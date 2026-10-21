"""Failures reproduced in the current EN/HI/MR contract matrix."""
import pytest

from eval.multilingual_contract import cases, evaluate_routing
from src.multilingual import detect_language


@pytest.mark.parametrize("case", cases(), ids=lambda case: case["id"])
def test_multilingual_pipeline_contract(case):
    assert evaluate_routing(case)["issues"] == []


@pytest.mark.parametrize("question,language", [
    ("ARSHA माझे GPS स्थान साठवते का?", "mr"),
    ("तुम्ही डासांच्या हॉटस्पॉटचा अहवाल सादर करू शकता का?", "mr"),
    ("क्या ARSHA मेरा GPS स्थान स्टोर करता है?", "hi"),
    ("क्या आप रिपोर्ट जमा कर सकते हैं?", "hi"),
])
def test_language_uses_marathi_context_for_shared_ka(question, language):
    assert detect_language(question) == language


@pytest.mark.parametrize("question", [
    "डेंग्यू म्हणजे काय?", "NMC म्हणजे काय?", "अहवाल म्हणजे काय?",
    "आज नाशिकमध्ये हवामान म्हणजे काय?", "हॉटस्पॉट म्हणजे काय?",
])
def test_marathi_definition_shape_does_not_bypass_domain_boundary(question):
    from src.capability_routing import CapabilityRouter
    assert CapabilityRouter().route(question).capability.value != "GENERAL"


def test_live_contract_catches_wrong_route_language_provenance_and_corpus():
    from eval.multilingual_contract import validate_live_contract
    case = next(case for case in cases() if case["id"] == "demo_hotspots_hi")
    assert set(validate_live_contract(case, 200, {"answer": "Official hotspots", "capability": "GENERAL"}, [])) >= {
        "route mismatch", "language detection mismatch", "synthetic disclosure missing", "English final prose"}
    case = next(case for case in cases() if case["id"] == "report_help_en")
    failures = validate_live_contract(case, 200, {
        "answer": "Use the report form.", "capability": "RAG", "metadata": {"language": "en"},
        "evidence": [{"source_kind": "reference_document"}],
    }, [{"metadata": {"corpus_domain": "public_health"}}])
    assert "cross-domain retrieval" in failures
    assert "submission action missing or mistranslated" in failures
