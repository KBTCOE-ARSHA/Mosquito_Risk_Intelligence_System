# Bounded `/ask` conversation context

## Contract and lifecycle

`POST /ask` accepts an optional opaque `conversation_id`. Without one, the server
creates a random ID and returns it with `conversation_reset=false` and
`context_used=false`. A later request may present that ID. Unknown, expired,
evicted, or identity-mismatched IDs all receive a fresh ID with the same generic
`conversation_reset=true` result; the caller cannot learn which condition applied.
The ordinary question-only payload remains valid. These three response fields
are additive and contain no stored identity or evidence.

The in-memory store is process-local and non-durable. It holds at most 256
conversations, with a sliding 15-minute idle TTL capped by the current verified
identity's expiry, and at most four compact turn hints per conversation. The
store uses a lock and deterministic least-recently-used eviction. Cleanup is
lazy on access. Restarts or requests routed to a different process reset context.
No Redis, database chat history, or external service is involved.

Each hint holds only a short capability/language marker, a recognized mosquito
control topic, or a canonical ward/zone and month/year reference from a
successful structured result. It does not hold assistant answer text, raw
transcripts, RAG chunks, provider records, images, GPS, authorization headers,
or credentials. Hint strings are capped at 160 characters. The next turn may
use only the immediately preceding completed hint; unrelated turns clear the
effective reference. No transcript is appended to an Ollama prompt.

## Identity and authorization

`/ask` resolves the current `AuthProvider` and `UserContext` before opening
conversation state. An authenticated conversation is bound to an HMAC of the
server-derived user ID, role, zone scope, actor type, session ID, expiry and
current credential. The process secret and binding are never returned. A token,
provider session, role, scope, or user change therefore resets reuse. A revoked
or expired credential is rejected by authentication before store lookup. Public
anonymous conversations contain public-only hints; their opaque ID is a
possession handle because this prototype has no separate anonymous login.
Possession of a staff ID alone cannot expose staff hints to an anonymous caller.

Context is a reference aid, never an authorization source. A follow-up is
rewritten only by narrow deterministic rules and sent through the existing
router, RAG authorization, HotspotProvider, evidence filtering, and formatting.
No previously retrieved chunk or hotspot value is replayed. Structured
follow-ups requery the provider with the current user context. EMPTY, stale,
unavailable or otherwise unsuccessful data results do not create a structured
reference. The source/provenance marker in a hint is descriptive only; the new
provider result supplies the answer's actual disclosure and provenance.

## Supported follow-ups and ambiguity

- After an NMC mosquito-control question, “Does that include fogging?” is
  rewritten as a stand-alone NMC mosquito-control question. Marathi and Hindi
  variants remain in the same language and retain the named agency.
- After a successful complete demo hotspot listing for a known ward/zone,
  “Which of those has the highest risk?” becomes a new, scoped hotspot ranking query. A prior top-N, comparison, or risk-filtered subset requires clarification because its exact result IDs are not retained. The
  deterministic SQL mapper defines the supported risk ranking metric and the
  provider is queried again.
- If the narrow reference cannot be resolved, the API asks for the topic or
  demo area. It does not guess an entity or widen to citywide data.

Other follow-ups continue as ordinary independent questions. There is no LLM
planner and no general transcript-based chat memory.

## Browser and parent-app implications

Each conversation keeps its server ID in memory. Switching chats leaves a pending reply with its originating conversation. Deleting the owner or resetting the role prevents that reply from appearing in a different session. The API checks the current identity on each turn.

Citizen history omits server IDs, so a refresh can restore visible messages without restoring follow-up context. A blocked storage API leaves chat usable in memory. Invalid report entries are skipped, and a failed write leaves previously loaded messages visible. Staff mode requires session storage. The quota cookie carries no conversation or staff identity.

A future parent ARSHA app may pass the ID between its own chat turns, but must
not treat it as identity or persist it as authorization. A multi-worker or
durable deployment needs an explicitly designed shared store and retention
policy; this prototype does not provide cross-process continuity. Staff context
resides in server memory until expiry or eviction, so operators should treat
process memory as sensitive and avoid debugging dumps of it.

## Performance limit

First-turn questions are unchanged (zero conversation-added characters). A
recognized follow-up is replaced by one short stand-alone question; no stored
turns are appended. The largest rewrite is 199 characters with a 160-character
scope plus fixed wording, so conversation-added prompt size does not grow with
history. Actual retrieved evidence and base prompt size remain under the existing
pipeline's limits; conversation growth does not increase with turn count.
Store lookup is a lock-protected
bounded dictionary operation. A local 10,000-lookup microbenchmark measured
about 4.7 microseconds per reuse and 5.9 microseconds for the recognized
fogging rewrite; the English example changed from a seven-word first question
to a six-word stand-alone follow-up. This is not an end-to-end Ollama latency
measurement. Provider/RAG execution still dominates
latency.
