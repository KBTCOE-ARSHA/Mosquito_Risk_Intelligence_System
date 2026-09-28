"""Security regression tests for isolated citizen hotspot reports."""

from __future__ import annotations

import hashlib
import io
import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import api, auth, reports, vision
from src.vision import VisionAssessmentResult


def image_bytes(image_format: str) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), color="green").save(buffer, format=image_format)
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def isolated_reports_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")

    # Mock vision client by default to return a deterministic fast result
    def _mock_assess(self, image_bytes, user_notes=None):
        if not image_bytes:
            return VisionAssessmentResult(
                assessment="indeterminate",
                risk="Indeterminate",
                narrative_summary="No photo attached.",
                success=True,
            )
        return VisionAssessmentResult(
            assessment="possible_breeding_evidence",
            risk="Medium",
            evidence=["open container with standing water"],
            confidence="high",
            limitations=["larvae not directly visible"],
            narrative_summary="AI Visual Evidence: Possible mosquito breeding evidence identified. Visible Features: open container with standing water. Assessed Visual Risk: Medium (Confidence: high). Note: Unverified observational AI screening; requires field verification by a vector control officer.",
            success=True,
        )

    monkeypatch.setattr(vision.VisionAssessmentClient, "assess_image", _mock_assess)
    reports.init_reports_db()
    auth.create_staff_user(
        staff_id="staff_reports_admin",
        name="Reports Admin",
        role=auth.Role.ADMIN,
        token="test-staff-token",
        scope_zones=None,
    )


@pytest.fixture
def client():
    with TestClient(api.app) as test_client:
        yield test_client


@pytest.fixture
def staff_headers():
    return {api.REPORTS_ADMIN_HEADER: "test-staff-token"}


def submit_report(client: TestClient, *, photo_format: str | None = None):
    data = {"user_query": "Stagnant water near ward 5", "latitude": "19.9975", "longitude": "73.7898", "location_accuracy": "12.5"}
    if photo_format is None:
        return client.post("/reports", data=data)
    extension = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}[photo_format]
    mime = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}[photo_format]
    return client.post("/reports", data=data, files={"photo": (f"hotspot.{extension}", image_bytes(photo_format), mime)})


def test_public_submission_returns_a_privacy_preserving_receipt(client):
    response = submit_report(client, photo_format="JPEG")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "pending_verification"
    assert "image_url" not in payload
    assert "latitude" not in payload
    assert "admin_notes" not in payload


def test_unauthenticated_report_listing_and_updates_are_rejected(client):
    report_id = submit_report(client).json()["report_id"]

    assert client.get("/reports").status_code == 401
    assert client.patch(f"/reports/{report_id}", json={"status": "verified"}).status_code == 401


def test_report_administration_fails_closed_when_staff_is_unconfigured(client):
    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        conn.execute("DELETE FROM staff_users")
    assert client.get("/reports", headers={"Authorization": "Bearer test-staff-token"}).status_code == 503


def test_authorized_staff_can_list_and_update_reports(client, staff_headers):
    report_id = submit_report(client).json()["report_id"]

    listed = client.get("/reports", headers=staff_headers)
    assert listed.status_code == 200
    assert listed.json()["reports"][0]["report_id"] == report_id

    updated = client.patch(
        f"/reports/{report_id}",
        headers=staff_headers,
        json={"status": "verified", "admin_notes": "Field inspection completed."},
    )
    assert updated.status_code == 200
    assert updated.json()["verified_by"] == "staff_reports_admin"
    assert updated.json()["verified_at"] is not None


def test_listing_rejects_unbounded_limit_and_invalid_status(client, staff_headers):
    assert client.get("/reports?limit=-1", headers=staff_headers).status_code == 422
    assert client.get("/reports?status=anything", headers=staff_headers).status_code == 422


@pytest.mark.parametrize("image_format", ["JPEG", "PNG", "WEBP"])
def test_valid_supported_images_are_accepted(client, image_format):
    response = submit_report(client, photo_format=image_format)
    assert response.status_code == 200


def test_spoofed_mime_and_malformed_image_are_rejected(client):
    spoofed = client.post(
        "/reports",
        data={"user_query": "photo"},
        files={"photo": ("hotspot.jpg", image_bytes("JPEG"), "image/png")},
    )
    malformed = client.post(
        "/reports",
        data={"user_query": "photo"},
        files={"photo": ("hotspot.jpg", b"not-an-image", "image/jpeg")},
    )
    corrupt_crc = bytearray(image_bytes("PNG"))
    corrupt_crc[corrupt_crc.index(b"IDAT") + 4] ^= 0x01
    corrupt_png = client.post(
        "/reports",
        data={"user_query": "photo"},
        files={"photo": ("hotspot.png", bytes(corrupt_crc), "image/png")},
    )

    assert spoofed.status_code == 422
    assert malformed.status_code == 422
    assert corrupt_png.status_code == 422


def test_oversized_and_dangerous_filename_uploads_are_rejected(client):
    oversized = client.post(
        "/reports",
        data={"user_query": "photo"},
        files={"photo": ("hotspot.jpg", b"x" * (reports.MAX_IMAGE_BYTES + 1), "image/jpeg")},
    )
    dangerous_extension = client.post(
        "/reports",
        data={"user_query": "photo"},
        files={"photo": ("hotspot.html", image_bytes("JPEG"), "image/jpeg")},
    )

    assert oversized.status_code == 413
    assert dangerous_extension.status_code == 422
    with pytest.raises(reports.ReportValidationError):
        reports.validate_uploaded_filename("../../hotspot.jpg")


def test_failed_database_persistence_removes_stored_upload(monkeypatch):
    reports.init_reports_db()
    monkeypatch.setattr(reports, "init_reports_db", lambda: None)
    monkeypatch.setattr(reports.sqlite3, "connect", lambda *_args, **_kwargs: (_ for _ in ()).throw(sqlite3.OperationalError("db unavailable")))

    with pytest.raises(sqlite3.OperationalError):
        reports.save_report(image_bytes=image_bytes("JPEG"), image_extension=".jpg", user_query="photo")

    assert list(reports.UPLOADS_DIR.glob("*")) == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("latitude", "90.1"),
        ("latitude", "-90.1"),
        ("longitude", "180.1"),
        ("longitude", "-180.1"),
        ("location_accuracy", "-0.1"),
    ],
)
def test_invalid_gps_values_are_rejected(client, field, value):
    data = {"user_query": "location", "latitude": "19.9", "longitude": "73.8", "location_accuracy": "10"}
    data[field] = value
    assert client.post("/reports", data=data).status_code == 422


def test_valid_gps_is_rounded_and_report_operations_do_not_modify_hotspots_db(client):
    hotspots_db = PROJECT_ROOT / "data" / "structured" / "hotspots.db"
    before_hash = hashlib.sha256(hotspots_db.read_bytes()).hexdigest()

    response = client.post(
        "/reports",
        data={"user_query": "location", "latitude": "19.99754", "longitude": "73.78984", "location_accuracy": "12.56"},
    )

    assert response.status_code == 200
    assert hashlib.sha256(hotspots_db.read_bytes()).hexdigest() == before_hash
    stored = reports.list_reports()[0]
    assert stored["latitude"] == 19.9975
    assert stored["longitude"] == 73.7898
    assert stored["location_accuracy"] == 12.6


def test_report_images_require_staff_authorization(client, staff_headers):
    report_id = submit_report(client, photo_format="PNG").json()["report_id"]

    assert client.get(f"/reports/{report_id}/image").status_code == 401
    authorized = client.get(f"/reports/{report_id}/image", headers=staff_headers)
    assert authorized.status_code == 200
    assert authorized.headers["content-type"] == "image/png"
    assert authorized.headers["x-content-type-options"] == "nosniff"
    assert client.get("/reports/rpt_000000000000/image", headers=staff_headers).status_code == 404
    assert client.get(f"/static/uploads/{report_id}.png").status_code == 404


def test_cors_allows_configured_origin_and_rejects_other_origin(client):
    allowed_origin = api.CORS_ORIGINS[0]
    allowed = client.options(
        "/reports",
        headers={"Origin": allowed_origin, "Access-Control-Request-Method": "POST"},
    )
    denied = client.options(
        "/reports",
        headers={"Origin": "https://untrusted.example", "Access-Control-Request-Method": "POST"},
    )

    assert allowed.headers.get("access-control-allow-origin") == allowed_origin
    assert denied.headers.get("access-control-allow-origin") is None


def test_photo_submission_with_vision_evidence_in_receipt(client):
    response = submit_report(client, photo_format="JPEG")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "pending_verification"
    assert payload["ai_risk_score"] == "Medium"
    assert "open container with standing water" in payload["ai_visual_assessment"]
    assert "AI Visual Evidence:" in payload["ai_visual_assessment"]


def test_photo_submission_vision_failure_leaves_report_pending_and_indeterminate(client, monkeypatch):
    def _mock_failing_assess(self, image_bytes, user_notes=None):
        return VisionAssessmentResult(
            assessment="indeterminate",
            risk="Indeterminate",
            narrative_summary="Photo logged for surveillance inspection. AI visual assessment unavailable or inconclusive; awaiting manual inspection by a Nashik vector control officer.",
            success=False,
            error="Connection timeout",
        )

    monkeypatch.setattr(vision.VisionAssessmentClient, "assess_image", _mock_failing_assess)
    response = submit_report(client, photo_format="WEBP")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "pending_verification"
    assert payload["ai_risk_score"] == "Indeterminate"
    assert "inconclusive" in payload["ai_visual_assessment"]

