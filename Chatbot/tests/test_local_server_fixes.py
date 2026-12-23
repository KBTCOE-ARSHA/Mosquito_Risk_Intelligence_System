"""Regression tests for local-server startup, resilience, and UI behavior."""

from __future__ import annotations

import asyncio
import sqlite3
import threading
import time
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from src import api, capability_handlers, db, llm, main, operations, reports, request_timing, reranker, vectorstore, vision


def test_default_local_ollama_url_uses_ipv4_loopback(monkeypatch):
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    assert llm.OllamaLLM().base_url == "http://127.0.0.1:11434"
    assert vision.VisionAssessmentClient().base_url == "http://127.0.0.1:11434"

    monkeypatch.setenv("OLLAMA_BASE_URL", "   ")
    assert llm.OllamaLLM().base_url == "http://127.0.0.1:11434"
    assert vision.VisionAssessmentClient().base_url == "http://127.0.0.1:11434"


def test_blank_numeric_env_vars_fall_back_to_defaults(monkeypatch):
    for var in (
        "OLLAMA_TIMEOUT",
        "OLLAMA_MAX_OUTPUT_TOKENS",
        "OLLAMA_NUM_CTX",
        "OLLAMA_TEMPERATURE",
        "ASK_INFERENCE_BUDGET_SECONDS",
        "OLLAMA_RETRY_BUDGET_SECONDS",
        "VISION_TIMEOUT",
    ):
        monkeypatch.setenv(var, "  ")

    profile = llm.TextModelProfile.from_env()
    assert profile.timeout > 0
    assert profile.max_output_tokens == 512
    assert profile.context_tokens == 8192
    assert profile.temperature == 0.1
    assert profile.ask_deadline_seconds == 55.0
    assert capability_handlers._form_retry_has_budget(time.time(), {"success": True}) is True
    assert vision._resolve_vision_timeout() == 15


def test_embedding_model_prefers_local_cache_with_online_fallback(monkeypatch):
    calls = []

    def fake_embeddings(**kwargs):
        calls.append(kwargs)
        if kwargs.get("model_kwargs", {}).get("local_files_only") and len(calls) == 1:
            raise OSError("not cached locally")
        return MagicMock()

    monkeypatch.setattr(vectorstore, "HuggingFaceEmbeddings", fake_embeddings)

    # Cache hit on local_files_only=True should only make one call.
    calls_before = []
    monkeypatch.setattr(
        vectorstore,
        "HuggingFaceEmbeddings",
        lambda **kwargs: calls_before.append(kwargs) or MagicMock(),
    )
    vectorstore._get_embedding_model()
    assert len(calls_before) == 1
    assert calls_before[0]["model_kwargs"] == {"device": "cpu", "local_files_only": True}

    # Cache miss falls back cleanly without local_files_only.
    monkeypatch.setattr(vectorstore, "HuggingFaceEmbeddings", fake_embeddings)
    vectorstore._get_embedding_model()
    assert len(calls) == 2
    assert calls[0]["model_kwargs"] == {"device": "cpu", "local_files_only": True}
    assert calls[1]["model_kwargs"] == {"device": "cpu"}


def test_reranker_prefers_local_cache_with_online_fallback(monkeypatch):
    import sentence_transformers

    calls = []

    def fake_cross_encoder(name, **kwargs):
        calls.append((name, kwargs))
        return MagicMock()

    monkeypatch.setattr(sentence_transformers, "CrossEncoder", fake_cross_encoder)
    reranker.CrossEncoderReranker("cross-encoder/ms-marco-MiniLM-L-6-v2")
    assert len(calls) == 1
    assert calls[0][1].get("local_files_only") is True

    calls.clear()

    def miss_then_hit(name, **kwargs):
        calls.append((name, kwargs))
        if kwargs.get("local_files_only"):
            raise OSError("not cached locally")
        return MagicMock()

    monkeypatch.setattr(sentence_transformers, "CrossEncoder", miss_then_hit)
    reranker.CrossEncoderReranker("cross-encoder/ms-marco-MiniLM-L-6-v2")
    assert len(calls) == 2
    assert calls[0][1].get("local_files_only") is True
    assert "local_files_only" not in calls[1][1]


def test_write_log_survives_oserror(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "LOG_DIR", tmp_path / "unwritable")
    monkeypatch.setattr(main, "LOG_FILE", tmp_path / "unwritable" / "llm_pipeline.jsonl")

    def deny_mkdir(*args, **kwargs):
        raise PermissionError("read-only logs directory")

    monkeypatch.setattr(Path, "mkdir", deny_mkdir)
    # Must not raise PermissionError onto /ask callers.
    main.write_log({"request_id": "123", "route": "rag"})


def test_health_ready_does_not_wait_for_full_pipeline_once_store_is_built(monkeypatch):
    store = MagicMock()
    store.backend_name = "ChromaDB compatibility shim"
    store.count.return_value = 682

    monkeypatch.setattr(api, "_pipeline", None)
    monkeypatch.setattr(api, "_health_store", None)
    monkeypatch.setattr(api, "PINECONE_API_KEY", "")
    monkeypatch.setattr(api, "get_vectorstore", lambda: store)

    reranker_started = threading.Event()
    release_pipeline = threading.Event()

    class SlowPipeline:
        def __init__(self, *, vectorstore=None, **_kwargs):
            self.vectorstore = vectorstore
            reranker_started.set()
            release_pipeline.wait(5)

    fake_main = ModuleType("src.main")
    fake_main.RAGPipeline = SlowPipeline
    monkeypatch.setitem(__import__("sys").modules, "src.main", fake_main)

    builder = threading.Thread(target=api._get_pipeline, daemon=True)
    builder.start()
    try:
        assert reranker_started.wait(2), "pipeline must acquire store and start init"
        t0 = time.perf_counter()
        detail = api._check_retrieval()
        elapsed = time.perf_counter() - t0
        assert detail["ok"] is True
        assert detail["vector_count"] == 682
        assert elapsed < 0.5, f"_check_retrieval blocked behind full pipeline init ({elapsed:.2f}s)"
    finally:
        release_pipeline.set()
        builder.join(timeout=2)


def test_health_ready_runs_retrieval_and_ollama_checks_concurrently(monkeypatch):
    def slow_retrieval():
        time.sleep(0.25)
        return {
            "ok": True,
            "backend": "fake",
            "pinecone_configured": False,
            "index": None,
            "vector_count": 682,
            "error": None,
        }

    def slow_ollama():
        time.sleep(0.25)
        return {"ok": True, "model": "llama3.2:3b", "error": None}

    monkeypatch.setattr(api, "_check_retrieval", slow_retrieval)
    monkeypatch.setattr(api, "_check_ollama", slow_ollama)
    monkeypatch.setattr(api, "structured_data_ready", lambda: True)
    monkeypatch.setattr(api, "_pipeline", SimpleNamespace(vectorstore=object()))

    t0 = time.perf_counter()
    with TestClient(api.app) as client:
        resp = client.get("/health/ready")
    elapsed = time.perf_counter() - t0
    assert resp.status_code == 200
    assert elapsed < 0.45, f"checks ran sequentially ({elapsed:.2f}s)"


def test_hotspots_endpoint_returns_503_when_db_uninitialized(tmp_path, monkeypatch):
    missing_db = tmp_path / "missing_hotspots.db"
    monkeypatch.setattr(db, "SQLITE_DB_PATH", missing_db)
    with TestClient(api.app) as client:
        resp = client.get("/hotspots")
    assert resp.status_code == 503


def test_operations_and_reports_reads_skip_write_locks_when_initialized(tmp_path, monkeypatch):
    ops_db = tmp_path / "operations.db"
    rep_db = tmp_path / "reports.db"
    uploads = tmp_path / "uploads"
    monkeypatch.setattr(operations, "OPERATIONS_DB_PATH", ops_db)
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", rep_db)
    monkeypatch.setattr(reports, "UPLOADS_DIR", uploads)

    operations.init_operations_db()
    reports.init_reports_db()

    executed_sql = []
    real_connect = sqlite3.connect

    class RecordingConnection:
        def __init__(self, inner):
            self._inner = inner

        def __enter__(self):
            self._inner.__enter__()
            return self

        def __exit__(self, *args):
            return self._inner.__exit__(*args)

        def __getattr__(self, name):
            return getattr(self._inner, name)

        def execute(self, sql, *args, **kwargs):
            executed_sql.append(sql.strip())
            return self._inner.execute(sql, *args, **kwargs)

        def cursor(self):
            inner_cur = self._inner.cursor()

            class RecordingCursor:
                def __getattr__(self, name):
                    return getattr(inner_cur, name)

                def execute(self, sql, *args, **kwargs):
                    executed_sql.append(sql.strip())
                    return inner_cur.execute(sql, *args, **kwargs)

            return RecordingCursor()

    monkeypatch.setattr(operations.sqlite3, "connect", lambda *a, **kw: RecordingConnection(real_connect(*a, **kw)))
    monkeypatch.setattr(reports.sqlite3, "connect", lambda *a, **kw: RecordingConnection(real_connect(*a, **kw)))

    assert operations.list_candidates() == []
    assert reports.list_reports() == []

    write_statements = [
        sql for sql in executed_sql
        if sql.upper().startswith(("BEGIN IMMEDIATE", "CREATE ", "ALTER ", "UPDATE "))
    ]
    assert write_statements == [], f"Read path executed write SQL: {write_statements}"


def test_static_ui_503_answer_fallback_gps_guard_and_hash_tabs():
    root = Path(__file__).resolve().parent.parent / "static"
    app_js = (root / "app.js").read_text(encoding="utf-8")
    dashboard_html = (root / "dashboard.html").read_text(encoding="utf-8")
    index_html = (root / "index.html").read_text(encoding="utf-8")
    map_html = (root / "map.html").read_text(encoding="utf-8")

    # D07 selects a localized fallback from status and allowlisted metadata.
    assert "data.detail || data.answer" not in app_js
    assert "if (status === 503)" in app_js
    assert 'data?.metadata?.error_type' in app_js
    assert "local(failureKey(response, data, false), lang)" in app_js
    assert "Number.isFinite(attachedGpsLocation.accuracy)" in app_js
    assert 'a.target = "_top"' in app_js
    assert 'id="demoMapLink"' in index_html and 'target="_top"' in index_html
    assert 'href="/ui"' in map_html and 'target="_top"' in map_html
    assert "window.location.hash" in dashboard_html


def test_conftest_isolates_logs_from_repo_logs_dir():
    repo_logs = (Path(__file__).resolve().parent.parent / "logs").resolve()
    assert Path(request_timing._LOG).resolve().parent != repo_logs
