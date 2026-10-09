"""Focused answer-quality regressions without changing routing or authorization."""

import pytest
from langchain_core.documents import Document

from src.main import _ensure_structured_facts
from src.prompt_builder import PromptBuilder
from src.query_normalizer import normalize_query
from src.response_formatter import sanitize_answer_text
from tests.test_pipeline_routes import build_fake_pipeline


def test_general_answer_is_direct_concise_and_non_repetitive():
    pipeline = build_fake_pipeline()
    pipeline.llm.generate.return_value = {
        "success": True,
        "response": (
            "Based on the provided context, Photosynthesis converts light energy into chemical energy. "
            "Photosynthesis converts light energy into chemical energy."
        ),
        "model": "llama3.2:3b",
        "latency_ms": 1.0,
    }

    result = pipeline.answer("what is photosynthesis?")

    assert result["answer"] == "Photosynthesis converts light energy into chemical energy."
    assert "Based on" not in result["answer"]
    assert "GENERAL" not in result["answer"]


def test_rag_cleanup_preserves_grounded_claim_and_sources():
    pipeline = build_fake_pipeline()
    pipeline.llm.generate.return_value = {
        "success": True,
        "response": (
            "Based on the provided context, Aedes mosquitoes breed in stagnant-water containers [Chunk 1]. "
            "Aedes mosquitoes breed in stagnant-water containers [Chunk 1]."
        ),
        "model": "llama3.2:3b",
        "latency_ms": 1.0,
    }

    result = pipeline.answer("Where do Aedes mosquitoes breed?")

    assert result["answer"] == "Aedes mosquitoes breed in stagnant-water containers."
    assert result["sources"]
    assert result["metadata"]["data_provenance"] == "reference_guideline_corpus"


def test_sql_wrong_number_is_replaced_by_exact_deterministic_result():
    pipeline = build_fake_pipeline()
    pipeline.structured_engine.execute_structured_query.return_value = {
        "status": "success",
        "data": [{"total_dengue": 289, "ward_id": 12}],
    }
    pipeline.llm.generate.return_value = {
        "success": True,
        "response": "Ward 12 has 999 dengue cases.",
        "model": "llama3.2:3b",
        "latency_ms": 1.0,
    }

    result = pipeline.answer("total dengue cases in ward 12")

    assert "289" in result["answer"]
    assert "999" not in result["answer"]
    assert result["answer"].count("289") == 1


def test_sql_guard_rejects_extra_numeric_claim_even_when_required_value_is_present():
    deterministic = "In Ward 12, the total dengue cases is **289**."
    answer = "Ward 12 has 289 dengue cases, up 17 percent."
    protected = _ensure_structured_facts(
        answer,
        deterministic,
        [{"total_dengue": 289, "ward_id": 12}],
        normalize_query("total dengue cases in ward 12"),
        strict_numeric_fidelity=True,
    )
    assert protected == deterministic


def test_hybrid_contains_db_fact_and_guidance_once():
    pipeline = build_fake_pipeline()
    pipeline.structured_engine.execute_structured_query.return_value = {
        "status": "success",
        "data": [{"ward_id": 5, "ward_name": "Ward 5", "zone": "Satpur", "total_dengue": 42}],
    }
    pipeline.llm.generate.return_value = {
        "success": True,
        "response": (
            "Ward 5 in Satpur has 42 dengue cases. "
            "Remove stagnant water and keep containers covered [Chunk 1]."
        ),
        "model": "llama3.2:3b",
        "latency_ms": 1.0,
    }

    result = pipeline.answer(
        "Which ward has the highest dengue cases and what prevention measures are recommended?"
    )

    assert result["metadata"]["route"] == "hybrid"
    assert result["answer"].count("42") == 1
    assert "stagnant water" in result["answer"]
    assert "[Chunk" not in result["answer"]
    pipeline.prompt_builder.build_hybrid.assert_called_once()


def test_prompts_separate_rag_sql_and_hybrid_authorities():
    builder = PromptBuilder()
    doc = Document(page_content="Cover water containers.", metadata={"source": "guide.pdf"})
    rag_prompt, _ = builder.build("How can breeding be prevented?", [doc])
    sql_prompt, _ = builder.build_structured(
        "How many cases?", '[{"total_dengue": 12}]'
    )
    hybrid_prompt, _ = builder.build_hybrid(
        "How many cases and what should be done?", "There are 12 cases.", [doc]
    )

    assert "Answer ONLY using the Retrieved Context" in rag_prompt
    assert "Synthesize the evidence in natural wording" in rag_prompt
    assert "Preserve every number, count, ID" in sql_prompt
    assert "According to [Chunk" not in rag_prompt
    assert "State the database result once" in hybrid_prompt
    assert "DATABASE FACTS" in hybrid_prompt and "GUIDANCE CONTEXT" in hybrid_prompt


def test_internal_labels_and_repeated_conclusions_do_not_leak():
    raw = (
        "CAPABILITY: HYBRID_RAG_SQL\n"
        "DATABASE RESULT (VERIFIED):\n"
        "The total is 12. The total is 12.\n"
        "INTERNAL STATUS: SUCCESS_WITH_DATA"
    )
    clean = sanitize_answer_text(raw)
    assert clean == "The total is 12."


@pytest.mark.parametrize(
    ("language", "answer"),
    [
        ("hi", "डेंगू एक viral infection है, जो संक्रमित Aedes मच्छरों से फैलता है।"),
        ("mr", "डेंग्यू हा viral infection आहे आणि तो संक्रमित Aedes डासांमुळे पसरतो."),
    ],
)
def test_general_answer_preserves_hindi_and_marathi(language, answer):
    pipeline = build_fake_pipeline()
    pipeline.llm.generate.return_value = {
        "success": True,
        "response": answer,
        "model": "llama3.2:3b",
        "latency_ms": 1.0,
    }

    result = pipeline.answer("what is photosynthesis?", language=language)

    assert result["answer"] == answer
    assert result["metadata"]["language"] == language


def test_rag_prompt_pins_english_for_romanized_questions():
    """Hinglish is detected as English; the model must not mirror romanized Hindi."""
    from langchain_core.documents import Document
    from src.prompt_builder import PromptBuilder

    doc = [Document(page_content="Empty water containers weekly.", metadata={"title": "T"})]
    prompt, _ = PromptBuilder().build("Dengue se bachne ke liye kya karein?", doc, language="en")
    assert "Answer in clear, concise English." in prompt
    prompt, _ = PromptBuilder().build("डेंगू से बचाव?", doc, language="hi")
    assert "HINDI" in prompt and "concise English" not in prompt
