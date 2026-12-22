"""
Role-Based Access Control (RBAC) for Mosquito RAG Nashik (Phase 7D).

Provides three orthogonal concepts:

    Role               — the user's organizational role (community / field_worker / admin)
    Permission         — a specific capability granted to one or more roles
    DataClassification — the sensitivity level of a data asset

Together they answer: "Given *who* this user is, *what* can they do, and *which data*
may they access?"

Authentication mechanism
~~~~~~~~~~~~~~~~~~~~~~~~
``AuthProvider`` resolves request credentials into a normalized ``AuthResult`` and
``UserContext``. The active local adapter looks up hashed prototype staff tokens in
the staff store. A configured trusted parent verifier replaces that adapter for
identity resolution; its transport and verification contract remain external.
Missing credentials on public routes produce an anonymous community context.
Supplied invalid or expired credentials are separate failure states and never
silently become anonymous at the API boundary. The legacy
``X-Reports-Admin-Token`` header remains accepted for prototype compatibility.

Design invariants
~~~~~~~~~~~~~~~~~
1.  Authorization is **server-side only**.  Frontend UI changes are convenience; the API
    rejects unauthorized requests regardless of what the client shows.
2.  The LLM is **never** the authorization mechanism.  Role-based filtering (when
    applicable) occurs at the data/retrieval layer, not as a post-generation redaction.
3.  ``DataClassification`` is orthogonal to ``SourceType`` (from ``src/provenance.py``).
    A ``SourceType.SYNTHETIC_DEMO`` asset is ``DataClassification.PUBLIC`` because it is
    demo data; a future ``SourceType.AUTHORITATIVE_NMC`` asset could be ``OPERATIONAL``
    or ``SENSITIVE`` depending on NMC policy — the classification is assigned, not derived.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import secrets
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, FrozenSet, Optional, Protocol, Set, Union

from dotenv import load_dotenv
from pathlib import Path

# Load project .env so token env-vars are available.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")

logger = logging.getLogger(__name__)


# ── Roles ─────────────────────────────────────────────────────────────────────

class Role(Enum):
    """Organizational role.  COMMUNITY is the default for unauthenticated callers."""

    COMMUNITY = "community"
    FIELD_WORKER = "field_worker"
    ADMIN = "admin"


# ── Permissions ───────────────────────────────────────────────────────────────

class Permission(Enum):
    """Granular capability.  Roles grant sets of permissions."""

    # ── Public capabilities ──
    ASK_PUBLIC = "ask_public"
    SUBMIT_REPORT = "submit_report"
    VIEW_OWN_REPORTS = "view_own_reports"
    VIEW_PUBLIC_GIS = "view_public_gis"

    # ── Operational capabilities ──
    VIEW_REPORTS = "view_reports"
    VIEW_REPORT_IMAGES = "view_report_images"
    VERIFY_REPORTS = "verify_reports"
    VIEW_OPERATIONAL_GIS = "view_operational_gis"
    ASK_OPERATIONAL = "ask_operational"
    VIEW_HOTSPOT_CANDIDATES = "view_hotspot_candidates"
    CREATE_HOTSPOT_CANDIDATE = "create_hotspot_candidate"

    # ── Admin capabilities ──
    REVIEW_HOTSPOT_CANDIDATE = "review_hotspot_candidate"
    PROMOTE_HOTSPOT_CANDIDATE = "promote_hotspot_candidate"
    MANAGE_REPORTS = "manage_reports"
    VIEW_SENSITIVE_DATA = "view_sensitive_data"
    MANAGE_USERS = "manage_users"


# ── Data Classification ──────────────────────────────────────────────────────

class DataClassification(Enum):
    """Sensitivity level of a data asset."""

    PUBLIC = "public"
    OPERATIONAL = "operational"
    SENSITIVE = "sensitive"
    AUTHORITATIVE = "authoritative"
    UNKNOWN = "unknown"


# ── Role -> Permissions mapping ───────────────────────────────────────────────

_COMMUNITY_PERMISSIONS: Set[Permission] = {
    Permission.ASK_PUBLIC,
    Permission.SUBMIT_REPORT,
    Permission.VIEW_OWN_REPORTS,
    Permission.VIEW_PUBLIC_GIS,
}

_FIELD_WORKER_PERMISSIONS: Set[Permission] = _COMMUNITY_PERMISSIONS | {
    Permission.ASK_OPERATIONAL,
    Permission.VIEW_REPORTS,
    Permission.VIEW_REPORT_IMAGES,
    Permission.VERIFY_REPORTS,
    Permission.VIEW_OPERATIONAL_GIS,
    Permission.VIEW_HOTSPOT_CANDIDATES,
    Permission.CREATE_HOTSPOT_CANDIDATE,
}

_ADMIN_PERMISSIONS: Set[Permission] = _FIELD_WORKER_PERMISSIONS | {
    Permission.REVIEW_HOTSPOT_CANDIDATE,
    Permission.PROMOTE_HOTSPOT_CANDIDATE,
    Permission.MANAGE_REPORTS,
    Permission.VIEW_SENSITIVE_DATA,
    Permission.MANAGE_USERS,
}

ROLE_PERMISSIONS: Dict[Role, Set[Permission]] = {
    Role.COMMUNITY: _COMMUNITY_PERMISSIONS,
    Role.FIELD_WORKER: _FIELD_WORKER_PERMISSIONS,
    Role.ADMIN: _ADMIN_PERMISSIONS,
}


# ── Role -> max data-classification access ────────────────────────────────────

ROLE_MAX_CLASSIFICATION: Dict[Role, Set[DataClassification]] = {
    Role.COMMUNITY: {DataClassification.PUBLIC},
    Role.FIELD_WORKER: {DataClassification.PUBLIC, DataClassification.OPERATIONAL},
    Role.ADMIN: {
        DataClassification.PUBLIC,
        DataClassification.OPERATIONAL,
        DataClassification.SENSITIVE,
        DataClassification.AUTHORITATIVE,
    },
}


# ── UserContext ───────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class UserContext:
    """
    Immutable snapshot of the authenticated caller.

    Created once per request by ``resolve_user()`` and threaded through
    endpoint handlers and downstream services.

    Phase 7G adds ``display_name`` (human-readable identity for audit display)
    and ``scope_zones`` (jurisdiction filter — ``None`` means unrestricted).
    """

    role: Role
    user_id: str
    permissions: frozenset[Permission] = field(default_factory=frozenset)
    authenticated: bool = False
    display_name: Optional[str] = None
    scope_zones: Optional[FrozenSet[str]] = None
    actor_type: str = "human"
    session_id: Optional[str] = None
    expires_at: Optional[datetime] = None

    def has_permission(self, permission: Permission) -> bool:
        """Check whether this user holds *permission*."""
        return permission in self.permissions

    def require_permission(self, permission: Permission) -> None:
        """Raise ``PermissionDeniedError`` if *permission* is not held."""
        if not self.has_permission(permission):
            raise PermissionDeniedError(
                f"Role '{self.role.value}' does not have permission '{permission.value}'."
            )

    def can_access_classification(self, classification: DataClassification) -> bool:
        """Check whether this user may access data at *classification* level."""
        return classification in ROLE_MAX_CLASSIFICATION.get(self.role, set())

    def is_in_scope(self, zone: Optional[str]) -> bool:
        """Check whether the user may access an object in *zone*.

        Rules:
        - ``scope_zones is None`` → unrestricted (admin default) → True
        - ``zone is None`` → unassigned object → False for a restricted scope
        - otherwise → ``zone in scope_zones``
        """
        if self.scope_zones is None:
            return True
        if zone is None:
            return False
        try:
            return zone in self.scope_zones
        except (TypeError, AttributeError):
            return False


class PermissionDeniedError(Exception):
    """Raised when a user lacks the required permission."""


# ── Anonymous (unauthenticated) default ───────────────────────────────────────

ANONYMOUS_USER = UserContext(
    role=Role.COMMUNITY,
    user_id="anonymous",
    permissions=frozenset(ROLE_PERMISSIONS[Role.COMMUNITY]),
    authenticated=False,
    actor_type="community",
)


class AuthState(str, Enum):
    ANONYMOUS = "anonymous"
    AUTHENTICATED = "authenticated"
    INVALID = "invalid"
    EXPIRED = "expired"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class AuthResult:
    user: UserContext
    state: AuthState
    credential_supplied: bool


class AuthProvider(Protocol):
    """Resolve request credentials into a server-derived identity state."""

    def resolve(
        self, authorization: Optional[str], legacy_token: Optional[str],
        db_path: Optional[Path | str] = None,
    ) -> AuthResult:
        ...


# ── Staff identity database initialization & resolution (Phase 7G) ────────────

def _get_reports_db_path(db_path: Optional[Path | str] = None) -> Path:
    if db_path is not None:
        return Path(db_path)
    from src import reports
    return reports.REPORTS_DB_PATH


def hash_token(token: str) -> str:
    """Return the SHA-256 hex digest of a bearer token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


_SQLITE_TIMEOUT = 30.0


def _connect_staff_db(db_path: Path | str) -> sqlite3.Connection:
    return sqlite3.connect(db_path, timeout=_SQLITE_TIMEOUT)


def init_staff_db(db_path: Optional[Path | str] = None) -> None:
    """Ensure the staff_users table exists in reports.db (idempotent)."""
    target_path = _get_reports_db_path(db_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if target_path.is_file():
        with _connect_staff_db(target_path) as conn:
            has_staff = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'staff_users'"
            ).fetchone()
            if has_staff is not None:
                return
    with _connect_staff_db(target_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS staff_users (
                staff_id       TEXT PRIMARY KEY,
                name           TEXT NOT NULL,
                role           TEXT NOT NULL CHECK(role IN ('field_worker', 'admin')),
                token_hash     TEXT NOT NULL UNIQUE,
                scope_zones    TEXT,
                is_active      INTEGER NOT NULL DEFAULT 1,
                created_at     TEXT NOT NULL,
                created_by     TEXT NOT NULL,
                revoked_at     TEXT,
                revoked_by     TEXT
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_staff_users_token_hash "
            "ON staff_users(token_hash)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_staff_users_active "
            "ON staff_users(is_active, role)"
        )


def is_staff_configured(db_path: Optional[Path | str] = None) -> bool:
    """Return True if at least one active staff user is provisioned in the database."""
    from src.identity_provider import parent_identity_configured
    if parent_identity_configured():
        return True
    target_path = _get_reports_db_path(db_path)
    if not target_path.is_file():
        return False
    try:
        with _connect_staff_db(target_path) as conn:
            row = conn.execute(
                "SELECT 1 FROM staff_users WHERE is_active = 1 LIMIT 1"
            ).fetchone()
            return row is not None
    except sqlite3.Error:
        return False


def create_staff_user(
    staff_id: str,
    name: str,
    role: Role | str,
    token: str,
    scope_zones: Optional[Union[list[str], set[str], FrozenSet[str]]] = None,
    is_active: bool = True,
    created_by: str = "system",
    db_path: Optional[Path | str] = None,
) -> Dict[str, Any]:
    """Helper to provision a staff user with hashed token in reports.db."""
    init_staff_db(db_path)
    target_path = _get_reports_db_path(db_path)
    role_str = role.value if isinstance(role, Role) else str(role)
    scope_json = json.dumps(sorted(list(scope_zones))) if scope_zones is not None else None
    token_h = hash_token(token)
    now = datetime.now(timezone.utc).isoformat()
    with _connect_staff_db(target_path) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO staff_users (
                staff_id, name, role, token_hash, scope_zones,
                is_active, created_at, created_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (staff_id, name, role_str, token_h, scope_json, 1 if is_active else 0, now, created_by),
        )
    return {
        "staff_id": staff_id,
        "name": name,
        "role": role_str,
        "token": token,
        "scope_zones": scope_zones,
    }


# Legacy header name — still accepted alongside ``Authorization: Bearer``.
LEGACY_STAFF_HEADER = "X-Reports-Admin-Token"


# ── Token -> UserContext resolution ───────────────────────────────────────────

def _resolve_from_token(token: str, db_path: Optional[Path | str] = None) -> Optional[UserContext]:
    """Look up active individual staff identity by SHA-256 token hash."""
    target_path = _get_reports_db_path(db_path)
    if not target_path.is_file():
        return None

    tok_hash = hash_token(token)
    try:
        with _connect_staff_db(target_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT staff_id, name, role, scope_zones FROM staff_users "
                "WHERE token_hash = ? AND is_active = 1",
                (tok_hash,),
            ).fetchone()
            if not row:
                return None

            role = Role(row["role"])
            raw_scope = row["scope_zones"]
            scope_zones: Optional[FrozenSet[str]] = None
            if raw_scope:
                try:
                    scope_zones = frozenset(json.loads(raw_scope))
                except (json.JSONDecodeError, TypeError):
                    logger.warning("Corrupt scope_zones JSON for staff %s", row["staff_id"])
                    scope_zones = frozenset()

            return UserContext(
                role=role,
                user_id=row["staff_id"],
                permissions=frozenset(ROLE_PERMISSIONS[role]),
                authenticated=True,
                display_name=row["name"],
                scope_zones=scope_zones,
                actor_type="human",
            )
    except sqlite3.Error as exc:
        logger.warning("Failed to query staff_users table: %s", exc)
        return None


class LocalTokenAuthProvider:
    """Active prototype adapter: hashed-token lookup in the existing staff store."""

    def resolve(
        self, authorization: Optional[str], legacy_token: Optional[str],
        db_path: Optional[Path | str] = None,
    ) -> AuthResult:
        supplied = bool(authorization or legacy_token)
        if not supplied:
            return AuthResult(ANONYMOUS_USER, AuthState.ANONYMOUS, False)

        # Preserve the existing bearer-first, legacy-header-second lookup.
        if authorization:
            token = authorization[7:] if authorization.lower().startswith("bearer ") else authorization
            token = token.strip()
            if token:
                user = _resolve_from_token(token, db_path=db_path)
                if user is not None:
                    return AuthResult(user, AuthState.AUTHENTICATED, True)
            logger.warning("Unrecognized or revoked bearer token presented")

        if legacy_token:
            token = legacy_token.strip()
            if token:
                user = _resolve_from_token(token, db_path=db_path)
                if user is not None:
                    return AuthResult(user, AuthState.AUTHENTICATED, True)
            logger.warning("Unrecognized or revoked legacy token presented")

        return AuthResult(ANONYMOUS_USER, AuthState.INVALID, True)


_local_auth_provider: AuthProvider = LocalTokenAuthProvider()


def resolve_auth_result(
    authorization: Optional[str] = None,
    legacy_token: Optional[str] = None,
    db_path: Optional[Path | str] = None,
) -> AuthResult:
    """Select the configured server-side provider; never use browser role/scope."""
    from src.identity_provider import ParentAppAuthProvider, parent_identity_configured
    provider: AuthProvider = ParentAppAuthProvider() if parent_identity_configured() else _local_auth_provider
    return provider.resolve(authorization, legacy_token, db_path)


def resolve_user_from_headers(
    authorization: Optional[str] = None,
    legacy_token: Optional[str] = None,
    db_path: Optional[Path | str] = None,
) -> tuple[UserContext, bool]:
    """Backward-compatible tuple view of the server-derived auth result."""
    result = resolve_auth_result(authorization, legacy_token, db_path)
    return result.user, result.credential_supplied
