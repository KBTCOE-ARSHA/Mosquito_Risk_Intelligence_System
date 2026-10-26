"""F12: real handler failures must surface as HTTP errors, not HTTP 200 error bodies."""
from fastapi.testclient import TestClient

from src import api
from src.hybrid_retriever import RetrievalUnavailableError
from tests.test_pipeline_routes import build_fake_pipeline

RAG_Q = "Where do Aedes mosquitoes breed?"


def _ask(pipeline, question=RAG_Q):
    api._pipeline, saved = pipeline, api._pipeline
    try:
        with TestClient(api.app) as client:
            return client.post("/ask", json={"question": question})
    finally:
        api._pipeline = saved


def test_normal_rag_is_200():
    r = _ask(build_fake_pipeline())
    assert r.status_code == 200
    assert r.json()["answer"]


def test_retrieval_unavailable_is_503_and_safe():
    p = build_fake_pipeline()
    p.hybrid_retriever.search.side_effect = RetrievalUnavailableError("secret /var/db path key=abc")
    r = _ask(p)
    assert r.status_code == 503
    body = r.json()
    assert "secret" not in r.text and "key=abc" not in r.text
    assert body["sources"] == []
    assert body["metadata"]["error_type"] == "retrieval_failed"


def test_llm_unavailable_general_is_503_and_safe():
    p = build_fake_pipeline()
    p.llm.generate.return_value = {"success": False, "response": None, "error": "boom http://internal"}
    p.llm.is_available.return_value = False
    r = _ask(p, "hello how are you")
    assert r.status_code == 503
    assert r.json()["metadata"]["error_type"] == "llm_unavailable"
    assert "internal" not in r.text


def test_rag_with_llm_down_keeps_authorized_degraded_200():
    p = build_fake_pipeline()
    p.llm.generate.return_value = {"success": False, "response": None, "error": "down"}
    p.llm.is_available.return_value = False
    r = _ask(p)
    assert r.status_code == 200
    assert "error_type" not in r.json()["metadata"]


def test_structured_deterministic_is_200():
    r = _ask(build_fake_pipeline(), "total dengue cases in 2024")
    assert r.status_code == 200
    assert "error_type" not in r.json()["metadata"]
