# Tasks

TODO
- FastAPI REST Wrapper & Streamlit Dashboard UI
- Domain-specific edge fine-tuning

DOING
- Phase 4: Field UI & FastAPI REST Wrapper Deployment

DEFERRED (non-blocking, not Phase 5.2 failures)
- `tests/test_query_router_comprehensive.py` reports 180/182: two stale fogging-query
  expectations predate the Phase 3.4.1 decision to treat `fogging` as a knowledge signal.
  The router is behaving as designed; the expectations are what is out of date.
- Pairwise `sys.modules` mock leakage: the full suite is green with a writable basetemp,
  but certain module/order combinations run in isolation can still fail.
- Demo GIS UX polish (`static/map.html`) — synthetic geometry only.
- Future authoritative NMC acquisition work — external, see Phase 5.5.
- Real NMC identity provider integration (OIDC/SAML/LDAP), citizen report ownership/IDOR,
  and role-aware RAG retrieval policy.

DONE
- Phase 7I Operational GIS & Spatial Assistance — Protected staff operational GIS endpoint (`GET /operational/hotspot-candidates/gis`), dynamic WGS84 coordinate join without duplication in `operations.db`, staff-only operational map tab on dashboard, status/accuracy/stale source visualization, unmapped candidate preservation, and boundary isolation (`src/operations.py`, `src/api.py`, `static/dashboard.html`, `static/style.css`, `tests/test_operational_gis.py`, `tests/test_dashboard_security.py`, `tests/test_ui_smoke.py`)
- Phase 7G Individual Staff Identity & Scope Authorization — `staff_users` table in `reports.db` with SHA-256 token hashing, `staff_cli` provisioning/revocation/rotation CLI, extended `UserContext` (`display_name`, `scope_zones`), server-side zone scope enforcement across report and candidate endpoints, individual verifier audit attribution, and fail-closed isolation (`src/auth.py`, `src/staff_cli.py`, `src/reports.py`, `src/operations.py`, `src/api.py`, `adr/010-individual-staff-identity.md`, `tests/test_staff_identity.py`, `tests/test_scope_authorization.py`)
- Phase 7F.1 Hotspot Candidate Implementation — isolated operational candidate/event store, explicit role permissions, source-verified protected APIs, constrained audit lifecycle, and non-authoritative/public-GIS boundary (`src/operations.py`, `src/auth.py`, `src/api.py`, `adr/009-hotspot-candidate-workflow.md`, `tests/test_hotspot_candidates.py`, `PHASE7F1_HOTSPOT_CANDIDATE_IMPLEMENTATION.md`)
- Phase 7E.1 Human Review Evidence Completion — protected staff display of stored AI evidence/confidence/limitations, derived report timing, explicit citizen-report provenance, honest historical absence, and documented future candidate boundary (`src/reports.py`, `static/dashboard.html`, `tests/test_report_verification.py`, `tests/test_dashboard_security.py`, `PHASE7E1_HUMAN_REVIEW_EVIDENCE.md`)
- Phase 7D.1 Security Remediation — dashboard stored-XSS elimination, page-memory-only staff token,
  authenticated blob-based photo display, and dashboard/image security regressions
  (`static/dashboard.html`, `static/app.js`, `static/map.html`, `tests/test_dashboard_security.py`,
  `tests/test_rbac.py`)
- Phase 7D RBAC + Citizen Report Governance — Role, Permission, DataClassification enums, UserContext, server-side FastAPI authorization enforcement, verification state machine, append-only report_events audit trail, structured AI snapshot preservation, Staff Verification Dashboard (/dashboard), role-aware UI/GIS (`src/auth.py`, `src/api.py`, `static/dashboard.html`, `static/map.html`, `static/index.html`, `static/app.js`, `adr/008-rbac-authorization-model.md`, `tests/test_rbac.py`)
- Phase 7C First-Class Provenance Model — SourceType and VerificationStatus orthogonal dimensions, canonical label mapping (`src/provenance.py`, `adr/006-provenance-model.md`, `tests/test_provenance.py`)
- Phase 5.2 Provenance & Answer Integrity — backend `data_provenance`, frontend consumption
  of it, and deterministic multi-row hybrid formatting (`src/response_schema.py`,
  `static/app.js`, `src/main.py`, `tests/test_response_schema_formatter.py`,
  `tests/test_ui_sanitization.py`, `tests/test_structured_semantic_coverage.py`)
- Phase 3.4 Evaluation & Observability Framework (`src/cost_tracker.py`, `eval/golden_dataset.json`, `eval/run_eval.py`, `tests/test_observability.py`, `adr/003-evaluation-and-observability.md`)
- Phase 3.1 Production Reliability & Security Remediation
- Phase 2.4 Structured Data Engine Quality Gate Verification (`src/db.py`, `src/seed_db.py`, `tests/test_structured_engine_verification.py`)
- Token-efficient documentation restructuring
- Rule-based Query Router in `src/query_router.py` & validation tests (`tests/test_query_router.py`)
- Document ingestion & ChromaDB persistence (`src/ingest.py`)
- Hybrid dense + sparse BM25 retriever (`src/hybrid_retriever.py`)
- Cross-Encoder reranker (`src/reranker.py`) & Parent-Child retriever (`src/parent_child_retriever.py`)
- Local LLM grounding chain & faithfulness evaluation (`src/evaluate_faithfulness.py`)

---

TASK:
CHUNK 1 � Chatbot Feature Boundary & Integration Contract

Status:
COMPLETED / VERIFIED

Date:
2026-09-03

Objective:
Prepare the existing Chatbot implementation so that it can function as a chatbot feature inside a larger college application, without breaking the verified baseline. Document the integration boundary.

What was inspected:
- Parent repository structure (Backend, Dashboard, Aerial_Intelligence, Ground_Intelligence - all empty stubs).
- src/api.py, src/query_router.py, src/main.py
- Existing FastAPI endpoints, RAG pipeline orchestration, structured data engine logic, and auth scoping.

What was changed:
- Created the Chatbot Feature Boundary & Integration Contract document.
- Verified that the current FastAPI implementation natively supports a clean feature boundary without requiring code refactoring or over-engineered abstractions.

Files changed:
- [NEW] docs/CHATBOT_INTEGRATION_CONTRACT.md
- [MODIFY] TASKS.md

Files intentionally not changed:
- src/api.py (Current POST /ask is a perfectly clean boundary).
- src/query_router.py (Routing is already decoupled from LLM execution).
- src/main.py (No orchestration changes needed yet).

Integration contract:
See docs/CHATBOT_INTEGRATION_CONTRACT.md.
The parent application should integrate by calling the existing POST /ask endpoint or by mounting the Chatbot/ routes. The UI should eventually become an embedded component rather than a standalone app.

Current architecture:
- Presentation (Standalone UI, to be replaced/embedded)
- API Boundary (src/api.py)
- Orchestration (src/main.py)
- Capabilities (RAG, Structured DB, Vision, Citizen Reports, Hotspot Candidates, Operational GIS)
- Models (Llama 3.2, all-MiniLM, Qwen2.5-VL)

Tests executed:
- tests/test_api_reliability.py
- tests/test_ui_smoke.py

Test results:
- 14 passed in 2.56s. No regressions in API or UI capabilities.

Security verification:
- Establishing the feature boundary conceptually did not weaken any existing authorization boundaries. The backend continues to use strict UserContext and RBAC for all operational routes.

Architecture impact:
- Formalized the transition from "standalone chatbot app" to "encapsulated chatbot feature".

Known limitations:
- Authorization-aware retrieval (governed corpus) is not yet implemented.
- The parent app integration is pending the parent app's actual backend/frontend implementation (currently empty).

Parent-app dependency:
- The parent application currently has no backend or frontend code. The Chatbot module is ready to be consumed when the parent app is built.

Next task:
Implement Governed Corpus Foundation (Authorization-Aware Retrieval).
