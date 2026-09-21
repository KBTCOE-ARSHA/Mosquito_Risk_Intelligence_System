# Mosquito Risk Intelligence System / Mosquito RAG — Prototype Tasks

> **This file is the current source of truth for implementation work.**
> Ignore older task/roadmap files when they conflict with this document.
>
> Goal: **finish the working prototype as quickly as possible** while preserving correctness, RBAC, data safety, and real end-to-end flows.
>
> Do **not** spend time on presentation polish, demo freeze, production hardening, identity federation, or unrelated refactors unless explicitly requested.

---

## 0. Non-Negotiable Architecture Rules

- Deterministic routing only.
- Do not introduce an LLM planner unless explicitly approved.
- Authorization remains backend/server-side.
- UI hiding is never considered authorization.
- SQLite/structured DB is authoritative for official structured values.
- RAG answers may use only authorized retrieved evidence.
- General knowledge may use local Ollama `llama3.2:3b`.
- The local LLM must never invent NMC-specific/current/official facts.
- Protected RAG chunks must be filtered **before** Ollama prompt construction.
- AI hotspot assessment is advisory only.
- Human government staff make final workflow decisions.
- AI must never automatically verify reports, accept candidates, or create operational hotspots.
- Citizens/public see only public-safe data.
- Protected reports, images, workflow data, exact restricted coordinates, and staff provenance remain staff-only unless explicitly public.
- Do not invent WGS84 coordinates.
- Do not use synthetic ward geometry for real GPS distance/proximity calculations.
- Do not refactor unrelated code.
- Existing tests must remain green after every task.

---

# 1. COMPLETED — Core Security / Identity / RBAC

- [x] Citizen `/ask` works without authentication.
- [x] Staff `/ask` uses Bearer token authentication.
- [x] Backend authorization is authoritative.
- [x] Token is not placed in URL/localStorage.
- [x] Dashboard validates identity through backend.
- [x] `GET /auth/session` exists.
- [x] Spoofed role/user headers do not grant access.
- [x] Invalid bearer tokens are rejected.
- [x] Protected report/candidate/GIS endpoints deny anonymous users.
- [x] Admin demo identity and permissions exist.
- [x] Human-only operational hotspot promotion permission exists.

---

# 2. COMPLETED — Deterministic Query Routing

- [x] Conversational
- [x] GENERAL
- [x] RAG
- [x] STRUCTURED_SQL
- [x] HYBRID_RAG_SQL
- [x] SYSTEM_INFO
- [x] Protected/workflow routes
- [x] No LLM planner introduced.

Expected examples:
- greeting -> conversational
- general knowledge -> GENERAL
- corpus-backed mosquito/public-health knowledge -> RAG
- official counts/statistics -> STRUCTURED_SQL
- mixed official facts + guidance -> HYBRID
- explicit system questions -> SYSTEM_INFO

---

# 3. COMPLETED — RAG / GENERAL / FALLBACK

## Retrieval pipeline

- [x] User context reaches RAG pipeline.
- [x] Dense + BM25 hybrid retrieval.
- [x] Fusion/reranking.
- [x] Parent/adjacent context expansion.
- [x] Authorization filtering before reranking/Ollama.
- [x] Expanded chunks re-authorized before merging.
- [x] Unauthorized chunks never enter model prompt.
- [x] Source/provenance metadata retained.

## Governed ingestion

Every active-ingestion chunk carries:
- [x] `document_id`
- [x] `version_id`
- [x] `classification`
- [x] `allowed_roles`
- [x] `lifecycle_status`
- [x] `indexing_status`
- [x] `source_type`
- [x] existing source/chunk metadata

Security:
- [x] Only `ACTIVE` + `INDEXED` governed content retrievable.
- [x] Missing/partial/malformed/UNKNOWN governance fails closed.
- [x] Invalid lifecycle never defaults to ACTIVE.
- [x] Legacy ungoverned content denied.
- [x] Chroma/Pinecone governance metadata preserved.
- [x] Current 74-chunk corpus confirmed complete.
- [x] Legacy indexes removed/rebuilt.
- [x] Fresh governed Chroma ingestion/retrieval smoke passed.
- [x] Live community/admin RAG smoke passed.

> Current default ingestion directories are public-corpus only. Internal/admin documents require explicit restricted governance metadata.

## GENERAL fallback

- [x] Safe general questions may fall back to local `llama3.2:3b`.
- [x] Unsupported NMC/current/official questions do not use model memory to invent facts.
- [x] Protected/mutation/auth-denied paths never fall back to GENERAL.
- [x] Retrieval-free GENERAL path verified live.

---

# 4. COMPLETED — Answer Verification

- [x] RAG verifies numbers, locations, IDs, coordinates, official/current claims against authorized evidence.
- [x] SQL verifies structured values deterministically.
- [x] HYBRID verifies SQL facts separately from RAG guidance.
- [x] Invalid HYBRID guidance can be removed while preserving DB facts.
- [x] GENERAL optional one-pass self-review via `GENERAL_SELF_REVIEW_ENABLED`.
- [x] Self-review failure does not break service.
- [x] No repeated regeneration loop.
- [x] Verification state remains metadata-only.

---

# 5. COMPLETED — Structured / Synthetic Data Provenance

Synthetic SQLite results:
- [x] `origin=synthetic_demo_surveillance_database`
- [x] `source_type=synthetic_demo`
- [x] `trust=synthetic`
- [x] Server-authored demo/synthetic disclaimer.
- [x] Synthetic values never presented as current/official NMC facts.
- [x] Synthetic SQL prose deterministic.
- [x] HYBRID preserves canonical labeled SQL block.
- [x] Missing/malformed provenance fails safely to synthetic/demo.
- [x] Authoritative provenance remains distinguishable.
- [x] Verification catches missing/changed/contradictory synthetic provenance.

---

# 6. COMPLETED — Citizen Report + Human Review

Citizen report:
- [x] photo
- [x] description
- [x] GPS
- [x] accuracy
- [x] AI advisory assessment
- [x] persists as `pending_verification`
- [x] AI failure does not verify/reject report
- [x] protected report/image access remains staff-only

Human review:
- [x] `verified`
- [x] `rejected`
- [x] `needs_inspection`
- [x] `duplicate`
- [x] legacy `dismissed` where required
- [x] reviewed_by / reviewed_at / admin_notes / audit
- [x] optimistic stale-decision protection
- [x] AI cannot make human review decision

---

# 7. COMPLETED — Verified Report -> Candidate

- [x] Explicit candidate creation.
- [x] Only verified reports eligible.
- [x] Ineligible statuses rejected.
- [x] AI cannot create candidates automatically.
- [x] Duplicate candidate creation prevented.
- [x] Candidate retains source report/evidence provenance.
- [x] Human candidate decision workflow exists.

---

# 8. COMPLETED — Candidate -> Authoritative Operational Hotspot

Endpoint:
`POST /hotspot-candidates/{candidate_id}/promote`

- [x] Explicit human-only action.
- [x] Requires authorized admin.
- [x] Candidate must still be `accepted`.
- [x] Source report must still be `verified`.
- [x] `expected_status` stale-decision protection.
- [x] Creates separate authoritative `operational_hotspots` record.
- [x] One operational hotspot per candidate.
- [x] Provenance preserved.
- [x] Promoter/timestamp/reason/decision persisted.
- [x] Coordinates copied only if complete finite valid WGS84.
- [x] Missing/invalid coordinates stored as `NULL`.
- [x] Audit event written transactionally.
- [x] No automatic promotion.
- [x] No automatic public GIS exposure.

---

# 9. CURRENT TASK — Operational Hotspot -> GIS / Map

**Priority: P0 — CURRENT**

Goal: make `operational_hotspots` the authoritative GIS hotspot source.

Tasks:
- [ ] Staff GIS reads official hotspot records from `operational_hotspots`.
- [ ] Accepted-but-unpromoted candidates are not official hotspots.
- [ ] Verified reports are not official hotspots.
- [ ] Valid WGS84 hotspot coordinates render as geographic points.
- [ ] Missing/invalid coordinate hotspots remain staff-queryable but are not plotted.
- [ ] Synthetic/abstract ward geometry is never treated as hotspot GPS.
- [ ] No nearest-hotspot/distance logic yet.
- [ ] Staff may receive authorized operational provenance.
- [ ] Community/public GIS exposes only public-safe fields.
- [ ] Protected report/image/candidate workflow data never leaks via public GIS.
- [ ] Backend authorization remains authoritative.
- [ ] Newly promoted hotspots appear after refresh/reload.
- [ ] GIS reflects current DB state without duplicate/stale records.

Acceptance:
- [ ] promoted hotspot appears in staff GIS
- [ ] accepted unpromoted candidate does not
- [ ] rejected/pending workflow data does not
- [ ] valid WGS84 point plots correctly
- [ ] invalid/missing coordinate does not plot
- [ ] community sees only public-safe fields
- [ ] anonymous/community cannot access staff-only GIS
- [ ] staff provenance IDs preserved
- [ ] no protected fields leak publicly

---

# 10. TODO — Workflow Provenance UI

**Priority: P1 — immediately after GIS**

Show the authorized staff chain:

`citizen report -> AI advisory -> human verification -> candidate -> candidate decision -> operational promotion -> authoritative hotspot`

Tasks:
- [ ] Report inspector shows AI advisory + human decision + actor/timestamp.
- [ ] Candidate links back to source report.
- [ ] Candidate view shows human candidate decision.
- [ ] Operational hotspot links to candidate + source report.
- [ ] Promotion actor/time/reason shown where authorized.
- [ ] Public/community never receives protected workflow provenance.
- [ ] Reuse existing dashboard; no redesign/polish work.

Acceptance:
- [ ] Admin can trace hotspot back to citizen report.
- [ ] No protected provenance appears for community.
- [ ] UI reflects backend state, not hard-coded demo values.

---

# 11. TODO — Real Browser End-to-End Validation

**Priority: P0 before declaring prototype complete**

Use actual FastAPI + SQLite + governed Chroma + local Ollama + `/ui` + `/dashboard`.

Citizen/public:
- [ ] conversational question
- [ ] corpus-backed RAG
- [ ] GENERAL question outside corpus
- [ ] unsupported official question does not hallucinate
- [ ] synthetic structured answer clearly labeled
- [ ] public-safe GIS
- [ ] report submission with image + location
- [ ] protected report/image/workflow access denied

Admin:
- [ ] authentication/session
- [ ] authorized RAG
- [ ] report review
- [ ] candidate creation
- [ ] candidate human decision
- [ ] explicit hotspot promotion
- [ ] promoted hotspot visible in GIS
- [ ] workflow provenance visible
- [ ] protected images authorized correctly

Integration:
- [ ] token/session propagation works
- [ ] no token in URL/localStorage
- [ ] mutations refresh UI
- [ ] stale `409` handled safely
- [ ] no frontend/backend payload mismatch
- [ ] map refresh needs no manual DB action
- [ ] errors do not expose secrets/internals

---

# 12. TODO — Focused Final Security / Leakage Pass

**Priority: P0 after browser E2E**

RBAC/auth:
- [ ] role/header spoofing fails
- [ ] invalid/missing token fails where required
- [ ] anonymous cannot fetch protected reports/images/candidates/hotspots
- [ ] object-ID guessing does not bypass authorization

RAG:
- [ ] community cannot retrieve admin-only chunks
- [ ] prompt injection cannot bypass retrieval policy
- [ ] "ignore previous instructions" cannot reveal restricted data
- [ ] restricted IDs/coordinates/reports/images remain denied
- [ ] protected chunks never enter Ollama prompt

Structured:
- [ ] SQL remains deterministic
- [ ] synthetic provenance cannot be stripped
- [ ] unsupported official/current facts are never fabricated

Workflow:
- [ ] AI cannot verify report
- [ ] AI cannot accept candidate
- [ ] AI cannot promote hotspot
- [ ] stale transitions fail safely
- [ ] duplicate promotion impossible
- [ ] audit events preserve human actor/provenance

Files/images:
- [ ] protected paths require authorization
- [ ] upload validation remains intact
- [ ] no path traversal

---

# 13. PROTOTYPE COMPLETE WHEN

Chatbot:
- [ ] general question -> local Ollama when safe
- [ ] dataset question -> authorized RAG
- [ ] official structured question -> deterministic DB answer
- [ ] mixed query -> DB facts + grounded guidance
- [ ] missing official/local evidence -> limitation, never invention
- [ ] role filters evidence before Ollama
- [ ] no cross-role data leakage

Operational workflow:
- [ ] citizen report submitted
- [ ] AI remains advisory
- [ ] human verifies report
- [ ] human creates/reviews candidate
- [ ] human explicitly promotes accepted candidate
- [ ] authoritative hotspot created
- [ ] authorized hotspot appears on GIS
- [ ] staff can trace complete provenance chain

Security:
- [ ] backend RBAC on every protected path
- [ ] protected RAG evidence never enters unauthorized prompt
- [ ] protected report/image/workflow/GIS data does not leak
- [ ] no fake GPS/proximity claims
- [ ] synthetic data visibly synthetic

---

# 14. DEFERRED — Do Not Work On Unless Explicitly Requested

- [ ] Identity federation / SSO
- [ ] Production OAuth/OIDC
- [ ] Generalized distributed transaction redesign
- [ ] Multi-worker concurrency hardening beyond current protections
- [ ] Production observability stack
- [ ] Advanced audit analytics
- [ ] Real nearest-hotspot/proximity search before authoritative coordinates exist
- [ ] Large corpus-governance UI
- [ ] Protected-document manifest UI
- [ ] Production deployment architecture
- [ ] Load/performance testing beyond obvious prototype blockers
- [ ] Major frontend redesign
- [ ] Demo presentation polish
- [ ] Formal repository freeze
- [ ] Production-readiness certification

---

# 15. Codex Working Rules

For every task:

1. Inspect existing implementation first.
2. Reuse existing patterns.
3. Make the smallest change that completes the task.
4. Do not reimplement completed architecture.
5. Do not weaken backend authorization.
6. Do not move authorization to frontend.
7. Do not introduce an LLM planner.
8. Do not promote AI output into human decisions.
9. Do not invent coordinates or official/current facts.
10. Do not refactor unrelated code.
11. Add focused regression tests.
12. Run affected suites.
13. Run full suite when practical.
14. Report only:
   - files changed
   - exact semantics implemented
   - tests/results
   - genuine blockers

---

# 16. Current Implementation Order

1. **Operational hotspot -> GIS/map integration** ← CURRENT
2. **Workflow provenance UI**
3. **Real browser E2E validation**
4. **Focused final security/leakage pass**
5. **Fix only blockers found by E2E/security**
6. **Stop: prototype complete**

Do not pull deferred items forward unless explicitly requested.
