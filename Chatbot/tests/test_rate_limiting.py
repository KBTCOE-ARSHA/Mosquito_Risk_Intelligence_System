from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import api
from src.rate_limit import (
    PublicRateLimitSettings,
    SlidingWindowRateLimiter,
    build_public_rate_limiter,
)


def _limiter(*, ask: int = 2, reports: int = 2, window: int = 60):
    return SlidingWindowRateLimiter(
        {"ask": ask, "reports": reports},
        window_seconds=window,
        max_keys=100,
    )


def _answer():
    return {
        "answer": "Grounded answer.",
        "sources": [],
        "metadata": {"route": "rag", "total_ms": 1.0},
    }


def test_normal_ask_requests_are_allowed(monkeypatch):
    pipeline = MagicMock()
    pipeline.answer.return_value = _answer()
    monkeypatch.setattr(api, "_pipeline", pipeline)

    with TestClient(api.app) as client:
        monkeypatch.setattr(api.app.state, "public_rate_limiter", _limiter(ask=2))
        assert client.post("/ask", json={"question": "First"}).status_code == 200
        assert client.post("/ask", json={"question": "Second"}).status_code == 200

    assert pipeline.answer.call_count == 2


def test_ask_burst_returns_429_before_expensive_pipeline(monkeypatch):
    pipeline = MagicMock()
    pipeline.answer.return_value = _answer()
    monkeypatch.setattr(api, "_pipeline", pipeline)

    with TestClient(api.app) as client:
        monkeypatch.setattr(api.app.state, "public_rate_limiter", _limiter(ask=1))
        assert client.post("/ask", json={"question": "Allowed"}).status_code == 200
        rejected = client.post("/ask", json={"question": "Rejected"})

    assert rejected.status_code == 429
    assert rejected.json() == {"detail": "Too many requests. Please try again later."}
    assert rejected.headers["retry-after"] == "60"
    assert pipeline.answer.call_count == 1


def test_normal_report_requests_are_allowed(monkeypatch):
    save_report = MagicMock(
        return_value={"report_id": "rpt_test", "status": "pending_verification"}
    )
    monkeypatch.setattr(api, "save_report", save_report)
    monkeypatch.setattr(api, "public_report_view", lambda report: dict(report))

    with TestClient(api.app) as client:
        monkeypatch.setattr(api.app.state, "public_rate_limiter", _limiter(reports=2))
        assert client.post("/reports", data={"user_query": "First"}).status_code == 200
        assert client.post("/reports", data={"user_query": "Second"}).status_code == 200

    assert save_report.call_count == 2


def test_report_burst_returns_429_before_upload_or_report_processing(monkeypatch):
    save_report = MagicMock(
        return_value={"report_id": "rpt_test", "status": "pending_verification"}
    )
    read_photo = MagicMock(side_effect=AssertionError("upload must not be decoded"))
    monkeypatch.setattr(api, "save_report", save_report)
    monkeypatch.setattr(api, "public_report_view", lambda report: dict(report))
    monkeypatch.setattr(api, "_read_validated_photo", read_photo)

    with TestClient(api.app) as client:
        monkeypatch.setattr(api.app.state, "public_rate_limiter", _limiter(reports=1))
        assert client.post("/reports", data={"user_query": "Allowed"}).status_code == 200
        rejected = client.post(
            "/reports",
            data={"user_query": "Rejected"},
            files={"photo": ("evidence.jpg", b"not-read", "image/jpeg")},
        )

    assert rejected.status_code == 429
    assert save_report.call_count == 1
    read_photo.assert_not_called()


def test_environment_configuration_can_be_overridden_for_tests(monkeypatch):
    monkeypatch.setenv("PUBLIC_ASK_RATE_LIMIT_REQUESTS", "3")
    monkeypatch.setenv("PUBLIC_REPORTS_RATE_LIMIT_REQUESTS", "4")
    monkeypatch.setenv("PUBLIC_RATE_LIMIT_WINDOW_SECONDS", "5")
    monkeypatch.setenv("PUBLIC_RATE_LIMIT_MAX_KEYS", "6")

    settings = PublicRateLimitSettings.from_env()

    assert settings == PublicRateLimitSettings(
        ask_requests=3, report_requests=4, window_seconds=5, max_keys=6
    )
    assert build_public_rate_limiter(settings).check("ask", "test-client").allowed


def test_limiter_state_expires_and_resets():
    now = [100.0]
    limiter = SlidingWindowRateLimiter(
        {"ask": 1}, window_seconds=10, max_keys=2, clock=lambda: now[0]
    )

    assert limiter.check("ask", "client-a").allowed
    assert not limiter.check("ask", "client-a").allowed
    now[0] = 110.0
    assert limiter.check("ask", "client-a").allowed
    limiter.reset()
    assert limiter.check("ask", "client-a").allowed


def test_spoofed_identity_headers_do_not_bypass_public_limit(monkeypatch):
    pipeline = MagicMock()
    pipeline.answer.return_value = _answer()
    monkeypatch.setattr(api, "_pipeline", pipeline)

    with TestClient(api.app) as client:
        monkeypatch.setattr(api.app.state, "public_rate_limiter", _limiter(ask=1))
        assert client.post("/ask", json={"question": "Allowed"}).status_code == 200
        rejected = client.post(
            "/ask",
            json={"question": "Spoofed"},
            headers={
                "X-Role": "admin",
                "X-User-Role": "administrator",
                "X-Forwarded-For": "203.0.113.20",
            },
        )

    assert rejected.status_code == 429
    assert pipeline.answer.call_count == 1


def test_protected_workflow_posts_are_not_rate_limited(monkeypatch):
    with TestClient(api.app) as client:
        monkeypatch.setattr(
            api.app.state, "public_rate_limiter", _limiter(ask=1, reports=1)
        )
        responses = [
            client.post(
                "/hotspot-candidates/candidate-1/decision",
                json={
                    "status": "accepted",
                    "review_reason": "Test",
                    "expected_status": "pending_operational_review",
                },
            )
            for _ in range(3)
        ]

    assert all(response.status_code != 429 for response in responses)
