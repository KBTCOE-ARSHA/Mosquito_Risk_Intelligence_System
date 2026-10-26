# Parent ARSHA authentication integration boundary

## Current implementation

`src.auth.AuthProvider.resolve` converts request credentials to an `AuthResult`
(`anonymous`, `authenticated`, `invalid`, `expired`, or `unavailable`) and a
server-derived `UserContext`. `resolve_auth_result` selects the local prototype
provider by default. If trusted startup code configures an `IdentityVerifier`, it
selects `ParentAppAuthProvider` instead; a parent verifier failure never falls back
to local tokens. No parent verifier or wire protocol is bundled with the chatbot.

The local provider preserves bearer-first and legacy
`X-Reports-Admin-Token` lookup against SHA-256 hashes in the existing staff store.
Active users retain their role, permissions, and `scope_zones`; inactive/revoked or
unknown local tokens are invalid. Local tokens have no independent expiry and local
logout removes the browser's token rather than revoking it in the store.

`src.api._request_identity` is the HTTP boundary. Public `/ask` and
`/auth/session` allow a missing credential as anonymous community context. A
supplied invalid or expired credential returns 401; a provider outage returns
503. Protected staff routes require an authenticated identity (401 when missing)
and retain permission and object-scope enforcement (403 or non-enumerating 404
where applicable). Existing report submission remains public. Authentication
does not grant permission by itself.

## Verified identity delivered by a future parent adapter

The parent adapter must verify the credential or session before returning
`VerifiedIdentity`. The current normalized fields are stable `user_id`, trusted
`Role`, trusted `scope_zones` (required for field workers), `session_id`, timezone
aware `expires_at`, optional `display_name`, and `actor_type`. `AuthResult` carries
the authenticated/anonymous/invalid/expired/unavailable state. The adapter must
check session validity and revocation before returning an identity. A revoked
session must return no identity; an outage must raise so the provider returns
`unavailable`. `issuer/source` and authentication time are required concepts for
the parent integration design, but no source identifier or auth-time field is
currently needed by chatbot authorization. Their trusted representation and audit
use are **REQUIRED FROM PARENT APP TEAM** before implementation.

`IdentityCredentials` currently carries opaque Authorization and legacy-header
values. This does not prescribe a parent token format. `configure_identity_verifier`
is callable only from trusted server startup code and has no HTTP route. The
browser cannot install a verifier or supply a `VerifiedIdentity`.

## Ownership and browser behavior

The parent ARSHA app must provide a verified stable identity, trusted role and
jurisdiction, expiry/session validity, and logout/revocation behavior. It also
owns the transport, credential issuance, cryptographic verification, issuer and
audience rules, and failure semantics. **REQUIRED FROM PARENT APP TEAM:** exact
transport mechanism, signing/verification details, issuer/source, authentication
time availability, session/revocation lookup and latency expectations, role and
zone mapping, and how the chatbot learns that a parent session has ended. No JWT
claim names, cookie names, SSO protocol, OAuth provider, endpoint, or user IDs are
assumed here.

The chatbot owns role-to-permission mapping, staff permission checks, jurisdiction
enforcement, RAG evidence filtering before inference, HotspotProvider filtering,
report/image/candidate/GIS/promotion workflow authorization, and fail-closed
responses. Downstream business logic consumes `UserContext` regardless of which
provider produced it.

Today the standalone chat UI keeps a prototype staff token in `sessionStorage`,
sends it in `Authorization: Bearer`, and checks `/auth/session` before treating it
as staff. It clears the token and resets conversation context on local logout or
invalid session, including stale response guards. A display role in `localStorage`
is UI state only. The dashboard has its own token/session UI. The future parent
app may replace those browser login flows after its contract is agreed; no
chatbot business logic should change. Browser body, query, and headers such as
`role=admin`, `scope_zones=*`, `jurisdiction=all`, `X-Role`, or `X-Zone` are never
trusted as identity or jurisdiction.

## Current coupling and route path

`src.auth` owns local token parsing, hashing, store lookup and `UserContext`.
`src.identity_provider` owns the optional trusted verifier adapter. `src.api`
extracts credentials and resolves identity once for `/ask`, `/auth/session`, and
staff dependencies. Reports, protected images, candidates, operational GIS,
promotion, and admin operations use the shared staff permission dependency plus
their existing resource checks. RAG and HotspotProvider receive the resulting
server-derived context. Public GIS still uses its existing fail-closed data
boundary. No browser role or scope value reaches provider selection.
