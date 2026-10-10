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
Its `normalized_records` view exposes known record ID, ward, zone, risk,
numeric metric values, coordinates, observation/update time, publication status
and synthetic flag.
Each record also retains its exact `values` mapping so existing deterministic
answers and ranking stay byte-for-byte compatible. Aggregate rows legitimately
have no record ID or coordinates. The current SQLite schema has `survey_date`
but no update timestamp, publication status or coordinates; those fields remain
unset. No freshness threshold is configured for the demo dataset.

The result also declares a server-assigned data classification. Successful
results default to `UNKNOWN` and are denied by the shared `query_hotspots`
boundary. The SQLite demo adapter explicitly marks its results `PUBLIC`.
Protected results require zone coverage for every returned row or aggregate;
scoped staff are denied when coverage is missing or includes an unauthorized
zone. Citizens cannot receive operational results. This second check is in
addition to the future adapter's own pre-aggregation scope enforcement.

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

## Concepts the pipeline service must supply

This is a conceptual contract, not a proposed request or JSON schema. The
adapter must validate each concept before creating a successful result:

| Concept | Why the chatbot needs it |
| --- | --- |
| Stable hotspot identifier | Evidence identity and duplicate handling for individual records. Aggregates need a defined grouping identity. |
| Location and coordinates, when actually available | Honest spatial claims; no inferred ward centroids or distance rankings. |
| Area, ward and zone identifiers | Deterministic filtering, display and jurisdiction checks. |
| Risk value/category and its definition | Prevents treating a predicted score, observed index and official category as interchangeable. |
| Observation and update timestamps | Distinguishes measurement date from service update and enables an agreed freshness policy. |
| Provenance/source and predicted/reported/verified/published state | Keeps AI prediction, citizen input, human verification, public publication and synthetic demo data distinct. |
| Data classification and access scope | Supports server-side role projection and complete zone coverage for aggregates. |
| Pagination and stable ordering, if results are large | Avoids incomplete ranked answers and ambiguous totals. |
| Explicit empty, stale, unavailable and error outcomes | A successful zero-match query cannot be interpreted as a safe area. |

**REQUIRED FROM PIPELINE TEAM:** actual transport and authentication contract;
request/response schema; canonical IDs and geographic identifiers; risk metric
definitions and units; source and publication authority; public versus staff
field policy; whether aggregates can be scoped before computation; pagination,
ordering and limits; no-results and error semantics; observation/update time
format and freshness threshold; authoritative coordinates and geographic
boundary if proximity is expected. Until these decisions arrive, the HTTP
provider remains unavailable and no external data enters `/ask`.

Every future provider must enforce authorization before records or aggregates are
returned. An aggregate must not include records outside the caller's permitted scope.
Caller identity is server-derived; a location or role in question text never grants access.
The upstream response must be validated into these internal result models; unknown
provenance must not become official. An operational promotion does not imply publication.

Tests exercise both chat paths with injected providers, distinct failure states,
pre-inference failure handling, missing identity, exception masking and SQL parameterization.
