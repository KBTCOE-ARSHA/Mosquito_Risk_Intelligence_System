# Changelog

## Unreleased

### 13 December 2026 · Deployment reliability

- Restored message delivery across refresh, conversation changes, blocked storage, malformed saved reports and incomplete responses.
- Added background pipeline preload, readiness checks for serving data and an optional strict Ollama generation check during preparation.
- Split browser and shared-network quotas. Bounded chat and vision inference and added retry guidance.
- Moved timing to the HTTP layer so validation failures and early rejections appear in the request log. Added response completion and request IDs.
- See [local verification](TEST_RESULTS.md) and [remaining deployment work](TASKS.md#remaining-work).
- Added a five-second readiness deadline, completion-based polling and ten-second staff verification deadlines in chat and the dashboard.

### Earlier prototype changes
- **Demo RAG hardening (TASKS.md §17):**
  - 36-file governed public corpus (WHO, CDC, NCVBDC, ICMR-NIMR, NMC, PMC) with the
    `raw/docs/SOURCES.json` provenance manifest.
  - Grounding-verifier fix for echoed chunk metadata.
  - Published-source / advice / out-of-coverage-statistics routing to RAG.
  - Idempotent, machine-independent ingestion; bootstrap `--reindex`, model pull and warm-up.
  - `eval/demo_questions.py`.
- **Prototype stabilization (TASKS.md §16)** — supersedes conflicting details in older entries below:
  - Human jurisdiction assignment for citizen reports; unassigned reports and legacy hotspots with
    unknown jurisdiction are hidden from zone-scoped staff (fail-closed). Promotion snapshots the
    source report's jurisdiction, which then governs operational scope.
  - Process-local rate limiting for public `POST /ask` and `POST /reports`; report vision work is
    offloaded from the async event loop.
  - Staff operational GIS at `GET /operational/hotspots/gis` (the candidate GIS route is deprecated);
    public operational GIS stays empty until an explicit publication process exists.
  - ARSHA client branding and UI polish; deterministic Playwright critical E2E suite (`npx playwright test`);
    stale-response isolation between staff and citizen sessions.
  - Reproducible bootstrap: `scripts/bootstrap.py` (+ `--check`), `requirements-dev.txt`, dependency
    manifest corrections, and removal of committed pytest artifacts.
  - Structured risk-list answers now label their order correctly ("Top" for descending lists).
- **Phase 7I Operational GIS & Spatial Assistance**:
  - Implemented staff-only operational GIS endpoint `GET /operational/hotspot-candidates/gis` gated by `Permission.VIEW_OPERATIONAL_GIS` and server-side jurisdiction scope (`UserContext.is_in_scope()`).
  - Added dynamic WGS84 coordinate join from `reports.db` in `src/operations.py` (`list_candidates_gis()`, `get_source_report_gis_data()`), preserving database boundaries without copying spatial data into `operations.db`.
  - Added dedicated staff operational map tab to `static/dashboard.html` with interactive self-contained SVG map projection, candidate status colors, location accuracy circles, stale source warnings, and inspector card.
  - Implemented explicit representation for unmapped candidates in the sidebar (never plotted at 0,0 and never dropped).
  - Maintained complete isolation of public GIS (`/hotspots`, `/api/hotspots`, `static/map.html`, `demo_wards.geojson`), databases (`hotspots.db`), and retrieval pipelines.
  - Added 9 tests in `tests/test_operational_gis.py` and updated `tests/test_dashboard_security.py` and `tests/test_ui_smoke.py`. Full suite: **505 passed, 1 skipped, 0 failed**; UI smoke: **70 passed**.
- **Phase 7G Individual Staff Identity & Scope Authorization**:
  - Added `staff_users` table to `reports.db` with SHA-256 token hashing (`token_hash`), role constraints (`field_worker`, `admin`), active status (`is_active`), and jurisdiction scoping (`scope_zones` JSON list).
  - Implemented offline provisioning CLI `src/staff_cli.py` (`bootstrap`, `create`, `revoke`, `rotate`, `list`).
  - Extended `UserContext` in `src/auth.py` with `display_name`, `scope_zones`, and `is_in_scope()`.
  - Replaced shared env-var token resolution with instant database-backed lookup; fails closed (503) if staff database is empty/unconfigured.
  - Enforced server-side zone scope authorization across report and candidate endpoints (`src/api.py`); out-of-scope objects return 404 (preventing info leakage), while unassigned reports remain accessible to all staff. Candidates inherit source report scope.
  - Attributed audit event `actor_id` and report `verified_by` to individual `staff_id` values while preserving historical audit records.
  - Accepted ADR 010 (`adr/010-individual-staff-identity.md`); added `tests/test_staff_identity.py` and `tests/test_scope_authorization.py`. Full test suite: 491 passed, 1 skipped, 0 failed.
- **Phase 7F.1 Hotspot Candidate Implementation**:
  - Added `src/operations.py` and isolated `operations.db` for non-authoritative operational candidates linked to verified citizen reports by `source_report_id` only.
  - Added explicit candidate view/create/review permissions and protected candidate create/list/detail/decision/event APIs. Candidate decisions are admin-only, constrained, source-revalidated, and audited.
  - Accepted ADR 009; added `tests/test_hotspot_candidates.py`. No report/hotspot/GIS/retrieval mutation or automatic AI candidate path was introduced.
- **Phase 7E.1 Human Review Evidence Completion**:
  - Made the already-persisted AI assessment snapshot usable in the protected staff dashboard: escaped evidence, confidence, and limitations now appear under a clear advisory label.
  - Added render-time pending age and appropriate elapsed review timing for verified/dismissed reports; no duration is stored.
  - Added staff-only source/verification provenance metadata from the existing model and an explicit unassigned classification state for citizen reports.
  - Kept historical snapshot absence honest, retained RBAC/photo/XSS safeguards, and documented the future-only hotspot-candidate boundary in `PHASE7E1_HUMAN_REVIEW_EVIDENCE.md`.
- **Phase 7D.1 Security Remediation**:
  - Removed stored-XSS execution paths in the staff dashboard by escaping all report/audit values before HTML rendering and replacing inline action handlers with delegated `data-*` actions.
  - Changed protected photo display to authenticated `fetch` + short-lived in-memory blob URLs. Images remain protected by the existing API permission checks; no token is placed in an image URL.
  - Made dashboard credentials page-memory-only and removed unnecessary staff-token forwarding from public report submission and synthetic GIS requests.
  - Added `tests/test_dashboard_security.py` and expanded image RBAC coverage. Verification: 461 passed, 1 skipped; UI smoke: 41 passed.
- **Phase 7D RBAC + Citizen Report Governance**:
  - Implemented `src/auth.py` with `Role` (`COMMUNITY`, `FIELD_WORKER`, `ADMIN`), `Permission` (12 granular permissions), `DataClassification` (`PUBLIC`, `OPERATIONAL`, `SENSITIVE`, `AUTHORITATIVE`), and immutable `UserContext`.
  - Added server-side role resolution and permission enforcement in `src/api.py` (`resolve_user`, `require_staff_view`, `require_staff_verify`, `require_staff_image`).
  - Added Staff Verification & Governance Dashboard at `/dashboard` (`static/dashboard.html`) for reviewing, verifying, and auditing citizen reports under RBAC.
  - Linked Dashboard with public synthetic GIS presentation in `static/index.html`, `static/app.js`, and `static/map.html`.
  - Accepted ADR 008 (`adr/008-rbac-authorization-model.md`).
  - Added 19 dedicated RBAC tests in `tests/test_rbac.py`. All 457 tests passing.
- **Phase 7C First-Class Provenance Model**:
  - Introduced `src/provenance.py` as single source of truth for `SourceType` and `VerificationStatus` orthogonal dimensions.
  - Accepted ADR 006 (`adr/006-provenance-model.md`). Added `tests/test_provenance.py` (17 tests).
- **Phase 7D Citizen Report Verification State Machine**:
  - Verification state machine with transition validation in `src/reports.py`.
  - Append-only `report_events` audit trail recording `event_type`, `previous_status`, `new_status`, `actor_type`, `actor_id`, `reason`, `timestamp`.
  - Structured AI assessment snapshot preservation (`ai_assessment_snapshot` JSON).
  - Accepted ADR 007 (`adr/007-citizen-report-verification.md`). Added `tests/test_report_verification.py` (24 tests).
- **Phase 5.2 Provenance & Answer Integrity**:
  - Added `ResponseMetadata.data_provenance`, stamped centrally in
    `UnifiedResponse.__post_init__` from `response_type` so no factory or direct
    construction can omit it, and emitted through `to_dict()` to `/ask`.
  - Provenance values: `synthetic_demo_surveillance_database` (structured, hybrid — the same
    literal `/hotspots` reports), `reference_guideline_corpus` (RAG),
    `system_capabilities_metadata` (system). Errors and refusals stay unlabelled.
  - `static/app.js` now derives the DEMO DATA notice from `metadata.data_provenance` instead
    of inferring it from `metadata.route`; a missing field yields no notice, and route alone
    can no longer trigger one. Notice wording, styling, and placement unchanged.
  - Added deterministic bounded formatting for `raw` and `trend` structured results in
    `_format_structured_answer()`, which previously returned `None` for them. Multi-row
    hybrid answers now carry exact DB records (no invented aggregation, omitted-record count
    stated, chronological order kept for trends) and `_ensure_structured_facts()` protection
    applies again. The raw JSON dump is now added to the hybrid prompt only for small results.
  - Extracted `_raw_listing_columns()` so the raw-listing SQL projection and its formatting
    cannot drift apart.
  - Tests: `tests/test_response_schema_formatter.py` (+5), `tests/test_ui_sanitization.py`
    (+5, 1 replaced), `tests/test_structured_semantic_coverage.py` (+9).
  - Baseline: 297 passed, 1 skipped, 0 failed, 0 errors.
  - No routing, retrieval, SQL-generation, database, GIS, model, or dependency changes.
- **Demo startup documentation (documentation only)**: README records the Ollama and model
  prerequisites, the uvicorn command, the `/health/ready` check, a read-only warm-up `/ask`,
  and the honest ~65-70s lazy pipeline cold start, plus the synthetic provenance and
  Pinecone/Chroma fallback caveats.
- **Data provenance cleanup (documentation & metadata only; no code, DB, or API change)**:
  - Corrected `dataset/metadata/dataset_inventory.csv`, `quality_scores.csv`, and
    `licenses.csv`: 44 rows whose `storage_path` holds no data file are now
    `recommended = planned` with fabricated quality scores withheld and
    `pass_fail = Not Assessed - not acquired`.
  - `DS-054`-`DS-060` (GIS) marked NOT ACQUIRED; `DS-060` (NMC ward boundaries) set to
    `LICENSE STATUS: UNKNOWN` - no shapefile, GeoJSON, or raster exists in the repository.
  - Documented `data/structured/hotspots.db` as **synthetic/demo data** generated by
    `src/seed_db.py` (`random.seed(42)`), not authoritative NMC surveillance, across
    `README.md`, `DATASET.md`, `CLAUDE.md`, and the `src/seed_db.py` docstring.
  - Recorded the three-tier provenance boundary (authoritative source data != synthetic
    hotspot data != citizen reports in `data/structured/reports.db`).
  - Flagged `dataset/metadata/generate_metadata.py` as a stale placeholder generator that
    would overwrite the audit if re-run.
- **Phase 4 Local Multimodal Visual Evidence Assessment**:
  - Built `src/vision.py` providing `VisionAssessmentClient` and `VisionAssessmentResult` for genuine image-based inspection using local Ollama multimodal vision models (configurable via `OLLAMA_VISION_MODEL`, default `qwen2.5-vl:3b`).
  - Integrated strict observational system prompt and JSON schema validation (`possible_breeding_evidence`, `potential_breeding_environment`, `no_breeding_evidence`, `indeterminate`).
  - Enforced strict public health invariant: `AI assessment != official hotspot` (reports always saved with `status = 'pending_verification'`; `data/structured/hotspots.db` is never modified).
  - Implemented fail-closed graceful fallback: if Ollama vision is offline, times out, or returns unparseable output, report creation still succeeds with `Indeterminate` visual risk score.
  - Added unit, integration, and safety test suite `tests/test_vision_assessment.py` (12 tests) and updated `tests/test_reports_api.py` (21 tests).
- **Phase 3.4 Evaluation & Observability Framework**:
  - Added UUID `request_id` generation per request across pipeline, FastAPI wrapper (`/ask`), and `logs/llm_pipeline.jsonl`.
  - Extracted Ollama `prompt_eval_count` and `eval_count` as `prompt_tokens` and `completion_tokens`.
  - Preserved vector `top_rrf_score` and cross-encoder `top_rerank_score` in `ResponseMetadata`.
  - Created provider-agnostic `CostTracker` (`src/cost_tracker.py`) with $0.00 rate for local Ollama.
  - Created canonical `eval/golden_dataset.json` (25 cases) and deterministic evaluation runner `eval/run_eval.py`.
  - Added `tests/test_observability.py` unit test suite (10 tests).
  - Recorded P50, P95, and P99 latency percentiles across pipeline stages.
  - Created `adr/003-evaluation-and-observability.md`.
- **Phase 3.1 Production Reliability & Security Remediation**:
  - Removed the local Pinecone secret file and added a credential-free `.env.example`; production secrets remain environment-managed.
  - Moved synchronous `/ask` pipeline work to FastAPI's worker pool, guarded lazy initialization, and return the canonical error response without serializing internal exceptions.
  - Added lexical BM25 fallback for dense Pinecone query failures only when it has matching grounded content; otherwise retrieval fails closed.
  - Reused the HybridRetriever corpus for parent-child indexing, avoiding a duplicate all-document vector-store fetch and corpus allocation at startup.
- **Phase 2.4.x Structured Query Quality & Semantic Coverage**:
  - Refactored deterministic structured intent handling in `src/main.py` around a minimal internal intent record; no LLM SQL generation or retrieval-path changes.
  - Added disease-specific case mapping, exact entomological metric mapping, explicit SUM/AVG/COUNT(DISTINCT ward_id) operations, multi-ward/zone scope retention, ward-level ranking aggregation, chronological trend ordering, and fail-closed unknown scope handling.
  - Strengthened SQL validation to check metric, operation, bound entity/time/risk filters, grouping granularity, entity projection, ranking order/limit, and trend chronology before SQLite execution.
  - Added `tests/test_structured_semantic_coverage.py`: 53 end-to-end natural-language semantic regressions plus semantic-negative checks against independent SQLite reference queries.
- **Phase 2.3.x Query Understanding & Router Hardening**:
  - Implemented `src/query_normalizer.py` pure text normalization layer for hyphen, whitespace, ward format, and domain typo canonicalization.
  - Resolved `high-risk` hyphen regex bug in `_requested_risk_level()`, restoring `risk_level = 'High'` SQL filtering.
  - Added typo normalization (`hostpots` -> `hotspots`, `denge` -> `dengue`) for canonical routing and structured intent mapping.
  - Expanded `LARVAL_INDEX_COLUMNS` to include `container_index` and `pupal_index`.
  - Added unit test suite `tests/test_query_normalizer.py` and updated regression test suite `tests/test_pipeline_routes.py`.
- Added FastAPI wrapper (`src/api.py`) with `/health/live`, `/health/ready`, `/ask`, CORS, and lazy pipeline initialization.
- Split health semantics: liveness is process-only; readiness requires populated Pinecone and reports Ollama availability without loading the full pipeline.
- Made Ollama endpoint configuration production-safe via `OLLAMA_BASE_URL` / `OLLAMA_MODEL` (empty env treated as unset; local default only when blank).
- Updated Render blueprint (`render.yaml`) with `healthCheckPath: /health/live`, production Pinecone index name, and Ollama env secrets.
- Verified production startup, Pinecone readiness, CORS preflight, and Ollama-unavailable fallback behavior.

## v0.6.0 - 2026-08-07
- **Pinecone Vector Store Migration**:
  - Migrated vector store from ChromaDB to Pinecone serverless (`src/vectorstore.py`)
  - Added clean public API: `similarity_search_with_score()`, `list_all_documents()`, `count()`
  - Refactored callers away from `_collection` internal access
  - Added `src/migrate_to_pinecone.py` one-shot migration script and `src/verify_pinecone_production.py` verification suite
  - Updated all ingestion scripts to support Pinecone upsert (with ChromaDB fallback)
- **Unified Response Schema & Response Formatter**:
  - Added `src/response_schema.py` — canonical `UnifiedResponse` dataclass with factory classmethods (`create_structured()`, `create_unstructured()`, `create_system()`, `create_error()`)
  - Added `src/response_formatter.py` — sole presentation layer with markdown answer sanitization and citation formatting
  - Updated `src/main.py` — all routes use `UnifiedResponse` factories and return `to_dict()`
  - Updated `src/answer_formatter.py` — delegates CLI display to `ResponseFormatter`
  - Updated `src/system_responses.py` — uses `UnifiedResponse.create_system()`
- **Phase 3 Backend Verification & System Intent Layer**:
  - Implemented 115-query pre-router system intent interceptor (`src/system_intent.py`, `src/system_responses.py`)
  - Pre-router interception for meta queries (help, capabilities, version, document list, scope)
  - Fixed `AttributeError` in `PineconeVectorStore.list_all_documents()` pagination handling
- **Test Suite & Verification Reports**:
  - Added 115-query intent test suite (`src/intent_tests.py`)
  - Added 500-query end-to-end system validation suite (`src/system_validation.py`)
  - Added `tests/test_response_schema_formatter.py`, `tests/test_pipeline_routes.py`, `tests/test_pinecone_smoke.py`
  - Achieved 100.00% validation pass rate across 500 system validation queries (0.04ms average latency)
  - All 20 unit tests pass cleanly in pytest suite

## v0.5.0 - 2026-08-07
- Implemented Phase 2.3.5 System Intent Layer (`src/system_intent.py`, `src/system_responses.py`)
- Pre-router interception for meta queries (help, capabilities, version, document list, scope)
- Achieved 100.00% intent classification accuracy across 115 test cases (`src/intent_tests.py`)

## v0.4.0 - 2026-08-06
- Completed Phase 2.4 Structured Data Engine Quality Gate Verification (162 fixed/raw SQL functional queries, 4.97ms latency). This verified structured-engine execution and fixed-query aggregations; it did not establish end-to-end natural-language-to-SQL semantic accuracy.

## v0.3.0 - 2026-08-05
- Added Rule-based Query Router (`src/query_router.py`) and validation test suite (`tests/test_query_router.py`)

## v0.2.0 - 2026-08-05
- Added local Ollama `llama3.2:3b` LLM grounding chain and refusal guardrails
- Achieved 97.62% claim lexical grounding score on initial benchmark

## v0.1.0 - 2026-08-04
- Built hybrid dense-sparse retriever, reranker, and parent-child context retriever
- Validated retrieval accuracy (Recall@3 = 92.55%)
