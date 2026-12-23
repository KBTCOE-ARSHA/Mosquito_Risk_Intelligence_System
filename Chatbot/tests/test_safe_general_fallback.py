"""Regression coverage for safe RAG/SQL-to-GENERAL fallback decisions."""

from unittest.mock import MagicMock

import pytest

from src.auth import ANONYMOUS_USER
from src.capability_contracts import CapabilityRequest, DataOutcome
from src.capability_handlers import StructuredSQLHandler
from src.capability_registry import Capability, Intent
from src.hybrid_retriever import RetrievalUnavailableError
from src.provenance import REFERENCE_GUIDELINE_CORPUS, SYNTHETIC_DEMO_SURVEILLANCE_DATABASE
from src.query_normalizer import normalize_query
from tests.test_pipeline_routes import build_fake_pipeline


def _no_rag_evidence(pipeline):
    pipeline.hybrid_retriever.search.return_value = []
    pipeline.reranker.rerank.return_value = ([], 0.1)
    pipeline.parent_child.expand_context.return_value = []


def _structured_handler(data=None, response="General mosquito-risk areas often involve stagnant water."):
    engine = MagicMock()
    engine.execute_structured_query.return_value = {"status": "success", "data": data or []}
    builder = MagicMock()
    builder.build_general.return_value = ("SAFE GENERAL PROMPT", {})
    builder.build_structured.return_value = ("STRUCTURED PROMPT", {})
    llm = MagicMock()
    llm.generate.return_value = {
        "success": True,
        "response": response,
        "model": "llama3.2:3b",
        "latency_ms": 1.0,
    }
    cost = MagicMock()
    cost.calculate_cost.return_value = 0.0
    return StructuredSQLHandler(engine, builder, llm, cost), engine, builder, llm


def _structured_request(question, language="en"):
    return CapabilityRequest(
        capability=Capability.STRUCTURED_SQL,
        intent=Intent.STRUCTURED_STATISTIC,
        user_context=ANONYMOUS_USER,
        raw_query=question,
        language=language,
        normalized_query=normalize_query(question),
    )


@pytest.mark.parametrize("question", ["what is a mosquito hotspot", "what is dengue"])
def test_conceptual_rag_with_insufficient_evidence_uses_general(question):
    pipeline = build_fake_pipeline()
    _no_rag_evidence(pipeline)
    pipeline.llm.generate.return_value = {
        "success": True,
        "response": "Safe general information.",
        "model": "llama3.2:3b",
        "latency_ms": 1.0,
    }

    result = pipeline.answer(question)

    assert result["metadata"]["answer_mode"] == "general_fallback"
    assert result["metadata"]["data_provenance"] == "general"
    assert result["metadata"]["data_outcome"] == DataOutcome.INSUFFICIENT_RAG_EVIDENCE.value


def test_supported_rag_and_structured_queries_keep_authoritative_paths():
    pipeline = build_fake_pipeline()
    pipeline.llm.generate.return_value["response"] = (
        "Aedes aegypti breeds in stagnant water containers [Chunk 1]."
    )
    rag = pipeline.answer("How can mosquito breeding be prevented?")
    assert rag["metadata"]["data_provenance"] == REFERENCE_GUIDELINE_CORPUS
    assert rag["metadata"]["data_outcome"] == DataOutcome.SUCCESS_WITH_DATA.value
    pipeline.prompt_builder.build_general.assert_not_called()

    pipeline = build_fake_pipeline()
    structured = pipeline.answer("how many hotspots in Ward 5")
    assert structured["metadata"]["route"] == "structured"
    assert structured["metadata"]["data_provenance"] == SYNTHETIC_DEMO_SURVEILLANCE_DATABASE
    assert structured["metadata"]["data_outcome"] == DataOutcome.SUCCESS_WITH_DATA.value
    pipeline.prompt_builder.build_general.assert_not_called()


def test_maharashtra_scope_gets_limitation_then_safe_general_information():
    handler, engine, builder, _ = _structured_handler()

    result = handler.execute(_structured_request(
        "can u give me hotspots all over Maharashtra for mosquitoes"
    ))

    answer = result.response_payload["answer"]
    assert answer.startswith("Verified surveillance data for that area isn't available;")
    assert "stagnant water" in answer
    assert result.response_payload["metadata"]["answer_mode"] == "structured_general_fallback"
    assert result.response_payload["metadata"]["data_provenance"] == "general"
    assert result.response_payload["metadata"]["data_outcome"] == DataOutcome.UNSUPPORTED_SCOPE.value
    engine.execute_structured_query.assert_not_called()
    builder.build_general.assert_called_once()


def test_structured_fallback_discards_fabricated_locations_and_counts():
    fabricated = "Mumbai has 23 hotspots, including Ward 7 at 19.9975, 73.7898."
    handler, _, _, _ = _structured_handler(response=fabricated)

    result = handler.execute(_structured_request("show mosquito hotspots across Maharashtra"))

    answer = result.response_payload["answer"]
    assert "Mumbai" not in answer
    assert "23" not in answer
    assert "Ward 7" not in answer
    assert "19.9975" not in answer
    assert result.response_payload["metadata"]["answer_mode"] == "structured_data_unavailable"


def test_rag_fallback_discards_fabricated_local_facts():
    pipeline = build_fake_pipeline()
    _no_rag_evidence(pipeline)
    pipeline.llm.generate.return_value = {
        "success": True,
        "response": "Nashik Ward 7 currently has 23 mosquito hotspots.",
        "model": "llama3.2:3b",
        "latency_ms": 1.0,
    }

    result = pipeline.answer("what is a mosquito hotspot")

    assert "Ward 7" not in result["answer"]
    assert "23" not in result["answer"]
    assert result["metadata"]["answer_mode"] == "grounded_insufficient"
    assert result["metadata"]["data_outcome"] == DataOutcome.INSUFFICIENT_RAG_EVIDENCE.value


def test_exact_official_count_with_no_rows_never_calls_general_model():
    handler, engine, builder, llm = _structured_handler()

    result = handler.execute(_structured_request("how many hotspots in Ward 99"))

    assert result.response_payload["metadata"]["data_outcome"] == DataOutcome.NO_DATA.value
    assert "can't provide an official figure" in result.response_payload["answer"]
    engine.execute_structured_query.assert_called_once()
    builder.build_general.assert_not_called()
    llm.generate.assert_not_called()


def test_real_database_exception_is_not_replaced_by_general_answer():
    handler, engine, builder, llm = _structured_handler()
    engine.execute_structured_query.side_effect = RuntimeError("database unavailable")

    result = handler.execute(_structured_request("how many hotspots in Ward 5"))

    assert result.success is False
    assert result.error_type == "db_error"
    assert result.response_payload["metadata"]["data_outcome"] == DataOutcome.DB_ERROR.value
    assert "database unavailable" not in result.response_payload["answer"]
    builder.build_general.assert_not_called()
    llm.generate.assert_not_called()


@pytest.mark.parametrize(
    ("language", "question", "general_text", "notice_fragment"),
    [
        ("hi", "महाराष्ट्र में मच्छर हॉटस्पॉट दिखाएं", "आम तौर पर रुका हुआ पानी जोखिम बढ़ाता है।", "verified survey data"),
        ("mr", "महाराष्ट्रातील डासांचे हॉटस्पॉट दाखवा", "साधारणपणे साचलेले पाणी धोका वाढवते.", "verified survey data"),
    ],
)
def test_structured_fallback_preserves_hindi_and_marathi(language, question, general_text, notice_fragment):
    handler, _, builder, _ = _structured_handler(response=general_text)

    result = handler.execute(_structured_request(question, language=language))

    assert notice_fragment in result.response_payload["answer"]
    assert general_text in result.response_payload["answer"]
    assert result.response_payload["metadata"]["language"] == language
    assert builder.build_general.call_args.kwargs["language"] == language


def test_rag_retrieval_failure_is_a_system_error_without_general_fallback():
    pipeline = build_fake_pipeline()
    pipeline.hybrid_retriever.search.side_effect = RetrievalUnavailableError("offline")

    result = pipeline.answer("what is dengue")

    assert result["metadata"]["data_outcome"] == DataOutcome.SYSTEM_ERROR.value
    pipeline.prompt_builder.build_general.assert_not_called()
    pipeline.llm.generate.assert_not_called()
