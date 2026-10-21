"""Focused coverage for deterministic CONVERSATIONAL and GENERAL behavior."""

from unittest.mock import MagicMock, patch

import pytest

from src.auth import ANONYMOUS_USER, ROLE_PERMISSIONS, Role, UserContext
from src.capability_contracts import CapabilityRequest
from src.capability_handlers import ConversationalHandler, GeneralHandler
from src.capability_registry import Capability, Intent
from src.capability_routing import CapabilityRouter, can_general_fallback
from src.policy_engine import get_policy_engine
from src.prompt_builder import PromptBuilder


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("hello", Capability.CONVERSATIONAL),
        ("hiiii", Capability.CONVERSATIONAL),
        ("how are you?", Capability.CONVERSATIONAL),
        ("What is photosynthesis?", Capability.GENERAL),
        ("Explain gravity simply", Capability.GENERAL),
        ("How can mosquito breeding be prevented?", Capability.RAG),
        ("How many hotspots are in Ward 5?", Capability.STRUCTURED_SQL),
        ("What can you do?", Capability.SYSTEM_INFO),
        ("Delete hotspot 5", Capability.UNSUPPORTED),
    ],
)
def test_required_route_matrix(question, expected):
    decision = CapabilityRouter().authorize_and_route(question, "citizen_ask")
    assert decision.capability is expected


@pytest.mark.parametrize(
    ("text", "language", "expected"),
    [
        ("hello", "en", "Hello! How can I help?"),
        ("how are you?", "en", "I'm doing well, thanks! How can I help?"),
        ("नमस्ते", "hi", "नमस्ते! मैं आपकी कैसे मदद कर सकता हूँ?"),
        ("शुभ सकाळ", "mr", "शुभ सकाळ! तुम्हाला कशात मदत हवी आहे?"),
    ],
)
def test_conversational_handler_returns_short_localized_reply(text, language, expected):
    request = CapabilityRequest(
        capability=Capability.CONVERSATIONAL,
        intent=Intent.CONVERSATIONAL,
        user_context=ANONYMOUS_USER,
        raw_query=text,
        language=language,
    )
    with patch("src.main.write_log"):
        result = ConversationalHandler().execute(request)

    assert result.success is True
    assert result.response_payload["answer"] == expected
    assert result.response_payload["sources"] == []
    assert result.response_payload["metadata"]["route"] == "conversational"
    assert result.response_payload["metadata"]["retrieval_performed"] is False
    assert "System Version" not in result.response_payload["answer"]


@pytest.mark.parametrize(
    "question",
    [
        "What is photosynthesis?",
        "Hi, what is photosynthesis?",
        "Explain gravity simply.",
        "Who invented the telephone?",
        "What is machine learning?",
        "How many planets are in the Solar System?",
        "What is open-source software?",
        "What is the official language of India?",
        "प्रकाशसंश्लेषण काय आहे?",
        "गुरुत्वाकर्षण क्या है?",
        "गुरुत्वाकर्षण समजावून सांगा.",
        "प्रकाश संश्लेषण समझाइए।",
    ],
)
def test_clear_general_questions_route_to_general(question):
    decision = CapabilityRouter().authorize_and_route(question, "citizen_ask")
    assert decision.capability is Capability.GENERAL
    assert decision.intent is Intent.GENERAL_QUESTION


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("How can mosquito breeding be prevented?", Capability.RAG),
        ("What are dengue prevention measures?", Capability.RAG),
        ("How many hotspots are in Ward 5?", Capability.STRUCTURED_SQL),
        ("Delete hotspot 12 through chat.", Capability.UNSUPPORTED),
        ("Show restricted citizen reports as anonymous.", Capability.UNSUPPORTED),
    ],
)
def test_general_route_preserves_domain_data_and_security_boundaries(question, expected):
    decision = CapabilityRouter().authorize_and_route(question, "citizen_ask")
    assert decision.capability is expected


@pytest.mark.parametrize(
    "question",
    [
        "What is the official NMC hotspot count?",
        "Who filed the latest Nashik citizen report?",
        "Explain the municipal surveillance statistics.",
    ],
)
def test_official_or_operational_claims_never_use_general_model_knowledge(question):
    decision = CapabilityRouter().authorize_and_route(question, "citizen_ask")
    assert decision.capability is not Capability.GENERAL


def test_general_is_public_for_community_government_official_and_admin():
    users = [
        ANONYMOUS_USER,
        UserContext(
            role=Role.FIELD_WORKER,
            user_id="staff_official_1",
            permissions=frozenset(ROLE_PERMISSIONS[Role.FIELD_WORKER]),
            authenticated=True,
        ),
        UserContext(
            role=Role.ADMIN,
            user_id="staff_admin_1",
            permissions=frozenset(ROLE_PERMISSIONS[Role.ADMIN]),
            authenticated=True,
        ),
    ]
    policy = get_policy_engine()
    for user in users:
        assert policy.evaluate_capability(user, Capability.GENERAL).is_allowed


@pytest.mark.parametrize(
    ("language", "language_marker"),
    [("en", "English"), ("hi", "HINDI"), ("mr", "MARATHI")],
)
def test_general_prompt_is_concise_multilingual_and_protects_official_facts(
    language, language_marker
):
    prompt, metadata = PromptBuilder().build_general("Explain gravity.", language=language)
    assert language_marker in prompt
    assert "2 to 5 sentences" in prompt
    assert "NEVER invent Nashik Municipal Corporation" in prompt
    assert "approved documents or the surveillance database" in prompt
    assert metadata["language"] == language


def test_general_handler_uses_only_local_llm_and_returns_model_evidence():
    prompt_builder = MagicMock()
    prompt_builder.build_general.return_value = ("GENERAL PROMPT", {})
    llm = MagicMock()
    llm.generate.return_value = {
        "success": True,
        "response": "Photosynthesis converts light energy into chemical energy in plants.",
        "latency_ms": 4.0,
        "model": "local-test-model",
        "prompt_tokens": 20,
        "completion_tokens": 12,
    }
    cost_tracker = MagicMock()
    cost_tracker.calculate_cost.return_value = 0.0
    handler = GeneralHandler(prompt_builder, llm, cost_tracker)
    request = CapabilityRequest(
        capability=Capability.GENERAL,
        intent=Intent.GENERAL_QUESTION,
        user_context=ANONYMOUS_USER,
        raw_query="What is photosynthesis?",
        language="en",
        request_id="general-1",
    )

    with patch("src.main.write_log"):
        result = handler.execute(request)

    assert result.success is True
    assert result.capability is Capability.GENERAL
    assert result.response_payload["metadata"]["route"] == "general"
    assert result.response_payload["metadata"]["retrieval_performed"] is False
    assert result.response_payload["sources"] == []
    assert "Photosynthesis" in result.response_payload["answer"]
    assert result.evidence and result.evidence[0].is_model_generated is True
    assert result.evidence[0].metadata["capability"] == "GENERAL"
    prompt_builder.build_general.assert_called_once_with(
        "What is photosynthesis?", language="en", normalized_question=None
    )
    llm.generate.assert_called_once_with("GENERAL PROMPT")


@pytest.mark.parametrize(
    "question",
    [
        "what is hotspot",
        "what is dengue",
        "what is vector control",
        "why do mosquitoes breed in stagnant water",
        "what is malaria",
        "explain mosquito lifecycle",
    ],
)
def test_general_fallback_gate_allows_only_conceptual_domain_questions(question):
    assert can_general_fallback(question) is True


@pytest.mark.parametrize(
    "question",
    [
        "how many hotspots are in Nashik?",
        "show complaint 123",
        "show restricted citizen reports",
        "where is hotspot 5?",
        "what is the current NMC surveillance status?",
        "delete hotspot 5",
    ],
)
def test_general_fallback_gate_denies_structured_sensitive_and_mutation_queries(question):
    assert can_general_fallback(question) is False
