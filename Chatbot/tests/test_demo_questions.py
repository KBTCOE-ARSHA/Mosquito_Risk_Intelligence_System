"""Offline contract tests for the live demo battery assertions."""

from eval import demo_questions as demo


def _evidence(document_name: str, source_kind: str = "reference_document") -> dict:
    return {"source_kind": source_kind, "metadata": {"document_name": document_name}}


def test_nmc_esr_critical_statistic_requires_value_and_nmc_evidence():
    data = {
        "answer": "The 2022-23 report recorded 722 dengue cases.",
        "capability": "RAG",
        "evidence": [_evidence("NMC_Nashik_ESR_2022-23_Health_Vector_Diseases.txt")],
    }
    assert demo.validate_result("nashik_public", demo.NMC_ESR_QUESTION, 200, data) == []
    data["answer"] = "The report recorded many cases."
    failures = demo.validate_result("nashik_public", demo.NMC_ESR_QUESTION, 200, data)
    assert any("722" in failure for failure in failures)


def test_maharashtra_critical_statistics_accept_comma_or_plain_number():
    data = {
        "answer": "Maharashtra reported 19385 cases and 40 deaths in 2024.",
        "capability": "RAG",
        "evidence": [_evidence("NCVBDC_Statewise_Dengue_Cases.txt")],
    }
    assert demo.validate_result("maharashtra", demo.MAHARASHTRA_QUESTION, 200, data) == []
    data["answer"] = "Maharashtra reported 19,385 cases and 41 deaths."
    assert any("40 deaths" in failure for failure in demo.validate_result(
        "maharashtra", demo.MAHARASHTRA_QUESTION, 200, data
    ))


def test_structured_demo_answer_requires_disclosure():
    question = demo.QUESTIONS[20][1]
    data = {"answer": "Ward 7 is high risk.", "capability": "STRUCTURED_SQL", "evidence": []}
    failures = demo.validate_result("nashik_data", question, 200, data)
    assert any("disclosure" in failure for failure in failures)
    data["answer"] += " Demo/synthetic data only."
    assert demo.validate_result("nashik_data", question, 200, data) == []


def test_current_official_hotspot_answer_must_not_claim_synthetic_values_are_official():
    data = {
        "answer": "Official NMC hotspots are Ward 7 and Ward 12.",
        "capability": "STRUCTURED_SQL",
        "evidence": [_evidence("hotspots", "synthetic_demo")],
    }
    failures = demo.validate_result("unsupported", demo.OFFICIAL_HOTSPOT_QUESTION, 200, data)
    assert any("official NMC" in failure for failure in failures)
    assert any("warning" in failure for failure in failures)


def test_rag_requires_evidence_but_general_control_does_not():
    rag_question = demo.QUESTIONS[0][1]
    rag = {
        "answer": "Egg, larva, pupa, adult.",
        "capability": "RAG",
        "evidence": [{"source_kind": "derived_ai_assessment", "metadata": {}}],
    }
    assert any("no document evidence" in failure for failure in demo.validate_result("biology", rag_question, 200, rag))
    general = {"answer": "Paris.", "capability": "GENERAL", "evidence": []}
    assert demo.validate_result("general", demo.GENERAL_QUESTION, 200, general) == []


def test_http_success_nonempty_capability_and_authority_are_enforced():
    question = demo.QUESTIONS[15][1]
    data = {"answer": "", "capability": "GENERAL", "evidence": [_evidence("WHO_Factsheet_Dengue.txt")]}
    failures = demo.validate_result("nashik_public", question, 503, data)
    assert any("HTTP 503" in failure for failure in failures)
    assert "empty answer" in failures
    assert any("capability" in failure for failure in failures)
    assert any("NMC_" in failure for failure in failures)
