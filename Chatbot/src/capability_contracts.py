"""
Capability Execution Contracts (Phase 8C / Task 5)
Mosquito RAG Nashik

Defines minimal, typed execution contracts separating routing and dispatch
from individual capability domain implementations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional, Protocol, Tuple, runtime_checkable

from src.auth import UserContext, ANONYMOUS_USER
from src.capability_registry import Capability, Intent


class DataOutcome(str, Enum):
    """What the authorized data source could actually do for a request.

    Fallback decisions branch on this value, never on user-visible error text.
    """

    SUCCESS_WITH_DATA = "success_with_data"
    NO_DATA = "no_data"
    UNSUPPORTED_SCOPE = "unsupported_scope"
    INSUFFICIENT_RAG_EVIDENCE = "insufficient_rag_evidence"
    AUTH_DENIED = "auth_denied"
    INVALID_REQUEST = "invalid_request"
    SYSTEM_ERROR = "system_error"
    DB_ERROR = "db_error"


class VerificationResult(str, Enum):
    """Internal post-answer verification outcome; never user-facing prose."""

    VERIFIED = "verified"
    REJECTED_GROUNDING = "rejected_grounding"
    DETERMINISTIC_SQL_FALLBACK = "deterministic_sql_fallback"
    SELF_REVIEW_PASSED = "self_review_passed"
    SELF_REVIEW_REJECTED = "self_review_rejected"
    SELF_REVIEW_DISABLED = "self_review_disabled"
    SELF_REVIEW_UNAVAILABLE = "self_review_unavailable"


@dataclass(frozen=True)
class CapabilityRequest:
    """
    Minimal typed input contract for capability dispatch.

    Carries the resolved capability, intent, caller identity, and normalized
    inputs without exposing internal server infrastructure or raw credentials.
    """
    capability: Capability
    intent: Intent
    user_context: UserContext
    raw_query: str
    search_query: Optional[str] = None
    language: str = "auto"
    request_id: Optional[str] = None
    normalized_query: Optional[Any] = None
    diagnostics: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CapabilityResult:
    """
    Minimal typed result contract returned by all capability handlers.

    Encapsulates the response payload (matching UnifiedResponse.to_dict() shape),
    success status, and optional error classification.
    """
    success: bool
    capability: Capability
    response_payload: Dict[str, Any]
    error_type: Optional[str] = None
    evidence: Optional[Tuple[Any, ...]] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class CapabilityHandler(Protocol):
    """Protocol for statically registered capability handlers."""

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        """Execute the capability domain operation and return a normalized result."""
        ...
