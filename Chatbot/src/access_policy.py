"""
Corpus Access Policy Evaluator (Phase 8B — TASK 3).

Deterministic, server-side, testable access-decision engine that answers:

    "Can this user retrieve this document?"

It does NOT answer "should the LLM mention this document?" — those are
completely different responsibilities.

The evaluator is independent of:
- The LLM (authorization is never an LLM instruction)
- Frontend behavior (client-side filtering is NOT security)
- Prompt content (prompt injection cannot bypass this)

Design invariants:
1. Authorization occurs server-side before documents enter the reranker or LLM.
2. Missing or ambiguous metadata → DENY (UNKNOWN ≠ PUBLIC).
3. Legacy or partially governed chunks are denied until they are re-ingested.
4. Operational scope (scope_zones) is NOT applied to corpus documents —
   knowledge corpus authorization and operational resource scope are separate.
"""

from __future__ import annotations

import logging
from enum import Enum
from typing import Optional, Tuple

from src.auth import (
    Role,
    UserContext,
)
from src.corpus_metadata import (
    DocumentLifecycleStatus,
    GovernedDocument,
    IndexingStatus,
)

logger = logging.getLogger(__name__)


class CorpusAccessDecision(Enum):
    """Binary access decision."""
    ALLOW = "allow"
    DENY = "deny"


class DenyReason(Enum):
    """Why a document was denied — for safe server-side logging only.

    These reasons must NEVER be exposed to the client, as they could
    reveal the existence of restricted documents.
    """
    INSUFFICIENT_CLASSIFICATION = "insufficient_classification"
    ROLE_NOT_ALLOWED = "role_not_allowed"
    MISSING_POLICY_METADATA = "missing_policy_metadata"
    INACTIVE_DOCUMENT = "inactive_document"
    INDEX_NOT_READY = "index_not_ready"
    MISSING_USER_CONTEXT = "missing_user_context"


def _resolve_governed_metadata(doc_metadata: dict) -> Optional[GovernedDocument]:
    """Strictly resolve a vector chunk's complete governance contract.

    Retrieval never invents defaults. Missing, partial, invalid, UNKNOWN, or
    legacy metadata returns ``None`` and is denied by the caller.
    """
    try:
        return GovernedDocument.from_index_metadata(doc_metadata)
    except (TypeError, ValueError):
        return None


def evaluate_access(
    user: UserContext,
    doc_metadata: dict,
) -> Tuple[CorpusAccessDecision, Optional[DenyReason]]:
    """Determine whether *user* may retrieve a document with *doc_metadata*.

    This function is:
    - Deterministic (same inputs → same output)
    - Server-side only (never called from frontend)
    - Independent of LLM behavior
    - Testable in isolation

    Parameters
    ----------
    user : UserContext
        Server-derived user identity.  Never trust client-supplied role/scope.
    doc_metadata : dict
        The flat metadata dictionary from the vector store chunk.

    Returns
    -------
    (CorpusAccessDecision, Optional[DenyReason])
        ALLOW with None, or DENY with a reason for server-side logging.
    """
    # Task 10A: a missing identity is not the anonymous user. Deny instead of
    # crashing on attribute access or, worse, being treated as unrestricted.
    if user is None:
        return CorpusAccessDecision.DENY, DenyReason.MISSING_USER_CONTEXT

    governed = _resolve_governed_metadata(doc_metadata)
    if governed is None:
        # Could not parse governance metadata at all
        logger.debug(
            "DENY: missing_policy_metadata for doc %s",
            doc_metadata.get("document_id", "unknown"),
        )
        return CorpusAccessDecision.DENY, DenyReason.MISSING_POLICY_METADATA

    # 1. Lifecycle check — only ACTIVE documents are retrievable
    if governed.lifecycle_status is not DocumentLifecycleStatus.ACTIVE:
        logger.debug(
            "DENY: inactive_document %s (status=%s)",
            governed.document_id,
            governed.lifecycle_status.value,
        )
        return CorpusAccessDecision.DENY, DenyReason.INACTIVE_DOCUMENT

    # Only chunks confirmed present in the active index may be retrieved.
    if governed.indexing_status is not IndexingStatus.INDEXED:
        logger.debug(
            "DENY: index_not_ready %s (status=%s)",
            governed.document_id,
            governed.indexing_status.value,
        )
        return CorpusAccessDecision.DENY, DenyReason.INDEX_NOT_READY

    # 2. Classification check — does the user's role allow this sensitivity?
    if not user.can_access_classification(governed.classification):
        logger.debug(
            "DENY: insufficient_classification user=%s role=%s classification=%s",
            user.user_id,
            user.role.value,
            governed.classification.value,
        )
        return CorpusAccessDecision.DENY, DenyReason.INSUFFICIENT_CLASSIFICATION

    # 3. Role check — is the user's role in the document's allowed_roles?
    allowed_roles = governed.access_policy.allowed_roles
    if not allowed_roles:
        # No roles specified → missing policy → deny
        logger.debug(
            "DENY: missing_policy_metadata (empty allowed_roles) for doc %s",
            governed.document_id,
        )
        return CorpusAccessDecision.DENY, DenyReason.MISSING_POLICY_METADATA

    user_role_value = user.role.value
    # Check role hierarchy: admin can access anything field_worker can,
    # field_worker can access anything community can.
    _ROLE_HIERARCHY = {
        Role.ADMIN: {"admin", "field_worker", "community"},
        Role.FIELD_WORKER: {"field_worker", "community"},
        Role.COMMUNITY: {"community"},
    }
    user_accessible_roles = _ROLE_HIERARCHY.get(user.role, {user_role_value})

    if not any(role in user_accessible_roles for role in allowed_roles):
        logger.debug(
            "DENY: role_not_allowed user=%s role=%s allowed=%s",
            user.user_id,
            user_role_value,
            allowed_roles,
        )
        return CorpusAccessDecision.DENY, DenyReason.ROLE_NOT_ALLOWED

    return CorpusAccessDecision.ALLOW, None


def filter_authorized_documents(
    user: UserContext,
    documents: list,
) -> list:
    """Filter a list of LangChain Document objects to only authorized ones.

    Parameters
    ----------
    user : UserContext
        Server-derived user identity.
    documents : list[Document]
        LangChain Document objects with metadata dicts.

    Returns
    -------
    list[Document]
        Only the documents the user is authorized to access.
    """
    authorized = []
    for doc in documents:
        meta = getattr(doc, "metadata", {}) or {}
        decision, reason = evaluate_access(user, meta)
        if decision == CorpusAccessDecision.ALLOW:
            authorized.append(doc)
    return authorized
