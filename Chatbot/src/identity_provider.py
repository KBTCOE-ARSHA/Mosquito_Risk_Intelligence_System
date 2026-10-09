"""Server-configured verified identity boundary; no assumed parent wire protocol.

Only trusted startup code installs a verifier. Credentials are opaque inputs;
claims/roles supplied directly by a browser are never a verified identity.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol
from src.auth import ANONYMOUS_USER, ROLE_PERMISSIONS, Role, UserContext


@dataclass(frozen=True)
class IdentityCredentials:
    authorization: str | None = None
    legacy_token: str | None = None


@dataclass(frozen=True)
class VerifiedIdentity:
    user_id: str
    role: Role
    scope_zones: frozenset[str] | None
    session_id: str
    expires_at: datetime
    display_name: str | None = None
    actor_type: str = "human"


class IdentityVerifier(Protocol):
    def verify(self, credentials: IdentityCredentials) -> VerifiedIdentity | None:
        """Verify authenticity, issuer/audience, expiry, revocation and role/scope.

        Return None for invalid credentials. Mapping the parent's actual contract
        belongs in this adapter, not in routes or the language model.
        """
        ...


_verifier: IdentityVerifier | None = None


def configure_identity_verifier(verifier: IdentityVerifier | None) -> None:
    """Trusted startup configuration only; there is no HTTP configuration route."""
    global _verifier
    if verifier is not None and not callable(getattr(verifier, "verify", None)):
        raise TypeError("Identity verifier must implement verify")
    _verifier = verifier


def parent_identity_configured() -> bool:
    return _verifier is not None


def resolve_parent_identity(authorization: str | None, legacy_token: str | None) -> tuple[UserContext, bool]:
    supplied = bool(authorization or legacy_token)
    if not supplied:
        return ANONYMOUS_USER, False
    try:
        identity = _verifier.verify(IdentityCredentials(authorization, legacy_token))
        if not isinstance(identity, VerifiedIdentity):
            return ANONYMOUS_USER, True
        if not isinstance(identity.role, Role):
            return ANONYMOUS_USER, True
        if any(not isinstance(value, str) or not value.strip() or len(value) > 256
               for value in (identity.user_id, identity.session_id)):
            return ANONYMOUS_USER, True
        if identity.actor_type not in {"human", "community", "service"}:
            return ANONYMOUS_USER, True
        scope = identity.scope_zones
        # An unrestricted parent field worker must not arise from a missing scope.
        if scope is None and identity.role is Role.FIELD_WORKER:
            return ANONYMOUS_USER, True
        if scope is not None and (not isinstance(scope, frozenset) or
                any(not isinstance(zone, str) or not zone.strip() for zone in scope)):
            return ANONYMOUS_USER, True
        expiry = identity.expires_at
        if not isinstance(expiry, datetime) or expiry.tzinfo is None or expiry.utcoffset() is None:
            return ANONYMOUS_USER, True
        if expiry <= datetime.now(timezone.utc):
            return ANONYMOUS_USER, True
        return UserContext(
            role=identity.role, user_id=identity.user_id,
            permissions=frozenset(ROLE_PERMISSIONS[identity.role]), authenticated=True,
            display_name=identity.display_name, scope_zones=scope,
            actor_type=identity.actor_type, session_id=identity.session_id,
            expires_at=expiry,
        ), True
    except Exception:
        # Verification outages and malformed identities do not enable local fallback.
        return ANONYMOUS_USER, True
