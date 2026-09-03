# ADR 010: Individual Staff Identity & Scope Authorization (Phase 7G)

## Status

Accepted

## Context

ADR 008 (Phase 7D) introduced RBAC with `Role`, `Permission`, `DataClassification`, and `UserContext`. Authentication resolves from shared bearer tokens configured via environment variables (`ADMIN_TOKEN`, `FIELD_WORKER_TOKEN`). ADR 009 (Phase 7F.1) added the hotspot candidate workflow with constrained audit trails.

The Phase 7F.1 audit identified two gaps preventing production readiness:

1. **Shared staff tokens provide no individual identity.** All field workers share one token; `verified_by` records `"field_worker_token"`, not the person who verified. Tokens cannot be individually revoked — revoking affects all staff of that role. There is no accountability trail.

2. **No operational object/jurisdiction scope.** Every authenticated field worker can view, verify, and create candidates for all reports across all zones. A field worker assigned to Ward 12 (West zone) can access reports from Ward 45 (East zone).

## Decision

### 1. `staff_users` table in `reports.db`

Add an individual staff identity table to the existing `reports.db` file:

```sql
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
);
```

Key properties:
- **No raw token storage.** Only `SHA-256(token)` is persisted in `token_hash`.
- **Immediate revocation.** Setting `is_active = 0` rejects the token on the next request.
- **Scope via `scope_zones`.** A JSON array of zone strings (e.g. `["West", "Central"]`) or `NULL` for unrestricted access.
- **Stored in `reports.db`** alongside the data it governs. No new database file.

### 2. Extended `UserContext`

Add two fields to the existing frozen dataclass:

```python
@dataclass(frozen=True)
class UserContext:
    role: Role
    user_id: str                                    # now 'staff_<id>' or 'anonymous'
    permissions: frozenset[Permission]
    authenticated: bool = False
    display_name: Optional[str] = None              # NEW
    scope_zones: Optional[frozenset[str]] = None    # NEW — None = unrestricted
```

Add `is_in_scope(self, zone: Optional[str]) -> bool` method:
- `scope_zones is None` → unrestricted → `True`
- `zone is None` → unassigned object → `True` (fail-open for unzoned data)
- otherwise → `zone in scope_zones`

### 3. Token resolution

Replace environment-variable token comparison with hashed database lookup:

```
incoming token → SHA-256(token) → SELECT FROM staff_users WHERE token_hash = ? AND is_active = 1
  → found: UserContext with individual identity and scope
  → not found: ANONYMOUS_USER
```

### 4. Offline provisioning CLI (`src/staff_cli.py`)

A CLI tool (not a web endpoint) for:
- **bootstrap**: Create first admin from `ADMIN_TOKEN` env var.
- **create**: Generate `secrets.token_urlsafe(32)` bearer token, store `SHA-256(token)`, print token once.
- **revoke**: Set `is_active = 0` with `revoked_at` and `revoked_by`.
- **rotate**: Revoke + create with new token for same staff_id.
- **list**: Print active staff (no tokens).

### 5. Scope enforcement

All staff-protected report and candidate endpoints check `is_in_scope(user, detected_zone)`. Out-of-scope objects return 404 (not 403) to prevent information leakage. Scope on candidates is inherited from the source report's `detected_zone` — no zone column is added to `operations.db`.

Unassigned reports (`detected_zone IS NULL`) are visible to all staff.

### 6. Audit accountability

`actor_id` in `report_events` and `candidate_events` now records the individual `staff_id` (e.g. `"staff_a1b2c3d4e5f6"`). Historical rows with role-level identifiers (`"reports_admin_token"`, `"field_worker_token"`) remain unchanged — they are truthful records of the shared-token era.

## Consequences

### Positive

- Every verification, candidate creation, and review decision is attributed to an individual.
- Tokens are individually revocable with immediate effect.
- Field workers are scoped to their assigned zones.
- No change to `hotspots.db`, public endpoints, RAG pipeline, or retrieval.
- Backward compatible: historical audit records remain truthful.

### Limitations

- Still token-based, not OIDC/LDAP — but now individual and revocable.
- Zone assignment on reports is opt-in (nullable `detected_zone`). Full zone inference from GPS → NMC ward boundaries requires GIS data that does not exist.
- No session management, MFA, or refresh tokens.
- Requires a one-time `bootstrap` CLI step after upgrade.

### Database

- `reports.db`: additive `staff_users` table. No existing tables altered.
- `operations.db`: no change.
- `hotspots.db`: no change.

### API

- No new endpoints. Existing endpoints gain scope enforcement.
- Shared environment-variable tokens (`ADMIN_TOKEN`, `FIELD_WORKER_TOKEN`) are no longer used at runtime. `ADMIN_TOKEN` is consumed only by the bootstrap CLI.

## Alternatives considered

- **Keep shared tokens with per-request logging.** Rejected: provides no revocation granularity and cannot distinguish individuals in audit trails.
- **Add a full user management API.** Rejected: premature; offline CLI is sufficient for the current prototype scale and avoids authentication bootstrapping problems.
- **Store users in a separate `identity.db`.** Rejected: adds a third database file; `staff_users` governs report/candidate access and belongs alongside that data.
- **JWT with rotation.** Rejected: adds complexity (signing keys, expiry, refresh) without a corresponding benefit at prototype scale.

## Explicit non-goals

- No OIDC/LDAP/Active Directory integration.
- No citizen identity or report ownership (IDOR).
- No RAG retrieval filtering by classification.
- No UI/dashboard/map/GIS changes.
- No changes to `hotspots.db`.
- No automatic zone inference from GPS coordinates.
- No session management, MFA, or refresh tokens.
- No NMC integration.

## Revisit

- When NMC provides an identity system, replace the `staff_users` table and CLI with claims-based identity from OIDC/LDAP.
- When NMC ward boundary GIS data is available, implement automatic zone assignment from GPS coordinates.
- When the system scales beyond a single instance, consider migrating from SQLite to a shared identity store.
