"""
Integration tests for authorization-aware retrieval (Phase 8B).
"""

import pytest
from fastapi.testclient import TestClient

from src.api import app
from src.auth import create_staff_user, Role
from src.reports import init_reports_db

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_test_db(tmp_path, monkeypatch):
    import src.reports
    monkeypatch.setattr(src.reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    init_reports_db()
    create_staff_user(
        staff_id="admin_1",
        name="Admin",
        role=Role.ADMIN,
        token="admin-token",
    )


def test_public_ask_endpoint_works_without_auth():
    """Verify that the /ask endpoint still works for public users without a token."""
    response = client.post(
        "/ask",
        json={"question": "What is dengue?"}
    )
    assert response.status_code == 200
    data = response.json()
    assert "answer" in data
    # Public user should hit retrieval and get an answer from public/legacy docs
    assert not data["metadata"].get("retrieval_unavailable", False)


def test_staff_ask_endpoint_works_with_auth():
    """Verify that staff can pass an Authorization header to the /ask endpoint."""
    response = client.post(
        "/ask",
        json={"question": "What are the operational guidelines?"},
        headers={"Authorization": "Bearer admin-token"}
    )
    assert response.status_code == 200
    data = response.json()
    assert "answer" in data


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
        Document(page_content="public info", metadata={"classification": "public", "allowed_roles": ["community"]}),
        Document(page_content="secret info", metadata={"classification": "sensitive", "allowed_roles": ["admin"]}),
    ]

    # Mock the internal fusion to just return our docs
    def mock_internal_fusion(*args, **kwargs):
        # Return fused results in the format: [(Document, rrf_score, dense_dist)]
        return [(docs[0], 0.9, 0.1), (docs[1], 0.8, 0.2)]

    # We patch the dense/bm25 parts so it just returns our docs
    monkeypatch.setattr(retriever.vectorstore, "similarity_search_with_score", lambda *args, **kwargs: [(d, 0.1) for d in docs])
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
