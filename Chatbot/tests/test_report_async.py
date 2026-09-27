from __future__ import annotations

import asyncio
import io
import threading
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from src import api, reports, vision
from src.rate_limit import SlidingWindowRateLimiter
from src.vision import VisionAssessmentResult


def _image_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), color="green").save(buffer, format="JPEG")
    return buffer.getvalue()


def _report_result(*, image: bool = False) -> dict[str, object]:
    return {
        "report_id": "rpt_async_test",
        "created_at": "2026-09-27T00:00:00+00:00",
        "user_query": "Standing water",
        "image_filename": "rpt_async_test.jpg" if image else None,
        "latitude": None,
        "longitude": None,
        "location_accuracy": None,
        "detected_zone": None,
        "ai_visual_assessment": "Awaiting human verification.",
        "ai_risk_score": "Indeterminate",
        "status": "pending_verification",
        "language": "en",
    }


@pytest.fixture(autouse=True)
def isolated_report_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(
        api.app.state,
        "public_rate_limiter",
        SlidingWindowRateLimiter(
            {"ask": 100, "reports": 100}, window_seconds=60, max_keys=100
        ),
    )
    reports.init_reports_db()


def test_upload_decode_and_report_processing_run_off_event_loop_thread(monkeypatch):
    observed_threads: dict[str, int] = {}

    def validating_image_bytes(_image_bytes, extension):
        observed_threads["validation"] = threading.get_ident()
        return extension

    def saving_report(**_kwargs):
        observed_threads["report"] = threading.get_ident()
        return _report_result(image=True)

    monkeypatch.setattr(api, "validate_image_bytes", validating_image_bytes)
    monkeypatch.setattr(api, "save_report", saving_report)

    async def submit() -> tuple[int, httpx.Response]:
        event_loop_thread = threading.get_ident()
        transport = httpx.ASGITransport(app=api.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/reports",
                data={"user_query": "Standing water"},
                files={"photo": ("evidence.jpg", b"image-bytes", "image/jpeg")},
            )
        return event_loop_thread, response

    event_loop_thread, response = asyncio.run(submit())

    assert response.status_code == 200
    assert observed_threads["validation"] != event_loop_thread
    assert observed_threads["report"] != event_loop_thread


def test_slow_report_processing_does_not_block_lightweight_async_request(monkeypatch):
    processing_started = threading.Event()
    release_processing = threading.Event()

    def slow_save_report(**_kwargs):
        processing_started.set()
        assert release_processing.wait(timeout=2.0), "test did not release report worker"
        return _report_result()

    monkeypatch.setattr(api, "save_report", slow_save_report)

    async def exercise_routes() -> tuple[httpx.Response, httpx.Response]:
        transport = httpx.ASGITransport(app=api.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            report_task = asyncio.create_task(
                client.post("/reports", data={"user_query": "Standing water"})
            )
            try:
                started = await asyncio.to_thread(processing_started.wait, 1.0)
                assert started, "report processing did not start"
                live_response = await asyncio.wait_for(
                    client.get("/health/live"), timeout=0.5
                )
                assert not report_task.done()
            finally:
                release_processing.set()
            report_response = await asyncio.wait_for(report_task, timeout=2.0)
        return live_response, report_response

    live_response, report_response = asyncio.run(exercise_routes())

    assert live_response.status_code == 200
    assert live_response.json()["status"] == "alive"
    assert report_response.status_code == 200


def test_successful_async_submission_preserves_persistence_and_audit(monkeypatch):
    def successful_assessment(self, image_bytes, user_notes=None):
        return VisionAssessmentResult(
            assessment="possible_breeding_evidence",
            risk="Medium",
            evidence=["open container with standing water"],
            confidence="high",
            limitations=["requires field verification"],
            narrative_summary="AI advisory: possible breeding evidence; requires human verification.",
            success=True,
        )

    monkeypatch.setattr(
        vision.VisionAssessmentClient, "assess_image", successful_assessment
    )

    with TestClient(api.app) as client:
        monkeypatch.setattr(
            api.app.state,
            "public_rate_limiter",
            SlidingWindowRateLimiter(
                {"ask": 100, "reports": 100}, window_seconds=60, max_keys=100
            ),
        )
        response = client.post(
            "/reports",
            data={
                "user_query": "Standing water",
                "latitude": "19.9975",
                "longitude": "73.7898",
            },
            files={"photo": ("evidence.jpg", _image_bytes(), "image/jpeg")},
        )

    assert response.status_code == 200
    receipt = response.json()
    assert receipt["status"] == "pending_verification"
    assert receipt["ai_risk_score"] == "Medium"
    assert "latitude" not in receipt

    stored = reports.list_reports()[0]
    assert stored["report_id"] == receipt["report_id"]
    assert stored["status"] == "pending_verification"
    assert stored["verification_status"] == "pending_verification"
    assert stored["image_filename"]
    assert (reports.UPLOADS_DIR / stored["image_filename"]).is_file()
    events = reports.list_report_events(stored["report_id"])
    assert [event["event_type"] for event in events] == ["submitted"]


def test_vision_failure_remains_advisory_and_report_is_persisted(monkeypatch):
    def failing_assessment(self, image_bytes, user_notes=None):
        raise RuntimeError("vision unavailable")

    monkeypatch.setattr(vision.VisionAssessmentClient, "assess_image", failing_assessment)

    with TestClient(api.app) as client:
        monkeypatch.setattr(
            api.app.state,
            "public_rate_limiter",
            SlidingWindowRateLimiter(
                {"ask": 100, "reports": 100}, window_seconds=60, max_keys=100
            ),
        )
        response = client.post(
            "/reports",
            data={"user_query": "Standing water"},
            files={"photo": ("evidence.jpg", _image_bytes(), "image/jpeg")},
        )

    assert response.status_code == 200
    receipt = response.json()
    assert receipt["status"] == "pending_verification"
    assert receipt["ai_risk_score"] == "Indeterminate"

    stored = reports.list_reports()[0]
    assert stored["status"] == "pending_verification"
    assert stored["verified_by"] is None
    assert stored["verified_at"] is None
    assert stored["image_filename"]
    assert len(reports.list_report_events(stored["report_id"])) == 1


def test_rate_limited_report_never_reaches_upload_or_processing(monkeypatch):
    save_report = MagicMock(return_value=_report_result())
    read_photo = MagicMock(side_effect=AssertionError("upload must not be decoded"))
    monkeypatch.setattr(api, "save_report", save_report)
    monkeypatch.setattr(api, "_read_validated_photo", read_photo)

    with TestClient(api.app) as client:
        monkeypatch.setattr(
            api.app.state,
            "public_rate_limiter",
            SlidingWindowRateLimiter(
                {"ask": 100, "reports": 1}, window_seconds=60, max_keys=100
            ),
        )
        allowed = client.post("/reports", data={"user_query": "Allowed"})
        rejected = client.post(
            "/reports",
            data={"user_query": "Rejected"},
            files={"photo": ("evidence.jpg", b"must-not-be-read", "image/jpeg")},
        )

    assert allowed.status_code == 200
    assert rejected.status_code == 429
    assert save_report.call_count == 1
    read_photo.assert_not_called()
