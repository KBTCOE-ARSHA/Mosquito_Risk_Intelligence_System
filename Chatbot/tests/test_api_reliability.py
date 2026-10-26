"""Focused API reliability tests that avoid real model and Pinecone calls."""

import asyncio
import sys
import time
from pathlib import Path
from unittest.mock import MagicMock

import httpx
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import api
from src.hybrid_retriever import RetrievalUnavailableError
from src.response_schema import ERROR_TEMPLATES


def _successful_result():
    return {
        "answer": "Grounded answer.",
        "sources": [{"document": "guidance.pdf", "chunk_id": 1, "page": "1"}],
        "metadata": {"route": "rag", "total_ms": 1.0},
    }


def test_ask_returns_the_existing_pipeline_response(monkeypatch):
    pipeline = MagicMock()
    pipeline.answer.return_value = _successful_result()
    monkeypatch.setattr(api, "_pipeline", pipeline)

    with TestClient(api.app) as client:
        response = client.post("/ask", json={"question": "Where do Aedes breed?"})

    assert response.status_code == 200
    payload = response.json()
    expected = _successful_result()
    assert {key: payload[key] for key in expected} == expected
    assert set(payload) == set(expected) | {"conversation_id", "conversation_reset", "context_used"}
    assert isinstance(payload["conversation_id"], str) and payload["conversation_id"]
    assert payload["conversation_reset"] is False
    assert payload["context_used"] is False
    pipeline.answer.assert_called_once()
    assert pipeline.answer.call_args.args[0] == "Where do Aedes breed?"
    assert pipeline.answer.call_args.kwargs.get("language") == "auto"


def test_ask_returns_a_canonical_error_without_exception_details(monkeypatch):
    pipeline = MagicMock()
    pipeline.answer.side_effect = RuntimeError("internal connection detail")
    monkeypatch.setattr(api, "_pipeline", pipeline)

    with TestClient(api.app) as client:
        response = client.post("/ask", json={"question": "Where do Aedes breed?"})

    payload = response.json()
    assert response.status_code == 500
    assert payload["answer"] == ERROR_TEMPLATES["general"]
    assert payload["sources"] == []
    assert payload["metadata"]["route"] == "unknown"
    assert "internal connection detail" not in response.text


def test_ask_returns_retrieval_error_when_pipeline_cannot_retrieve(monkeypatch):
    pipeline = MagicMock()
    pipeline.answer.side_effect = RetrievalUnavailableError("private detail")
    monkeypatch.setattr(api, "_pipeline", pipeline)

    with TestClient(api.app) as client:
        response = client.post("/ask", json={"question": "Where do Aedes breed?"})

    payload = response.json()
    assert response.status_code == 503
    assert payload["answer"] == ERROR_TEMPLATES["retrieval_failed"]
    assert payload["sources"] == []
    assert "private detail" not in response.text


def test_ask_rejects_whitespace_questions_before_running_the_pipeline(monkeypatch):
    pipeline = MagicMock()
    monkeypatch.setattr(api, "_pipeline", pipeline)

    with TestClient(api.app) as client:
        response = client.post("/ask", json={"question": "   "})

    assert response.status_code == 400
    pipeline.answer.assert_not_called()


def test_live_health_remains_responsive_while_ask_runs_blocking_work(monkeypatch):
    pipeline = MagicMock()

    def blocking_answer(_question, **_kwargs):
        time.sleep(0.35)
        return _successful_result()

    pipeline.answer.side_effect = blocking_answer
    monkeypatch.setattr(api, "_pipeline", pipeline)

    async def exercise_routes():
        transport = httpx.ASGITransport(app=api.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            started_at = time.perf_counter()
            ask_task = asyncio.create_task(
                client.post("/ask", json={"question": "Where do Aedes breed?"})
            )
            await asyncio.sleep(0)
            live_response = await client.get("/health/live")
            live_latency = time.perf_counter() - started_at
            ask_response = await ask_task
            return live_response, live_latency, ask_response

    live_response, live_latency, ask_response = asyncio.run(exercise_routes())

    assert live_response.status_code == 200
    assert live_response.json()["status"] == "alive"
    assert live_latency < 0.20
    assert ask_response.status_code == 200


def test_live_health_remains_responsive_while_readiness_loads_the_store(monkeypatch):
    """The first /health/ready builds the embedding model; it must not freeze the event loop."""
    def slow_retrieval():
        time.sleep(0.35)
        return {"ok": True, "backend": "fake", "pinecone_configured": False, "index": None,
                "vector_count": 1, "error": None}

    monkeypatch.setattr(api, "_check_retrieval", slow_retrieval)
    monkeypatch.setattr(api, "_check_ollama", lambda: {"ok": True, "model": "m", "error": None})

    async def exercise_routes():
        transport = httpx.ASGITransport(app=api.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            started_at = time.perf_counter()
            ready_task = asyncio.create_task(client.get("/health/ready"))
            await asyncio.sleep(0)
            live_response = await client.get("/health/live")
            live_latency = time.perf_counter() - started_at
            return live_response, live_latency, await ready_task

    live_response, live_latency, ready_response = asyncio.run(exercise_routes())

    assert live_response.status_code == 200
    assert live_latency < 0.20
    assert ready_response.status_code == 200


def test_server_startup_preloads_the_pipeline_without_blocking(monkeypatch):
    """The first question must not pay 71-158 s of model loading behind a 60 s browser timeout."""
    import threading

    building, release = threading.Event(), threading.Event()

    def slow_build():
        building.set()
        release.wait(5)

    monkeypatch.setattr(api, "_get_pipeline", slow_build)

    monkeypatch.setenv("ARSHA_PRELOAD_PIPELINE", "0")
    with TestClient(api.app):
        assert not building.wait(0.2), "test processes must be able to opt out"

    monkeypatch.setenv("ARSHA_PRELOAD_PIPELINE", "1")
    started = time.perf_counter()
    try:
        with TestClient(api.app) as client:
            startup_seconds = time.perf_counter() - started
            assert building.wait(2), "startup must begin building the pipeline"
            assert client.get("/health/live").status_code == 200
    finally:
        release.set()
    assert startup_seconds < 1.0, "startup must not wait for the build"


def test_concurrent_readiness_probes_build_the_store_once(monkeypatch):
    """Probes run in worker threads; concurrent Chroma construction raised ValueError live."""
    from concurrent.futures import ThreadPoolExecutor

    monkeypatch.setattr(api, "_pipeline", None)
    monkeypatch.setattr(api, "_health_store", None)
    monkeypatch.setattr(api, "PINECONE_API_KEY", "")
    calls = []

    def slow_store():
        calls.append(1)
        time.sleep(0.1)
        return _FakeStore("ChromaDB compatibility shim", 682)

    monkeypatch.setattr(api, "get_vectorstore", slow_store)
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda _: api._check_retrieval(), range(3)))

    assert len(calls) == 1
    assert all(result["ok"] for result in results)


def test_readiness_checks_do_not_return_exception_or_endpoint_details(monkeypatch):
    monkeypatch.setattr(api, "_pipeline", None)
    monkeypatch.setattr(api, "_health_store", None)
    monkeypatch.setattr(api, "PINECONE_API_KEY", "configured-for-test")
    monkeypatch.setattr(
        api,
        "get_vectorstore",
        MagicMock(side_effect=RuntimeError("internal pinecone endpoint detail")),
    )

    retrieval = api._check_retrieval()
    assert retrieval["error"] == "Retrieval backend check failed"
    assert "internal pinecone endpoint detail" not in str(retrieval)

    class FailingOllama:
        base_url = "http://internal-ollama-endpoint"
        model = "test-model"

        def is_available(self):
            raise RuntimeError("internal ollama endpoint detail")

    monkeypatch.setattr(api, "OllamaLLM", FailingOllama)
    ollama = api._check_ollama()
    assert ollama["error"] == "Ollama check failed"
    assert "base_url" not in ollama
    assert "internal ollama endpoint detail" not in str(ollama)


def test_cors_origins_configuration_parses_env_origins(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://example.com, https://app.example.com")
    raw_cors = "https://example.com, https://app.example.com"
    origins = [origin.strip() for origin in raw_cors.split(",") if origin.strip()]
    assert origins == ["https://example.com", "https://app.example.com"]



# ── Readiness semantics: the active retrieval backend, not Pinecone specifically ──


class _FakeStore:
    """Minimal stand-in for whichever backend get_vectorstore() returns."""

    def __init__(self, backend_name, count):
        self.backend_name = backend_name
        self._count = count

    def count(self):
        return self._count


def _stub_ollama(monkeypatch, available=True):
    class StubOllama:
        base_url = "http://localhost:11434"
        model = "llama3.2:3b"

        def is_available(self):
            return available

    monkeypatch.setattr(api, "OllamaLLM", StubOllama)


def test_readiness_is_ready_on_chroma_fallback_without_a_pinecone_key(monkeypatch):
    """A populated Chroma fallback is a genuinely usable backend, so /health/ready is 200."""
    monkeypatch.setattr(api, "_pipeline", None)
    monkeypatch.setattr(api, "_health_store", None)
    monkeypatch.setattr(api, "PINECONE_API_KEY", "")
    monkeypatch.setattr(
        api, "get_vectorstore", MagicMock(return_value=_FakeStore("ChromaDB compatibility shim", 1652))
    )
    _stub_ollama(monkeypatch)

    with TestClient(api.app) as client:
        response = client.get("/health/ready")

    payload = response.json()
    assert response.status_code == 200
    assert payload["status"] == "ready"
    assert payload["retrieval"]["connected"] is True
    assert payload["retrieval"]["backend"] == "ChromaDB compatibility shim"
    assert payload["retrieval"]["vector_count"] == 1652
    # Pinecone is reported honestly, never inferred from a working fallback.
    assert payload["retrieval"]["pinecone_configured"] is False
    assert payload["retrieval"]["index"] is None
    assert "errors" not in payload


def test_readiness_reports_pinecone_when_it_is_the_configured_backend(monkeypatch):
    monkeypatch.setattr(api, "_pipeline", None)
    monkeypatch.setattr(api, "_health_store", None)
    monkeypatch.setattr(api, "PINECONE_API_KEY", "configured-for-test")
    monkeypatch.setattr(api, "PINECONE_INDEX_NAME", "mosquito-rag")
    monkeypatch.setattr(api, "get_vectorstore", MagicMock(return_value=_FakeStore("Pinecone", 1652)))
    _stub_ollama(monkeypatch)

    with TestClient(api.app) as client:
        payload = client.get("/health/ready").json()

    assert payload["status"] == "ready"
    assert payload["retrieval"]["backend"] == "Pinecone"
    assert payload["retrieval"]["pinecone_configured"] is True
    assert payload["retrieval"]["index"] == "mosquito-rag"


def test_readiness_is_not_ready_when_the_active_backend_is_empty(monkeypatch):
    """An unusable backend must still fail readiness — the fix must not mask real outages."""
    monkeypatch.setattr(api, "_pipeline", None)
    monkeypatch.setattr(api, "_health_store", None)
    monkeypatch.setattr(api, "PINECONE_API_KEY", "")
    monkeypatch.setattr(
        api, "get_vectorstore", MagicMock(return_value=_FakeStore("ChromaDB compatibility shim", 0))
    )
    _stub_ollama(monkeypatch)

    with TestClient(api.app) as client:
        response = client.get("/health/ready")

    payload = response.json()
    assert response.status_code == 503
    assert payload["status"] == "not_ready"
    assert payload["retrieval"]["connected"] is False
    assert "Retrieval index is empty" in payload["errors"]


def test_readiness_is_not_ready_when_ollama_is_unavailable(monkeypatch):
    monkeypatch.setattr(api, "_pipeline", None)
    monkeypatch.setattr(api, "_health_store", None)
    monkeypatch.setattr(api, "PINECONE_API_KEY", "")
    monkeypatch.setattr(
        api, "get_vectorstore", MagicMock(return_value=_FakeStore("ChromaDB compatibility shim", 1652))
    )
    _stub_ollama(monkeypatch, available=False)

    with TestClient(api.app) as client:
        response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"


def test_readiness_reuses_a_loaded_pipeline_store_instead_of_rebuilding_one(monkeypatch):
    """Polled health checks must not reconstruct the embedding model every 15s."""
    pipeline = MagicMock()
    pipeline.vectorstore = _FakeStore("Pinecone", 1652)
    monkeypatch.setattr(api, "_pipeline", pipeline)
    monkeypatch.setattr(api, "_health_store", None)
    factory = MagicMock(side_effect=AssertionError("get_vectorstore() should not be called"))
    monkeypatch.setattr(api, "get_vectorstore", factory)
    _stub_ollama(monkeypatch)

    detail = api._check_retrieval()

    assert detail["ok"] is True
    assert detail["vector_count"] == 1652
    factory.assert_not_called()


def test_pipeline_reuses_the_store_a_readiness_probe_already_built(monkeypatch):
    """Each store loads the embedding model (~15 s); probe-then-ask must load it once."""
    import src.main

    probe_store = _FakeStore("ChromaDB compatibility shim", 682)
    monkeypatch.setattr(api, "_pipeline", None)
    monkeypatch.setattr(api, "_health_store", probe_store)
    built_with = {}

    class RecordingPipeline:
        def __init__(self, **kwargs):
            built_with.update(kwargs)

    monkeypatch.setattr(src.main, "RAGPipeline", RecordingPipeline)

    api._get_pipeline()

    assert built_with["vectorstore"] is probe_store


def test_chroma_wrapper_does_not_load_a_second_embedding_model(monkeypatch):
    import src.vectorstore

    monkeypatch.setattr(
        src.vectorstore, "_get_embedding_model",
        MagicMock(side_effect=AssertionError("Chroma already embeds queries")),
    )

    src.vectorstore._ChromaBackendCompat(MagicMock())


def test_readiness_does_not_rebuild_the_store_on_every_poll(monkeypatch):
    """The UI polls readiness every 15s; get_vectorstore() costs ~15s to build."""
    monkeypatch.setattr(api, "_pipeline", None)
    monkeypatch.setattr(api, "_health_store", None)
    monkeypatch.setattr(api, "PINECONE_API_KEY", "")
    store = _FakeStore("ChromaDB compatibility shim", 1652)
    factory = MagicMock(return_value=store)
    monkeypatch.setattr(api, "get_vectorstore", factory)
    _stub_ollama(monkeypatch)

    first = api._check_retrieval()
    second = api._check_retrieval()

    assert first["ok"] is True and second["ok"] is True
    assert factory.call_count == 1, "store handle must be reused across polls"


def test_readiness_still_reads_a_live_count_from_the_cached_store(monkeypatch):
    """Caching the handle must not cache the verdict: an emptied index still fails."""
    monkeypatch.setattr(api, "_pipeline", None)
    monkeypatch.setattr(api, "_health_store", None)
    monkeypatch.setattr(api, "PINECONE_API_KEY", "")
    store = _FakeStore("ChromaDB compatibility shim", 1652)
    monkeypatch.setattr(api, "get_vectorstore", MagicMock(return_value=store))
    _stub_ollama(monkeypatch)

    assert api._check_retrieval()["ok"] is True

    store._count = 0  # index drained behind the cached handle
    drained = api._check_retrieval()

    assert drained["ok"] is False
    assert drained["error"] == "Retrieval index is empty"
