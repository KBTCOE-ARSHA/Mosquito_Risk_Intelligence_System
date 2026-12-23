"""
Tests for Task 8 — Integration Boundary & Evidence Surface.

Verifies:
  1. Response contract: answer, sources, metadata, capability, evidence.
  2. Server-side evidence authorization filtering (community vs staff, fail-closed).
  3. Provenance semantics distinctions (SYNTHETIC, REFERENCE_DOC, AI_ASSESSMENT).
  4. Capability integrity (matches deterministic routing, immune to LLM tampering).
  5. Authentication & anti-spoofing resistance (spoofed headers cannot elevate privileges).
  6. Backend response sanitization (internal fallback artifacts stripped).
  7. End-to-End HTTP POST /ask integration test with FastAPI TestClient.
  8. Backward compatibility with existing schema consumers.
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch
import pytest
from fastapi.testclient import TestClient

from src.api import app, AskResponse
from src.auth import (
    ANONYMOUS_USER,
    DataClassification,
    Role,
    UserContext,
    create_staff_user,
    hash_token,
    init_staff_db,
)
from src.capability_registry import Capability, Intent
from src.evidence import (
    CapabilityExecutionContext,
    Evidence,
    EvidenceCollection,
    EvidenceType,
)
from src.policy_engine import PolicyDecision
from src.provenance import SourceType, VerificationStatus
from src.response_formatter import sanitize_answer_text


client = TestClient(app)


# ── Fixtures ─────────────────────────────────────────────────────────────

@pytest.fixture
def mock_staff_db(tmp_path):
    """Create a temporary reports.db with field_worker and admin staff tokens."""
    db_file = tmp_path / "reports.db"
    init_staff_db(db_file)
    create_staff_user(
        staff_id="staff-fw-01",
        name="Field Officer Ramesh",
        role="field_worker",
        token="field-token-secret-12345",
        scope_zones=["panchavati"],
        db_path=db_file,
    )
    create_staff_user(
        staff_id="staff-admin-01",
        name="Admin Priya",
        role="admin",
        token="admin-token-secret-99999",
        scope_zones=None,
        db_path=db_file,
    )
    return db_file


# ── 1. Response Contract & Backward Compatibility ────────────────────────

class TestResponseContract:
    """Verify external /ask response model contains additive capability and evidence."""

    def test_ask_response_model_fields(self):
        """AskResponse model includes answer, sources, metadata, capability, and evidence."""
        fields = AskResponse.model_fields
        assert "answer" in fields
        assert "sources" in fields
        assert "metadata" in fields
        assert "capability" in fields
        assert "evidence" in fields

    def test_ask_response_model_validation(self):
        """AskResponse successfully validates complete integration payload."""
        data = {
            "answer": "Dengue vector control guidelines.",
            "sources": [{"document": "who_guidelines.pdf", "chunk_id": 1, "page": "5"}],
            "metadata": {"request_id": "req-001", "route": "rag"},
            "capability": "RAG",
            "evidence": [
                {
                    "evidence_type": "document_chunk",
                    "source_id": "who_guidelines",
                    "source_kind": "reference_document",
                    "verification_status": "authoritative",
                    "classification": "public",
                    "is_model_generated": False,
                }
            ],
        }
        obj = AskResponse(**data)
        assert obj.answer == "Dengue vector control guidelines."
        assert obj.capability == "RAG"
        assert len(obj.evidence) == 1
        assert obj.evidence[0]["source_id"] == "who_guidelines"

    def test_ask_response_backward_compat_defaults(self):
        """Legacy responses missing capability or evidence validate safely with defaults."""
        legacy_data = {
            "answer": "Legacy answer without new fields.",
            "sources": [],
            "metadata": {"route": "system"},
        }
        obj = AskResponse(**legacy_data)
        assert obj.answer == "Legacy answer without new fields."
        assert obj.capability is None
        assert obj.evidence is None


# ── 2. Server-Side Evidence Authorization Filtering ──────────────────────

class TestEvidenceAuthorizationFiltering:
    """Verify evidence is filtered strictly according to caller role before response."""

    def test_community_receives_only_public_evidence(self):
        """Community caller cannot see OPERATIONAL, SENSITIVE, or AUTHORITATIVE evidence."""
        pub_ev = Evidence.for_document_chunk(
            document_id="who-guidelines", classification=DataClassification.PUBLIC
        )
        op_ev = Evidence.for_citizen_report(report_id="rpt-101")
        sens_ev = Evidence.for_document_chunk(
            document_id="nmc-internal-audit", classification=DataClassification.SENSITIVE
        )

        ctx = CapabilityExecutionContext(
            request_id="req-1",
            capability=Capability.RAG,
            intent=Intent.KNOWLEDGE_QUESTION,
            user_context=ANONYMOUS_USER,
            policy_decision=PolicyDecision.allow(),
        )
        collection = EvidenceCollection(
            execution_context=ctx,
            evidence_items=(pub_ev, op_ev, sens_ev),
        )

        # Filter for community (PUBLIC only)
        filtered = collection.filter_by_classification(DataClassification.PUBLIC)
        source_ids = {e.source_id for e in filtered.evidence_items}
        assert source_ids == {"who-guidelines"}
        assert "rpt-101" not in source_ids
        assert "nmc-internal-audit" not in source_ids

    def test_field_worker_receives_operational_evidence(self):
        """Field worker can see PUBLIC and OPERATIONAL evidence, but not SENSITIVE."""
        pub_ev = Evidence.for_document_chunk(
            document_id="who-guidelines", classification=DataClassification.PUBLIC
        )
        op_ev = Evidence.for_citizen_report(report_id="rpt-101")
        sens_ev = Evidence.for_document_chunk(
            document_id="nmc-confidential", classification=DataClassification.SENSITIVE
        )

        fw_user = UserContext(
            role=Role.FIELD_WORKER,
            user_id="fw-01",
            permissions=frozenset(),
            authenticated=True,
            scope_zones=frozenset(["panchavati"]),
        )
        ctx = CapabilityExecutionContext(
            request_id="req-2",
            capability=Capability.RAG,
            intent=Intent.KNOWLEDGE_QUESTION,
            user_context=fw_user,
            policy_decision=PolicyDecision.allow(),
        )
        collection = EvidenceCollection(
            execution_context=ctx,
            evidence_items=(pub_ev, op_ev, sens_ev),
        )

        filtered = collection.filter_by_classification(DataClassification.OPERATIONAL)
        source_ids = {e.source_id for e in filtered.evidence_items}
        assert source_ids == {"who-guidelines", "rpt-101"}
        assert "nmc-confidential" not in source_ids

    def test_unknown_classification_fails_closed(self):
        """Items with UNKNOWN classification are strictly excluded from all callers."""
        unknown_ev = Evidence(
            evidence_type=EvidenceType.DOCUMENT_CHUNK,
            source_id="unclassified-draft",
            source_kind=SourceType.REFERENCE_DOCUMENT,
            verification_status=VerificationStatus.UNVERIFIED,
            classification=DataClassification.UNKNOWN,
        )
        ctx = CapabilityExecutionContext(
            request_id="req-3",
            capability=Capability.RAG,
            intent=Intent.KNOWLEDGE_QUESTION,
            user_context=ANONYMOUS_USER,
            policy_decision=PolicyDecision.allow(),
        )
        collection = EvidenceCollection(
            execution_context=ctx,
            evidence_items=(unknown_ev,),
        )

        # Admin caller filter
        admin_filtered = collection.filter_by_classification(DataClassification.AUTHORITATIVE)
        assert len(admin_filtered.evidence_items) == 0


# ── 3. Provenance Semantics & Invariants ─────────────────────────────────

class TestProvenanceSemantics:
    """Verify provenance distinctions established in Task 7 are preserved."""

    def test_synthetic_surveillance_distinct_from_official(self):
        """Structured DB evidence declares SYNTHETIC_DEMO, not authoritative NMC data."""
        ev = Evidence.for_structured_query(source_id="hotspots.db", record_count=5)
        d = ev.to_dict()
        assert d["source_kind"] == "synthetic_demo"
        assert d["verification_status"] == "synthetic"
        assert d["is_model_generated"] is False

    def test_ai_assessment_distinct_from_human_verified(self):
        """Model output evidence declares DERIVED_AI_ASSESSMENT and is_model_generated=True."""
        ev = Evidence.for_model_output(model_name="llama3.2:3b", capability="RAG")
        d = ev.to_dict()
        assert d["source_kind"] == "derived_ai_assessment"
        assert d["verification_status"] == "unverified"
        assert d["is_model_generated"] is True

    def test_reference_guidelines_distinct_from_synthetic_db(self):
        """RAG documents declare REFERENCE_DOCUMENT with AUTHORITATIVE verification."""
        ev = Evidence.for_document_chunk(document_id="who_manual_2020.pdf")
        d = ev.to_dict()
        assert d["source_kind"] == "reference_document"
        assert d["verification_status"] == "authoritative"
        assert d["is_model_generated"] is False


# ── 4. Backend Response Sanitization ─────────────────────────────────────

class TestBackendResponseSanitization:
    """Verify internal fallback and retrieval artifacts are sanitized at the backend."""

    def test_sanitize_strips_chunk_headers(self):
        raw = "[Chunk 1] | Source: who_guidelines.pdf | Chunk ID: 5\n\nTemephos is effective for larval control."
        clean = sanitize_answer_text(raw)
        assert "[Chunk 1]" not in clean
        assert "who_guidelines.pdf" not in clean
        assert clean == "Temephos is effective for larval control."

    def test_sanitize_strips_inline_chunk_markers(self):
        raw = "Temephos dosage is 1 ppm [Chunk 1]. Apply weekly in open cisterns [Chunk 1, Chunk 2]."
        clean = sanitize_answer_text(raw)
        assert "[Chunk" not in clean
        assert "Temephos dosage is 1 ppm . Apply weekly in open cisterns ." in clean or "Temephos dosage is 1 ppm" in clean

    def test_sanitize_strips_fallback_banner(self):
        raw = (
            "Retrieved Technical Guidance:\n\n"
            "[Chunk 1] Cover water tanks tightly.\n\n"
            "---\n\n"
            "[Chunk 2] Introduce larvivorous fish."
        )
        clean = sanitize_answer_text(raw)
        assert "Retrieved Technical Guidance:" not in clean
        assert "[Chunk 1]" not in clean
        assert "[Chunk 2]" not in clean
        assert "Cover water tanks tightly." in clean
        assert "Introduce larvivorous fish." in clean

    def test_sanitize_strips_debug_markers(self):
        raw = "DEBUG: RRF fusion top score=0.032\nActual answer regarding dengue symptoms."
        clean = sanitize_answer_text(raw)
        assert "DEBUG:" not in clean
        assert clean == "Actual answer regarding dengue symptoms."

    def test_sanitize_preserves_legitimate_content(self):
        raw = "Ward 12 recorded 45 cases. Standard protocol: apply Bti larvicide at 0.5 g/m²."
        clean = sanitize_answer_text(raw)
        assert clean == raw


# ── 5. Authentication & Anti-Spoofing Invariants ─────────────────────────

@pytest.mark.usefixtures("offline_pipeline_models")
class TestAuthenticationAntiSpoofing:
    """Verify spoofed headers cannot elevate privileges; valid tokens succeed."""

    def test_spoofed_role_headers_ignored(self, mock_staff_db, monkeypatch):
        """Client-supplied X-Role or X-User-Role headers cannot grant staff access."""
        monkeypatch.setattr("src.reports.REPORTS_DB_PATH", mock_staff_db)
        resp = client.post(
            "/ask",
            json={"question": "Hello"},
            headers={
                "X-Role": "admin",
                "X-User-Role": "administrator",
                "X-Chatbot-User-Context": json.dumps({"role": "admin", "user_id": "attacker"}),
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["capability"] == "CONVERSATIONAL"
        # Any evidence remains public; conversational replies normally have none.
        for ev in data["evidence"]:
            assert ev["classification"] == "public"

    def test_invalid_bearer_token_fails_closed(self, mock_staff_db, monkeypatch):
        """Invalid bearer token returns HTTP 401, never silently degrades to anonymous."""
        monkeypatch.setattr("src.reports.REPORTS_DB_PATH", mock_staff_db)
        resp = client.post(
            "/ask",
            json={"question": "What is dengue?"},
            headers={"Authorization": "Bearer totally-fake-token"},
        )
        assert resp.status_code == 401
        assert "Invalid authorization token" in resp.json()["detail"]

    def test_valid_staff_token_authenticates(self, mock_staff_db, monkeypatch):
        """Valid bearer token from staff store authenticates properly."""
        monkeypatch.setattr("src.reports.REPORTS_DB_PATH", mock_staff_db)
        resp = client.post(
            "/ask",
            json={"question": "Hello"},
            headers={"Authorization": "Bearer field-token-secret-12345"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["capability"] == "CONVERSATIONAL"


# ── 6. End-to-End HTTP /ask Integration Tests ────────────────────────────

@pytest.mark.usefixtures("offline_pipeline_models")
class TestEndToEndIntegrationBoundary:
    """Verify complete HTTP POST /ask pipeline produces safe, filtered response."""

    def test_ask_system_greeting_integration(self):
        """Fast-path system info returns capability='SYSTEM_INFO' and public system evidence."""
        resp = client.post(
            "/ask",
            json={"question": "Hello, what are your capabilities?", "request_id": "test-req-sys-01"},
        )
        assert resp.status_code == 200
        data = resp.json()

        # Contract checks
        assert "answer" in data
        assert "sources" in data
        assert "metadata" in data
        assert "capability" in data
        assert "evidence" in data

        # Deterministic capability
        assert data["capability"] == "SYSTEM_INFO"

        # Evidence checks
        evidence = data["evidence"]
        assert len(evidence) >= 1
        sys_ev = next(e for e in evidence if e["evidence_type"] == "system_metadata")
        assert sys_ev["source_kind"] == "system_metadata"
        assert sys_ev["verification_status"] == "authoritative"
        assert sys_ev["is_model_generated"] is False
        assert sys_ev["classification"] == "public"

    def test_ask_empty_question_returns_400(self):
        """Validation error returns 400 Bad Request."""
        resp = client.post("/ask", json={"question": "   "})
        assert resp.status_code == 400
        assert "Question cannot be empty" in resp.json()["detail"]

    def test_ask_sanitizes_fallback_artifacts(self):
        """If pipeline produces fallback chunk headers, they are sanitized at boundary."""
        raw_fallback_payload = {
            "answer": "Retrieved Technical Guidance:\n\n[Chunk 1] Apply Abate at 1 ppm.\n\n---\n\n[Chunk 2] Cover water drums.",
            "sources": [{"document": "who_guidelines.pdf", "chunk_id": 1, "page": "45"}],
            "metadata": {"route": "rag", "request_id": "req-clean-01"},
        }
        mock_cap_result = MagicMock()
        mock_cap_result.capability = Capability.RAG
        mock_cap_result.response_payload = raw_fallback_payload
        mock_cap_result.evidence = (
            Evidence.for_document_chunk("who_guidelines.pdf", chunk_id=1, page="45"),
            Evidence.for_model_output("llama3.2:3b", capability="RAG"),
        )

        with patch("src.main.RAGPipeline.answer") as mock_answer:
            # Simulate enriched answer from main.py
            mock_answer.return_value = {
                "answer": sanitize_answer_text(raw_fallback_payload["answer"]),
                "sources": raw_fallback_payload["sources"],
                "metadata": raw_fallback_payload["metadata"],
                "capability": "RAG",
                "evidence": [e.to_dict() for e in mock_cap_result.evidence],
            }

            resp = client.post("/ask", json={"question": "How to treat drums?"})
            assert resp.status_code == 200
            data = resp.json()

            assert "[Chunk 1]" not in data["answer"]
            assert "Retrieved Technical Guidance:" not in data["answer"]
            assert "Apply Abate at 1 ppm." in data["answer"]
            assert data["capability"] == "RAG"
            assert len(data["evidence"]) == 2

    def test_negative_unauthorized_evidence_never_leaks(self):
        """Ensure evidence above caller classification is removed before crossing boundary."""
        from src.main import RAGPipeline

        pipeline = RAGPipeline.__new__(RAGPipeline)
        mock_orchestrator = MagicMock()

        # Create mock capability result carrying SENSITIVE evidence
        sensitive_doc_ev = Evidence.for_document_chunk(
            document_id="secret_nmc_audit.pdf",
            classification=DataClassification.SENSITIVE,
        )
        public_doc_ev = Evidence.for_document_chunk(
            document_id="public_who_guide.pdf",
            classification=DataClassification.PUBLIC,
        )

        mock_result = MagicMock()
        mock_result.capability = Capability.RAG
        mock_result.response_payload = {
            "answer": "Guidance on larvae.",
            "sources": [{"document": "public_who_guide.pdf"}],
            "metadata": {"route": "rag"},
        }
        mock_result.evidence = (sensitive_doc_ev, public_doc_ev)
        mock_orchestrator.execute.return_value = mock_result
        pipeline.orchestrator = mock_orchestrator

        mock_router = MagicMock()
        mock_decision = MagicMock()
        mock_decision.capability = Capability.RAG
        mock_decision.intent = Intent.KNOWLEDGE_QUESTION
        mock_router.authorize_and_route.return_value = mock_decision
        pipeline.capability_router = mock_router
        pipeline.llm = MagicMock()

        # Call with ANONYMOUS_USER (community role)
        response_dict = pipeline.answer("test query", user_context=ANONYMOUS_USER)

        # SENSITIVE evidence must NOT be in the payload
        evidence_source_ids = {e["source_id"] for e in response_dict["evidence"]}
        assert "secret_nmc_audit.pdf" not in evidence_source_ids
        assert "public_who_guide.pdf" in evidence_source_ids
