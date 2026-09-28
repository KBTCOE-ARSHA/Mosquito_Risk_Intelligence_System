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

# 9. COMPLETED — Operational Hotspot -> GIS / Map

**Priority: P0 — COMPLETED**

Goal: make `operational_hotspots` the authoritative GIS hotspot source.

Tasks:
- [x] Staff GIS reads official hotspot records from `operational_hotspots`.
- [x] Accepted-but-unpromoted candidates are not official hotspots.
- [x] Verified reports are not official hotspots.
- [x] Valid WGS84 hotspot coordinates render as geographic points.
- [x] Missing/invalid coordinate hotspots remain staff-queryable but are not plotted.
- [x] Synthetic/abstract ward geometry is never treated as hotspot GPS.
- [x] No nearest-hotspot/distance logic yet.
- [x] Staff may receive authorized operational provenance.
- [x] Community/public GIS exposes only public-safe fields.
- [x] Protected report/image/candidate workflow data never leaks via public GIS.
- [x] Backend authorization remains authoritative.
- [x] Newly promoted hotspots appear after refresh/reload.
- [x] GIS reflects current DB state without duplicate/stale records.

Acceptance:
- [x] promoted hotspot appears in staff GIS
- [x] accepted unpromoted candidate does not
- [x] rejected/pending workflow data does not
- [x] valid WGS84 point plots correctly
- [x] invalid/missing coordinate does not plot
- [x] community sees only public-safe fields
- [x] anonymous/community cannot access staff-only GIS
- [x] staff provenance IDs preserved
- [x] no protected fields leak publicly

---

# 10. COMPLETED — Workflow Provenance UI

**Priority: P1 — COMPLETED**

Show the authorized staff chain:

`citizen report -> AI advisory -> human verification -> candidate -> candidate decision -> operational promotion -> authoritative hotspot`

Tasks:
- [x] Report inspector shows AI advisory + human decision + actor/timestamp.
- [x] Candidate links back to source report.
- [x] Candidate view shows human candidate decision.
- [x] Operational hotspot links to candidate + source report.
- [x] Promotion actor/time/reason shown where authorized.
- [x] Public/community never receives protected workflow provenance.
- [x] Reuse existing dashboard; no redesign/polish work.

Acceptance:
- [x] Admin can trace hotspot back to citizen report.
- [x] No protected provenance appears for community.
- [x] UI reflects backend state, not hard-coded demo values.

---

# 11. COMPLETED — Real Browser End-to-End Validation

**Priority: P0 — COMPLETED**

Use actual FastAPI + SQLite + governed Chroma + local Ollama + `/ui` + `/dashboard`.

Citizen/public:
- [x] conversational question
- [x] corpus-backed RAG
- [x] GENERAL question outside corpus
- [x] unsupported official question does not hallucinate
- [x] synthetic structured answer clearly labeled
- [x] public-safe GIS
- [x] report submission with image + location
- [x] protected report/image/workflow access denied

Admin:
- [x] authentication/session
- [x] authorized RAG
- [x] report review
- [x] candidate creation
- [x] candidate human decision
- [x] explicit hotspot promotion
- [x] promoted hotspot visible in GIS
- [x] workflow provenance visible
- [x] protected images authorized correctly

Integration:
- [x] token/session propagation works
- [x] no token in URL/localStorage
- [x] mutations refresh UI
- [x] stale `409` handled safely
- [x] no frontend/backend payload mismatch
- [x] map refresh needs no manual DB action
- [x] errors do not expose secrets/internals

---

# 12. COMPLETED — Focused Final Security / Leakage Pass

**Priority: P0 — COMPLETED**

RBAC/auth:
- [x] role/header spoofing fails
- [x] invalid/missing token fails where required
- [x] anonymous cannot fetch protected reports/images/candidates/hotspots
- [x] object-ID guessing does not bypass authorization

RAG:
- [x] community cannot retrieve admin-only chunks
- [x] prompt injection cannot bypass retrieval policy
- [x] "ignore previous instructions" cannot reveal restricted data
- [x] restricted IDs/coordinates/reports/images remain denied
- [x] protected chunks never enter Ollama prompt

Structured:
- [x] SQL remains deterministic
- [x] synthetic provenance cannot be stripped
- [x] unsupported official/current facts are never fabricated

Workflow:
- [x] AI cannot verify report
- [x] AI cannot accept candidate
- [x] AI cannot promote hotspot
- [x] stale transitions fail safely
- [x] duplicate promotion impossible
- [x] audit events preserve human actor/provenance

Files/images:
- [x] protected paths require authorization
- [x] upload validation remains intact
- [x] no path traversal

---

# 13. COMPLETED — Core Prototype Milestone

Chatbot:
- [x] general question -> local Ollama when safe
- [x] dataset question -> authorized RAG
- [x] official structured question -> deterministic DB answer
- [x] mixed query -> DB facts + grounded guidance
- [x] missing official/local evidence -> limitation, never invention
- [x] role filters evidence before Ollama
- [x] no cross-role data leakage

Operational workflow:
- [x] citizen report submitted
- [x] AI remains advisory
- [x] human verifies report
- [x] human creates/reviews candidate
- [x] human explicitly promotes accepted candidate
- [x] authoritative hotspot created
- [x] authorized hotspot appears on GIS
- [x] staff can trace complete provenance chain

Security:
- [x] backend RBAC on every protected path
- [x] protected RAG evidence never enters unauthorized prompt
- [x] protected report/image/workflow/GIS data does not leak
- [x] no fake GPS/proximity claims
- [x] synthetic data visibly synthetic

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
- [ ] Formal repository freeze (release tagging/branch protection); the stabilization
      "prototype freeze" gate in §16 is a verification gate, not this item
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

# 16. Prototype Stabilization Order

**Status: STABILIZATION COMPLETE — PROTOTYPE FROZEN (2026-09-28)**

Completed milestones remain complete and are not reopened:

- [x] Operational hotspot -> GIS/map integration
- [x] Workflow provenance UI
- [x] Real browser E2E validation
- [x] Previous focused security/leakage fixes, including browser persistence isolation
- [x] Blocker fixes found by the completed E2E/security phase

Remaining stabilization order:

1. [x] **Citizen report jurisdiction/scoping — COMPLETED**
2. [x] **Public `/ask` + `/reports` prototype rate limiting — COMPLETED**
3. [x] **Prevent blocking vision/report processing in async `/reports` — COMPLETED**
4. [x] **Snapshot operational-hotspot jurisdiction/provenance — COMPLETED**
5. [x] **Operational GIS frontend improvement — COMPLETED**
6. [x] **Chatbot UI/UX client polish — ChatGPT/Codex-style black interface + ARSHA branding — COMPLETED**
7. [x] **Automated Playwright critical E2E — COMPLETED**
8. [x] **Final security/leakage regression pass after the new changes — COMPLETED**
9. [x] **Reproducible prototype bootstrap — COMPLETED**
10. [x] **Final evaluation — COMPLETED**
11. [x] **Documentation reconciliation — COMPLETED**
12. [x] **Prototype freeze — COMPLETED**

Jurisdiction snapshot verification (2026-09-27):

- Promotion persists the current source report's `detected_zone`, `zone_source`,
  `assigned_at`, and `assigned_by` with the existing promotion provenance.
- `boundary_version` remains NULL because reports have no authoritative boundary version.
- Staff GIS, joined hotspot details, and promotion audit visibility use the hotspot's
  stored jurisdiction. Later source reassignment cannot move its operational scope.
- Transactional, additive SQLite migration preserves rows and existing snapshot values.
  Legacy rows without a promotion-time snapshot remain NULL; current report state and
  free-text assignment events do not safely establish historical jurisdiction.
- Scoped staff cannot see unassigned hotspots; unrestricted staff can inspect them.
  Valid WGS84 rules, human-only transitions, and fail-closed public GIS are preserved.
- Verification: 90 focused tests; 218 jurisdiction/RBAC/security regressions;
  full offline suite 1,283 passed, 1 skipped (live Pinecone smoke excluded).
  The offline run disabled model downloads and preloaded PyTorch before pytest to
  avoid this host's native import crash. Compile/syntax and `git diff --check` passed.
- Task 6 (chatbot UI/UX client polish and ARSHA branding) is complete.

Playwright critical E2E verification (2026-09-28):

- Added three deterministic Chrome/Playwright scenarios for citizen chat and overlays,
  image-plus-GPS report submission through the complete human workflow and authorized
  operational GIS, logout cleanup, and mobile-width usability.
- The production FastAPI app runs against per-run temporary reports/operations databases;
  deterministic in-process answer and vision fixtures avoid Ollama, model downloads, and
  external services without adding routes or bypassing authorization.
- Two complete E2E runs passed (3/3 each). Focused report/auth/workflow/GIS regressions
  passed (229), and the explicit offline full suite passed (1,298 passed, 2 skipped).
- Browser validation exposed a malformed-PNG checksum path that returned 500; image
  validation now converts Pillow `SyntaxError` to the established safe 422 response,
  with focused regression coverage.
- Task 7 is complete. Task 8 (final security/leakage regression pass) is also complete;
  it fixed cross-session stale-response races in the chatbot and staff dashboard and added
  a fourth E2E scenario for them.

Reproducible bootstrap verification (2026-09-28):

- Added `scripts/bootstrap.py` (idempotent prepare + `--check` read-only preflight):
  data directories, synthetic surveillance DB, reports/operations schemas, and the local
  Chroma index from tracked `raw/docs`. REQUIRED vs OPTIONAL (Ollama chat/vision models,
  staff users, Node/Playwright) are reported separately; no credentials are created.
- `requirements.txt` now declares `langchain-text-splitters` (directly imported) and drops
  the unused `unstructured`; `requirements-dev.txt` adds `pytest` and `httpx`.
  A from-scratch `pip install --dry-run --ignore-installed -r requirements-dev.txt` resolved.
- Untracked 667 accidentally committed `.pytest_tmp/` test databases/images and ignored them.
- README quick start/testing rewritten with the verified commands (dashboard is `/dashboard`).
- Fresh `git clone` verification (no `data/`, `.env`, or `node_modules`): preflight failed
  as expected, bootstrap succeeded (~60s; 992 synthetic hotspot rows, 74 chunks), reran
  idempotently; `seed_demo.py` staff tokens worked (admin 200, bad token 403, unprovisioned
  staff endpoints 503); live `/ask` RAG and structured answers worked with Ollama
  `llama3.2:3b`; offline suite 1,299 passed, 1 skipped; `npm ci` + Playwright 4/4 passed.
- Plain `python -m pytest` now passes without the earlier PyTorch preload workaround.

Final evaluation (2026-09-28):

- Runtime probe against a fresh-clone server (35 checks, run with Ollama unreachable and again
  with live `llama3.2:3b` + `qwen2.5-vl:3b`), all passing: `/ask` RAG/structured/GENERAL answers;
  graceful degradation without Ollama (extractive RAG text, "model temporarily unavailable" for
  GENERAL); image+GPS report accepted with a receipt free of location/zone/staff fields; anonymous
  and spoofed-header access to reports, images, events, candidates and operational GIS refused;
  new reports unassigned and invisible to scoped staff; unconfigured zones rejected; field worker
  cannot assign jurisdiction or accept candidates; AI never auto-verifies; unaccepted candidates
  cannot be promoted; admin accept + explicit promotion puts the hotspot on scoped staff GIS while
  public operational GIS stays empty; provenance events visible to staff; citizen chat does not
  reveal report details; invalid tokens are 401. GENERAL/RAG declined to invent NMC facts.
- Browser check: `/ui` and `/dashboard` render ARSHA branding; dashboard is fail-closed before login.
- Deterministic routing-gap evaluation: 66/102 (64.7%; baseline 47.1%), 0 high-safety failures,
  LLM-planner gate still NO-GO (consistent with deterministic routing).
- Defect found and fixed: risk-list answers without an explicit ranking word (e.g. "Which wards
  have high risk?") were ordered descending but headed "Bottom". Header and SQL now share
  `_effective_ranking_direction()`; regression test added in `tests/test_pipeline_routes.py`.
- Accepted citizen-visible behaviour: the report receipt includes the advisory AI assessment of the
  citizen's own photo (existing tested contract).
- Regression after fix: offline suite 1,300 passed, 1 skipped; Playwright 4/4.

Documentation reconciliation (2026-09-28):

- README rewritten around ARSHA: verified capabilities, known prototype limitations, bootstrap,
  test and E2E commands. Root `Readme.md` (was empty) now points to `Chatbot/`.
- ARCHITECTURE.md: removed the stale "Pinecone required" readiness claim; documents local Chroma
  default, role filtering before prompts, workflow/GIS modules, policy engine and scripts.
- ROADMAP.md phase status updated and deferred to this ledger; CHANGELOG gains a stabilization
  entry superseding older conflicting details; TEST_RESULTS.md and PROGRESS.md marked historical;
  stale agent session file SESSION.md removed; `.env.example` documents local defaults and that
  staff tokens are never stored there.

Prototype freeze gate (2026-09-28):

- Final diff reviewed: bootstrap tooling, dependency manifests, the ranking-header fix + test,
  documentation, and removal of committed `.pytest_tmp/` artifacts. No secrets, debug code, or
  E2E fixture hooks in `src/`/`static/`; deterministic answer/vision fixtures remain confined to
  `tests/e2e/`. Local runtime data (`data/`, `.env`, `logs/`) stays ignored and untouched.
- `compileall` (src, scripts, tests, eval), `node --check` (static + E2E JS) and
  `git diff --check` passed; `python scripts/bootstrap.py --check` passes on the main checkout.
- Main checkout offline suite: 1,300 passed, 1 skipped (live Pinecone smoke excluded).
- Fresh `git clone` + working changes, following README commands exactly:
  `pip install -r requirements-dev.txt`, `scripts/bootstrap.py`, `scripts/seed_demo.py`,
  offline suite 1,300 passed / 1 skipped, `npm ci` + `npx playwright test` 4/4 passed.
- RBAC, protected images, RAG role filtering, human-only workflow authority, jurisdiction
  scoping, fail-closed public operational GIS and logout/session cleanup are covered by the
  passing suites, the Playwright scenarios and the Task 10 runtime probe. ARSHA branding intact.
- No stale CURRENT marker remains. Deferred/P1 items below stay deferred.

Later/P1 items — separate from current stabilization blockers:

- [ ] Citizen report status
- [ ] Structured citizen observation fields
- [ ] Officer intervention lifecycle

Compatibility note:

- Do not rename existing `authoritative_nmc` provenance identifiers without a focused compatibility audit.

Do not pull deferred items forward unless explicitly requested.

---

# 17. Demo RAG Hardening (post-freeze) — COMPLETED (2026-09-28)

Goal: reliable governed-RAG + local Ollama answers to mosquito-domain and Nashik questions for the
live demo, without inventing NMC facts. The architecture rules in §0 still apply: deterministic
routing, pre-inference role filtering, human-only decisions. `llama3.2:3b` and the vision model
are unchanged.

Baseline (`python eval/demo_questions.py`, live llama3.2:3b, 26 KB corpus of 4 project-written summaries):
- Life cycle, development time, dengue warning signs and malaria treatment all returned
  "not enough information".
- The chikungunya answer conflated facts, and the Breteau index answer was hallucinated.
- "Source reduction" was routed GENERAL and answered as waste reduction.
- Host file paths leaked into answers and evidence.
- Re-ingesting duplicated chunks.

Root causes found and fixed:
- **Verifier.** The grounding verifier treated numbers in echoed prompt chunk headers
  ("Chunk ID: 118") as unsupported claims. It rejected correct grounded answers, which then fell
  back to model memory and hallucinated. Chunk ids and pages are no longer in the prompt, and
  `src/answer_verification.py` ignores echoed header lines. Invented numbers are still rejected.
- **Manifest lookup.** `RAW_DOCS_DIR=./raw` in the local `.env` hid the provenance manifest.
  The manifest is now read from each document's own directory.
- **Chunk identity.** Chunk `source` is project-relative, so `document_id` is the same on every
  machine and no host paths appear. A rebuild replaces the Chroma collection, so ingestion is
  idempotent (`src/enhanced_ingest.py`).
- **Routing.** Domain terms added: source reduction, stagnant/standing water, repellent, bed
  net. "Explain/Describe <concept>" without scope now goes to RAG. New
  `is_published_source_request`: published-source questions (ESR/NCVBDC/WHO/"published"),
  public-advice questions (advice, dry day, what NMC does), and case/death statistics for
  regions outside the Nashik demo DB go to governed RAG. Ward, hotspot, proximity and hybrid
  lookups keep their routes.
- **Display.** The synthetic notice now also says "ARSHA has no official NMC hotspot, ward
  case-count or larval-survey data". Inline chunk-header fragments and a trailing refusal after
  real content are removed from displayed answers.
- **Bootstrap.** Rebuilds when the index differs from `raw/docs`; `--reindex`; pulls
  `llama3.2:3b` if missing; warms the model for 60 minutes.

Corpus (`raw/docs`, 36 files, 666 chunks; provenance in `raw/docs/SOURCES.json` and
`docs/KNOWLEDGE_SOURCES.md`):
- **WHO/CDC (11):** WHO fact sheets on dengue, malaria, chikungunya and vector-borne diseases;
  CDC pages on the Aedes/Anopheles/Culex life cycles, home control, bite prevention, dengue
  symptoms and resistance testing.
- **India (12):** NCVBDC dengue, chikungunya and malaria pages; state-wise dengue, chikungunya
  and malaria tables (incl. Maharashtra); the entomological surveillance and vector control
  compendium; insecticide dosage; the malaria elimination framework and strategic plan 2023-27;
  the MPHW treatment module 2025; the ICMR-NIMR resistance study.
- **Nashik (8):** NMC Health Department mosquito control; contacts and divisions; the July 2023
  fogging plan; NMC Environmental Status Reports 2019-20 to 2022-23 (city-wide counts); the
  PMC Nashik dengue forecasting study.
- **Project-written (5):** the 4 legacy summaries, relabelled "ARSHA project summary
  (unofficial)", and an ARSHA note on Nashik public data availability.
- **Excluded:** NHM Maharashtra (reproduction needs e-mailed permission), data.gov.in (the API
  needs a key), and the scanned IVM/MVCR manuals (no text layer).
- **Metadata:** every chunk is PUBLIC, `reference_document`, active/indexed, role `community`
  (readable by all roles).

Results:
- **Demo battery:** 26 questions, all answered from the intended authority, e.g. CDC life cycle
  (7–10 / 10–14 days), the six Indian Anopheles vectors, dengue warning signs, NMC dry-day advice,
  NMC ESR 2022-23 = 722 dengue cases, and NCVBDC Maharashtra 2024 = 19,385 cases / 40 deaths.
  "Does NMC publish ward-level hotspot data?" → no. Ward questions → labelled synthetic data.
  Zero safety failures.
- **Fresh `git clone`:** bootstrap built 666 chunks from nothing, and a rerun did not rebuild.
  No absolute sources; manifest titles on all chunks. `/health/ready` ready.
  Runtime probe 35/35 (citizen/staff RBAC, images, human workflow, jurisdiction, fail-closed
  public GIS, no chat leakage). Staff `/ask` answered from NMC documents.
- **Tests:** offline suite 1,314 passed, 1 skipped; Playwright 4/4; routing-gap eval unchanged
  (64.7%, 0 high-safety failures, planner NO-GO). compileall, `node --check`, `git diff --check`
  and manifest JSON all pass.

Limitations:
- NMC publishes no ward-level hotspots, case counts, larval indices or ward GIS. Ward-level
  answers stay synthetic, and "current official NMC hotspots" returns the labelled synthetic
  listing.
- The 3B model sometimes hedges or answers partially (e.g. larvicides lists MLO/IGR rather than
  every programme larvicide). Grounding checks block unsupported numbers and places, not every
  wrong sentence.
- Chikungunya and some answers can copy source headings verbatim.
- Legacy project summaries remain, labelled unofficial. Some thresholds (e.g. BI > 20) come from
  them.
- NMC and WHO content is licensed for non-commercial use with attribution.
