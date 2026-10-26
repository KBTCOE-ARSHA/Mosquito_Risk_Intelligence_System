"""
Tests for Task 7 — Capability Context, Provenance & Evidence Contract.

Covers:
  1.  Execution context immutability
  2.  Evidence creation via factory methods
  3.  Evidence authorization filtering by classification
  4.  RAG evidence (DOCUMENT_CHUNK)
  5.  SQL evidence (STRUCTURED_QUERY_RESULT)
  6.  Hybrid evidence (distinguishes RAG vs SQL)
  7.  Citizen report provenance
  8.  Hotspot candidate provenance chain
  9.  GIS scope restriction
  10. Model output distinction (is_model_generated)
  11. Masquerading prevention
  12. End-to-end restricted document filtering
  13. Policy decision immutability in execution context
"""

from __future__ import annotations

import dataclasses
import pytest

from src.auth import DataClassification, Role, UserContext, ANONYMOUS_USER
from src.capability_registry import Capability, Intent
from src.evidence import (
    CapabilityExecutionContext,
    Evidence,
    EvidenceCollection,
    EvidenceType,
)
from src.policy_engine import DecisionType, PolicyDecision, PolicyDenyReason
from src.provenance import SourceType, VerificationStatus


# ── Helpers ──────────────────────────────────────────────────────────────

def _make_context(
    request_id: str = "test-req-001",
    capability: Capability = Capability.RAG,
    intent: Intent = Intent.KNOWLEDGE_QUESTION,
    user_context: UserContext | None = None,
    policy_decision: PolicyDecision | None = None,
) -> CapabilityExecutionContext:
    """Build a CapabilityExecutionContext for tests."""
    return CapabilityExecutionContext(
        request_id=request_id,
        capability=capability,
        intent=intent,
        user_context=user_context or ANONYMOUS_USER,
        policy_decision=policy_decision or PolicyDecision.allow(),
        created_at="2026-09-14T00:00:00+00:00",
    )


def _make_collection(
    evidence_items: tuple[Evidence, ...] = (),
    capability: Capability = Capability.RAG,
) -> EvidenceCollection:
    """Build an EvidenceCollection for tests."""
    ctx = _make_context(capability=capability)
    return EvidenceCollection(
        execution_context=ctx,
        evidence_items=evidence_items,
    )


# ── 1. Execution Context Immutability ─────────────────────────────────

class TestExecutionContextImmutability:
    """Verify CapabilityExecutionContext is frozen and cannot be mutated."""

    def test_context_is_frozen(self):
        ctx = _make_context()
        with pytest.raises(dataclasses.FrozenInstanceError):
            ctx.request_id = "tampered"  # type: ignore[misc]

    def test_capability_cannot_be_changed(self):
        ctx = _make_context(capability=Capability.RAG)
        with pytest.raises(dataclasses.FrozenInstanceError):
            ctx.capability = Capability.STRUCTURED_SQL  # type: ignore[misc]

    def test_policy_decision_cannot_be_replaced(self):
        ctx = _make_context(policy_decision=PolicyDecision.deny(PolicyDenyReason.UNAUTHENTICATED))
        with pytest.raises(dataclasses.FrozenInstanceError):
            ctx.policy_decision = PolicyDecision.allow()  # type: ignore[misc]

    def test_user_context_cannot_be_replaced(self):
        ctx = _make_context()
        with pytest.raises(dataclasses.FrozenInstanceError):
            ctx.user_context = UserContext(  # type: ignore[misc]
                role=Role.ADMIN,
                user_id="attacker",
                permissions=frozenset(),
                authenticated=True,
            )

    def test_context_fields_preserved(self):
        decision = PolicyDecision.allow(message="Test allow")
        ctx = _make_context(
            request_id="req-123",
            capability=Capability.HYBRID_RAG_SQL,
            intent=Intent.HYBRID_QUESTION,
            policy_decision=decision,
        )
        assert ctx.request_id == "req-123"
        assert ctx.capability == Capability.HYBRID_RAG_SQL
        assert ctx.intent == Intent.HYBRID_QUESTION
        assert ctx.policy_decision.is_allowed is True
        assert ctx.policy_decision.message == "Test allow"


# ── 2. Evidence Creation ──────────────────────────────────────────────

class TestEvidenceCreation:
    """Verify Evidence factory methods produce correct types and fields."""

    def test_document_chunk_evidence(self):
        ev = Evidence.for_document_chunk(
            document_id="doc-abc",
            chunk_id=42,
            page="7",
            document_name="WHO_Guidelines.pdf",
        )
        assert ev.evidence_type == EvidenceType.DOCUMENT_CHUNK
        assert ev.source_id == "doc-abc"
        assert ev.source_kind == SourceType.REFERENCE_DOCUMENT
        assert ev.verification_status == VerificationStatus.AUTHORITATIVE
        assert ev.is_model_generated is False
        assert ev.metadata["chunk_id"] == 42
        assert ev.metadata["page"] == "7"
        assert ev.metadata["document_name"] == "WHO_Guidelines.pdf"

    def test_structured_query_evidence(self):
        ev = Evidence.for_structured_query(
            source_id="hotspots.db",
            summary="Ward-level case counts",
            record_count=15,
        )
        assert ev.evidence_type == EvidenceType.STRUCTURED_QUERY_RESULT
        assert ev.source_id == "hotspots.db"
        assert ev.source_kind == SourceType.SYNTHETIC_DEMO
        assert ev.verification_status == VerificationStatus.SYNTHETIC
        assert ev.is_model_generated is False
        assert ev.metadata["record_count"] == 15

    def test_model_output_evidence(self):
        ev = Evidence.for_model_output(model_name="llama-3.2", capability="rag")
        assert ev.evidence_type == EvidenceType.AI_ASSESSMENT
        assert ev.source_kind == SourceType.DERIVED_AI_ASSESSMENT
        assert ev.verification_status == VerificationStatus.UNVERIFIED
        assert ev.is_model_generated is True
        assert ev.metadata["model"] == "llama-3.2"

    def test_system_metadata_evidence(self):
        ev = Evidence.for_system_metadata()
        assert ev.evidence_type == EvidenceType.SYSTEM_METADATA
        assert ev.source_kind == SourceType.SYSTEM_METADATA
        assert ev.verification_status == VerificationStatus.AUTHORITATIVE
        assert ev.is_model_generated is False

    def test_evidence_is_frozen(self):
        ev = Evidence.for_system_metadata()
        with pytest.raises(dataclasses.FrozenInstanceError):
            ev.is_model_generated = True  # type: ignore[misc]

    def test_evidence_to_dict_serialization(self):
        ev = Evidence.for_document_chunk(
            document_id="doc-1",
            chunk_id=5,
            page="3",
            document_name="test.pdf",
            classification=DataClassification.OPERATIONAL,
        )
        d = ev.to_dict()
        assert d["evidence_type"] == "document_chunk"
        assert d["source_id"] == "doc-1"
        assert d["source_kind"] == "reference_document"
        assert d["verification_status"] == "authoritative"
        assert d["classification"] == "operational"
        assert d["is_model_generated"] is False
        assert d["metadata"]["chunk_id"] == 5


# ── 3. Evidence Authorization Filtering ───────────────────────────────

class TestEvidenceAuthorizationFiltering:
    """Verify EvidenceCollection.filter_by_classification removes items above caller level."""

    def test_community_sees_only_public(self):
        public_ev = Evidence.for_document_chunk(
            document_id="pub-1", classification=DataClassification.PUBLIC
        )
        operational_ev = Evidence.for_citizen_report(report_id="rpt-1")
        collection = _make_collection(evidence_items=(public_ev, operational_ev))
        filtered = collection.filter_by_classification(DataClassification.PUBLIC)
        assert len(filtered.evidence_items) == 1
        assert filtered.evidence_items[0].source_id == "pub-1"

    def test_field_worker_sees_public_and_operational(self):
        public_ev = Evidence.for_document_chunk(
            document_id="pub-1", classification=DataClassification.PUBLIC
        )
        operational_ev = Evidence.for_citizen_report(report_id="rpt-1")
        sensitive_ev = Evidence.for_document_chunk(
            document_id="sens-1", classification=DataClassification.SENSITIVE
        )
        collection = _make_collection(evidence_items=(public_ev, operational_ev, sensitive_ev))
        filtered = collection.filter_by_classification(DataClassification.OPERATIONAL)
        assert len(filtered.evidence_items) == 2
        ids = {e.source_id for e in filtered.evidence_items}
        assert ids == {"pub-1", "rpt-1"}

    def test_admin_sees_all_classified(self):
        public_ev = Evidence.for_document_chunk(
            document_id="pub-1", classification=DataClassification.PUBLIC
        )
        auth_ev = Evidence.for_document_chunk(
            document_id="auth-1", classification=DataClassification.AUTHORITATIVE
        )
        collection = _make_collection(evidence_items=(public_ev, auth_ev))
        filtered = collection.filter_by_classification(DataClassification.AUTHORITATIVE)
        assert len(filtered.evidence_items) == 2

    def test_unknown_classification_always_excluded(self):
        unknown_ev = Evidence(
            evidence_type=EvidenceType.DOCUMENT_CHUNK,
            source_id="unknown-doc",
            source_kind=SourceType.REFERENCE_DOCUMENT,
            verification_status=VerificationStatus.UNVERIFIED,
            classification=DataClassification.UNKNOWN,
        )
        collection = _make_collection(evidence_items=(unknown_ev,))
        filtered = collection.filter_by_classification(DataClassification.AUTHORITATIVE)
        assert len(filtered.evidence_items) == 0

    def test_filtering_preserves_execution_context(self):
        ev = Evidence.for_system_metadata()
        collection = _make_collection(evidence_items=(ev,))
        filtered = collection.filter_by_classification(DataClassification.PUBLIC)
        assert filtered.execution_context is collection.execution_context


# ── 4. RAG Evidence ───────────────────────────────────────────────────

class TestRAGEvidence:
    """RAG evidence carries DOCUMENT_CHUNK type and REFERENCE_DOCUMENT source kind."""

    def test_rag_evidence_types(self):
        ev = Evidence.for_document_chunk(document_id="who-guidelines")
        assert ev.evidence_type == EvidenceType.DOCUMENT_CHUNK
        assert ev.source_kind == SourceType.REFERENCE_DOCUMENT
        assert ev.verification_status == VerificationStatus.AUTHORITATIVE

    def test_rag_evidence_classification_default_public(self):
        ev = Evidence.for_document_chunk(document_id="who-guidelines")
        assert ev.classification == DataClassification.PUBLIC


# ── 5. SQL Evidence ───────────────────────────────────────────────────

class TestSQLEvidence:
    """SQL evidence carries STRUCTURED_QUERY_RESULT type and SYNTHETIC_DEMO source kind."""

    def test_sql_evidence_types(self):
        ev = Evidence.for_structured_query()
        assert ev.evidence_type == EvidenceType.STRUCTURED_QUERY_RESULT
        assert ev.source_kind == SourceType.SYNTHETIC_DEMO
        assert ev.verification_status == VerificationStatus.SYNTHETIC

    def test_sql_evidence_no_raw_sql_exposed(self):
        ev = Evidence.for_structured_query(summary="Ward-level counts")
        # SQL query is in summary as a description, not raw executable SQL
        d = ev.to_dict()
        assert "summary" in d
        assert d["source_id"] == "hotspots.db"


# ── 6. Hybrid Evidence ───────────────────────────────────────────────

class TestHybridEvidence:
    """Hybrid evidence distinguishes RAG vs SQL contributions."""

    def test_hybrid_contains_both_types(self):
        rag_ev = Evidence.for_document_chunk(document_id="doc-1")
        sql_ev = Evidence.for_structured_query()
        model_ev = Evidence.for_model_output(model_name="llama-3.2")
        collection = _make_collection(
            evidence_items=(rag_ev, sql_ev, model_ev),
            capability=Capability.HYBRID_RAG_SQL,
        )
        types = {e.evidence_type for e in collection.evidence_items}
        assert EvidenceType.DOCUMENT_CHUNK in types
        assert EvidenceType.STRUCTURED_QUERY_RESULT in types
        assert EvidenceType.AI_ASSESSMENT in types

    def test_hybrid_rag_and_sql_distinguishable(self):
        rag_ev = Evidence.for_document_chunk(document_id="doc-1")
        sql_ev = Evidence.for_structured_query()
        collection = _make_collection(evidence_items=(rag_ev, sql_ev))
        rag_items = [e for e in collection.evidence_items if e.evidence_type == EvidenceType.DOCUMENT_CHUNK]
        sql_items = [e for e in collection.evidence_items if e.evidence_type == EvidenceType.STRUCTURED_QUERY_RESULT]
        assert len(rag_items) == 1
        assert len(sql_items) == 1
        assert rag_items[0].source_kind == SourceType.REFERENCE_DOCUMENT
        assert sql_items[0].source_kind == SourceType.SYNTHETIC_DEMO


# ── 7. Citizen Report Provenance ──────────────────────────────────────

class TestCitizenReportProvenance:
    """Citizen report evidence preserves provenance chain."""

    def test_citizen_report_evidence_fields(self):
        ev = Evidence.for_citizen_report(
            report_id="rpt-001",
            verification_status=VerificationStatus.PENDING_VERIFICATION,
            source_report_id="original-rpt",
        )
        assert ev.evidence_type == EvidenceType.CITIZEN_REPORT
        assert ev.source_id == "rpt-001"
        assert ev.source_kind == SourceType.CITIZEN_REPORT
        assert ev.verification_status == VerificationStatus.PENDING_VERIFICATION
        assert ev.classification == DataClassification.OPERATIONAL
        assert ev.metadata["source_report_id"] == "original-rpt"
        assert ev.is_model_generated is False

    def test_citizen_report_verified_status(self):
        ev = Evidence.for_citizen_report(
            report_id="rpt-002",
            verification_status=VerificationStatus.HUMAN_VERIFIED,
        )
        assert ev.verification_status == VerificationStatus.HUMAN_VERIFIED


# ── 8. Hotspot Candidate Provenance ───────────────────────────────────

class TestHotspotCandidateProvenance:
    """Hotspot candidate evidence preserves source_report_id chain."""

    def test_candidate_evidence_fields(self):
        ev = Evidence.for_hotspot_candidate(
            candidate_id="cand-001",
            source_report_id="rpt-001",
        )
        assert ev.evidence_type == EvidenceType.HOTSPOT_CANDIDATE
        assert ev.source_id == "cand-001"
        assert ev.classification == DataClassification.OPERATIONAL
        assert ev.metadata["source_report_id"] == "rpt-001"
        assert ev.is_model_generated is False

    def test_candidate_preserves_verification(self):
        ev = Evidence.for_hotspot_candidate(
            candidate_id="cand-002",
            source_report_id="rpt-002",
            verification_status=VerificationStatus.HUMAN_VERIFIED,
        )
        assert ev.verification_status == VerificationStatus.HUMAN_VERIFIED


# ── 9. GIS Scope Restriction ─────────────────────────────────────────

class TestGISScopeRestriction:
    """GIS evidence carries scope zone metadata."""

    def test_gis_evidence_fields(self):
        ev = Evidence.for_gis_data(scope_zone="panchavati")
        assert ev.evidence_type == EvidenceType.GIS_DATA
        assert ev.classification == DataClassification.OPERATIONAL
        assert ev.metadata["scope_zone"] == "panchavati"
        assert ev.is_model_generated is False

    def test_gis_evidence_filtered_for_community(self):
        ev = Evidence.for_gis_data(scope_zone="panchavati")
        collection = _make_collection(evidence_items=(ev,))
        filtered = collection.filter_by_classification(DataClassification.PUBLIC)
        assert len(filtered.evidence_items) == 0  # OPERATIONAL not visible to PUBLIC


# ── 10. Model Output Distinction ─────────────────────────────────────

class TestModelOutputDistinction:
    """LLM-generated content is distinguishable from authoritative evidence."""

    def test_model_output_flagged(self):
        ev = Evidence.for_model_output(model_name="llama-3.2")
        assert ev.is_model_generated is True
        assert ev.verification_status == VerificationStatus.UNVERIFIED
        assert ev.source_kind == SourceType.DERIVED_AI_ASSESSMENT

    def test_collection_detects_model_content(self):
        doc_ev = Evidence.for_document_chunk(document_id="doc-1")
        model_ev = Evidence.for_model_output(model_name="llama-3.2")
        collection = _make_collection(evidence_items=(doc_ev, model_ev))
        assert collection.has_model_generated_content() is True

    def test_collection_without_model_content(self):
        ev = Evidence.for_system_metadata()
        collection = _make_collection(evidence_items=(ev,))
        assert collection.has_model_generated_content() is False


# ── 11. Masquerading Prevention ───────────────────────────────────────

class TestMasqueradingPrevention:
    """AI output cannot masquerade as authoritative evidence."""

    def test_ai_source_requires_model_generated_flag(self):
        with pytest.raises(ValueError, match="cannot masquerade"):
            Evidence(
                evidence_type=EvidenceType.AI_ASSESSMENT,
                source_id="llm:test",
                source_kind=SourceType.DERIVED_AI_ASSESSMENT,
                verification_status=VerificationStatus.AUTHORITATIVE,
                is_model_generated=False,  # This should fail
            )

    def test_valid_ai_evidence_with_flag(self):
        # This should succeed
        ev = Evidence(
            evidence_type=EvidenceType.AI_ASSESSMENT,
            source_id="llm:test",
            source_kind=SourceType.DERIVED_AI_ASSESSMENT,
            verification_status=VerificationStatus.UNVERIFIED,
            is_model_generated=True,
        )
        assert ev.is_model_generated is True


# ── 12. End-to-End Restricted Document Filtering ──────────────────────

class TestEndToEndRestrictedDocumentFiltering:
    """Evidence for a restricted document is filtered out for unauthorized callers."""

    def test_restricted_document_filtered(self):
        # A restricted SENSITIVE document
        sensitive_ev = Evidence.for_document_chunk(
            document_id="nmc-internal-report",
            document_name="NMC_Internal_Report.pdf",
            classification=DataClassification.SENSITIVE,
        )
        # A public document
        public_ev = Evidence.for_document_chunk(
            document_id="who-guidelines",
            document_name="WHO_Guidelines.pdf",
            classification=DataClassification.PUBLIC,
        )
        # Model output
        model_ev = Evidence.for_model_output(model_name="llama-3.2")

        collection = _make_collection(evidence_items=(sensitive_ev, public_ev, model_ev))

        # Community user can only see PUBLIC
        community_filtered = collection.filter_by_classification(DataClassification.PUBLIC)
        source_ids = {e.source_id for e in community_filtered.evidence_items}
        assert "nmc-internal-report" not in source_ids
        assert "who-guidelines" in source_ids
        assert "llm:llama-3.2" in source_ids  # Model output is PUBLIC

        # Field worker can see PUBLIC + OPERATIONAL but not SENSITIVE
        fw_filtered = collection.filter_by_classification(DataClassification.OPERATIONAL)
        fw_source_ids = {e.source_id for e in fw_filtered.evidence_items}
        assert "nmc-internal-report" not in fw_source_ids
        assert "who-guidelines" in fw_source_ids

        # Admin can see everything
        admin_filtered = collection.filter_by_classification(DataClassification.AUTHORITATIVE)
        admin_source_ids = {e.source_id for e in admin_filtered.evidence_items}
        assert "nmc-internal-report" in admin_source_ids
        assert "who-guidelines" in admin_source_ids


# ── 13. Policy Decision Immutability in Context ───────────────────────

class TestPolicyDecisionImmutabilityInContext:
    """Handlers cannot replace policy_decision on the execution context."""

    def test_policy_decision_frozen_in_context(self):
        deny_decision = PolicyDecision.deny(
            PolicyDenyReason.INSUFFICIENT_ROLE,
            message="Staff only",
        )
        ctx = _make_context(policy_decision=deny_decision)
        # Cannot replace the decision
        with pytest.raises(dataclasses.FrozenInstanceError):
            ctx.policy_decision = PolicyDecision.allow()  # type: ignore[misc]
        # Original decision preserved
        assert ctx.policy_decision.is_allowed is False
        assert ctx.policy_decision.deny_reason == PolicyDenyReason.INSUFFICIENT_ROLE

    def test_context_decision_accessible(self):
        allow_decision = PolicyDecision.allow(audit_required=True)
        ctx = _make_context(policy_decision=allow_decision)
        assert ctx.policy_decision.is_allowed is True
        assert ctx.policy_decision.audit_required is True

    def test_execution_context_in_evidence_collection(self):
        ctx = _make_context(request_id="req-abc", capability=Capability.STRUCTURED_SQL)
        ev = Evidence.for_structured_query()
        collection = EvidenceCollection(
            execution_context=ctx,
            evidence_items=(ev,),
        )
        d = collection.to_dict()
        assert d["execution_context"]["request_id"] == "req-abc"
        assert d["execution_context"]["capability"] == "STRUCTURED_SQL"
        assert len(d["evidence"]) == 1
        assert d["evidence"][0]["evidence_type"] == "structured_query_result"


# ── 14. EvidenceCollection Immutability ───────────────────────────────

class TestEvidenceCollectionImmutability:
    """EvidenceCollection is frozen."""

    def test_collection_is_frozen(self):
        collection = _make_collection()
        with pytest.raises(dataclasses.FrozenInstanceError):
            collection.evidence_items = ()  # type: ignore[misc]

    def test_collection_serialization(self):
        ev = Evidence.for_document_chunk(document_id="test-doc", chunk_id=1)
        collection = _make_collection(evidence_items=(ev,))
        d = collection.to_dict()
        assert "execution_context" in d
        assert "evidence" in d
        assert d["model_output_distinguished"] is True
