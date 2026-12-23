from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests
from fastapi.testclient import TestClient

from src import api, llm


@pytest.mark.parametrize("provider", ["ollama", "compatible"])
def test_selected_provider_on_ready_and_ask(monkeypatch, provider):
    for key, value in dict(LLM_PROVIDER=provider, LLM_BASE_URL="https://example.test/v1",
                           LLM_MODEL="demo", LLM_API_KEY="dummy-private",
                           ALLOW_EXTERNAL_TEXT="true", OLLAMA_MODEL="demo",
                           OLLAMA_BASE_URL="http://localhost:11434").items():
        monkeypatch.setenv(key, value)
    generator = llm.create_text_generator()
    response = Mock(status_code=200)
    response.json.return_value = {"done": True, "response": "answer", "choices": [
        {"finish_reason": "stop", "message": {"content": "answer"}}]}
    post = Mock(return_value=response)
    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr(requests.Session, "post", post)
    monkeypatch.setattr(llm.OllamaLLM, "is_available", lambda self: True)

    def answer(question, user_context, **kwargs):
        result = llm.generate_public(generator, question, SimpleNamespace(user_context=user_context))
        return dict(answer=result["response"], sources=[], metadata={"route": "general"})

    monkeypatch.setattr(api, "_pipeline", SimpleNamespace(answer=answer, llm=generator))
    monkeypatch.setattr(api, "structured_data_ready", lambda: True)
    monkeypatch.setattr(api, "_check_retrieval", lambda: dict(
        ok=True, backend="fixture", vector_count=1, pinecone_configured=False, index=None))
    with TestClient(api.app) as client:
        ready = client.get("/health/ready")
        assert ready.status_code == 200
        assert ready.json()["text_provider"]["provider"] == provider
        assert "dummy-private" not in ready.text
        post.assert_not_called()
        result = client.post("/ask", json={"question": "What is the capital of France?"})
        assert result.status_code == 200
        assert result.json()["answer"] == "answer"
        post.assert_called_once()


def test_cloud_deadline_holds_own_capacity_until_worker_finishes(monkeypatch):
    import asyncio
    import threading
    import time

    local = threading.BoundedSemaphore(1)
    cloud = threading.BoundedSemaphore(1)
    monkeypatch.setattr(api.inference_capacity, "slots", local)
    monkeypatch.setattr(api.inference_capacity, "compatible_slots", cloud)
    monkeypatch.setenv("LLM_PROVIDER", "compatible")
    monkeypatch.setenv("ASK_INFERENCE_BUDGET_SECONDS", "0.2")
    release = threading.Event()
    monkeypatch.setattr(api, "_answer_with_pipeline", lambda: release.wait(2))

    async def check():
        try:
            with pytest.raises(api.InferenceBusy):
                await api._admit_chat(object(), time.perf_counter())
            assert not cloud.acquire(False)
            assert local.acquire(False)
        finally:
            release.set()
        await asyncio.sleep(0.1)
        assert cloud.acquire(False)

    asyncio.run(check())


def test_invalid_startup_config_is_safe_and_stable(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "compatible")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr(api, "_pipeline", None)
    monkeypatch.setattr(api, "structured_data_ready", lambda: True)
    answer = Mock(side_effect=AssertionError("invalid configuration reached pipeline"))
    monkeypatch.setattr(api, "_answer_with_pipeline", answer)
    with TestClient(api.app) as client:
        monkeypatch.setenv("LLM_PROVIDER", "ollama")
        monkeypatch.setattr(llm.OllamaLLM, "is_available", lambda self: True)
        ready = client.get("/health/ready")
        assert ready.json()["text_provider"]["provider"] == "invalid"
        reply = client.post("/ask", json={"question": "Hello"})
        assert reply.status_code == 503
        assert reply.json()["metadata"]["provider_error"] == "configuration"
        answer.assert_not_called()


@pytest.mark.parametrize("status", [200, 401, 429])
def test_hosted_general_pipeline_with_mock_transport(monkeypatch, status):
    from src.prompt_builder import PromptBuilder
    from tests.test_pipeline_routes import build_fake_pipeline

    for key, value in dict(LLM_PROVIDER="compatible", LLM_BASE_URL="https://example.test/v1",
                           LLM_MODEL="demo", LLM_API_KEY="dummy-private",
                           ALLOW_EXTERNAL_TEXT="true").items():
        monkeypatch.setenv(key, value)
    pipeline = build_fake_pipeline()
    pipeline.prompt_builder = PromptBuilder()
    pipeline.llm = llm.create_text_generator()
    monkeypatch.setattr(api, "_pipeline", pipeline)
    response = Mock(status_code=status)
    response.json.return_value = {"choices": [
        {"finish_reason": "stop", "message": {"content": "Paris is the capital of France."}}]}
    post = Mock(return_value=response)
    monkeypatch.setattr(requests.Session, "post", post)
    with TestClient(api.app) as client:
        result = client.post("/ask", json={"question": "What is the capital of France?"})
        post.assert_called_once()
        assert "dummy-private" not in result.text
        if status == 200:
            assert result.status_code == 200 and "Paris" in result.json()["answer"]
        else:
            assert result.status_code == 503
            expected = "credentials" if status == 401 else "rate_limit"
            assert result.json()["metadata"]["provider_error"] == expected
            assert ("Retry-After" in result.headers) == (status == 429)
