"""Routing precedence for hotspot / location / official-data questions.

The defect: "what are nearby hotspot" and "what are mosquito hotspots in
Nashik" were classified as definitions by the "what is/are ..." heuristic,
routed to RAG, and — when authorized retrieval came back thin — allowed
through `can_general_fallback`, so the local model answered a surveillance
question from model memory.

The invariant these tests protect: a request for surveillance RECORDS is
answered from the database or declared unavailable, never from model memory.
A request for a CONCEPT stays on RAG and may still fall back safely.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.capability_registry import Capability, Intent
from src.capability_routing import (
    CapabilityRouter,
    can_general_fallback,
    is_official_data_request,
    is_proximity_request,
)
from src.query_normalizer import normalize_query


@pytest.fixture(scope="module")
def router():
    return CapabilityRouter()


def _route(router, question: str) -> Capability:
    return router.authorize_and_route(question, execution_boundary="citizen_ask").capability


# ── The six required cases ───────────────────────────────────────────────────

REQUIRED_CASES = [
    ("what is a mosquito hotspot", Capability.RAG),
    ("what are mosquito hotspots in Nashik", Capability.STRUCTURED_SQL),
    ("what are nearby mosquito hotspots", Capability.STRUCTURED_SQL),
    ("how many hotspots in Ward 5", Capability.STRUCTURED_SQL),
    ("what is photosynthesis", Capability.GENERAL),
]


@pytest.mark.parametrize("question,expected", REQUIRED_CASES)
def test_required_routing_precedence(router, question, expected):
    assert _route(router, question) == expected


# ── 1. Nearby / location queries ─────────────────────────────────────────────

PROXIMITY_QUERIES = [
    "what are nearby hotspot",
    "what are nearby mosquito hotspot",
    "what are nearby mosquito hotspots",
    "hotspots near me",
    "nearest hotspot to me",
    "closest mosquito hotspots",
    "are there any hotspots around me",
    "show mosquito hotspots in my area",
    "मला जवळील हॉटस्पॉट सांगा",
    "मेरे पास के हॉटस्पॉट दिखाओ",
]


@pytest.mark.parametrize("question", PROXIMITY_QUERIES)
def test_proximity_queries_use_structured_data(router, question):
    assert _route(router, question) == Capability.STRUCTURED_SQL


@pytest.mark.parametrize("question", PROXIMITY_QUERIES)
def test_proximity_queries_never_fall_back_to_model_knowledge(router, question):
    assert can_general_fallback(question) is False


# ── 2. Official / NMC hotspot queries ────────────────────────────────────────

OFFICIAL_DATA_QUERIES = [
    "what are mosquito hotspots in Nashik",
    "show hotspots in Nashik",
    "hotspots in Ward 5",
    "current hotspots",
    "list hotspots",
    "where are the hotspots",
    "which wards are hotspots",
    "how many hotspots in Ward 5",
    "total dengue cases in Satpur",
    "नाशिक में हॉटस्पॉट दिखाओ",
]


@pytest.mark.parametrize("question", OFFICIAL_DATA_QUERIES)
def test_official_hotspot_queries_use_structured_data(router, question):
    assert _route(router, question) == Capability.STRUCTURED_SQL


@pytest.mark.parametrize("question", OFFICIAL_DATA_QUERIES)
def test_official_hotspot_queries_never_fall_back_to_model_knowledge(router, question):
    assert can_general_fallback(question) is False


# ── 3. Conceptual domain queries stay on RAG ─────────────────────────────────

CONCEPT_QUERIES = [
    "what is a mosquito hotspot",
    "what does hotspot mean",
    "how is a hotspot identified",
    "what is the difference between a hotspot and a breeding site",
]


@pytest.mark.parametrize("question", CONCEPT_QUERIES)
def test_conceptual_hotspot_queries_use_rag(router, question):
    assert _route(router, question) == Capability.RAG


def test_explain_phrasing_is_a_conceptual_rag_question(router):
    """"Explain/Describe <concept>" without data, place or time scoping is a
    definition (demo RAG hardening). It previously over-routed to a hybrid data
    join; it must stay document-grounded and never become GENERAL."""
    assert _route(router, "explain what a mosquito hotspot is") == Capability.RAG
    assert _route(router, "explain the house index and container index") == Capability.RAG
    assert _route(router, "explain the dengue cases in satpur") != Capability.RAG
    assert _route(router, "explain what a mosquito hotspot is") != Capability.GENERAL


def test_conceptual_hotspot_queries_may_still_fall_back_safely():
    """Requirement 3: RAG first, safe GENERAL fallback when evidence is thin."""
    assert can_general_fallback("what is a mosquito hotspot") is True
    assert can_general_fallback("what does hotspot mean") is True


# ── 4. GENERAL stays available for genuinely unrelated questions ─────────────

GENERAL_QUERIES = [
    "what is photosynthesis",
    "who wrote hamlet",
    "how many planets are in the solar system",
    "what is the capital of France",
]


@pytest.mark.parametrize("question", GENERAL_QUERIES)
def test_unrelated_questions_still_reach_general(router, question):
    assert _route(router, question) == Capability.GENERAL


# ── 6. The invariant: no official/location query may reach GENERAL ───────────

NEVER_GENERAL = PROXIMITY_QUERIES + OFFICIAL_DATA_QUERIES + [
    "how many dengue cases in ward 12",
    "which ward has the highest breteau index",
    "show me the citizen reports for Cidco",
    "what is the current surveillance data for Panchavati",
    "latest case count in Nashik East",
]


@pytest.mark.parametrize("question", NEVER_GENERAL)
def test_official_and_location_queries_never_route_to_general(router, question):
    decision = router.authorize_and_route(question, execution_boundary="citizen_ask")
    assert decision.capability != Capability.GENERAL
    assert decision.intent != Intent.GENERAL_QUESTION


@pytest.mark.parametrize("question", NEVER_GENERAL)
def test_official_and_location_queries_never_permit_model_memory(question):
    """Second layer: even an evidence-poor RAG answer cannot leak to the model."""
    assert can_general_fallback(question) is False


# ── Predicate unit checks ────────────────────────────────────────────────────

def test_record_noun_alone_is_a_concept_not_a_lookup():
    """The conjunction is what keeps "what is a hotspot" educational."""
    assert is_official_data_request("what is a mosquito hotspot") is False
    assert is_official_data_request("what does hotspot mean") is False
    assert is_official_data_request("hotspots in ward 5") is True
    assert is_official_data_request("nearby hotspots") is True
    assert is_official_data_request("list hotspots") is True


def test_scope_alone_is_not_a_lookup():
    """A place with no record noun is not a surveillance request."""
    assert is_official_data_request("how do i get to nashik") is False
    assert is_official_data_request("what is photosynthesis") is False


def test_proximity_detection():
    assert is_proximity_request("hotspots near me") is True
    assert is_proximity_request("what are nearby hotspots") is True
    assert is_proximity_request("hotspots in ward 5") is False


# ── RBAC is unchanged by this routing change ─────────────────────────────────

def test_routing_change_does_not_widen_access(router):
    """Staff-only capabilities stay blocked from the citizen boundary."""
    for question in ("show me the operational gis hotspot map", "show hotspot candidates"):
        assert _route(router, question) == Capability.UNSUPPORTED


def test_structured_route_reads_only_public_demo_surveillance_data(router):
    """The nearby/official route lands on the same public hotspots.db path the
    structured capability already used — no new data source, no new privilege."""
    from src.main import map_sql_intent, validate_sql_intent

    for question in ("what are nearby mosquito hotspots", "what are mosquito hotspots in Nashik"):
        assert _route(router, question) == Capability.STRUCTURED_SQL
        norm = normalize_query(question)
        sql, params = map_sql_intent(norm)
        ok, _ = validate_sql_intent(norm, sql, params)
        assert ok
        assert " from hotspots" in " ".join(sql.lower().split())
        assert "staff" not in sql.lower()
        assert "candidate" not in sql.lower()


# ── Proximity answers declare that distance ranking is unavailable ───────────

def test_proximity_answer_states_that_distance_ranking_is_unavailable():
    from unittest.mock import MagicMock

    from src.capability_contracts import CapabilityRequest
    from src.capability_handlers import StructuredSQLHandler
    from src.auth import ANONYMOUS_USER

    engine = MagicMock()
    engine.execute_structured_query.return_value = {
        "status": "success",
        "data": [{"ward_name": "Ward 5", "zone": "Satpur", "risk_level": "High", "dengue_cases": 12}],
    }
    prompt_builder = MagicMock()
    prompt_builder.build_structured.return_value = ("prompt", {})
    llm = MagicMock()
    llm.generate.return_value = {"success": True, "response": "Ward 5 is High risk.", "latency_ms": 1.0}
    cost_tracker = MagicMock()
    cost_tracker.calculate_cost.return_value = 0.0

    handler = StructuredSQLHandler(engine, prompt_builder, llm, cost_tracker)
    result = handler.execute(CapabilityRequest(
        capability=Capability.STRUCTURED_SQL,
        intent=Intent.STRUCTURED_STATISTIC,
        user_context=ANONYMOUS_USER,
        raw_query="what are nearby mosquito hotspots",
        normalized_query=normalize_query("what are nearby mosquito hotspots"),
    ))

    answer = result.response_payload["answer"]
    assert "proximity ranking is unavailable" in answer
    assert result.response_payload["metadata"]["proximity_filtering"] == "unavailable_no_coordinates"


def test_non_proximity_structured_answer_has_no_notice():
    from unittest.mock import MagicMock

    from src.capability_contracts import CapabilityRequest
    from src.capability_handlers import StructuredSQLHandler
    from src.auth import ANONYMOUS_USER

    engine = MagicMock()
    engine.execute_structured_query.return_value = {
        "status": "success",
        "data": [{"ward_name": "Ward 5", "zone": "Satpur", "risk_level": "High", "dengue_cases": 12}],
    }
    prompt_builder = MagicMock()
    prompt_builder.build_structured.return_value = ("prompt", {})
    llm = MagicMock()
    llm.generate.return_value = {"success": True, "response": "Ward 5 is High risk.", "latency_ms": 1.0}
    cost_tracker = MagicMock()
    cost_tracker.calculate_cost.return_value = 0.0

    handler = StructuredSQLHandler(engine, prompt_builder, llm, cost_tracker)
    result = handler.execute(CapabilityRequest(
        capability=Capability.STRUCTURED_SQL,
        intent=Intent.STRUCTURED_STATISTIC,
        user_context=ANONYMOUS_USER,
        raw_query="how many hotspots in ward 5",
        normalized_query=normalize_query("how many hotspots in ward 5"),
    ))

    assert "proximity ranking is unavailable" not in result.response_payload["answer"]
    assert "proximity_filtering" not in result.response_payload["metadata"]
