"""
Integration tests for authorization-aware retrieval (Phase 8B).
"""

import pytest
from fastapi.testclient import TestClient

import sys
from unittest.mock import MagicMock
for mod in list(sys.modules.keys()):
    if mod.startswith("src.") or mod in ["langchain", "langchain_community", "chromadb", "pinecone", "sentence_transformers", "rank_bm25"]:
        if isinstance(sys.modules[mod], MagicMock):
            del sys.modules[mod]

from src.api import app
from src.auth import create_staff_user, Role
from src.reports import init_reports_db

client = TestClient(app)


def _metadata(document_id, classification, role):
    return {
        "document_id": document_id,
        "version_id": "1",
        "classification": classification,
        "allowed_roles": [role],
        "lifecycle_status": "active",
        "indexing_status": "indexed",
        "source_type": "reference_document",
    }

@pytest.fixture(autouse=True)
def setup_test_db(tmp_path, monkeypatch):
    import src.reports
    import src.vectorstore
    import src.api
    monkeypatch.setattr(src.reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(src.api, "_pipeline", None)
    
    mock_embeddings = MagicMock()
    mock_embeddings.embed_query.return_value = [0.1] * 384
    mock_embeddings.embed_documents.return_value = [[0.1] * 384]
    monkeypatch.setattr(src.vectorstore, "_get_embedding_model", lambda: mock_embeddings)
    init_reports_db()
    create_staff_user(
        staff_id="admin_1",
        name="Admin",
        role=Role.ADMIN,
        token="admin-token",
    )


def test_public_ask_endpoint_works_without_auth(monkeypatch):
    """Verify that the /ask endpoint still works for public users without a token."""
    captured_users = []

    def fake_answer(question, language, request_id, user_context):
        captured_users.append(user_context)
        return {"answer": "Public answer", "sources": [], "metadata": {"route": "system"}}

    monkeypatch.setattr("src.api._answer_with_pipeline", fake_answer)
    response = client.post(
        "/ask",
        json={"question": "What is dengue?"}
    )
    assert response.status_code == 200
    data = response.json()
    assert "answer" in data
    # Public requests remain available and reach the pipeline without a staff identity.
    assert not data["metadata"].get("retrieval_unavailable", False)
    assert captured_users[0].role is Role.COMMUNITY
    assert captured_users[0].user_id == "anonymous"
    assert captured_users[0].authenticated is False


def test_staff_ask_endpoint_works_with_auth(monkeypatch):
    """Verify that staff can pass an Authorization header to the /ask endpoint."""
    captured_users = []

    def fake_answer(question, language, request_id, user_context):
        captured_users.append(user_context)
        return {"answer": "Staff answer", "sources": [], "metadata": {"route": "system"}}

    monkeypatch.setattr("src.api._answer_with_pipeline", fake_answer)
    response = client.post(
        "/ask",
        json={"question": "What are the operational guidelines?"},
        headers={"Authorization": "Bearer admin-token"}
    )
    assert response.status_code == 200
    data = response.json()
    assert "answer" in data
    assert captured_users[0].role is Role.ADMIN
    assert captured_users[0].user_id == "admin_1"
    assert captured_users[0].authenticated is True


def test_invalid_auth_fails_closed():
    """Verify that an explicitly invalid token fails closed rather than falling back to anonymous."""
    response = client.post(
        "/ask",
        json={"question": "What is dengue?"},
        headers={"Authorization": "Bearer invalid-token"}
    )
    assert response.status_code == 401
    assert "Invalid authorization token" in response.json()["detail"]


def test_hybrid_retriever_filters_results(monkeypatch):
    """Verify that HybridRetriever.search() filters out unauthorized documents."""
    from src.api import _get_pipeline
    from src.auth import UserContext, Role, DataClassification
    from langchain_core.documents import Document

    pipeline = _get_pipeline()
    retriever = pipeline.hybrid_retriever

    # Create dummy documents
    docs = [
        Document(page_content="public info", metadata=_metadata("public", "public", "community")),
        Document(page_content="secret info", metadata=_metadata("secret", "sensitive", "admin")),
    ]

    # Mock the internal fusion to just return our docs
    def mock_internal_fusion(*args, **kwargs):
        # Return fused results in the format: [(Document, rrf_score, dense_dist)]
        return [(docs[0], 0.9, 0.1), (docs[1], 0.8, 0.2)]

    # We patch the dense/bm25 parts so it just returns our docs
    monkeypatch.setattr(retriever.vectorstore, "similarity_search_with_score", lambda *args, **kwargs: [(d, 0.1) for d in docs])
    from unittest.mock import MagicMock
    if retriever.bm25 is None:
        retriever.bm25 = MagicMock()
    monkeypatch.setattr(retriever.bm25, "get_scores", lambda *args, **kwargs: [1.0, 1.0])
    monkeypatch.setattr(retriever, "documents", docs)

    # 1. Anonymous user (community)
    from src.auth import ANONYMOUS_USER
    results_anon = retriever.search("query", user_context=ANONYMOUS_USER)
    
    # secret info should be filtered out
    assert len(results_anon) == 1
    assert results_anon[0][0].page_content == "public info"

    # 2. Admin user
    admin_user = UserContext(
        user_id="admin_1",
        display_name="Admin",
        role=Role.ADMIN,
        scope_zones=None,
    )
    results_admin = retriever.search("query", user_context=admin_user)
    
    # admin sees both
    assert len(results_admin) == 2
    contents = [d[0].page_content for d in results_admin]
    assert "public info" in contents
    assert "secret info" in contents

def test_llm_context_leak_prevention(monkeypatch):
    """
    Prove that a restricted document cannot reach the final LLM context.
    We mock the HybridRetriever to return a mixed set of public and sensitive documents,
    then we intercept the call to the LLM to verify the constructed prompt does NOT
    contain the secret marker if the user is anonymous.
    """
    from src.api import _get_pipeline
    from langchain_core.documents import Document

    pipeline = _get_pipeline()

    secret_marker = "SECRET_RESTRICTED_MARKER_123"
    
    docs = [
        Document(page_content="This is public information.", metadata=_metadata("public-leak", "public", "community")),
        Document(page_content=f"This is sensitive. {secret_marker}", metadata=_metadata("secret-leak", "sensitive", "admin")),
    ]

    # Mock the internal hybrid search to return our docs
    original_search = pipeline.hybrid_retriever.search
    def mock_search(query, top_k=5, fetch_k=20, diagnostics=None, user_context=None):
        # Call the original search but we'll mock the internal vectorstore/bm25 
        # so it returns our docs, then the real authorization filtering runs.
        pass

    monkeypatch.setattr(pipeline.hybrid_retriever.vectorstore, "similarity_search_with_score", lambda *args, **kwargs: [(d, 0.1) for d in docs])
    from unittest.mock import MagicMock
    if pipeline.hybrid_retriever.bm25 is None:
        pipeline.hybrid_retriever.bm25 = MagicMock()
    monkeypatch.setattr(pipeline.hybrid_retriever.bm25, "get_scores", lambda *args, **kwargs: [1.0, 1.0])
    monkeypatch.setattr(pipeline.hybrid_retriever, "documents", docs)

    # Intercept the LLM call to capture the actual prompt
    captured_prompts = []
    original_generate = pipeline.llm.generate
    def mock_generate(prompt_text, *args, **kwargs):
        captured_prompts.append(prompt_text)
        return {"success": True, "response": "Mocked answer", "latency_ms": 10.0}
    monkeypatch.setattr(pipeline.llm, "generate", mock_generate)

    # 1. Anonymous Request (should NOT have secret marker in prompt)
    response_anon = client.post(
        "/ask",
        json={"question": "What is the mosquito control guidance?"}
    )
    assert response_anon.status_code == 200
    
    assert len(captured_prompts) > 0
    final_prompt = captured_prompts[-1]
    
    # Prove the LLM context does NOT contain the secret marker
    assert secret_marker not in final_prompt
    assert "This is public information." in final_prompt
    
    # 2. Admin Request (SHOULD have secret marker in prompt)
    captured_prompts.clear()
    response_admin = client.post(
        "/ask",
        json={"question": "What is the mosquito control guidance?"},
        headers={"Authorization": "Bearer admin-token"}
    )
    assert response_admin.status_code == 200
    
    assert len(captured_prompts) > 0
    final_prompt = captured_prompts[-1]
    
    # Prove the LLM context DOES contain the secret marker for admin
    assert secret_marker in final_prompt
