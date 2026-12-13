"""Offline inference admission and cancellation checks."""
import asyncio
import threading
import time
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from src import api, inference_capacity


def test_busy_chat_returns_prompt_retry_and_recovers(monkeypatch):
    slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(inference_capacity, "slots", slots)
    pipeline = Mock()
    pipeline.answer.return_value = dict(answer="Done", metadata={}, sources=[])
    monkeypatch.setattr(api, "_pipeline", pipeline)
    with TestClient(api.app) as client:
        with slots:
            response = client.post("/ask", json={"question": "Hello"})
            assert response.status_code == 503
            assert response.headers["retry-after"] == "5"
            assert response.json()["metadata"]["error_type"] == "inference_busy"
            pipeline.answer.assert_not_called()
            assert client.get("/health/live").status_code == 200
        assert client.post("/ask", json={"question": "Hello"}).status_code == 200


def test_cancelled_chat_holds_slot_until_worker_finishes(monkeypatch):
    started, finish = threading.Event(), threading.Event()
    slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(inference_capacity, "slots", slots)

    def work():
        started.set()
        assert finish.wait(5)

    monkeypatch.setattr(api, "_answer_with_pipeline", work)

    async def exercise():
        task = asyncio.create_task(api._admit_chat(object(), time.perf_counter()))
        try:
            assert await asyncio.to_thread(started.wait, 3)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            with pytest.raises(api.InferenceBusy):
                await api._admit_chat(object(), time.perf_counter())
        finally:
            finish.set()
        assert await asyncio.to_thread(slots.acquire, True, 3)
        slots.release()

    asyncio.run(exercise())


def test_expired_request_skips_pipeline_and_releases_capacity(monkeypatch):
    slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(inference_capacity, "slots", slots)
    work = Mock()
    monkeypatch.setattr(api, "_answer_with_pipeline", work)
    monkeypatch.setenv("ASK_INFERENCE_BUDGET_SECONDS", "1")
    with pytest.raises(api.InferenceBusy):
        asyncio.run(api._admit_chat(object(), time.perf_counter() - 2))
    work.assert_not_called()
    assert slots.acquire(False)
    slots.release()
