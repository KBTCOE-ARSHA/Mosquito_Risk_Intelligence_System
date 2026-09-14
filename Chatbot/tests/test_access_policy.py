"""
Unit tests for the corpus access policy evaluator (Phase 8B).
"""

import pytest

from src.access_policy import (
    CorpusAccessDecision,
    DenyReason,
    evaluate_access,
    filter_authorized_documents,
)
from src.auth import ANONYMOUS_USER, DataClassification, Role, UserContext


@pytest.fixture
def field_worker():
    return UserContext(
        user_id="fw_1",
        display_name="Field Worker",
        role=Role.FIELD_WORKER,
        scope_zones=None,
    )


@pytest.fixture
def admin_user():
    return UserContext(
        user_id="admin_1",
        display_name="Admin",
        role=Role.ADMIN,
        scope_zones=None,
    )


def test_anonymous_user_can_access_public_community_docs():
    doc_meta = {
        "document_id": "doc_1",
        "classification": "public",
        "allowed_roles": ["community"],
        "lifecycle_status": "active",
    }
    decision, reason = evaluate_access(ANONYMOUS_USER, doc_meta)
    assert decision == CorpusAccessDecision.ALLOW
    assert reason is None


def test_anonymous_user_denied_operational_doc():
    doc_meta = {
        "document_id": "doc_2",
        "classification": "operational",
        "allowed_roles": ["community"],  # Even if role allows, classification denies
        "lifecycle_status": "active",
    }
    decision, reason = evaluate_access(ANONYMOUS_USER, doc_meta)
    assert decision == CorpusAccessDecision.DENY
    assert reason == DenyReason.INSUFFICIENT_CLASSIFICATION


def test_field_worker_can_access_operational_doc(field_worker):
    doc_meta = {
        "document_id": "doc_3",
        "classification": "operational",
        "allowed_roles": ["field_worker"],
        "lifecycle_status": "active",
    }
    decision, reason = evaluate_access(field_worker, doc_meta)
    assert decision == CorpusAccessDecision.ALLOW


def test_field_worker_denied_admin_doc(field_worker):
    doc_meta = {
        "document_id": "doc_4",
        "classification": "operational",
        "allowed_roles": ["admin"],  # Field worker not in allowed roles
        "lifecycle_status": "active",
    }
    decision, reason = evaluate_access(field_worker, doc_meta)
    assert decision == CorpusAccessDecision.DENY
    assert reason == DenyReason.ROLE_NOT_ALLOWED


def test_admin_can_access_everything_below(admin_user):
    doc_meta = {
        "document_id": "doc_5",
        "classification": "operational",
        "allowed_roles": ["field_worker"],  # Admin inherits field_worker access
        "lifecycle_status": "active",
    }
    decision, reason = evaluate_access(admin_user, doc_meta)
    assert decision == CorpusAccessDecision.ALLOW


def test_missing_metadata_denied_by_default(field_worker):
    doc_meta = {
        "document_id": "doc_6",
        # Missing classification
        "allowed_roles": ["field_worker"],
    }
    # GovernedDocument.from_legacy_metadata() will treat missing metadata
    # as legacy, falling back to UNKNOWN which fails classification checks.
    decision, reason = evaluate_access(field_worker, doc_meta)
    assert decision == CorpusAccessDecision.DENY
    assert reason == DenyReason.INSUFFICIENT_CLASSIFICATION


def test_explicit_empty_roles_denied(admin_user):
    doc_meta = {
        "document_id": "doc_7",
        "classification": "public",
        "allowed_roles": [],  # Explicitly empty roles
        "lifecycle_status": "active",
    }
    decision, reason = evaluate_access(admin_user, doc_meta)
    assert decision == CorpusAccessDecision.DENY
    assert reason == DenyReason.MISSING_POLICY_METADATA


def test_inactive_document_denied(admin_user):
    doc_meta = {
        "document_id": "doc_8",
        "classification": "public",
        "allowed_roles": ["community"],
        "lifecycle_status": "deprecated",
    }
    decision, reason = evaluate_access(admin_user, doc_meta)
    assert decision == CorpusAccessDecision.DENY
    assert reason == DenyReason.INACTIVE_DOCUMENT


def test_legacy_document_treated_as_unknown_and_denied(admin_user):
    doc_meta = {
        "doc_name": "WHO_Guidelines.pdf",
        "source": "raw/docs/WHO_Guidelines.pdf",
        "chunk_id": "chunk_1",
    }
    decision, reason = evaluate_access(admin_user, doc_meta)
    assert decision == CorpusAccessDecision.DENY
    assert reason == DenyReason.INSUFFICIENT_CLASSIFICATION

    # Anonymous user should also be denied
    decision, reason = evaluate_access(ANONYMOUS_USER, doc_meta)
    assert decision == CorpusAccessDecision.DENY
    assert reason == DenyReason.INSUFFICIENT_CLASSIFICATION


def test_filter_authorized_documents(field_worker):
    from langchain_core.documents import Document

    docs = [
        Document(page_content="public doc", metadata={"classification": "public", "allowed_roles": ["community"]}),
        Document(page_content="op doc", metadata={"classification": "operational", "allowed_roles": ["field_worker"]}),
        Document(page_content="admin doc", metadata={"classification": "sensitive", "allowed_roles": ["admin"]}),
        Document(page_content="legacy doc", metadata={"source": "legacy.pdf"}),
        Document(page_content="deprecated", metadata={"classification": "public", "allowed_roles": ["community"], "lifecycle_status": "deprecated"}),
    ]

    filtered = filter_authorized_documents(field_worker, docs)
    assert len(filtered) == 2
    contents = [d.page_content for d in filtered]
    assert "public doc" in contents
    assert "op doc" in contents
    assert "legacy doc" not in contents
    assert "admin doc" not in contents
    assert "deprecated" not in contents
