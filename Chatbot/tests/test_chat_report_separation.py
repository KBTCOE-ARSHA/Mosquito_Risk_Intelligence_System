"""Chat stays read-only; real routing runs with offline inference dependencies."""
import sqlite3
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from src import api, reports
from src.system_intent import SystemIntentClassifier
from src.system_responses import SystemResponseGenerator
from src.prompt_builder import PromptBuilder
from src.multilingual import detect_language, translate_query_to_english
from src.capability_routing import CapabilityRouter, can_general_fallback
from tests.test_pipeline_routes import build_fake_pipeline

CASES = [
    ("What can you do?", "en", "SYSTEM_INFO", "ARSHA"),
    ("How do mosquitoes breed?", "en", "RAG", "water"),
    ("Are there hotspots in Nashik?", "en", "STRUCTURED_SQL", "synthetic"),
    ("I saw stagnant water near my home. Is that dangerous?", "en", "RAG", "water"),
    ("What is dengue?", "en", "RAG", "Dengue"),
    ("नाशिकमध्ये डासांची पैदास कशी थांबवायची?", "mr", "RAG", "पाणी"),
    ("तू काय करू शकतोस?", "mr", "SYSTEM_INFO", "ARSHA"),
    ("डेंगू से कैसे बचें?", "hi", "RAG", "पानी"),
    ("नाशिक में मच्छरों के हॉटस्पॉट कहाँ हैं?", "hi", "STRUCTURED_SQL", "demo"),
    ("Nashik मध्ये mosquito breeding कशी prevent करायची?", "mr", "RAG", "पाणी"),
    ("मच्छरों से dengue prevention कैसे करें?", "hi", "RAG", "पानी"),
    ("How can you help me?", "en", "SYSTEM_INFO", "ARSHA"),
    ("What is ARSHA?", "en", "SYSTEM_INFO", "ARSHA"),
    ("What can I ask you?", "en", "SYSTEM_INFO", "ARSHA"),
    ("आप क्या कर सकते हैं?", "hi", "SYSTEM_INFO", "ARSHA"),
]


def offline_chat_pipeline(question):
    p = build_fake_pipeline()
    p.system_intent_classifier = SystemIntentClassifier()
    p.system_response_generator = SystemResponseGenerator()
    p.prompt_builder = PromptBuilder()
    p.hybrid_retriever.search.return_value = []
    p.reranker.rerank.return_value = ([], 0.0)
    p.parent_child.expand_context.return_value = []
    lang = detect_language(question)
    text = {
        "en": "Mosquitoes breed in standing water. Empty and scrub water containers. Dengue is a mosquito-borne viral disease.",
        "mr": "डासांची पैदास थांबवण्यासाठी साचलेले पाणी काढा आणि पाण्याची भांडी स्वच्छ ठेवा.",
        "hi": "डेंगू से बचने के लिए जमा पानी हटाएं और पानी के बर्तन साफ रखें.",
    }[lang]
    p.llm.generate.return_value = {"success": True, "response": text, "model": "llama3.2:3b", "latency_ms": 0.1}
    return p


@pytest.fixture
def chat_client(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    reports.init_reports_db()
    pipelines = []
    def answer(question, language, request_id, user_context):
        p = offline_chat_pipeline(question)
        pipelines.append(p)
        return p.answer(question, language, request_id=request_id, user_context=user_context)
    monkeypatch.setattr(api, "_answer_with_pipeline", answer)
    monkeypatch.setattr(api, "save_report", MagicMock(side_effect=AssertionError("Chat attempted report mutation")))
    with TestClient(api.app) as client:
        yield client, pipelines


@pytest.mark.parametrize("question,language,capability,fragment", CASES)
def test_normal_ask_never_creates_report(chat_client, question, language, capability, fragment):
    client, pipelines = chat_client
    response = client.post("/ask", json={"question": question, "language": "auto"})
    assert response.status_code == 200
    data = response.json()
    assert data["capability"] == capability
    assert data["metadata"]["language"] == language
    assert fragment.lower() in data["answer"].lower()
    assert "report_id" not in data
    assert "Hotspot Report Submitted Successfully" not in data["answer"]
    api.save_report.assert_not_called()
    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        assert conn.execute("SELECT COUNT(*) FROM citizen_reports").fetchone()[0] == 0
    p = pipelines[-1]
    if capability == "RAG":
        p.llm.generate.assert_called_once()
        prompt = p.llm.generate.call_args.args[0]
        assert question in prompt
        assert data["metadata"]["answer_mode"] == "general_fallback"
    if capability == "SYSTEM_INFO":
        p.llm.generate.assert_not_called()
        p.hybrid_retriever.search.assert_not_called()


@pytest.mark.parametrize("question,lang", [("तू काय करू शकतोस?", "mr"), ("आप क्या कर सकते हैं?", "hi")])
def test_help_is_recognized_before_model_can_mistranslate(question, lang):
    model = MagicMock()
    model.generate.return_value = {"success": True, "response": "How to prevent mosquito breeding?"}
    translated = translate_query_to_english(question, lang, model)
    assert CapabilityRouter().route(translated).capability.value == "SYSTEM_INFO"
    model.generate.assert_not_called()


@pytest.mark.parametrize("question", [
    "How can I prevent mosquito breeding in Nashik?",
    "नाशिकमध्ये डासांची पैदास कशी थांबवायची?",
    "I saw stagnant water near my home. Is that dangerous?",
])
def test_safe_prevention_fallback(question):
    translated = translate_query_to_english(question, detect_language(question))
    assert can_general_fallback(translated)


@pytest.mark.parametrize("question", [
    "Tell me today's official Nashik hotspots",
    "Does NMC publish ward-level hotspots?",
    "How many dengue cases in Nashik today?",
    "What is the official NMC mosquito prevention schedule?",
    "Explain confidential mosquito prevention inspection records",
    "Describe private mosquito prevention reports",
])
def test_official_facts_never_use_model_memory(question):
    assert not can_general_fallback(question)
