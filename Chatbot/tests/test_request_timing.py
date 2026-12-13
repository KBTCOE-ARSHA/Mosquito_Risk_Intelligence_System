"""Verify the HTTP outcome and timing row agree, including failures outside ask()."""
import asyncio
import json
from unittest.mock import Mock
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from src import api, request_timing


@pytest.fixture
def timed_client(monkeypatch, tmp_path):
    log = tmp_path / "timings.jsonl"
    monkeypatch.setattr(request_timing, "_LOG", log)
    pipeline = Mock()
    pipeline.answer.return_value = dict(answer="private reply", sources=[], metadata={"route": "general"})
    monkeypatch.setattr(api, "_pipeline", pipeline)
    monkeypatch.setenv("PUBLIC_ASK_RATE_LIMIT_REQUESTS", "10")
    with TestClient(api.app) as client:
        yield client, log, pipeline


def check_rows(log, pairs):
    raw = log.read_text(encoding="utf8")
    assert "private" not in raw
    rows = [json.loads(line) for line in raw.splitlines()]
    assert len(rows) == len(pairs)
    for row, (response, failure) in zip(rows, pairs):
        assert row["request_id"] == str(UUID(response.headers["X-Request-ID"]))
        assert row["status"] == response.status_code
        assert row["failure"] == failure
        assert row["response_complete"]
        assert row["total_ms"] >= row["stages_ms"]["response_start"]


def test_invalid_pipeline_result_and_recovery(timed_client, caplog):
    client, log, pipeline = timed_client
    pipeline.answer.side_effect = [
        dict(sources=[], metadata={"route": "private route"}, extra="private answer"),
        RuntimeError("private reason"),
        dict(answer="private answer", metadata={}, sources=[]),
    ]
    responses = [client.post("/ask", json={"question": "private", "request_id": "private"})
                 for _ in range(3)]
    assert [r.status_code for r in responses] == [500, 500, 200]
    assert "private" not in responses[0].text + caplog.text
    check_rows(log, list(zip(responses, ["response_validation", "pipeline_error", None])))


def test_early_rejections_and_rate_limit(timed_client, monkeypatch):
    from src.rate_limit import SlidingWindowRateLimiter
    client, log, pipeline = timed_client
    monkeypatch.setattr(api.app.state, "public_rate_limiter",
                        SlidingWindowRateLimiter({"ask": 3}, window_seconds=60, max_keys=10))
    client.get("/health/live")
    responses = [client.post("/ask", json=body) for body in (
        {}, {"question": " "}, {"question": "x" * 70000}, {"question": "private"})]
    assert [r.status_code for r in responses] == [422, 400, 413, 429]
    check_rows(log, list(zip(responses, ["request_validation", "bad_request",
                                         "body_too_large", "rate_limited"])))
    pipeline.answer.assert_not_called()


def test_failed_timing_write_does_not_change_response(timed_client, monkeypatch):
    client, _, _ = timed_client
    monkeypatch.setattr(request_timing, "write", Mock(side_effect=OSError("private")))
    assert client.post("/ask", json={"question": "hello"}).status_code == 200


def test_dependency_failure_is_logged_once(timed_client):
    client, log, pipeline = timed_client
    pipeline.answer.return_value = dict(answer="Unavailable", sources=[],
                                        metadata={"error_type": "llm_unavailable"})
    response = client.post("/ask", json={"question": "private"})
    assert response.status_code == 503
    check_rows(log, [(response, "llm_unavailable")])


def test_interrupted_response_keeps_sent_status_and_marks_incomplete(tmp_path, monkeypatch):
    log = tmp_path / "partial.jsonl"
    monkeypatch.setattr(request_timing, "_LOG", log)

    async def partial(scope, receive, send):
        await send({"type": "http.response.start", "status": 200})
        await send({"type": "http.response.body", "body": b"private", "more_body": True})
        raise OSError("private disconnect")

    async def send(message):
        pass

    scope = {"type": "http", "method": "POST", "path": "/ask"}
    with pytest.raises(OSError):
        asyncio.run(request_timing.AskTimingMiddleware(partial)(scope, None, send))
    raw = log.read_text(encoding="utf8")
    assert "private" not in raw
    row = json.loads(raw)
    assert row["status"] == 200
    assert row["failure"] == "response_interrupted"
    assert row["response_complete"] is False
