"""Server-side identity adapter contract; no assumed SSO/JWT wire format."""
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
import pytest
from src import auth, identity_provider


def identity(**changes):
    fields = dict(user_id="parent-worker", role=auth.Role.FIELD_WORKER,
        scope_zones=frozenset({"West"}), session_id="verified-parent-session",
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5))
    fields.update(changes)
    return identity_provider.VerifiedIdentity(**fields)


@pytest.fixture
def verifier(monkeypatch):
    v = Mock()
    v.verify.return_value = identity()
    monkeypatch.setattr(identity_provider, "_verifier", v)
    return v


def test_parent_verified_identity_reaches_existing_rbac(verifier):
    user, supplied = auth.resolve_user_from_headers("Bearer opaque-credential")
    assert supplied and user.authenticated
    assert user.role is auth.Role.FIELD_WORKER
    assert user.user_id == "parent-worker"
    assert user.scope_zones == frozenset({"West"})
    assert user.is_in_scope("West") and not user.is_in_scope("East")
    assert not user.has_permission(auth.Permission.MANAGE_USERS)
    assert user.session_id == "verified-parent-session"


def test_expired_parent_identity_fails_closed(verifier):
    verifier.verify.return_value = identity(expires_at=datetime.now(timezone.utc)-timedelta(seconds=1))
    assert auth.resolve_user_from_headers("Bearer expired") == (auth.ANONYMOUS_USER, True)


def test_verifier_failure_never_falls_back_to_local_tokens(verifier, monkeypatch):
    verifier.verify.side_effect = RuntimeError("secret")
    local = Mock()
    monkeypatch.setattr(auth, "_resolve_from_token", local)
    assert auth.resolve_user_from_headers("Bearer local-token") == (auth.ANONYMOUS_USER, True)
    local.assert_not_called()


def test_anonymous_works_without_parent_verification(verifier):
    assert auth.resolve_user_from_headers() == (auth.ANONYMOUS_USER, False)
    verifier.verify.assert_not_called()


@pytest.mark.parametrize("changes", [dict(role="admin"), dict(session_id=""), dict(user_id=""),
    dict(scope_zones=None), dict(scope_zones="West"), dict(expires_at=datetime.now())])
def test_invalid_canonical_identity_is_denied(verifier, changes):
    verifier.verify.return_value = identity(**changes)
    assert auth.resolve_user_from_headers("Bearer bad") == (auth.ANONYMOUS_USER, True)


def test_parent_staff_session_works_without_local_provisioning(verifier, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from src.api import app
    monkeypatch.setattr("src.reports.REPORTS_DB_PATH", tmp_path/"missing.db")
    with TestClient(app) as client:
        response = client.get("/auth/session", headers={"Authorization":"Bearer opaque"})
        assert response.status_code == 200
        assert response.json()["role"] == "field_worker"
        assert client.get("/reports", headers={"X-Role":"admin"}).status_code == 401


def test_service_identity_cannot_impersonate_human(verifier):
    verifier.verify.return_value = identity(actor_type="service")
    user, _ = auth.resolve_user_from_headers("Bearer opaque")
    assert user.actor_type == "service"
