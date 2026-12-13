# ARSHA progress · 13 December 2026

The local deployment fixes have passed targeted checks. Public rollout is pending target-host verification. The cause of the college incident remains unknown.

| Area | Current behavior |
|---|---|
| Returning users | Citizen chat works with blocked storage. Invalid report records are skipped and valid history survives a failed write. |
| Startup | The API preloads the pipeline by default. Strict bootstrap requires completed Ollama text generation. |
| Shared Wi-Fi | Each browser has a separate allowance under a shared network ceiling. Chat and optional vision share two inference slots by default. |
| Diagnosis | Match X-Request-ID to a timing record to see HTTP status, failure category and response completion. |

Health polling now waits for completion before scheduling the next request. Chat and dashboard sign-in recover after a timeout. D07 is implemented in English, Hindi and Marathi. The local Chroma rebuild passed. Strict preparation and admission remain blocked by unavailable Ollama. See [deployment verification](docs/DEPLOYMENT_VERIFICATION.md). See [open tasks](TASKS.md#remaining-work), [test evidence](TEST_RESULTS.md) and [operations](docs/DEPLOYMENT_RUNBOOK.md).

## Historical milestones

> **Historical log.** Phase notes below are kept as history and may describe superseded
> behaviour or test counts. `TASKS.md` is the current task ledger and verification record.

Completed
- Phase 1: Ingestion & Hybrid Retrieval Pipeline
- Phase 2: Local LLM Grounding & Faithfulness Evaluation
- Phase 3: Rule-based Query Router & Validation Suite
- Phase 2.4: Structured Data Engine Quality Gate Verification
- Phase 2.4.x: Structured Query Quality & Semantic Coverage
- Phase 3.1: Production Reliability & Security Remediation
- **Phase 3.4 Evaluation & Observability Framework**:
  - UUID `request_id` tracing across pipeline, FastAPI wrapper (`/ask`), and `logs/llm_pipeline.jsonl`
  - Token counter extraction (`prompt_tokens`, `completion_tokens`, `total_tokens`) in `src/llm.py`
  - Vector score preservation (`top_rrf_score`, `top_rerank_score`) in response metadata
  - Provider-agnostic `CostTracker` ($0.00/query for local Ollama)
  - Canonical `eval/golden_dataset.json` (initially 25 cases, later expanded to 37 — see Phase 3.4.2 note) & deterministic evaluation runner `eval/run_eval.py`
  - Statistical P50/P95/P99 latency percentile reporting
  - 64/64 unit & integration tests passing cleanly

- **Phase 3.4.1 — Evaluation Failure Investigation & Targeted Fixes**:
  - Investigated 25-case online benchmark failure modes across production pipeline, evaluator, and ground-truth dataset.
  - Resolved `_requested_risk_level` filter injection during ranking queries in `src/main.py`.
  - Expanded `allowed_scope_starters` and domain/guidance vocabulary to protect hybrid and technical RAG queries.
  - Added procedural trigger knowledge signals (`"fogging"`, `"triggers"`, `"emergency"`) and standalone `"density"` routing in `src/query_router.py`.
  - Expanded Devanagari domain map (`"डेंग्यूचे"`, `"वॉर्डातील"`, `"रुग्णांची"`, etc.) with length-descending replacement in `src/multilingual.py`.
  - Updated parameterized SQL evaluation context checking in `eval/run_eval.py` and expanded WHO document sources in `eval/golden_dataset.json`.
  - Verified benchmark improvements: Routing 96.0%, Retrieval Recall@3 90.91% (+54.55%), Recall@5 100%, MRR 0.8409 (+0.5076), Ground Truth Answer Match 52.0% (+12.0%).

- **Phase 3.4.2 — Final Golden-Case Failure Investigation & Benchmark Baseline**:
  - Conducted root-cause investigation across all 25 canonical golden cases (`eval/golden_dataset.json`).
  - Added scope tag context injection (`_prepare_structured_data_context`) in `src/main.py` so LLM prompts explicitly receive ward/zone scope grounding (`ward_id`, `zone`, `month`, `year`).
  - Updated `_is_sum_request` in `src/main.py` to match case total queries regardless of word order (`"cases ... how many"`).
  - Added standalone `"density"` intent mapping to `breteau_index` ranking in `src/main.py`.
  - Added word boundary regex `\b` enforcement in `src/query_router.py` to prevent substring false-positives (`"forecast"` matching `"case"`).
  - Updated `eval/run_eval.py` to strip formatting commas in digits (`"11,089"` -> `11089`) and support Devanagari spelling variants (`"देंगू"`, `"डेंगू"`, `"डेंग्यू"`).
  - Established final frozen evaluation baseline: **Routing Accuracy 96.0%**, **Ground Truth Answer Match 72.0%** (up from 40.0%, +32.0%), **Structured Value Match 66.67%** (up from 33.33%, +33.34%), **Retrieval Recall@5 100.0%**, **Claim Grounding 92.50%**.
  - Documented legitimate corpus evidence limitations (`GOLD-R02` missing 45° posture, `GOLD-R04` missing numerical fogging threshold) per strict Fix Policy.
  - Phase 3.4 Evaluation & Observability Framework is **FROZEN and CLOSED**.
  - *(Benchmark Dataset Evolution Note: The golden dataset was initially established with 25 cases in Phase 3.4 and subsequently expanded to 37 canonical cases during Phases 5.3.3–5.4.4 with metric-plural symmetry, Devanagari expansion, and adversarial edge cases; see `eval/golden_dataset.json` v2.1 and `TEST_RESULTS.md`)*.

- **Phase 4 Local Multimodal Visual Evidence Assessment**:
  - Implemented decoupled `VisionAssessmentClient` in `src/vision.py` supporting local Ollama vision models (e.g. `qwen2.5-vl:3b`, `moondream`, `llava:7b`).
  - Strict JSON schema validation and observational prompt guardrails.
  - Enforced fail-closed safety boundary: `AI assessment != official hotspot`, `status` initialized to `pending_verification`, zero writes to `hotspots.db`.
  - Added test suites (`tests/test_vision_assessment.py`, `tests/test_reports_api.py`) with 33 passing tests and full mocking isolation.

- **Phase 5.2 Provenance & Answer Integrity** — COMPLETE:
  - *Task 1 — Backend provenance*: `ResponseMetadata.data_provenance` added and stamped
    centrally in `UnifiedResponse.__post_init__`, so no construction path can omit it, and
    serialized through `to_dict()` to `/ask`. Values: `synthetic_demo_surveillance_database`
    for structured and hybrid (deliberately identical to the `/hotspots` source literal),
    `reference_guideline_corpus` for RAG, `system_capabilities_metadata` for system.
    Errors and refusals stay unlabelled — they carry no retrieved or queried facts.
  - *Task 2 — Frontend provenance*: `static/app.js` now reads `metadata.data_provenance`
    instead of inferring demo status from `metadata.route`. A response without the field
    gets no demo label, and route alone can no longer produce one. The DEMO DATA wording,
    styling, and position inside the assistant bubble are unchanged.
  - *Task 3 — Hybrid answer integrity*: `raw` and `trend` operations previously had no
    branch in `_format_structured_answer()` and returned `None`, so multi-row hybrid results
    (160 rows for a zone-wide listing, 32 for a monthly trend) fell back to a raw JSON dump
    with `_ensure_structured_facts()` skipped. Both now produce a deterministic bounded
    section: exact DB values, no invented aggregation, representative records with the
    omitted count stated, and chronological order preserved for trends. The raw JSON dump is
    now included in the prompt only for small results, and fact reinjection engages again.
  - Verification baseline: **297 passed, 1 skipped, 0 failed, 0 errors**
    (`pytest tests/ -q --basetemp=.pytest_temp/p52_task3`); `tests/test_ui_smoke.py` 41 passed;
    `test_structured_semantic_coverage.py` 71 passed; `test_response_schema_formatter.py`
    16 passed; `test_hotspots_api.py` + `test_demo_wards_geojson.py` +
    `test_ui_sanitization.py` 51 passed.
  - No routing, retrieval, SQL-generation, schema, model, or dependency changes.

- **Phase 7C Provenance Model** — COMPLETE:
  - First-class provenance vocabulary module `src/provenance.py` defining `SourceType` and `VerificationStatus` enums.
  - Backward-compatible external labels (`SYNTHETIC_DEMO_SURVEILLANCE_DATABASE`, `REFERENCE_GUIDELINE_CORPUS`, `SYSTEM_CAPABILITIES_METADATA`).
  - Single source of truth across `api.py`, `db.py`, `response_schema.py`, and `app.js`.
  - ADR 006 accepted; 17 unit tests passing in `tests/test_provenance.py`.

- **Phase 7D RBAC + Citizen Report Governance** — IMPLEMENTED (demo-only access model):
  - Role-Based Access Control module `src/auth.py` with `Role` (COMMUNITY, FIELD_WORKER, ADMIN), `Permission` (12 granular permissions), `DataClassification` (PUBLIC, OPERATIONAL, SENSITIVE, AUTHORITATIVE), and immutable `UserContext`.
  - Server-side authorization enforcement on protected report APIs (`src/api.py`); public chatbot and synthetic GIS remain intentionally public.
  - Verification state machine with transition validation and append-only `report_events` audit trail.
  - Structured AI assessment snapshot preservation (`ai_assessment_snapshot` JSON).
  - Staff verification & governance dashboard at `/dashboard` (`static/dashboard.html`) for report review, verification, and audit inspection.
  - Staff dashboard integration and public synthetic GIS presentation (`static/map.html`, `static/app.js`, `static/index.html`).
  - ADR 007 (Verification Workflow) & ADR 008 (RBAC Authorization Model) accepted.
  - 19 dedicated RBAC tests in `tests/test_rbac.py` + 24 verification tests in `tests/test_report_verification.py`.
  - Verification baseline superseded by Phase 7D.1 below.

- **Phase 7D.1 Security Remediation** — COMPLETE WITH DEFERRED GAPS:
  - Eliminated stored dashboard XSS by escaping every report and audit-event field at the dashboard's actual rendering boundary; inline event handlers were removed.
  - Staff credentials are page-memory-only and are no longer persisted in browser storage or forwarded to public report/GIS requests.
  - Restored protected dashboard image review through authenticated `fetch` plus temporary blob URLs; tokens are not exposed in image URLs, logs, or referrers.
  - Added `tests/test_dashboard_security.py` and strengthened report-image RBAC coverage to test render payloads, event payloads, authorized blob loading, and 401/403/authorized image bytes.
  - Verification: **461 passed, 1 skipped, 0 failed**; UI smoke: **41 passed**. `reports.db` and `hotspots.db` checksums remained unchanged.

- **Phase 7E.1 Human Review Evidence Completion** — COMPLETE:
  - Enriched the existing protected staff report-list representation with `citizen_report` source type, status-derived verification status, and an honest unassigned data-classification value; no new public endpoint or database schema was introduced.
  - Dashboard review cards now show canonical stored AI evidence, confidence, and limitations as explicitly advisory; legacy reports with no snapshot display an honest unavailable state without backfill.
  - Added derived pending age and non-pending elapsed review timing, while retaining existing status controls, officer notes, audit events, protected photos, and safe rendering.
  - Documented the future-only, non-authoritative hotspot-candidate contract in `PHASE7E1_HUMAN_REVIEW_EVIDENCE.md`; no candidate, NMC, GIS, RAG, or hotspot implementation was added.

- **Phase 7F.1 Hotspot Candidate Implementation** — COMPLETE WITH DEFERRED GAPS:
  - Added a separate `operations.db` workflow for explicitly human-created, non-authoritative hotspot candidates linked only by immutable `source_report_id`; `reports.db` and synthetic `hotspots.db` remain unchanged.
  - Added explicit view/create/review permissions, protected candidate APIs, constrained state transitions, source-report rechecks, and append-only candidate events. Field workers propose; admins decide.
  - Accepted ADR 009 and added 12 focused candidate security/lifecycle/integrity tests. Candidate GIS, public exposure, automatic AI action, NMC integration, duplicate detection, identity, and jurisdiction scope remain deferred.

- **Phase 7G Individual Staff Identity & Scope Authorization** — COMPLETE:
  - Added `staff_users` table in `reports.db` storing only SHA-256 hashed bearer tokens, individual staff metadata, and optional jurisdiction scope (`scope_zones` JSON).
  - Implemented offline `src/staff_cli.py` for bootstrap, token generation, instant revocation, rotation, and listing.
  - Extended `UserContext` with `display_name`, `scope_zones`, and `is_in_scope()`.
  - Replaced shared environment-variable token resolution with immediate database-backed lookup; fails closed (503) if staff database is empty/unconfigured.
  - Enforced server-side zone scope authorization across report and candidate endpoints; out-of-scope objects return 404 (preventing info leakage), while unassigned reports remain accessible to all staff. Candidates inherit source report scope.
  - Attributed audit event `actor_id` and report `verified_by` to individual `staff_id` values while preserving historical audit records.
  - Accepted ADR 010; added 15 focused tests across `tests/test_staff_identity.py` and `tests/test_scope_authorization.py`. Full test suite: **491 passed, 1 skipped, 0 failed**.

- **Phase 7I Operational GIS & Spatial Assistance** — COMPLETE:
  - Implemented protected operational GIS endpoint `GET /operational/hotspot-candidates/gis` gated by `Permission.VIEW_OPERATIONAL_GIS` and server-side jurisdiction scope (`user.is_in_scope()`).
  - Dynamic WGS84 coordinate join from `reports.db` without copying coordinates into `operations.db`.
  - Added dedicated staff operational map tab in `static/dashboard.html` with interactive SVG projection, status-colored pins, GPS accuracy circles, and stale source report warnings.
  - Provided explicit representation for unmapped candidates (never plotted at 0,0 and never dropped).
  - Public GIS routes (`/hotspots`, `/api/hotspots`, `static/map.html`, `demo_wards.geojson`), databases (`hotspots.db`), and retrieval pipelines remain completely isolated and unmodified.
  - Added 9 dedicated GIS security, scope, and coordinate tests (`tests/test_operational_gis.py`) and updated dashboard security tests. Full test suite: **505 passed, 1 skipped, 0 failed**; UI smoke: **70 passed**.

Current
- Phase 7I Operational GIS & Spatial Assistance is complete. Protected GIS endpoint and staff operational map operate with dynamic coordinate joins and strict scope authorization.

Deferred (non-blocking)
- `tests/test_query_router_comprehensive.py` 180/182 — two stale fogging-query expectations;
  routing itself is correct and was not altered.
- Pairwise `sys.modules` mock leakage — full suite green with a writable basetemp; isolated
  module/order combinations can still fail.
- Demo GIS UX polish; future authoritative NMC acquisition work (external, Phase 5.5).
- Real NMC identity provider integration (OIDC/SAML/LDAP), citizen report ownership/IDOR,
  and role-aware RAG retrieval policy.

Superseded
- Phase 4: Ready with Local Vision Assessment — Citizen report intake with multimodal visual evidence assessment, report isolation, and staff verification boundary.

Next
- Real NMC identity provider integration (OIDC/SAML/LDAP) when municipal infrastructure is connected.

Blocked
- Phase 5.5 (authoritative NMC GIS proof of concept) — external. No NMC data has been
  acquired, no authorization has been received, no real ward geometry or official
  surveillance data is integrated, and the NMC request letter remains an unsent draft.
  The shipped demo GIS is synthetic and does not advance it. See
  `dataset/knowledge/Government/README.md` §7.
