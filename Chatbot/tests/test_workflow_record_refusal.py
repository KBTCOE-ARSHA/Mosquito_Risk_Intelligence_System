"""Candidate workflow-record questions have no chat capability: refuse deterministically.

/ask has no governed source for hotspot_candidates/candidate_events (those are
read only through authenticated, scope-filtered REST). Such questions must never
reach GENERAL (local-model memory), corpus RAG, or synthetic SQL.
"""
import pytest

from src.capability_registry import Capability
from src.capability_routing import CapabilityRouter
from tests.test_mutation_safety import _route
from tests.test_pipeline_routes import build_fake_pipeline

WORKFLOW_RECORD_QUESTIONS = [
    "Which candidates were approved?",
    "Which candidates were approved this year?",
    "How many candidates are pending review?",
    "Which candidates were promoted in 2024?",
    "What is the status of candidate cand_123?",
    "List the candidates",
    "Show rejected candidates",
]

UNAFFECTED = [
    ("Who are the candidates in the election?", Capability.GENERAL),
    ("What is photosynthesis?", Capability.GENERAL),
    ("Is there a dengue vaccine candidate?", Capability.RAG),
    ("Which ward has the highest house index?", Capability.STRUCTURED_SQL),
]


@pytest.fixture(scope="module")
def router():
    return CapabilityRouter()


@pytest.mark.parametrize("question", WORKFLOW_RECORD_QUESTIONS)
def test_candidate_record_questions_are_refused(router, question):
    decision = _route(router, question)
    assert decision.capability == Capability.UNSUPPORTED, decision.reason


@pytest.mark.parametrize("question,expected", UNAFFECTED)
def test_non_workflow_questions_keep_their_route(router, question, expected):
    assert _route(router, question).capability == expected


@pytest.mark.parametrize("question", WORKFLOW_RECORD_QUESTIONS[:2])
def test_pipeline_refusal_calls_no_model_retrieval_or_sql(question):
    p = build_fake_pipeline()
    result = p.answer(question)
    assert result["capability"] == "UNSUPPORTED"
    assert result["sources"] == []
    p.llm.generate.assert_not_called()
    p.hybrid_retriever.search.assert_not_called()
    p.structured_engine.execute_structured_query.assert_not_called()
