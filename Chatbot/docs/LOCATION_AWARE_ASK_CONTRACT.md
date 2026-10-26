# Location-aware `/ask` contract

## Request and lifecycle

`POST /ask` still accepts question-only clients. For a proximity question, a client may add:

```json
{
  "question": "Show demo mosquito risks near me",
  "conversation_id": "optional opaque server-issued ID",
  "location": {"latitude": 19.99, "longitude": 73.79, "radius_km": 5}
}
```

`location` is optional. Latitude and longitude are finite WGS84 numbers in the global ranges `[-90,90]` and `[-180,180]`. `radius_km` is optional, greater than zero, and at most 50 km. If omitted, a deterministic “within N km” phrase is used where recognized; otherwise the default is 5 km. Structured `radius_km` takes precedence over a textual radius. Invalid structured input yields FastAPI validation 422; an invalid textual radius yields 422. Global coordinates are valid even when outside Nashik, because no authoritative NMC boundary polygon is available.

The response retains the existing `/ask` shape and conversation metadata. Proximity responses add `metadata.location_state` (`available`, `empty`, `location_required`, `context_required`, `location_unavailable`, `stale`, `unavailable`, `unauthorized`, or `error`), `radius_km`, and, only for available synthetic records, rounded `proximity_matches` and provenance. The input coordinates are never echoed. `empty` means no matching records in the available dataset; it never means an area is safe.

## Routing, data and authorization

English, Hindi and Marathi proximity phrases take a deterministic structured path. Missing coordinates produce a localized request for a location or named ward/zone. The server never infers GPS from IP, account, free text, report GPS, or conversation history. Ollama does not plan or compute distances on this path.

Current `AuthProvider` resolves `UserContext` before conversation hints or provider access on every turn. Browser location and extra JSON fields such as role, scope and ward cannot change that identity. `HotspotProvider.query` receives a typed `ProximityCriteria`; `query_hotspots` enforces current classification and protected zone coverage. The proximity formatter accepts only explicit public `synthetic_demo` results with `synthetic` trust, even for staff. Protected, unknown and out-of-scope results never become public proximity output. A future official proximity path requires a separate reviewed publication, freshness and authorization contract.

The active SQLite demo has 992 surveillance rows but **no hotspot latitude/longitude columns**. Its proximity provider returns `location_unavailable` without querying rows or inventing points. The deterministic Haversine calculation and nearest-first ordering are available only for an injected provider that supplies valid coordinates on explicitly public synthetic records. Distances are rounded to 0.1 km and labelled approximate. Invalid or missing coordinates make the whole candidate set unavailable. Current/official NMC proximity requests never silently return synthetic records; they state that current official proximity data is unavailable.

## Conversation and privacy

Proximity follow-ups may reuse only a compact boolean hint that a public synthetic result was previously available. No location, record, distance, answer, or provider evidence enters the process-local conversation store. A follow-up must send location again, triggers fresh authentication and provider authorization, and reruns the provider query. Missing location gets `location_required`; an unresolved “which one” reference gets `context_required`. Role, scope, session and credential transitions reset the conversation under the existing identity binding.

No frontend GPS collection was added. The current browser report-location workflow is separate and chat Send still targets `/ask`. A future parent client should request browser location only after an explicit action, keep coordinates in memory for that request, handle permission denial, and never put precise GPS or staff conversation IDs in localStorage or generic logs. This implementation does not persist GPS to SQLite or the conversation store, and does not include it in response metadata or timing traces.

**BLOCKED / REQUIRED FROM PARENT/NMC TEAM:** an authoritative NMC service boundary; published coordinate-bearing hotspot source and provenance; public release policy; precision, freshness and expiry rules; protected scope geometry and upstream provider authorization contract. Until supplied, ARSHA cannot claim real or current NMC proximity coverage.
