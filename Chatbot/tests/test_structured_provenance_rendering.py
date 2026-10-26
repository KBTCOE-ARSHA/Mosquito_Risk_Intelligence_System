"""Regression coverage for immutable structured-data provenance rendering."""

from __future__ import annotations

import pytest

from src.capability_contracts import VerificationResult
from src.db import StructuredDataEngine
from src.main import _format_structured_answer
from src.provenance import (
    AUTHORITATIVE_NMC_LABEL,
    SYNTHETIC_DEMO_ANSWER_NOTICE,
    SYNTHETIC_DEMO_SURVEILLANCE_DATABASE,
    SourceType,
    VerificationStatus,
    structured_query_provenance,
)
from src.query_normalizer import normalize_query
from tests.test_pipeline_routes import build_fake_pipeline


def _model_response(text: str) -> dict:
    return {
        "success": True,
        "response": text,
        "model": "llama3.2:3b",
        "latency_ms": 1.0,
    }


def _synthetic_result(records: list[dict]) -> dict:
    return {
        "status": "success",
        "data": records,
        "provenance": structured_query_provenance(),
    }


def test_current_nmc_count_is_refused_without_sql_or_model():
    """A *current* NMC value has no governed source; the domain boundary refuses it.

    It must not be answered from synthetic SQL, stale RAG or model knowledge.
    """
    pipeline = build_fake_pipeline()
    pipeline.structured_engine.execute_structured_query.return_value = _synthetic_result(
        [{"total_dengue": 1651}]
    )

    result = pipeline.answer("What is the current NMC dengue count?")

    assert result["metadata"]["route"] == "unsupported"
    assert result["capability"] == "UNSUPPORTED"
    assert "1,651" not in result["answer"] and "1651" not in result["answer"]
    assert result["sources"] == []
    pipeline.structured_engine.execute_structured_query.assert_not_called()
    pipeline.llm.generate.assert_not_called()


@pytest.mark.parametrize("question", ["What is the official NMC dengue count?"])
def test_current_or_official_nmc_count_is_rendered_as_demo_not_official(question):
    pipeline = build_fake_pipeline()
    pipeline.structured_engine.execute_structured_query.return_value = _synthetic_result(
        [{"total_dengue": 1651}]
    )
    pipeline.llm.generate.return_value = _model_response(
        "NMC officially reports a current dengue count of 1,651."
    )

    result = pipeline.answer(question)

    assert result["metadata"]["route"] == "structured"
    assert result["answer"].startswith(SYNTHETIC_DEMO_ANSWER_NOTICE)
    assert "1,651" in result["answer"]
    rendered_facts = result["answer"][len(SYNTHETIC_DEMO_ANSWER_NOTICE):].lower()
    assert "official nmc" not in rendered_facts
    assert "current nmc" not in rendered_facts
    assert result["metadata"]["data_provenance"] == SYNTHETIC_DEMO_SURVEILLANCE_DATABASE
    assert result["metadata"]["verification_result"] == VerificationResult.VERIFIED.value
    pipeline.llm.generate.assert_not_called()
    structured = next(
        item for item in result["evidence"]
        if item["evidence_type"] == "structured_query_result"
    )
    assert structured["source_kind"] == SourceType.SYNTHETIC_DEMO.value
    assert structured["verification_status"] == VerificationStatus.SYNTHETIC.value


@pytest.mark.parametrize(
    ("question", "records", "expected"),
    [
        (
            "total dengue cases in ward 5",
            [{"total_dengue": 42, "ward_id": 5}],
            ("Ward 5", "42"),
        ),
        (
            "total dengue cases in Panchavati zone",
            [{"total_dengue": 1651, "zone": "Panchavati"}],
            ("Panchavati", "1,651"),
        ),
        (
            "how many high risk wards are in Nashik",
            [{"ward_count": 3, "risk_level": "High"}],
            ("High risk", "3 wards"),
        ),
        (
            "list high risk wards in Panchavati",
            [{
                "ward_id": 5,
                "ward_name": "Ward 5",
                "zone": "Panchavati",
                "risk_level": "High",
                "average_breteau_index": 25.0,
            }],
            ("Panchavati", "High risk"),
        ),
    ],
)
def test_synthetic_ward_zone_count_and_status_rendering_keeps_provenance(
    question, records, expected
):
    answer = _format_structured_answer(
        records,
        normalize_query(question),
        question,
        structured_query_provenance(),
    )

    assert answer is not None
    assert answer.startswith(SYNTHETIC_DEMO_ANSWER_NOTICE)
    assert all(value in answer for value in expected)


def test_hybrid_keeps_server_authored_demo_label_and_grounded_guidance():
    pipeline = build_fake_pipeline()
    question = "Which ward has the highest dengue cases and what prevention measures are recommended?"
    records = [
        {"ward_id": 5, "ward_name": "Ward 5", "zone": "Satpur", "total_dengue": 42}
    ]
    provenance = structured_query_provenance()
    pipeline.structured_engine.execute_structured_query.return_value = _synthetic_result(records)
    deterministic = _format_structured_answer(
        records, normalize_query(question), question, provenance
    )
    pipeline.llm.generate.return_value = _model_response(
        f"{deterministic}\n\nAedes aegypti breeds in stagnant water containers."
    )

    result = pipeline.answer(question)

    assert result["metadata"]["route"] == "hybrid"
    assert result["answer"].startswith(SYNTHETIC_DEMO_ANSWER_NOTICE)
    assert "42" in result["answer"]
    assert "stagnant water containers" in result["answer"]
    assert result["metadata"]["verification_result"] == VerificationResult.VERIFIED.value
    assert result["metadata"]["data_provenance"] == SYNTHETIC_DEMO_SURVEILLANCE_DATABASE


def test_hybrid_model_cannot_remove_label_from_otherwise_grounded_answer():
    pipeline = build_fake_pipeline()
    pipeline.structured_engine.execute_structured_query.return_value = _synthetic_result(
        [{"ward_id": 5, "ward_name": "Ward 5", "zone": "Satpur", "total_dengue": 42}]
    )
    pipeline.llm.generate.return_value = _model_response(
        "Ward 5 in Satpur has 42 dengue cases. "
        "Remove stagnant water and keep containers covered [Chunk 1]."
    )

    result = pipeline.answer(
        "Which ward has the highest dengue cases and what prevention measures are recommended?"
    )

    assert result["answer"].startswith(SYNTHETIC_DEMO_ANSWER_NOTICE)
    assert result["answer"].count("42") == 1
    assert "stagnant water" in result["answer"]
    assert (
        result["metadata"]["verification_result"]
        == VerificationResult.DETERMINISTIC_SQL_FALLBACK.value
    )


@pytest.mark.parametrize(
    "model_text",
    [
        "NMC officially reports 1,651 current dengue cases.",
        SYNTHETIC_DEMO_ANSWER_NOTICE.replace("not current or official", "current official")
        + "\n\nIn Nashik, the total dengue cases is **1,651**.",
    ],
)
def test_llm_cannot_remove_or_rewrite_synthetic_disclaimer(model_text):
    pipeline = build_fake_pipeline()
    pipeline.structured_engine.execute_structured_query.return_value = _synthetic_result(
        [{"total_dengue": 1651}]
    )
    pipeline.llm.generate.return_value = _model_response(model_text)

    result = pipeline.answer("total dengue cases in Nashik")

    assert result["answer"].startswith(SYNTHETIC_DEMO_ANSWER_NOTICE)
    assert result["answer"].count(SYNTHETIC_DEMO_ANSWER_NOTICE) == 1
    assert "1,651" in result["answer"]
    assert result["metadata"]["verification_result"] == VerificationResult.VERIFIED.value
    pipeline.llm.generate.assert_not_called()


@pytest.mark.parametrize("raw_provenance", [None, {"origin": "unknown"}])
def test_missing_or_malformed_structured_provenance_fails_safe_to_demo(raw_provenance):
    pipeline = build_fake_pipeline()
    sql_result = {"status": "success", "data": [{"total_dengue": 1651}]}
    if raw_provenance is not None:
        sql_result["provenance"] = raw_provenance
    pipeline.structured_engine.execute_structured_query.return_value = sql_result
    pipeline.llm.generate.return_value = _model_response(
        "NMC officially reports a current dengue count of 1,651."
    )

    result = pipeline.answer("What is the official NMC dengue count?")

    assert result["answer"].startswith(SYNTHETIC_DEMO_ANSWER_NOTICE)
    assert result["metadata"]["data_provenance"] == SYNTHETIC_DEMO_SURVEILLANCE_DATABASE
    assert result["metadata"]["verification_result"] == VerificationResult.VERIFIED.value
    pipeline.llm.generate.assert_not_called()


def test_explicit_authoritative_structured_result_keeps_existing_unlabeled_rendering():
    pipeline = build_fake_pipeline()
    question = "total dengue cases in Panchavati zone"
    records = [{"total_dengue": 100, "zone": "Panchavati"}]
    provenance = structured_query_provenance(
        source_type=SourceType.AUTHORITATIVE_NMC,
        verification_status=VerificationStatus.AUTHORITATIVE,
    )
    pipeline.structured_engine.execute_structured_query.return_value = {
        "status": "success",
        "data": records,
        "provenance": provenance,
    }
    deterministic = _format_structured_answer(
        records, normalize_query(question), question, provenance
    )
    pipeline.llm.generate.return_value = _model_response(deterministic)

    result = pipeline.answer(question)

    assert result["answer"] == deterministic
    assert SYNTHETIC_DEMO_ANSWER_NOTICE not in result["answer"]
    assert result["metadata"]["data_provenance"] == AUTHORITATIVE_NMC_LABEL
    assert result["metadata"]["verification_result"] == VerificationResult.VERIFIED.value
    structured = next(
        item for item in result["evidence"]
        if item["evidence_type"] == "structured_query_result"
    )
    assert structured["source_kind"] == SourceType.AUTHORITATIVE_NMC.value
    assert structured["verification_status"] == VerificationStatus.AUTHORITATIVE.value


def test_sqlite_engine_emits_synthetic_provenance_with_every_result():
    result = StructuredDataEngine().execute_structured_query("SELECT 1 AS value")

    assert result["status"] == "success"
    assert result["provenance"] == structured_query_provenance()
