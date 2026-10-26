"""Focused provider and API dependency regressions without a Windows event loop."""
import sqlite3
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
from fastapi import HTTPException, Response

from src import api, auth, identity_provider, reports


@pytest.fixture
def local_staff(tmp_path, monkeypatch):
    monkeypatch.setattr(identity_provider, "_verifier", None)
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    auth.create_staff_user("admin-local", "Admin", auth.Role.ADMIN, "admin-secret")
    auth.create_staff_user(
        "worker-local", "Worker", auth.Role.FIELD_WORKER, "worker-secret",
        scope_zones={"West"},
    )
    monkeypatch.setattr(api, "is_staff_configured", lambda: True)


def _status(call):
    with pytest.raises(HTTPException) as error:
        call()
    return error.value.status_code


def test_local_provider_preserves_hashed_admin_and_scoped_worker(local_staff):
    admin = auth.resolve_auth_result("Bearer admin-secret")
    worker = auth.resolve_auth_result("Bearer worker-secret")
    assert admin.state is auth.AuthState.AUTHENTICATED
    assert admin.user.user_id == "admin-local"
    assert admin.user.has_permission(auth.Permission.PROMOTE_HOTSPOT_CANDIDATE)
    assert worker.state is auth.AuthState.AUTHENTICATED
    assert worker.user.scope_zones == frozenset({"West"})
    assert worker.user.is_in_scope("West") and not worker.user.is_in_scope("East")
    assert not worker.user.has_permission(auth.Permission.PROMOTE_HOTSPOT_CANDIDATE)


def test_public_missing_credential_and_invalid_supplied_credential_are_distinct(local_staff):
    anonymous = auth.resolve_auth_result()
    invalid = auth.resolve_auth_result("Bearer invalid")
    assert anonymous.state is auth.AuthState.ANONYMOUS
    assert anonymous.user is auth.ANONYMOUS_USER
    assert not anonymous.credential_supplied
    assert invalid.state is auth.AuthState.INVALID
    assert invalid.credential_supplied
    assert api.resolve_user(None, None) is auth.ANONYMOUS_USER
    assert _status(lambda: api.resolve_user("Bearer invalid", None)) == 401


def test_revoked_local_token_is_rejected(local_staff):
    with sqlite3.connect(reports.REPORTS_DB_PATH) as connection:
        connection.execute("UPDATE staff_users SET is_active = 0 WHERE staff_id = ?", ("worker-local",))
    assert auth.resolve_auth_result("Bearer worker-secret").state is auth.AuthState.INVALID
    assert _status(lambda: api.require_staff_view("Bearer worker-secret", None)) == 401


@pytest.mark.parametrize("dependency", [
    api.require_staff_view, api.require_staff_image, api.require_candidate_view,
    api.require_candidate_review, api.require_candidate_promotion,
    api.require_operational_gis,
])
def test_protected_dependencies_require_verified_credential(local_staff, dependency):
    assert _status(lambda: dependency(None, None)) == 401
    assert _status(lambda: dependency("Bearer invalid", None)) == 401
    assert dependency("Bearer admin-secret", None).role is auth.Role.ADMIN


def test_browser_supplied_role_and_scope_cannot_widen_identity(local_staff):
    body = api.AskRequest.model_validate({
        "question": "dengue cases", "role": "admin", "scope_zones": "*",
        "jurisdiction": "all",
    })
    assert not hasattr(body, "role") and not hasattr(body, "scope_zones")
    # X-Role and X-Zone are absent from the shared credential-only dependency.
    user = api.resolve_user("Bearer worker-secret", None)
    assert user.role is auth.Role.FIELD_WORKER
    assert user.scope_zones == frozenset({"West"})
    assert _status(lambda: api.require_candidate_promotion("Bearer worker-secret", None)) == 403
    assert api.resolve_user(None, None).role is auth.Role.COMMUNITY


def test_ask_passes_server_identity_to_pipeline(local_staff, monkeypatch):
    seen = []

    def answer(question, language, request_id, user_context):
        seen.append(user_context)
        return {"answer": "ok", "sources": [], "metadata": {"route": "structured"}}

    async def immediate(func, *args):
        return func(*args)

    def run_ask(authorization):
        request = api.AskRequest.model_validate({
            "question": "dengue cases", "role": "admin", "scope_zones": "*",
            "jurisdiction": "all",
        })
        coroutine = api.ask(request, Response(), authorization, None)
        try:
            coroutine.send(None)
        except StopIteration as done:
            return done.value
        raise AssertionError("Unexpected asynchronous suspension")

    monkeypatch.setattr(api, "_answer_with_pipeline", answer)
    monkeypatch.setattr(api, "run_in_threadpool", immediate)
    monkeypatch.setattr(api.request_timing, "write", lambda trace: None)
    assert run_ask(None)["answer"] == "ok"
    assert seen[-1].role is auth.Role.COMMUNITY
    assert run_ask("Bearer worker-secret")["answer"] == "ok"
    assert seen[-1].scope_zones == frozenset({"West"})
    assert _status(lambda: run_ask("Bearer invalid")) == 401
    assert len(seen) == 2


def test_unconfigured_parent_provider_and_outage_fail_closed(local_staff, monkeypatch):
    assert identity_provider.ParentAppAuthProvider().resolve("Bearer opaque", None).state is auth.AuthState.UNAVAILABLE
    verifier = Mock()
    verifier.verify.side_effect = RuntimeError("provider outage")
    monkeypatch.setattr(identity_provider, "_verifier", verifier)
    assert auth.resolve_auth_result("Bearer admin-secret").state is auth.AuthState.UNAVAILABLE
    assert _status(lambda: api.resolve_user("Bearer admin-secret", None)) == 503


def test_expired_parent_identity_is_unauthorized(local_staff, monkeypatch):
    verifier = Mock()
    verifier.verify.return_value = identity_provider.VerifiedIdentity(
        user_id="parent-worker", role=auth.Role.FIELD_WORKER,
        scope_zones=frozenset({"West"}), session_id="parent-session",
        expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
    )
    monkeypatch.setattr(identity_provider, "_verifier", verifier)
    assert auth.resolve_auth_result("Bearer opaque").state is auth.AuthState.EXPIRED
    assert _status(lambda: api.resolve_user("Bearer opaque", None)) == 401
