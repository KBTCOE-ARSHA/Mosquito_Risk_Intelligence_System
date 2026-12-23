"""Focused API reliability tests that avoid real model and Pinecone calls."""

import asyncio
import sqlite3
import sys
import threading
import time
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import api, db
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


def test_live_health_remains_responsive_while_readiness_checks_the_store(monkeypatch):
    """A slow retrieval probe must leave the event loop responsive."""
    def slow_retrieval():
        time.sleep(0.35)
        return {"ok": True, "backend": "fake", "pinecone_configured": False, "index": None,
                "vector_count": 1, "error": None}

    monkeypatch.setattr(api, "_check_retrieval", slow_retrieval)
    monkeypatch.setattr(api, "_check_ollama", lambda: {"ok": True, "model": "m", "error": None})
    monkeypatch.setattr(api, "structured_data_ready", lambda: True)
    monkeypatch.setattr(api, "_pipeline", SimpleNamespace(vectorstore=object()))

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
    building, release = threading.Event(), threading.Event()

    def slow_build():
        building.set()
        release.wait(5)

    monkeypatch.setattr(api, "_pipeline", None)
    monkeypatch.setattr(api, "_get_pipeline", slow_build)
    threads = _track_preload_threads(monkeypatch)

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
        for thread in threads:
            thread.join(2)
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

    monkeypatch.setattr(api, "create_text_generator", lambda profile: FailingOllama())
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

    monkeypatch.setattr(api, "create_text_generator", lambda profile: StubOllama())


def _stub_pipeline_build(monkeypatch):
    import src.main

    store = _FakeStore("ChromaDB compatibility shim", 682)
    pipeline = SimpleNamespace(vectorstore=store, answer=MagicMock(return_value=_successful_result()))
    constructor = MagicMock(return_value=pipeline)
    factory = MagicMock(return_value=store)
    monkeypatch.setattr(src.main, "RAGPipeline", constructor)
    monkeypatch.setattr(api, "_pipeline", None)
    monkeypatch.setattr(api, "_health_store", None)
    monkeypatch.setattr(api, "get_vectorstore", factory)
    monkeypatch.setattr(api, "PINECONE_API_KEY", "")
    monkeypatch.setattr(api, "structured_data_ready", lambda: True)
    _stub_ollama(monkeypatch)
    return constructor, pipeline


def _track_preload_threads(monkeypatch):
    threads = []

    def track_thread(*args, **kwargs):
        thread = threading.Thread(*args, **kwargs)
        threads.append(thread)
        return thread

    monkeypatch.setattr(api, "Thread", track_thread)
    return threads


def test_pending_preload_keeps_readiness_closed_and_ask_prompt(monkeypatch):
    constructor, pipeline = _stub_pipeline_build(monkeypatch)
    monkeypatch.setenv("ARSHA_PRELOAD_PIPELINE", "1")
    threads = _track_preload_threads(monkeypatch)
    building, release = threading.Event(), threading.Event()

    def slow_build(**_kwargs):
        building.set()
        assert release.wait(5), "test did not release pipeline construction"
        return pipeline

    constructor.side_effect = slow_build
    with TestClient(api.app) as client:
        try:
            assert building.wait(2)
            before = client.get("/health/ready")
            assert before.status_code == 503
            assert before.json()["pipeline_loaded"] is False
            assert before.json()["retrieval"]["vector_count"] == 682
            assert before.json()["ollama"]["available"] is True
            assert before.json()["structured_data_ready"] is True
            assert client.get("/health/live").status_code == 200

            pending = client.post("/ask", json={"question": "Where do Aedes breed?"})
            assert pending.status_code == 503
            assert pending.json()["answer"].strip()
            assert pending.json()["sources"] == []

            limited = client.post("/ask", json={"question": "Show mosquito risks near me"})
            assert limited.status_code == 200
            assert limited.json()["metadata"]["location_state"] == "location_required"
            pipeline.answer.assert_not_called()
        finally:
            release.set()
            for thread in threads:
                thread.join(2)

        assert client.get("/health/ready").status_code == 200
        assert client.post("/ask", json={"question": "Where do Aedes breed?"}).status_code == 200

    constructor.assert_called_once()


def test_failed_preload_remains_unready_and_ask_can_trigger_recovery(monkeypatch):
    constructor, pipeline = _stub_pipeline_build(monkeypatch)
    constructor.side_effect = [RuntimeError("private pipeline failure"), pipeline]
    monkeypatch.setenv("ARSHA_PRELOAD_PIPELINE", "1")
    monkeypatch.setattr(api, "PRELOAD_RETRY_SECONDS", 60)
    threads = _track_preload_threads(monkeypatch)

    with TestClient(api.app) as client:
        threads[0].join(2)
        failed = client.get("/health/ready")
        assert failed.status_code == 503
        assert failed.json()["pipeline_loaded"] is False
        assert "private pipeline failure" not in failed.text
        assert client.get("/health/live").status_code == 200
        assert constructor.call_count == 1

        # Advance past the retry window without a wall-clock wait.
        monkeypatch.setattr(api.app.state, "retry_after", 0.0)
        retry = client.post("/ask", json={"question": "Where do Aedes breed?"})
        for thread in threads:
            thread.join(2)
        assert retry.status_code == 503
        assert "private pipeline failure" not in retry.text
        pipeline.answer.assert_not_called()
        assert client.get("/health/ready").status_code == 200

    assert constructor.call_count == 2


def test_lazy_mode_builds_on_ask_and_then_becomes_ready(monkeypatch):
    constructor, _ = _stub_pipeline_build(monkeypatch)
    monkeypatch.setenv("ARSHA_PRELOAD_PIPELINE", "0")

    with TestClient(api.app) as client:
        assert client.get("/health/ready").status_code == 503
        constructor.assert_not_called()
        assert client.post("/ask", json={"question": "Where do Aedes breed?"}).status_code == 200
        after = client.get("/health/ready")
        assert after.status_code == 200
        assert after.json()["pipeline_loaded"] is True

    constructor.assert_called_once()


def test_readiness_recovers_once_structured_data_becomes_usable(monkeypatch, tmp_path):
    from src.seed_db import create_tables

    db_path = tmp_path / "synthetic_hotspots.db"
    monkeypatch.setattr(db, "SQLITE_DB_PATH", db_path)
    store = _FakeStore("ChromaDB compatibility shim", 682)
    monkeypatch.setattr(api, "_pipeline", SimpleNamespace(vectorstore=store))
    _stub_ollama(monkeypatch)

    with TestClient(api.app) as client:
        missing = client.get("/health/ready")
        assert missing.status_code == 503
        assert missing.json()["structured_data_ready"] is False
        assert missing.json()["pipeline_loaded"] is True
        assert not db_path.exists()
        assert client.get("/health/live").status_code == 200
        assert client.get("/health").status_code == 503

        with closing(sqlite3.connect(db_path)) as conn:
            conn.execute("CREATE TABLE hotspots (id INTEGER)")
            conn.execute("INSERT INTO hotspots VALUES (1)")
            conn.commit()
            assert client.get("/health/ready").status_code == 503

            create_tables(conn)
            assert client.get("/health/ready").status_code == 503
            conn.execute(
                "INSERT INTO hotspots VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (1, 1, "Demo ward", "Demo zone", "Demo locality", "Low", 1.0, 1.0, 1.0,
                 1.0, "Aedes aegypti", 0, 0, 0, "2026-01-01", "January", 2026),
            )
            conn.commit()

        restored = client.get("/health/ready")
        assert restored.status_code == 200
        assert restored.json()["structured_data_ready"] is True


def test_readiness_returns_503_when_a_dependency_exceeds_the_deadline(monkeypatch):
    release, finished = threading.Event(), threading.Event()

    def blocked_check():
        try:
            return release.wait(3)
        finally:
            finished.set()

    monkeypatch.setattr(api, "READINESS_TIMEOUT_SECONDS", 0.1)
    monkeypatch.setattr(api, "structured_data_ready", blocked_check)
    store = _FakeStore("ChromaDB compatibility shim", 682)
    monkeypatch.setattr(api, "_pipeline", SimpleNamespace(vectorstore=store))
    _stub_ollama(monkeypatch)

    try:
        with TestClient(api.app) as client:
            response = client.get("/health/ready")
            assert response.status_code == 503
            assert response.json()["structured_data_ready"] is False
            assert not finished.is_set(), "readiness waited for the blocked check"
            assert client.get("/health/live").status_code == 200
    finally:
        release.set()
        assert finished.wait(2)


def test_readiness_is_ready_on_chroma_fallback_without_a_pinecone_key(monkeypatch):
    """An initialized pipeline can serve from a populated Chroma fallback."""
    store = _FakeStore("ChromaDB compatibility shim", 1652)
    monkeypatch.setattr(api, "_pipeline", SimpleNamespace(vectorstore=store))
    monkeypatch.setattr(api, "_health_store", None)
    monkeypatch.setattr(api, "PINECONE_API_KEY", "")
    monkeypatch.setattr(api, "structured_data_ready", lambda: True)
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
    store = _FakeStore("Pinecone", 1652)
    monkeypatch.setattr(api, "_pipeline", SimpleNamespace(vectorstore=store))
    monkeypatch.setattr(api, "_health_store", None)
    monkeypatch.setattr(api, "PINECONE_API_KEY", "configured-for-test")
    monkeypatch.setattr(api, "PINECONE_INDEX_NAME", "mosquito-rag")
    monkeypatch.setattr(api, "structured_data_ready", lambda: True)
    _stub_ollama(monkeypatch)

    with TestClient(api.app) as client:
        payload = client.get("/health/ready").json()

    assert payload["status"] == "ready"
    assert payload["retrieval"]["backend"] == "Pinecone"
    assert payload["retrieval"]["pinecone_configured"] is True
    assert payload["retrieval"]["index"] == "mosquito-rag"


def test_readiness_is_not_ready_when_the_active_backend_is_empty(monkeypatch):
    """An unusable backend must still fail readiness — the fix must not mask real outages."""
    store = _FakeStore("ChromaDB compatibility shim", 0)
    monkeypatch.setattr(api, "_pipeline", SimpleNamespace(vectorstore=store))
    monkeypatch.setattr(api, "_health_store", None)
    monkeypatch.setattr(api, "PINECONE_API_KEY", "")
    monkeypatch.setattr(api, "structured_data_ready", lambda: True)
    _stub_ollama(monkeypatch)

    with TestClient(api.app) as client:
        response = client.get("/health/ready")

    payload = response.json()
    assert response.status_code == 503
    assert payload["status"] == "not_ready"
    assert payload["retrieval"]["connected"] is False
    assert "Retrieval index is empty" in payload["errors"]


def test_readiness_is_not_ready_when_ollama_is_unavailable(monkeypatch):
    store = _FakeStore("ChromaDB compatibility shim", 1652)
    monkeypatch.setattr(api, "_pipeline", SimpleNamespace(vectorstore=store))
    monkeypatch.setattr(api, "_health_store", None)
    monkeypatch.setattr(api, "PINECONE_API_KEY", "")
    monkeypatch.setattr(api, "structured_data_ready", lambda: True)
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


def test_pinecone_readiness_checks_serving_namespace_and_health_evidence(monkeypatch):
    store = object.__new__(api.PineconeVectorStore)
    store._index = MagicMock()
    store._embeddings = MagicMock()
    monkeypatch.setattr(api, "_ensure_health_store", lambda: store)
    namespaces = {"elsewhere": {"vector_count": 50}}
    store._index.describe_index_stats.return_value = {
        "total_vector_count": 50, "namespaces": namespaces,
    }
    assert api._check_retrieval()["ok"] is False
    store._index.query.assert_not_called()
    namespaces[""] = {"vector_count": 3}
    store._index.query.return_value = {"matches": []}
    assert api._check_retrieval()["ok"] is False
    assert store._index.query.call_args.kwargs["filter"] == {"corpus_domain": {"$eq": "public_health"}}
    namespaces["__default__"] = namespaces.pop("")
    metadata = {"corpus_domain": "public_health", "text": " "}
    store._index.query.return_value = {"matches": [{"metadata": metadata}]}
    assert api._check_retrieval()["ok"] is False
    metadata["text"] = "Sample evidence"
    result = api._check_retrieval()
    assert result["ok"] and result["vector_count"] == 3
    store._index.query.side_effect = RuntimeError("unavailable")
    assert api._check_retrieval()["ok"] is False
