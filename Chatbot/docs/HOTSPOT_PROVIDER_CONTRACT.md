# Hotspot provider integration boundary

The chatbot's STRUCTURED_SQL and HYBRID_RAG_SQL capabilities obtain records through
HotspotProvider.query(HotspotQuery, user=verified_context). Capability names remain
stable for existing API consumers. A provider is configured by server code only.
The browser cannot select providers, supply SQL, or assign role/jurisdiction.

## Active implementation

SQLiteHotspotProvider is the active demo adapter. It owns deterministic intent-to-SQL
mapping, semantic validation and parameter-bound read-only execution using the existing
StructuredDataEngine. All current SQLite surveillance remains public synthetic/demo.
Operational reports, candidates and staff GIS are separate and are not read here.

HotspotQuery carries the existing normalized query and original question. This is an
internal Python contract, not a proposed upstream HTTP schema. No model plans requests.
HotspotResult carries normalized records, provenance, source identity and optional
observation time; SQL is optional internal diagnostic information specific to SQLite.

## Outcomes

- success: non-empty authorized records; deterministic fact/provenance protection applies.
- empty: no matching records; not proof that an area has no risk.
- stale: current conditions cannot be established; records are withheld from inference.
- unavailable: provider is unconfigured or unavailable; never replaced by invented data.
- error: normalized failure; exception details/credentials are not sent to users/models.
- unsupported_scope / invalid_request / auth_denied: explicit limitations, not success.

The HTTPHotspotProvider is deliberately unconfigured and performs no network access.
It reports unavailable until an actual implementation can be written against the
external team's agreed contract. No URLs, JWT claims, API keys or payloads are assumed.

## Required external-team decisions (BLOCKED)

Supply the real endpoint and request/response schemas; authentication and credential
rotation mechanism; verified caller delegation and jurisdiction enforcement; publication
rules and public/staff field projections; stable IDs and risk definitions; observation
and update timestamps, freshness policy; pagination, supported filters, rate limits,
timeouts and error semantics. Supply authoritative coordinates and an NMC boundary
before any real proximity/geofencing integration.

Every future provider must enforce authorization before records or aggregates are
returned. An aggregate must not include records outside the caller's permitted scope.
Caller identity is server-derived; a location or role in question text never grants access.
The upstream response must be validated into these internal result models; unknown
provenance must not become official. An operational promotion does not imply publication.

Tests exercise both chat paths with injected providers, distinct failure states,
pre-inference failure handling, missing identity, exception masking and SQL parameterization.
