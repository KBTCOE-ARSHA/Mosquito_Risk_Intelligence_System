"""Latency fast path and replaceable local text-model contract."""

import json
import time
from time import perf_counter
from unittest.mock import Mock
import requests
from fastapi.testclient import TestClient
from langchain_core.documents import Document

from src.llm import OllamaLLM
from src.capability_handlers import _form_retry_has_budget
from src import request_timing
from tests.test_pipeline_routes import build_fake_pipeline


def test_synthetic_structured_answer_skips_discarded_model_call():
    pipeline = build_fake_pipeline()
    result = pipeline.answer("आज के आधिकारिक नाशिक हॉटस्पॉट दिखाइए")
    assert result["capability"] == "STRUCTURED_SQL"
    assert result["metadata"]["generation_attempts"] == 0
    assert "synthetic" in result["answer"].lower()
    pipeline.llm.generate.assert_not_called()


def test_text_model_settings_are_runtime_configurable(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "alternative-text:4b")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/")
    monkeypatch.setenv("OLLAMA_TIMEOUT", "45")
    monkeypatch.setenv("OLLAMA_KEEP_ALIVE", "15m")
    monkeypatch.setenv("OLLAMA_MAX_OUTPUT_TOKENS", "256")
    monkeypatch.setenv("OLLAMA_NUM_CTX", "6144")
    monkeypatch.setenv("OLLAMA_TEMPERATURE", "0.2")
    response = Mock(status_code=200)
    response.json.return_value = {
        "done": True, "response": "ok", "prompt_eval_count": 20, "eval_count": 10,
        "load_duration": 1_000_000, "prompt_eval_duration": 2_000_000,
        "eval_duration": 500_000_000,
    }
    post = Mock(return_value=response)
    monkeypatch.setattr("src.llm.requests.post", post)
    client = OllamaLLM()
    result = client.generate("short prompt")
    sent = post.call_args.kwargs
    assert client.model == "alternative-text:4b"
    assert sent["json"]["model"] == "alternative-text:4b"
    assert sent["json"]["keep_alive"] == "15m"
    assert sent["json"]["options"]["num_predict"] == 256
    assert sent["json"]["options"]["num_ctx"] == 6144
    assert sent["json"]["options"]["temperature"] == 0.2
    assert sent["timeout"] == (3, 45)
    assert result["tokens_per_second"] == 20.0
    assert result["load_duration_ms"] == 1.0


def test_default_context_fits_largest_logged_rag_prompt_plus_answer(monkeypatch):
    """Ollama's implicit 4096 window truncated the prompt head; the window is now explicit."""
    monkeypatch.delenv("OLLAMA_NUM_CTX", raising=False)
    monkeypatch.delenv("OLLAMA_MAX_OUTPUT_TOKENS", raising=False)
    response = Mock(status_code=200)
    response.json.return_value = {"done": True, "response": "ok"}
    post = Mock(return_value=response)
    monkeypatch.setattr("src.llm.requests.post", post)

    OllamaLLM().generate("short prompt")

    options = post.call_args.kwargs["json"]["options"]
    largest_logged_rag_prompt = 3681
    assert options["num_predict"] == 512
    assert options["num_ctx"] >= largest_logged_rag_prompt + options["num_predict"]


def test_timing_trace_never_serializes_prompt_or_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(request_timing, "_LOG", tmp_path / "ask_timing.jsonl")
    trace = request_timing.RequestTiming("safe-id")
    token = request_timing.activate(trace)
    try:
        with request_timing.span("routing"):
            pass
        trace.generation({"latency_ms": 2, "success": True,
                          "prompt_tokens": 3, "completion_tokens": 4,
                          "response": "private response", "prompt": "private prompt"})
        request_timing.write(trace)
    finally:
        request_timing.reset(token)
    raw = (tmp_path / "ask_timing.jsonl").read_text()
    assert "private" not in raw
    saved = json.loads(raw)
    assert saved["model_call_count"] == 1
    assert saved["stages_ms"]["routing"] >= 0
    assert saved["stages_ms"]["first_ollama_generation"] == 2


def test_retry_budget_skips_slow_or_failed_generation(monkeypatch):
    monkeypatch.setenv("OLLAMA_RETRY_BUDGET_SECONDS", "20")
    assert _form_retry_has_budget(time.time(), {"success": True})
    assert not _form_retry_has_budget(time.time() - 21, {"success": True})
    assert not _form_retry_has_budget(time.time(), {"success": False})


def test_ask_writes_content_free_request_timing(tmp_path, monkeypatch):
    from src import api

    class Pipeline:
        def answer(self, question, language="auto", request_id=None, user_context=None):
            return {"answer": "sensitive answer", "sources": [], "capability": "GENERAL",
                    "metadata": {"route": "general", "request_id": request_id}}

    monkeypatch.setattr(api, "_pipeline", Pipeline())
    monkeypatch.setattr(request_timing, "_LOG", tmp_path / "ask.jsonl")
    with TestClient(api.app) as client:
        response = client.post("/ask", json={"question": "sensitive question"})
    assert response.status_code == 200
    saved = json.loads((tmp_path / "ask.jsonl").read_text())
    assert saved["request_id"] == response.json()["metadata"]["request_id"]
    assert saved["route"] == "general"
    assert saved["stages_ms"]["authentication_context"] >= 0
    assert saved["stages_ms"]["pipeline_and_threadpool"] >= 0
    assert "sensitive" not in (tmp_path / "ask.jsonl").read_text()


def test_benchmark_percentile_and_synthetic_checks():
    from eval.benchmark_local_models import assess, percentile

    assert percentile([5, 1, 4, 2, 3], .95) == 5
    assert percentile([5, 1, 4, 2, 3], .5) == 3
    issues = assess("hindi_slow_case", "आज के आधिकारिक नाशिक हॉटस्पॉट दिखाइए",
                    "STRUCTURED_SQL", "hi", 200,
                    {"answer": "यह आधिकारिक डेटा है।", "capability": "STRUCTURED_SQL",
                     "metadata": {"language": "hi"}}, 0)
    assert "synthetic_provenance" in issues
    assert "synthetic_disclosure" in issues
    assert "structured_facts" in issues


def test_second_generation_is_capped_by_remaining_request_budget(monkeypatch):
    monkeypatch.setenv("OLLAMA_TIMEOUT", "50")
    monkeypatch.setenv("ASK_INFERENCE_BUDGET_SECONDS", "55")
    response = Mock(status_code=200)
    response.json.return_value = {"done": True, "response": "ok"}
    post = Mock(return_value=response)
    monkeypatch.setattr("src.llm.requests.post", post)
    trace = request_timing.RequestTiming("budget-id", started=perf_counter() - 40)
    token = request_timing.activate(trace)
    try:
        assert OllamaLLM().generate("prompt")["success"]
    finally:
        request_timing.reset(token)
    connect, read = post.call_args.kwargs["timeout"]
    assert connect == 3
    assert 14 < read < 15


def test_english_prevention_uses_authorized_facts_after_malformed_citation():
    pipeline = build_fake_pipeline()
    doc = Document(
        page_content="Cover, empty and clean domestic water storage containers on a weekly basis. "
                     "Dispose of solid waste properly and remove artificial habitats that can hold water.",
        metadata={"source": "raw/docs/WHO_Factsheet_Dengue.txt", "classification": "public",
                  "allowed_roles": ["community"], "document_id": "public-prevention",
                  "version_id": "1", "lifecycle_status": "active", "indexing_status": "indexed",
                  "source_type": "reference_document"},
    )
    pipeline.hybrid_retriever.search.return_value = [(doc, 0.9, 0.1)]
    pipeline.reranker.rerank.return_value = ([(doc, 0.9)], 1.0)
    pipeline.parent_child.expand_context.return_value = [doc]
    pipeline.llm.generate.return_value = {
        "success": True, "response": "Empty water containers weekly. [Chunk 2 (a)]",
        "model": "test-model", "latency_ms": 1,
    }
    result = pipeline.answer("How can I prevent mosquito breeding?", language="en")
    assert "Empty and clean domestic water containers weekly" in result["answer"]
    assert result["metadata"]["localized_recovery"] == "authorized_bounded_facts"
    pipeline.llm.generate.assert_called_once()


def test_failed_model_call_still_records_elapsed_time(monkeypatch):
    monkeypatch.setattr("src.llm.requests.post", Mock(side_effect=requests.Timeout()))
    result = OllamaLLM().generate("prompt")
    assert not result["success"]
    assert result["latency_ms"] > 0
