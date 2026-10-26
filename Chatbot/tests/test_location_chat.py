"""Location-aware /ask stays deterministic, public-safe and request scoped."""
import sqlite3
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
from fastapi import HTTPException, Response
from pydantic import ValidationError

from src import api, auth, conversation_context as ctx, location_chat as loc, reports
from src.hotspot_provider import (HotspotResult, HotspotState, ProximityCriteria,
                                  SQLiteHotspotProvider)
from src.provenance import structured_query_provenance


def _drive(coroutine):
    try:
        coroutine.send(None)
    except StopIteration as done:
        return done.value
    raise AssertionError("Unexpected asynchronous suspension")


def _user(role=auth.Role.ADMIN, zones=None, session="session-1"):
    return auth.UserContext(
        role=role, user_id="staff-1", authenticated=True,
        permissions=frozenset(auth.ROLE_PERMISSIONS[role]),
        scope_zones=frozenset(zones) if zones is not None else None,
        session_id=session, expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )


def _provider_result(records=None, state=HotspotState.SUCCESS,
                     classification=auth.DataClassification.PUBLIC, zones=None,
                     provenance=None):
    return HotspotResult(
        state, "synthetic-test-provider", records=tuple(records or ()),
        classification=classification, covered_zones=zones,
        provenance=provenance or structured_query_provenance(),
    )


def _points():
    return [
        {"id": 2, "ward_name": "Far", "zone": "East", "risk_level": "High",
         "latitude": 19.01, "longitude": 73.0},
        {"id": 1, "ward_name": "Near", "zone": "East", "risk_level": "Low",
         "latitude": 19.001, "longitude": 73.0},
    ]


def _setup_api(monkeypatch, provider, current=None):
    current = current or [auth.ANONYMOUS_USER]
    store = ctx.ConversationStore()
    async def immediate(func, *args, **kwargs):
        return func(*args, **kwargs)
    monkeypatch.setattr(ctx, "CONVERSATIONS", store)
    monkeypatch.setattr(api, "_get_location_provider", lambda: provider)
    monkeypatch.setattr(api, "_request_identity", lambda *args: auth.AuthResult(
        current[0], auth.AuthState.AUTHENTICATED if current[0].authenticated else auth.AuthState.ANONYMOUS,
        bool(args[0]),
    ))
    monkeypatch.setattr(api, "run_in_threadpool", immediate)
    monkeypatch.setattr(api, "_answer_with_pipeline", lambda *args: (_ for _ in ()).throw(
        AssertionError("Proximity must not reach Ollama/pipeline")))
    monkeypatch.setattr(api.request_timing, "write", lambda trace: None)
    return current, store


def _ask(question, location=None, conversation_id=None, credential=None, language="auto", **extra):
    payload = {"question": question, "language": language, "location": location,
               "conversation_id": conversation_id, **extra}
    return _drive(api.ask(api.AskRequest.model_validate(payload), Response(), credential, None))


def test_location_schema_global_bounds_and_question_only_compatibility():
    assert api.AskRequest(question="hello").location is None
    assert api.AskRequest(question="near me", location={"latitude": -90, "longitude": 180}).location
    for location in (
        {"latitude": 91, "longitude": 73}, {"latitude": 19, "longitude": -181},
        {"latitude": float("nan"), "longitude": 73},
        {"latitude": True, "longitude": 73},
        {"latitude": 19, "longitude": 73, "radius_km": 0},
        {"latitude": 19, "longitude": 73, "radius_km": 50.1},
        {"latitude": 19, "longitude": 73, "radius_km": float("inf")},
    ):
        with pytest.raises(ValidationError):
            api.AskRequest(question="near me", location=location)
    assert loc.radius_from_question("risks within 2 km") == 2
    with pytest.raises(ValueError):
        loc.radius_from_question("risks within 51 km")
    assert not loc.is_location_intent("I saw stagnant water near my home. Is that dangerous?")
    assert loc.is_location_intent("What is closest to my location?")


@pytest.mark.parametrize("question,language,word", [
    ("Show mosquito risks near me", "en", "location"),
    ("माझ्या जवळ डासांचा धोका कुठे आहे?", "mr", "स्थान"),
    ("मेरे पास मच्छरों का खतरा कहाँ है?", "hi", "स्थान"),
])
def test_missing_location_localized_without_provider_or_llm(monkeypatch, question, language, word):
    provider = Mock()
    _setup_api(monkeypatch, provider)
    result = _ask(question, language=language)
    assert result["metadata"]["location_state"] == "location_required"
    assert word in result["answer"]
    provider.query.assert_not_called()


def test_active_sqlite_has_no_coordinates_and_never_invents_them(monkeypatch):
    provider = SQLiteHotspotProvider(engine=Mock())
    _setup_api(monkeypatch, provider)
    result = _ask("Show demo hotspots near me", {"latitude": 19.99, "longitude": 73.79})
    assert result["metadata"]["location_state"] == "location_unavailable"
    assert not result["metadata"].get("proximity_matches")
    assert "no usable coordinates" in result["answer"]
    provider.engine.execute_structured_query.assert_not_called()


def test_public_synthetic_distance_order_radius_and_disclosure(monkeypatch):
    provider = Mock()
    provider.query.return_value = _provider_result(_points())
    _setup_api(monkeypatch, provider)
    result = _ask("Show mosquito risks within 2 km near me",
                  {"latitude": 19.0, "longitude": 73.0})
    assert result["metadata"]["location_state"] == "available"
    assert result["metadata"]["radius_km"] == 2
    assert [item["record_id"] for item in result["metadata"]["proximity_matches"]] == ["1", "2"]
    assert [item["distance_km"] for item in result["metadata"]["proximity_matches"]] == [0.1, 1.1]
    assert result["metadata"]["source_kind"] == "synthetic_demo"
    assert "Synthetic/demo" in result["answer"]
    assert "latitude" not in repr(result) and "longitude" not in repr(result)
    assert result["evidence"]
    assert provider.query.call_args.args[0].location == ProximityCriteria(19.0, 73.0, 2.0)
    assert loc.haversine_km(0, 0, 0, 1) == pytest.approx(111.195, abs=0.01)


def test_nearest_order_uses_unrounded_distance(monkeypatch):
    provider = Mock()
    provider.query.return_value = _provider_result([
        {"id": 1, "ward_name": "Further", "latitude": 19.0004, "longitude": 73.0},
        {"id": 2, "ward_name": "Closer", "latitude": 19.0001, "longitude": 73.0},
    ])
    _setup_api(monkeypatch, provider)
    result = _ask("nearest mosquito risk", {"latitude": 19, "longitude": 73})
    assert [row["record_id"] for row in result["metadata"]["proximity_matches"]] == ["2", "1"]


def test_empty_unavailable_stale_error_and_missing_coordinates(monkeypatch):
    provider = Mock()
    _setup_api(monkeypatch, provider)
    for provider_state, expected in [
        (HotspotState.EMPTY, "empty"), (HotspotState.UNAVAILABLE, "unavailable"),
        (HotspotState.STALE, "stale"), (HotspotState.ERROR, "error"),
    ]:
        provider.query.return_value = _provider_result(state=provider_state)
        result = _ask("hotspots near me", {"latitude": 19, "longitude": 73})
        assert result["metadata"]["location_state"] == expected
        if expected == "empty":
            assert "does not mean the area is safe" in result["answer"]
    provider.query.return_value = _provider_result([{"id": 1, "ward_name": "Unmapped"}])
    result = _ask("hotspots near me", {"latitude": 19, "longitude": 73})
    assert result["metadata"]["location_state"] == "location_unavailable"
    provider.query.return_value = _provider_result(
        state=HotspotState.EMPTY, classification=auth.DataClassification.OPERATIONAL)
    result = _ask("hotspots near me", {"latitude": 19, "longitude": 73})
    assert result["metadata"]["location_state"] == "unauthorized"


def test_hindi_marathi_radius_phrases():
    for question in ("२ किमी के भीतर मच्छरों का खतरा", "२ किमीच्या आत डासांचा धोका"):
        assert loc.is_location_intent(question)
        assert loc.radius_from_question(question) == 2


def test_official_current_never_relabels_demo(monkeypatch):
    provider = Mock()
    provider.query.return_value = _provider_result(_points())
    _setup_api(monkeypatch, provider)
    result = _ask("Show official NMC hotspots near me right now",
                  {"latitude": 19, "longitude": 73})
    assert result["metadata"]["location_state"] == "location_unavailable"
    assert "official NMC" in result["answer"]
    assert "Near" not in result["answer"]
    provider.query.assert_not_called()


def test_unknown_provenance_cannot_be_ranked_as_demo(monkeypatch):
    provider = Mock()
    provider.query.return_value = _provider_result(
        _points(), provenance={"origin": "unknown", "source_type": "unknown", "trust": "unknown"})
    _setup_api(monkeypatch, provider)
    result = _ask("hotspots near me", {"latitude": 19, "longitude": 73})
    assert result["metadata"]["location_state"] == "location_unavailable"
    assert "Near" not in result["answer"]


def test_gps_and_spoofed_role_scope_cannot_bypass_provider_authorization(monkeypatch):
    provider = Mock()
    provider.query.return_value = _provider_result(
        _points(), classification=auth.DataClassification.OPERATIONAL,
        zones=frozenset({"East"}))
    current, _ = _setup_api(monkeypatch, provider)
    result = _ask("hotspots near me", {"latitude": 19, "longitude": 73},
                  role="admin", scope_zones="*", ward="East")
    assert result["metadata"]["location_state"] == "unauthorized"
    assert provider.query.call_args.kwargs["user"].role is auth.Role.COMMUNITY
    current[0] = _user(auth.Role.FIELD_WORKER, zones={"West"})
    result = _ask("hotspots near me", {"latitude": 19, "longitude": 73},
                  credential="Bearer worker", role="admin", scope_zones="*")
    assert result["metadata"]["location_state"] == "unauthorized"
    assert provider.query.call_args.kwargs["user"].scope_zones == frozenset({"West"})


def test_followup_requeries_with_fresh_location_and_role_change_resets(monkeypatch):
    provider = Mock()
    provider.query.return_value = _provider_result(_points())
    current, store = _setup_api(monkeypatch, provider)
    current[0] = _user()
    first = _ask("Show demo mosquito risks near me", {"latitude": 19, "longitude": 73},
                 credential="Bearer admin")
    conversation_id = first["conversation_id"]
    assert store.open(current[0], "Bearer admin", None, conversation_id).proximity
    assert "19.0" not in repr(store._entries[conversation_id])
    second = _ask("Which one is closest?", {"latitude": 19, "longitude": 73},
                  conversation_id, "Bearer admin")
    assert second["context_used"] and provider.query.call_count == 2
    no_location = _ask("Which one is closest?", conversation_id=conversation_id,
                       credential="Bearer admin")
    assert no_location["metadata"]["location_state"] == "location_required"
    retried = _ask("Which one is closest?", {"latitude": 19, "longitude": 73},
                   conversation_id, "Bearer admin")
    assert retried["context_used"] and provider.query.call_count == 3
    current[0] = _user(auth.Role.FIELD_WORKER, zones={"West"})
    changed = _ask("Which one is closest?", {"latitude": 19, "longitude": 73},
                   conversation_id, "Bearer worker")
    assert changed["conversation_reset"] and not changed["context_used"]
    assert changed["metadata"]["location_state"] == "context_required"


def test_bad_auth_precedes_location_state_and_no_report_creation(monkeypatch, tmp_path):
    provider = Mock()
    _setup_api(monkeypatch, provider)
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    reports.init_reports_db()
    monkeypatch.setattr(api, "save_report", lambda *args, **kwargs: (_ for _ in ()).throw(
        AssertionError("Chat cannot create a report")))
    _ask("hotspots near me", {"latitude": 19, "longitude": 73})
    with sqlite3.connect(reports.REPORTS_DB_PATH) as connection:
        assert connection.execute("SELECT COUNT(*) FROM citizen_reports").fetchone()[0] == 0
    monkeypatch.setattr(api, "_request_identity", lambda *args: (_ for _ in ()).throw(HTTPException(401)))
    with pytest.raises(HTTPException) as error:
        _ask("hotspots near me", {"latitude": 19, "longitude": 73})
    assert error.value.status_code == 401
