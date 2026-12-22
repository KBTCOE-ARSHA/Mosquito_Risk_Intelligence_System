"""Regressions for the failed basic conversation, with external execution forbidden."""
from unittest.mock import patch

import pytest

from src.capability_registry import Capability
from src.capability_routing import CapabilityRouter
from src.system_intent import SystemIntentClassifier
from src.system_responses import SYSTEM_METADATA, SystemResponseGenerator
from test_pipeline_routes import build_fake_pipeline


def _pipeline(model="llama3.2:3b"):
    pipeline = build_fake_pipeline()
    pipeline.system_intent_classifier = SystemIntentClassifier()
    pipeline.system_response_generator = SystemResponseGenerator(
        {**SYSTEM_METADATA, "llm_model": model}
    )
    return pipeline


def test_screenshot_conversation_uses_metadata_and_clarification_without_external_calls():
    pipeline = _pipeline()
    with patch("src.main.write_log"):
        greeting = pipeline.answer("Hello")
        topic = pipeline.answer("Mosquitoes")
        model = pipeline.answer("Which model are you?")
        sources = pipeline.answer("what documents are you referring?")
        complete_sources = pipeline.answer("what documents are you referring to?")
    assert greeting["capability"] == "CONVERSATIONAL"
    assert "life cycle" in topic["answer"]
    assert topic["sources"] == []
    assert model["capability"] == "SYSTEM_INFO"
    assert "llama3.2:3b" in model["answer"]
    assert "Ollama" in model["answer"]
    for result in (sources, complete_sources):
        assert result["capability"] == "SYSTEM_INFO"
        assert "WHO" in result["answer"]
        assert "not the documents used for a particular reply" in result["answer"]
        assert "synthetic" in result["answer"]
    pipeline.hybrid_retriever.search.assert_not_called()
    pipeline.structured_engine.execute_structured_query.assert_not_called()
    pipeline.llm.generate.assert_not_called()


@pytest.mark.parametrize("question", ["Hello Arsha", "Hello, ARSHA!", "Hi Arsha", "Good morning Arsha"])
def test_addressed_greeting_never_retrieves_unrelated_guidance(question):
    pipeline = _pipeline()
    with patch("src.main.write_log"):
        result = pipeline.answer(question)
    assert result["capability"] == "CONVERSATIONAL"
    assert result["sources"] == []
    pipeline.hybrid_retriever.search.assert_not_called()
    pipeline.llm.generate.assert_not_called()


@pytest.mark.parametrize("question", ["Hello Arsha, how do mosquitoes breed?", "How do mosquitoes breed, Arsha?"])
def test_addressed_health_questions_still_use_evidence(question):
    assert CapabilityRouter().route(question).capability is Capability.RAG


@pytest.mark.parametrize("model", ["llama3.2:3b", "gemma4:e2b"])
@pytest.mark.parametrize("question", ["Which model are you?", "What model are you using?",
                                      "Which language model are you running?"])
def test_model_identity_comes_from_configured_metadata(model, question):
    response = SystemResponseGenerator({**SYSTEM_METADATA, "llm_model": model})
    assert CapabilityRouter().route(question).capability is Capability.SYSTEM_INFO
    assert model in response.get_formatted_response(question)["answer"]


@pytest.mark.parametrize("question", [
    "What documents are you referring to?", "Which sources do you mean?",
    "What documents do you have?", "Show sources",
])
def test_source_recovery_is_system_metadata(question):
    assert CapabilityRouter().route(question).capability is Capability.SYSTEM_INFO


@pytest.mark.parametrize("question", [
    "What do WHO documents say about mosquito breeding?",
    "Which model predicts dengue cases in Ward 5?",
    "What sources support mosquito prevention?",
    "Mosquitoes in Ward 5", "How do mosquitoes breed?",
])
def test_substantive_questions_still_require_evidence(question):
    assert CapabilityRouter().route(question).capability in {
        Capability.RAG, Capability.STRUCTURED_SQL, Capability.HYBRID_RAG_SQL,
    }


@pytest.mark.parametrize("question,language", [("मच्छर", "hi"), ("डास", "mr")])
def test_bare_topic_clarifies_in_selected_language(question, language):
    with patch("src.main.write_log"):
        result = _pipeline().answer(question, language=language)
    assert result["capability"] == "CONVERSATIONAL"
    assert "?" in result["answer"]
    assert "What would" not in result["answer"]


def test_screenshot_sequence_through_ask_api(monkeypatch):
    from fastapi.testclient import TestClient
    from src import api

    pipeline = _pipeline()
    monkeypatch.setattr(api, "_pipeline", pipeline)
    conversation_id = None
    answers = []
    with patch("src.main.write_log"), TestClient(api.app) as client:
        for question in ("Hello Arsha", "Mosquitoes", "Which model are you?",
                         "what documents are you referring?"):
            response = client.post("/ask", json={
                "question": question, "conversation_id": conversation_id,
            })
            assert response.status_code == 200
            payload = response.json()
            conversation_id = payload["conversation_id"]
            answers.append(payload["answer"])
    assert "life cycle" in answers[1]
    assert "llama3.2:3b" in answers[2]
    assert "WHO" in answers[3]
    pipeline.llm.generate.assert_not_called()
    pipeline.hybrid_retriever.search.assert_not_called()
