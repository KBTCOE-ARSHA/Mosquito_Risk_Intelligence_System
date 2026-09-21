"""
Capability Execution Context, Evidence & Provenance Contract (Task 7)
Mosquito RAG Nashik

Provides typed, immutable contracts for:
  1. CapabilityExecutionContext — carries request_id, capability, intent,
     user_context, and the immutable policy_decision that authorized execution.
  2. Evidence — a single piece of structured evidence with source_id,
     source_kind, verification_status, classification, and model-generated flag.
  3. EvidenceCollection — groups evidence items for a capability execution,
     with authorization-aware filtering.

Design principles:
  - Reuses existing SourceType, VerificationStatus (src/provenance.py)
    and DataClassification (src/auth.py). No new provenance vocabulary.
  - All types are frozen dataclasses — handlers cannot elevate authorization
    or mutate policy decisions after context creation.
  - Model-generated content is explicitly distinguishable from authoritative
    evidence via is_model_generated flag.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.auth import ROLE_MAX_CLASSIFICATION, DataClassification, UserContext
from src.capability_registry import Capability, Intent
from src.provenance import SourceType, VerificationStatus


# ── Classification ordering for filtering ─────────────────────────────────────

_CLASSIFICATION_ORDER: Dict[DataClassification, int] = {
    DataClassification.PUBLIC: 0,
    DataClassification.OPERATIONAL: 1,
    DataClassification.SENSITIVE: 2,
    DataClassification.AUTHORITATIVE: 3,
    DataClassification.UNKNOWN: -1,  # Fail-closed: UNKNOWN is never allowed
}

# Role → maximum classification level (mirrors src/auth.py ROLE_MAX_CLASSIFICATION)
_ROLE_MAX_CLASSIFICATION_ORDER: Dict[str, int] = {
    "community": 0,   # PUBLIC only
    "field_worker": 1, # up to OPERATIONAL
    "admin": 3,        # up to AUTHORITATIVE
}


def max_classification_for_role(role: Any) -> DataClassification:
    """Return the highest classification *role* may see.

    Derived from ``src.auth.ROLE_MAX_CLASSIFICATION`` so there is a single source
    of truth for this mapping. Fails closed to PUBLIC for an unknown, missing, or
    empty role rather than granting a default level.
    """
    allowed = ROLE_MAX_CLASSIFICATION.get(role) or {DataClassification.PUBLIC}
    return max(allowed, key=lambda c: _CLASSIFICATION_ORDER.get(c, -1))


# ── Evidence Types ────────────────────────────────────────────────────────────

class EvidenceType(Enum):
    """Classifies the kind of evidence attached to a capability execution."""

    DOCUMENT_CHUNK = "document_chunk"
    STRUCTURED_QUERY_RESULT = "structured_query_result"
    CITIZEN_REPORT = "citizen_report"
    HOTSPOT_CANDIDATE = "hotspot_candidate"
    GIS_DATA = "gis_data"
    AI_ASSESSMENT = "ai_assessment"
    SYSTEM_METADATA = "system_metadata"


# ── Evidence ──────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Evidence:
    """
    A single piece of structured evidence attached to a capability execution.

    Immutable. Carries enough provenance to answer: where did this come from,
    how verified is it, and is it model-generated or authoritative?
    """

    evidence_type: EvidenceType
    source_id: str
    source_kind: SourceType
    verification_status: VerificationStatus
    confidence: Optional[str] = None
    classification: DataClassification = DataClassification.PUBLIC
    summary: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    is_model_generated: bool = False

    def __post_init__(self) -> None:
        """Validate invariants at creation time."""
        # Masquerading prevention: AI-derived content must be flagged as model-generated
        if (
            self.source_kind == SourceType.DERIVED_AI_ASSESSMENT
            and not self.is_model_generated
        ):
            raise ValueError(
                "Evidence with source_kind=DERIVED_AI_ASSESSMENT must have "
                "is_model_generated=True. AI output cannot masquerade as "
                "authoritative evidence."
            )

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to a JSON-compatible dictionary."""
        result: Dict[str, Any] = {
            "evidence_type": self.evidence_type.value,
            "source_id": self.source_id,
            "source_kind": self.source_kind.value,
            "verification_status": self.verification_status.value,
            "classification": self.classification.value,
            "is_model_generated": self.is_model_generated,
        }
        if self.confidence is not None:
            result["confidence"] = self.confidence
        if self.summary is not None:
            result["summary"] = self.summary
        if self.metadata:
            result["metadata"] = dict(self.metadata)
        return result

    # ── Factory classmethods ──────────────────────────────────────────

    @classmethod
    def for_document_chunk(
        cls,
        document_id: str,
        chunk_id: Optional[int] = None,
        page: Optional[str] = None,
        document_name: Optional[str] = None,
        classification: DataClassification = DataClassification.PUBLIC,
    ) -> Evidence:
        """Create evidence for a RAG-retrieved document chunk."""
        meta: Dict[str, Any] = {}
        if chunk_id is not None:
            meta["chunk_id"] = chunk_id
        if page is not None:
            meta["page"] = page
        if document_name is not None:
            meta["document_name"] = document_name
        return cls(
            evidence_type=EvidenceType.DOCUMENT_CHUNK,
            source_id=document_id,
            source_kind=SourceType.REFERENCE_DOCUMENT,
            verification_status=VerificationStatus.AUTHORITATIVE,
            classification=classification,
            summary=f"Document chunk from {document_name or document_id}",
            metadata=meta,
            is_model_generated=False,
        )

    @classmethod
    def for_structured_query(
        cls,
        source_id: str = "hotspots.db",
        summary: Optional[str] = None,
        record_count: Optional[int] = None,
        source_kind: SourceType = SourceType.SYNTHETIC_DEMO,
        verification_status: VerificationStatus = VerificationStatus.SYNTHETIC,
    ) -> Evidence:
        """Create evidence for a structured SQL query result."""
        meta: Dict[str, Any] = {}
        if record_count is not None:
            meta["record_count"] = record_count
        return cls(
            evidence_type=EvidenceType.STRUCTURED_QUERY_RESULT,
            source_id=source_id,
            source_kind=source_kind,
            verification_status=verification_status,
            classification=DataClassification.PUBLIC,
            summary=summary or "Structured surveillance query result",
            metadata=meta,
            is_model_generated=False,
        )

    @classmethod
    def for_citizen_report(
        cls,
        report_id: str,
        verification_status: VerificationStatus = VerificationStatus.PENDING_VERIFICATION,
        source_report_id: Optional[str] = None,
    ) -> Evidence:
        """Create evidence for a citizen-submitted field report."""
        meta: Dict[str, Any] = {}
        if source_report_id is not None:
            meta["source_report_id"] = source_report_id
        return cls(
            evidence_type=EvidenceType.CITIZEN_REPORT,
            source_id=report_id,
            source_kind=SourceType.CITIZEN_REPORT,
            verification_status=verification_status,
            classification=DataClassification.OPERATIONAL,
            summary=f"Citizen report {report_id}",
            metadata=meta,
            is_model_generated=False,
        )

    @classmethod
    def for_hotspot_candidate(
        cls,
        candidate_id: str,
        source_report_id: str,
        verification_status: VerificationStatus = VerificationStatus.PENDING_VERIFICATION,
        candidate_status: Optional[str] = None,
    ) -> Evidence:
        """Create evidence for an operationally derived hotspot candidate.

        ``verification_status`` describes the SOURCE citizen report (ADR 009:
        ``source_verification_status``), never the candidate decision. The
        operational review outcome is carried separately as ``candidate_status``
        metadata so a review decision can never be read as verification.
        """
        meta: Dict[str, Any] = {"source_report_id": source_report_id}
        if candidate_status is not None:
            meta["candidate_status"] = candidate_status
        return cls(
            evidence_type=EvidenceType.HOTSPOT_CANDIDATE,
            source_id=candidate_id,
            source_kind=SourceType.CITIZEN_REPORT,
            verification_status=verification_status,
            classification=DataClassification.OPERATIONAL,
            summary=f"Hotspot candidate {candidate_id}",
            metadata=meta,
            is_model_generated=False,
        )

    @classmethod
    def for_gis_data(
        cls,
        scope_zone: str,
    ) -> Evidence:
        """Create evidence for scope-restricted authoritative hotspot GIS data."""
        return cls(
            evidence_type=EvidenceType.GIS_DATA,
            source_id="operational_hotspots",
            source_kind=SourceType.AUTHORITATIVE_NMC,
            verification_status=VerificationStatus.AUTHORITATIVE,
            classification=DataClassification.OPERATIONAL,
            summary=f"Authoritative operational hotspot GIS data for zone {scope_zone}",
            metadata={"scope_zone": scope_zone},
            is_model_generated=False,
        )

    @classmethod
    def for_model_output(
        cls,
        model_name: str = "unknown",
        capability: Optional[str] = None,
    ) -> Evidence:
        """Create evidence marking LLM-generated content."""
        meta: Dict[str, Any] = {"model": model_name}
        if capability is not None:
            meta["capability"] = capability
        return cls(
            evidence_type=EvidenceType.AI_ASSESSMENT,
            source_id=f"llm:{model_name}",
            source_kind=SourceType.DERIVED_AI_ASSESSMENT,
            verification_status=VerificationStatus.UNVERIFIED,
            classification=DataClassification.PUBLIC,
            summary="LLM-generated synthesis (not authoritative evidence)",
            metadata=meta,
            is_model_generated=True,
        )

    @classmethod
    def for_vision_assessment(
        cls,
        report_id: str,
        snapshot: Dict[str, Any],
    ) -> Evidence:
        """Map a stored AI vision snapshot into the existing evidence vocabulary.

        Always ``is_model_generated=True`` and never ``HUMAN_VERIFIED``: a later
        human verification of the report is a separate decision recorded on the
        report itself, and must never be back-propagated onto the AI assessment.
        Classified OPERATIONAL because the structured assessment detail is a
        staff-only surface — the public receipt exposes only the narrative.
        """
        snapshot = snapshot or {}
        meta: Dict[str, Any] = {
            "ai_ran": snapshot.get("ai_ran"),
            "model": snapshot.get("model"),
            "assessment": snapshot.get("assessment"),
            "risk": snapshot.get("risk"),
            "limitations": list(snapshot.get("limitations") or ()),
        }
        return cls(
            evidence_type=EvidenceType.AI_ASSESSMENT,
            source_id=f"vision:{report_id}",
            source_kind=SourceType.DERIVED_AI_ASSESSMENT,
            verification_status=VerificationStatus.UNVERIFIED,
            confidence=snapshot.get("confidence"),
            classification=DataClassification.OPERATIONAL,
            summary="AI vision assessment (advisory, not human-verified)",
            metadata=meta,
            is_model_generated=True,
        )

    @classmethod
    def for_system_metadata(cls) -> Evidence:
        """Create evidence for deterministic system info responses."""
        return cls(
            evidence_type=EvidenceType.SYSTEM_METADATA,
            source_id="system_metadata",
            source_kind=SourceType.SYSTEM_METADATA,
            verification_status=VerificationStatus.AUTHORITATIVE,
            classification=DataClassification.PUBLIC,
            summary="System capabilities and identity metadata",
            is_model_generated=False,
        )


# ── Capability Execution Context ──────────────────────────────────────────────

@dataclass(frozen=True)
class CapabilityExecutionContext:
    """
    Immutable execution context carrying the authorization decision.

    Created by the orchestrator after policy evaluation. Handlers receive this
    as read-only context and cannot elevate the policy_decision or mutate
    any field.
    """

    request_id: str
    capability: Capability
    intent: Intent
    user_context: UserContext
    policy_decision: Any  # PolicyDecision (Any to avoid circular import)
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


# ── Evidence Collection ───────────────────────────────────────────────────────

@dataclass(frozen=True)
class EvidenceCollection:
    """
    Groups evidence items for a single capability execution.

    Immutable. Provides authorization-aware filtering to ensure evidence
    above the caller's classification level is removed before reaching
    the response boundary.
    """

    execution_context: CapabilityExecutionContext
    evidence_items: Tuple[Evidence, ...] = ()
    model_output_distinguished: bool = True

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the full evidence collection."""
        return {
            "execution_context": {
                "request_id": self.execution_context.request_id,
                "capability": self.execution_context.capability.value,
                "intent": self.execution_context.intent.value,
                "created_at": self.execution_context.created_at,
            },
            "evidence": [e.to_dict() for e in self.evidence_items],
            "model_output_distinguished": self.model_output_distinguished,
        }

    def filter_by_classification(
        self, max_classification: DataClassification
    ) -> EvidenceCollection:
        """
        Return a new EvidenceCollection with only evidence items at or below
        the given classification level.

        UNKNOWN classification items are always excluded (fail-closed).
        """
        max_order = _CLASSIFICATION_ORDER.get(max_classification, -1)
        filtered = tuple(
            item
            for item in self.evidence_items
            if _CLASSIFICATION_ORDER.get(item.classification, -1) >= 0
            and _CLASSIFICATION_ORDER.get(item.classification, -1) <= max_order
        )
        return EvidenceCollection(
            execution_context=self.execution_context,
            evidence_items=filtered,
            model_output_distinguished=self.model_output_distinguished,
        )

    def has_model_generated_content(self) -> bool:
        """Return True if any evidence item is model-generated."""
        return any(item.is_model_generated for item in self.evidence_items)


# ── Workflow evidence surface (Task 9B) ───────────────────────────────────────

def build_workflow_evidence(
    *,
    capability: Capability,
    intent: Intent,
    user: UserContext,
    evidence_items: Iterable[Optional[Evidence]],
    policy_decision: Any = None,
    request_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Assemble, authorization-filter, then serialize evidence for a workflow endpoint.

    The order is the security property and is not optional:

        internal evidence -> classification filter -> serialization

    Evidence is DATA, never authorization. The caller MUST already have been
    authorized by PolicyEngine before calling this; nothing here grants access,
    and an item above the caller's classification is dropped rather than shown.

    *policy_decision* carries the real ``PolicyDecision`` that authorized the
    request where one exists. It is left ``None`` for genuinely unauthenticated
    public surfaces rather than fabricating a decision that never happened.
    """
    context = CapabilityExecutionContext(
        request_id=request_id or str(uuid.uuid4()),
        capability=capability,
        intent=intent,
        user_context=user,
        policy_decision=policy_decision,
    )
    collection = EvidenceCollection(
        execution_context=context,
        evidence_items=tuple(item for item in evidence_items if item is not None),
    )
    filtered = collection.filter_by_classification(
        max_classification_for_role(getattr(user, "role", None))
    )
    return [item.to_dict() for item in filtered.evidence_items]
