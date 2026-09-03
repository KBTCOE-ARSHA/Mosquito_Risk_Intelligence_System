# ADR 008: Role-Based Access Control (RBAC) Authorization Model (Phase 7D)

## Status

Accepted

## Context

The Mosquito RAG Nashik system serves multiple stakeholder categories — citizens seeking
vector control guidance, field workers managing surveillance operations, and administrators
overseeing the system — through a single chatbot application.

Before Phase 7D, the only authorization mechanism was a single shared `REPORTS_ADMIN_TOKEN`
environment variable guarding citizen-report staff operations (`GET /reports`,
`PATCH /reports/{id}`, `GET /reports/{id}/image`, `GET /reports/{id}/events`). All other
endpoints — including the RAG pipeline (`POST /ask`), surveillance data (`GET /hotspots`),
and the GIS visualization — were fully public with no access control.

This meant:
- Any anonymous caller could query the full surveillance database via `/ask` or `/hotspots`.
- The same shared token was used by all staff, with no role distinction between a field
  worker conducting inspections and an administrator managing the system.
- The `verified_by` field recorded `"reports_admin_token"` — a role, not an identity.
- The frontend had no concept of authentication; hiding UI elements was the only
  differentiation, which is not a security boundary.

Phase 7C (`src/provenance.py`, ADR 006) established the provenance model with `SourceType`
and `VerificationStatus` enums. Phase 7D (ADR 007) added the verification state machine
with audit trail. This ADR introduces the authorization layer that determines *who* can
perform *which actions* on *what data*.

## Decision

### 1. Role / Permission / DataClassification model

Introduce `src/auth.py` with three orthogonal enums:

- **`Role`**: `COMMUNITY`, `FIELD_WORKER`, `ADMIN` — organizational roles, not capabilities.
- **`Permission`**: 12 granular capabilities (e.g. `ASK_PUBLIC`, `VIEW_REPORTS`,
  `VERIFY_REPORTS`, `MANAGE_REPORTS`, `VIEW_SENSITIVE_DATA`).
- **`DataClassification`**: `PUBLIC`, `OPERATIONAL`, `SENSITIVE`, `AUTHORITATIVE` — data
  sensitivity levels orthogonal to `SourceType` (from `src/provenance.py`).

Each role grants a set of permissions. Each data classification requires a minimum role
level. These are configured as static Python dictionaries (`ROLE_PERMISSIONS`,
`ROLE_MAX_CLASSIFICATION`), not database tables.

### 2. UserContext

A frozen dataclass (`UserContext`) is created once per request and threaded through
endpoint handlers:

```python
@dataclass(frozen=True)
class UserContext:
    role: Role
    user_id: str
    permissions: frozenset[Permission]
    authenticated: bool
```

`user.require_permission(Permission.VIEW_REPORTS)` raises `PermissionDeniedError` if the
permission is not held. `user.can_access_classification(DataClassification.SENSITIVE)`
checks data-level access.

### 3. Token-based authentication (local prototype)

Resolution is a FastAPI dependency (`resolve_user`) that extracts the caller's identity
from bearer tokens in the `Authorization` header (or the legacy `X-Reports-Admin-Token`
header for backward compatibility). Three configured environment variables:

- `ADMIN_TOKEN` (or `REPORTS_ADMIN_TOKEN`) → `Role.ADMIN`
- `FIELD_WORKER_TOKEN` → `Role.FIELD_WORKER`
- (missing/invalid) → `Role.COMMUNITY` (anonymous)

All token comparisons use `secrets.compare_digest()` (constant-time). Invalid tokens
default to anonymous — endpoint handlers then enforce permissions.

### 4. Server-side enforcement

All staff-protected operational endpoints (report viewing, verification, event logs, image retrieval,
candidate creation, candidate review, and operational GIS) receive `user: UserContext = Depends(resolve_user)`
and call `user.require_permission(...)` before accessing data. Public citizen endpoints (`POST /ask`,
`POST /reports`, public synthetic `/hotspots`, `/ui`, `/health/*`) intentionally operate without authentication.
This is the authorization boundary — not the frontend, not the LLM, not UI element visibility.

### 5. RAG retrieval security boundary (designed, not implemented)

The current RAG corpus (4 WHO/NVBDCP public documents) contains no access-controlled
content. No retrieval filter is implemented. The design is documented for future use:

When NMC provides classified documents, they would be tagged with
`DataClassification.OPERATIONAL` or `SENSITIVE` at ingestion time. The retrieval layer
would accept a `metadata_filter` parameter derived from `user.can_access_classification()`,
ensuring unauthorized documents are excluded from the retrieval candidate pool — not
redacted after generation.

The LLM is **never** the authorization mechanism.

## Consequences

### Positive

- Server-side RBAC enforcement on all protected operational endpoints while preserving open access for citizen intake and guidance.
- Clean separation of Role (who), Permission (what), and DataClassification (which data).
- Backward compatible: the legacy `X-Reports-Admin-Token` header still works, mapped to
  `Role.ADMIN`.
- Future-proof: when NMC provides an identity system, only `resolve_user()` changes.

### Limitations (explicitly documented)

- Token-based auth is **not production-grade**: shared tokens, no rotation, no per-user
  identity, no session management, no MFA.
- `user_id` records the token identifier (`"admin_token"`, `"field_worker_token"`,
  `"anonymous"`), not a real person's identity.
- No per-ward jurisdictional scoping for field workers (designed but not implemented).
- No document-level retrieval filtering (no classified documents exist).

### Database

- No schema changes. Authorization is code-level, not data-level.

### API

- All endpoints now accept `Authorization: Bearer <token>` header.
- Unauthenticated callers default to COMMUNITY role with limited permissions.
- `GET /reports`, `PATCH /reports/{id}`, `GET /reports/{id}/image`,
  `GET /reports/{id}/events` now require `VIEW_REPORTS` or `VERIFY_REPORTS` permission
  (previously: `REPORTS_ADMIN_TOKEN`).

## Alternatives considered

- **OAuth 2.0 / OIDC provider (Keycloak/Auth0)**: Rejected — overkill for a local
  prototype with no existing identity infrastructure. The RBAC model is compatible with
  OIDC claims if/when an identity provider is introduced.
- **Database-stored roles/users**: Rejected — premature; the three-role model can be
  fully expressed in code. A user management database is warranted only when real NMC
  identity integration occurs.
- **LLM-based access control**: Rejected — explicitly prohibited. The LLM cannot be
  trusted to enforce authorization; it may leak information in its reasoning chain.

## Revisit

- When NMC provides an identity system (AD/LDAP/OIDC), replace `resolve_user()` token
  resolution with claims-based identity extraction.
- When NMC provides classified documents, implement metadata-filter-based retrieval
  scoping using `DataClassification`.
- When per-ward jurisdictional scoping is needed for field workers, extend `UserContext`
  with `assigned_wards: Optional[Set[int]]` and filter structured queries accordingly.
