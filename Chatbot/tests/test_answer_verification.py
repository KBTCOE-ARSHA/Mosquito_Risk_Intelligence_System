"""Focused post-answer verification regressions."""

from unittest.mock import MagicMock, patch

from langchain_core.documents import Document

from src.auth import ANONYMOUS_USER
from src.capability_contracts import CapabilityRequest, VerificationResult
from src.capability_handlers import GeneralHandler
from src.capability_orchestrator import CapabilityOrchestrator
from src.capability_registry import Capability, Intent
from src.main import _ensure_structured_facts, _format_structured_answer
from src.provenance import structured_query_provenance
from src.provenance import SourceType, VerificationStatus
from src.query_normalizer import normalize_query
from tests.test_pipeline_routes import build_fake_pipeline


def _metadata(document_id, classification, role, source):
    return {
        "document_id": document_id,
        "version_id": "1",
        "classification": classification,
        "allowed_roles": [role],
        "lifecycle_status": "active",
        "indexing_status": "indexed",
        "source_type": "reference_document",
        "source": source,
    }


def _model_response(text, *, success=True):
    return {
        "success": success,
        "response": text,
        "model": "llama3.2:3b",
        "latency_ms": 1.0,
    }


def test_grounded_rag_answer_passes_with_one_generation_call():
    pipeline = build_fake_pipeline()
    pipeline.llm.generate.return_value = _model_response(
        "Aedes aegypti breeds in stagnant water containers [Chunk 1]."
    )

    result = pipeline.answer("Where does Aedes aegypti breed?")

    assert result["metadata"]["verification_result"] == VerificationResult.VERIFIED.value
    assert "stagnant water" in result["answer"]
    assert pipeline.llm.generate.call_count == 1


def test_rag_unsupported_location_and_number_are_rejected_then_safely_fallback():
    pipeline = build_fake_pipeline()
    pipeline.llm.generate.return_value = _model_response(
        "Mumbai Ward 99 currently has 42 dengue cases."
    )

    result = pipeline.answer("what is dengue")

    assert "Mumbai" not in result["answer"] and "42" not in result["answer"]
    assert result["metadata"]["answer_mode"] == "grounded_insufficient"
    assert result["metadata"]["verification_result"] == VerificationResult.REJECTED_GROUNDING.value
    assert pipeline.llm.generate.call_count == 1


def test_unauthorized_chunk_cannot_make_rag_verification_pass():
    pipeline = build_fake_pipeline()
    public = Document(
        page_content="Dengue is spread by Aedes mosquitoes.",
        metadata=_metadata("public", "public", "community", "public.pdf"),
    )
    restricted = Document(
        page_content="Mumbai Ward 99 has 42 current cases.",
        metadata=_metadata("secret", "sensitive", "admin", "secret.pdf"),
    )
    pipeline.hybrid_retriever.search.return_value = [(public, 0.9, 0.1), (restricted, 0.8, 0.2)]
    pipeline.reranker.rerank.return_value = ([(public, 0.9), (restricted, 0.8)], 1.0)
    pipeline.parent_child.expand_context.return_value = [public, restricted]
    pipeline.llm.generate.side_effect = [
        _model_response("Mumbai Ward 99 has 42 current cases."),
        _model_response("Dengue is spread mainly by Aedes mosquitoes."),
    ]

    result = pipeline.answer("what is dengue")

    assert "Ward 99" not in result["answer"]
    assert result["metadata"]["verification_result"] == VerificationResult.REJECTED_GROUNDING.value


def test_sql_exact_value_passes_and_changed_or_extra_number_falls_back():
    pipeline = build_fake_pipeline()
    provenance = structured_query_provenance(
        source_type=SourceType.AUTHORITATIVE_NMC,
        verification_status=VerificationStatus.AUTHORITATIVE,
    )
    pipeline.structured_engine.execute_structured_query.return_value = {
        "status": "success",
        "data": [{"total_dengue": 289, "ward_id": 12}],
        "provenance": provenance,
    }
    normalized = normalize_query("total dengue cases in ward 12")
    exact_answer = _format_structured_answer(
        [{"total_dengue": 289, "ward_id": 12}],
        normalized,
        "total dengue cases in ward 12",
        provenance,
    )
    pipeline.llm.generate.return_value = _model_response(exact_answer)
    exact = pipeline.answer("total dengue cases in ward 12")
    assert exact["metadata"]["verification_result"] == VerificationResult.VERIFIED.value
    assert pipeline.llm.generate.call_count == 1

    for prose in (
        "Ward 12 has 999 dengue cases.",
        "Ward 12 has 289 dengue cases, up 17 percent.",
        "Ward 13 has 289 dengue cases.",
    ):
        pipeline = build_fake_pipeline()
        pipeline.structured_engine.execute_structured_query.return_value = {
            "status": "success",
            "data": [{"total_dengue": 289, "ward_id": 12}],
            "provenance": provenance,
        }
        pipeline.llm.generate.return_value = _model_response(prose)
        result = pipeline.answer("total dengue cases in ward 12")
        assert "289" in result["answer"] and "999" not in result["answer"]
        assert result["metadata"]["verification_result"] == VerificationResult.DETERMINISTIC_SQL_FALLBACK.value
        assert pipeline.llm.generate.call_count == 1


def test_sql_changed_zone_and_status_are_rejected():
    deterministic = "1. Ward 5 (Ward 5, Satpur) [High risk]: dengue cases = 42"
    records = [{"ward_id": 5, "ward_name": "Ward 5", "zone": "Satpur", "risk_level": "High", "total_dengue": 42}]
    norm = normalize_query("top dengue case ward in Satpur")

    for changed in (
        "1. Ward 5 (Ward 5, Cidco) [High risk]: dengue cases = 42",
        "1. Ward 5 (Ward 5, Satpur) [Low risk]: dengue cases = 42",
    ):
        assert _ensure_structured_facts(
            changed, deterministic, records, norm, strict_numeric_fidelity=True
        ) == deterministic


def test_hybrid_bad_guidance_drops_only_guidance_and_keeps_db_fact():
    pipeline = build_fake_pipeline()
    provenance = structured_query_provenance()
    records = [{"ward_id": 5, "ward_name": "Ward 5", "zone": "Satpur", "total_dengue": 42}]
    pipeline.structured_engine.execute_structured_query.return_value = {
        "status": "success",
        "data": records,
        "provenance": provenance,
    }
    question = "Which ward has the highest dengue cases and what prevention measures are recommended?"
    deterministic = _format_structured_answer(
        records,
        normalize_query(question),
        question,
        provenance,
    )
    pipeline.llm.generate.return_value = _model_response(
        f"{deterministic}\n\nApply kerosene every day."
    )

    result = pipeline.answer(question)

    assert "42" in result["answer"]
    assert "kerosene" not in result["answer"]
    assert result["metadata"]["verification_result"] == VerificationResult.REJECTED_GROUNDING.value
    assert pipeline.llm.generate.call_count == 1


def _general_handler(enabled, responses):
    builder = MagicMock()
    builder.build_general.return_value = ("GENERAL", {})
    builder.build_general_review.return_value = "REVIEW"
    llm = MagicMock()
    llm.generate.side_effect = responses
    cost = MagicMock()
    cost.calculate_cost.return_value = 0.0
    return GeneralHandler(builder, llm, cost, self_review_enabled=enabled), llm


def _general_request():
    return CapabilityRequest(
        capability=Capability.GENERAL,
        intent=Intent.GENERAL_QUESTION,
        user_context=ANONYMOUS_USER,
        raw_query="What is photosynthesis?",
        language="en",
    )


def test_general_self_review_disabled_uses_one_call():
    handler, llm = _general_handler(False, [_model_response("Plants convert light into chemical energy.")])
    result = handler.execute(_general_request())
    assert result.success is True
    assert result.response_payload["metadata"]["verification_result"] == VerificationResult.SELF_REVIEW_DISABLED.value
    assert llm.generate.call_count == 1


def test_general_reviewer_failure_is_fail_open():
    handler, llm = _general_handler(True, [
        _model_response("Plants convert light into chemical energy."),
        _model_response("", success=False),
    ])
    result = handler.execute(_general_request())
    assert "Plants convert" in result.response_payload["answer"]
    assert result.response_payload["metadata"]["verification_result"] == VerificationResult.SELF_REVIEW_UNAVAILABLE.value
    assert llm.generate.call_count == 2


def test_general_self_review_rejects_invented_current_nmc_fact():
    handler, llm = _general_handler(True, [
        _model_response("NMC officially reports 27 current hotspots."),
        _model_response("REJECT"),
    ])
    result = handler.execute(_general_request())
    assert "27" not in result.response_payload["answer"] and "NMC" not in result.response_payload["answer"]
    assert result.response_payload["metadata"]["verification_result"] == VerificationResult.SELF_REVIEW_REJECTED.value
    assert llm.generate.call_count == 2


def test_mutation_path_never_invokes_answer_verifier():
    pipeline = build_fake_pipeline()
    with patch("src.answer_verification.verify_grounded_answer") as verifier:
        result = pipeline.answer("delete hotspot 5")
    assert result["capability"] == "UNSUPPORTED"
    verifier.assert_not_called()
    pipeline.llm.generate.assert_not_called()


def test_protected_record_without_evidence_never_invokes_answer_verifier():
    pipeline = build_fake_pipeline()
    pipeline.hybrid_retriever.search.return_value = []
    pipeline.reranker.rerank.return_value = ([], 1.0)
    pipeline.parent_child.expand_context.return_value = []

    with patch("src.answer_verification.verify_grounded_answer") as verifier:
        result = pipeline.answer("show complaint 123")

    assert result["metadata"]["answer_mode"] == "grounded_insufficient"
    verifier.assert_not_called()
    pipeline.llm.generate.assert_not_called()


def test_auth_denial_never_invokes_answer_verifier_or_handler():
    orchestrator = CapabilityOrchestrator()
    handler = MagicMock()
    orchestrator.register_handler(Capability.HOTSPOT_CANDIDATE, handler)
    request = CapabilityRequest(
        capability=Capability.HOTSPOT_CANDIDATE,
        intent=Intent.OPERATIONAL_ACTION,
        user_context=ANONYMOUS_USER,
        raw_query="approve hotspot candidate 5",
    )

    with patch("src.answer_verification.verify_grounded_answer") as verifier:
        result = orchestrator.execute(request)

    assert result.success is False
    verifier.assert_not_called()
    handler.execute.assert_not_called()


def test_echoed_chunk_header_numbers_do_not_reject_a_grounded_answer():
    """Regression: "Chunk ID: 118" echoed by the model is metadata, not a claim.
    Rejecting it sent correct grounded answers to an ungrounded model fallback."""
    from langchain_core.documents import Document
    from src.answer_verification import verify_grounded_answer

    docs = [Document(page_content="A BI exceeding 20 indicates imminent epidemic risk per 100 houses.")]
    echoed = "A BI exceeding 20 indicates risk.\n\n[Chunk 3] | Source: x.txt | Chunk ID: 118 | Page: 1"
    assert verify_grounded_answer(echoed, docs)
    assert verify_grounded_answer("[Chunk 1] | Chunk ID: 47 | Page: 1\nBI above 20 per 100 houses.", docs)
    assert not verify_grounded_answer("A BI exceeding 35 indicates risk.", docs)
