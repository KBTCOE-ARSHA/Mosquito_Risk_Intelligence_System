"""Bounded, reauthorized server conversation hints for /ask."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException, Response

from src import api, auth, conversation_context as ctx


def _user(user_id="staff-1", role=auth.Role.ADMIN, zones=None, session="session-1", expiry=None):
    return auth.UserContext(
        role=role, user_id=user_id, authenticated=True,
        permissions=frozenset(auth.ROLE_PERMISSIONS[role]),
        scope_zones=frozenset(zones) if zones is not None else None,
        session_id=session, expires_at=expiry,
    )


def _result(capability="RAG", outcome=None, provenance=None):
    metadata = {"route": "structured" if capability == "STRUCTURED_SQL" else "rag"}
    if outcome:
        metadata["data_outcome"] = outcome
    if provenance:
        metadata["data_provenance"] = provenance
    return {"answer": "ok", "sources": [], "capability": capability, "metadata": metadata}


def test_bounded_reuse_expiry_unknown_and_lru_eviction():
    now = [100.0]
    store = ctx.ConversationStore(capacity=2, ttl_seconds=10, max_turns=2, clock=lambda: now[0])
    first = store.open(auth.ANONYMOUS_USER, None, None, None)
    assert not first.reset and len(first.conversation_id) >= 24
    store.record(first, auth.ANONYMOUS_USER, "What does NMC do for mosquito control?", _result(), "en")
    store.record(first, auth.ANONYMOUS_USER, "Mosquito control advice", _result(), "en")
    store.record(first, auth.ANONYMOUS_USER, "More mosquito control advice", _result(), "en")
    assert store.turn_count(first.conversation_id) == 2
    reused = store.open(auth.ANONYMOUS_USER, None, None, first.conversation_id)
    assert reused.conversation_id == first.conversation_id and not reused.reset
    assert reused.topic == "mosquito_control"
    unknown = store.open(auth.ANONYMOUS_USER, None, None, "unknown")
    assert unknown.reset and unknown.conversation_id != first.conversation_id
    third = store.open(auth.ANONYMOUS_USER, None, None, None)
    assert store.open(auth.ANONYMOUS_USER, None, None, first.conversation_id).reset
    now[0] += 11
    assert store.open(auth.ANONYMOUS_USER, None, None, third.conversation_id).reset


def test_identity_role_scope_session_and_credential_switch_reset():
    store = ctx.ConversationStore()
    admin = _user()
    original = store.open(admin, "Bearer token-a", None, None)
    variants = [
        (_user(user_id="staff-2"), "Bearer token-a"),
        (_user(role=auth.Role.FIELD_WORKER, zones={"West"}), "Bearer token-a"),
        (_user(zones={"West"}), "Bearer token-a"),
        (_user(session="session-2"), "Bearer token-a"),
        (admin, "Bearer token-b"),
        (auth.ANONYMOUS_USER, None),
    ]
    for user, credential in variants:
        mismatch = store.open(user, credential, None, original.conversation_id)
        assert mismatch.reset and mismatch.conversation_id != original.conversation_id
        assert mismatch.topic is None and mismatch.structured is None
    assert store.open(admin, "Bearer token-a", None, original.conversation_id).conversation_id == original.conversation_id


def test_parent_expiry_caps_ttl_and_failed_auth_never_reads_context(monkeypatch):
    store = ctx.ConversationStore()
    expiry = datetime.now(timezone.utc) + timedelta(seconds=1)
    user = _user(expiry=expiry)
    view = store.open(user, "Bearer parent", None, None)
    assert store._entries[view.conversation_id].expires_at - store.clock() <= 1.1
    monkeypatch.setattr(api, "_request_identity", lambda *args: (_ for _ in ()).throw(HTTPException(401)))
    monkeypatch.setattr(ctx, "CONVERSATIONS", store)
    assert _ask_status("Does that include fogging?", view.conversation_id, "Bearer parent") == 401


def test_deterministic_english_marathi_hindi_followups_and_clarification():
    store = ctx.ConversationStore()
    examples = [
        ("What does NMC do for mosquito control?", "Does that include fogging?", "en", "NMC mosquito control"),
        ("नाशिक महानगरपालिका डास नियंत्रणासाठी काय करते?", "यात फॉगिंगचा समावेश आहे का?", "mr", "डास नियंत्रणात"),
        ("नाशिक में मच्छर नियंत्रण के लिए क्या किया जाता है?", "क्या इसमें फॉगिंग भी शामिल है?", "hi", "मच्छर नियंत्रण में"),
    ]
    for first, followup, language, expected in examples:
        view = store.open(auth.ANONYMOUS_USER, None, None, None)
        store.record(view, auth.ANONYMOUS_USER, first, _result(), language)
        next_view = store.open(auth.ANONYMOUS_USER, None, None, view.conversation_id)
        effective, used, clarify = ctx.resolve_followup(followup, next_view, language)
        assert used and not clarify and expected in effective
        assert "फॉगिंग" in effective if language != "en" else "fogging" in effective
        if language == "en":
            from src.query_router import route_query
            assert route_query(effective) == "rag"
    fresh = store.open(auth.ANONYMOUS_USER, None, None, None)
    assert ctx.resolve_followup("Does that include fogging?", fresh, "en")[2]


def test_structured_followup_requeries_scope_and_never_reuses_empty_results():
    store = ctx.ConversationStore()
    first = store.open(auth.ANONYMOUS_USER, None, None, None)
    question = "Show demo hotspot risk in Panchavati"
    store.record(first, auth.ANONYMOUS_USER, question,
                 _result("STRUCTURED_SQL", "success_with_data", "synthetic_demo_surveillance_database"), "en")
    next_view = store.open(auth.ANONYMOUS_USER, None, None, first.conversation_id)
    assert next_view.structured.provenance == "synthetic_demo_surveillance_database"
    effective, used, clarify = ctx.resolve_followup("Which of those has the highest risk?", next_view, "en")
    assert used and not clarify and "Panchavati zone" in effective
    assert "highest risk" in effective
    assert len(effective) <= ctx.MAX_HINT_CHARS + 65
    empty = store.open(auth.ANONYMOUS_USER, None, None, None)
    store.record(empty, auth.ANONYMOUS_USER, question,
                 _result("STRUCTURED_SQL", "no_data", "synthetic_demo_surveillance_database"), "en")
    empty_view = store.open(auth.ANONYMOUS_USER, None, None, empty.conversation_id)
    assert empty_view.structured is None
    assert ctx.resolve_followup("Which of those has the highest risk?", empty_view, "en")[2]
    subset = store.open(auth.ANONYMOUS_USER, None, None, None)
    store.record(subset, auth.ANONYMOUS_USER, "Top 2 high risk hotspots in Panchavati",
                 _result("STRUCTURED_SQL", "success_with_data", "synthetic_demo_surveillance_database"), "en")
    assert store.open(auth.ANONYMOUS_USER, None, None, subset.conversation_id).structured is None


def _drive(coroutine):
    try:
        coroutine.send(None)
    except StopIteration as done:
        return done.value
    raise AssertionError("Unexpected asynchronous suspension")


def _ask_status(question, conversation_id=None, credential=None):
    try:
        _drive(api.ask(api.AskRequest(question=question, conversation_id=conversation_id),
                       Response(), credential, None))
    except HTTPException as exc:
        return exc.status_code
    raise AssertionError("Expected HTTPException")


def test_ask_contract_context_and_current_server_identity(monkeypatch):
    store = ctx.ConversationStore()
    seen = []
    current = [auth.ANONYMOUS_USER]

    async def immediate(func, *args):
        return func(*args)

    def answer(question, language, request_id, user_context):
        seen.append((question, user_context))
        return _result("RAG")

    monkeypatch.setattr(ctx, "CONVERSATIONS", store)
    monkeypatch.setattr(api, "_request_identity", lambda *args: auth.AuthResult(
        current[0], auth.AuthState.AUTHENTICATED if current[0].authenticated else auth.AuthState.ANONYMOUS,
        bool(args[0]),
    ))
    monkeypatch.setattr(api, "run_in_threadpool", immediate)
    monkeypatch.setattr(api, "_answer_with_pipeline", answer)
    monkeypatch.setattr(api.request_timing, "write", lambda trace: None)

    first = _drive(api.ask(api.AskRequest.model_validate({"question": "What does NMC do for mosquito control?",
                                                        "role": "admin", "scope_zones": "*"}),
                           Response(), None, None))
    assert first["conversation_id"] and not first["context_used"]
    second = _drive(api.ask(api.AskRequest(question="Does that include fogging?",
                                         conversation_id=first["conversation_id"]), Response(), None, None))
    assert second["conversation_id"] == first["conversation_id"] and second["context_used"]
    assert seen[-1][0] == "Does NMC mosquito control include fogging?"
    assert seen[-1][1].role is auth.Role.COMMUNITY
    current[0] = _user()
    staff = _drive(api.ask(api.AskRequest(question="Does that include fogging?",
                                        conversation_id=first["conversation_id"]),
                           Response(), "Bearer staff", None))
    assert staff["conversation_reset"] and not staff["context_used"]
    assert staff["conversation_id"] != first["conversation_id"]


def test_ask_structured_followup_reenters_pipeline_with_current_identity(monkeypatch):
    store = ctx.ConversationStore()
    seen = []
    current = [_user(zones={"Panchavati"}, role=auth.Role.FIELD_WORKER)]

    async def immediate(func, *args):
        return func(*args)

    def answer(question, language, request_id, user_context):
        seen.append((question, user_context))
        return _result("STRUCTURED_SQL", "success_with_data", "synthetic_demo_surveillance_database")

    monkeypatch.setattr(ctx, "CONVERSATIONS", store)
    monkeypatch.setattr(api, "_request_identity", lambda *args: auth.AuthResult(
        current[0], auth.AuthState.AUTHENTICATED, True))
    monkeypatch.setattr(api, "run_in_threadpool", immediate)
    monkeypatch.setattr(api, "_answer_with_pipeline", answer)
    monkeypatch.setattr(api.request_timing, "write", lambda trace: None)
    first = _drive(api.ask(api.AskRequest(question="Show demo hotspot risk in Panchavati"),
                           Response(), "Bearer worker", None))
    second = _drive(api.ask(api.AskRequest(question="Which of those has the highest risk?",
                                         conversation_id=first["conversation_id"]),
                            Response(), "Bearer worker", None))
    assert second["context_used"] and seen[-1][0].endswith("Panchavati zone has the highest risk?")
    assert seen[-1][1] is current[0]
    from src.query_router import route_query
    from src.main import map_sql_intent
    assert route_query(seen[-1][0]) == "structured"
    sql, params = map_sql_intent(seen[-1][0])
    assert "WHERE zone = ?" in sql and params == ("Panchavati",)
    current[0] = auth.ANONYMOUS_USER
    third = _drive(api.ask(api.AskRequest(question="Which of those has the highest risk?",
                                        conversation_id=first["conversation_id"]),
                           Response(), None, None))
    assert third["conversation_reset"] and not third["context_used"]
    assert len(seen) == 2  # Clarification never reused the protected scoped query.


def test_staff_to_citizen_and_admin_to_worker_never_reuse_context():
    store = ctx.ConversationStore()
    admin = _user()
    first = store.open(admin, "Bearer admin", None, None)
    store.record(first, admin, "What does NMC do for mosquito control?", _result(), "en")
    citizen = store.open(auth.ANONYMOUS_USER, None, None, first.conversation_id)
    worker = store.open(_user(role=auth.Role.FIELD_WORKER, zones={"West"}),
                        "Bearer worker", None, first.conversation_id)
    for view in (citizen, worker):
        assert view.reset and view.topic is None
        assert ctx.resolve_followup("Does that include fogging?", view, "en")[2]


def test_protected_rag_answer_and_evidence_are_never_saved_as_hints():
    store = ctx.ConversationStore()
    admin = _user()
    view = store.open(admin, "Bearer admin", None, None)
    result = _result()
    result["answer"] = "PROTECTED_CHUNK_MARKER"
    result["evidence"] = [{"summary": "PROTECTED_CHUNK_MARKER"}]
    store.record(view, admin, "What does NMC do for mosquito control?", result, "en")
    assert "PROTECTED_CHUNK_MARKER" not in repr(store._entries[view.conversation_id])
    citizen = store.open(auth.ANONYMOUS_USER, None, None, view.conversation_id)
    assert citizen.reset and citizen.topic is None
