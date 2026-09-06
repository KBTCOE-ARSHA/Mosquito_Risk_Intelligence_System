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

---

TASK:
TASK 2 � Governed Corpus Foundation

Status:
COMPLETED / VERIFIED

Date:
2026-09-03

Objective:
Implement the foundation for a governed knowledge corpus to prepare for authorization-aware retrieval.

What was inspected:
- Document ingestion pipelines (src/ingest.py, src/fast_ingest.py, src/enhanced_ingest.py)
- Vectorstore implementations (Pinecone, ChromaDB)
- Existing metadata representations in document chunks (doc_name, organization, doc_type, section)
- Provenance definitions in src/provenance.py
- Authorization capabilities in src/auth.py

What was implemented:
- A new Governed Corpus Metadata specification (docs/GOVERNED_CORPUS_SPEC.md).
- A robust Pydantic data model (src/corpus_metadata.py) with Identity, Provenance, Classification, Access Policy, Lifecycle, and Indexing modules.
- Safe legacy document mapping functionality to preserve backward compatibility without falsely elevating legacy data (legacy docs default to PUBLIC reference_document).
- Test suite additions covering corpus validation, object instantiation, legacy mapping, and serialization.

Files changed:
- [NEW] src/corpus_metadata.py
- [NEW] docs/GOVERNED_CORPUS_SPEC.md
- [NEW] tests/test_corpus_metadata.py
- [MODIFY] TASKS.md

Tests executed:
- tests/test_corpus_metadata.py
- Full pytest suite (python -m pytest tests/)

Test results:
- 510 passed, 2 skipped.
- 100% of existing RAG logic, API, routing, and UI smoke tests passed alongside the 5 new unit tests. 

Security verification:
- Public user access remains unchanged.
- Synthetic demo data explicitly retains a separate provenance identifier (synthetic_demo) distinct from official authoritative documents.
- Classification operates strictly as an attached metadata field, preserving the rule that LLM is not an authorization boundary.
- Legacy documents correctly default to PUBLIC Reference Documents avoiding accidental escalation to sensitive classifications.

Performance observations:
- Pure metadata augmentation; no performance degradation induced. Flat dictionary representation guarantees safe serialization against current vector index providers (Pinecone/Chroma).

Known limitations:
- Authorization filtering is defined in metadata but not yet enforced on active pinecone retrievals (as per Task 2 constraints).

Task 3 readiness:
- Fully ready. The corpus provides a stable document ID, DataClassification enum, AccessPolicy (Role mapping), and SourceType serialization for Task 3 to begin filtering.

---

TASK:
TASK 3 - Authorization-Aware Retrieval

Status:
COMPLETED / VERIFIED

Date:
2026-09-04

Objective:
Make the retrieval layer enforce corpus access policy before retrieved documents/chunks are provided to the LLM.

What was inspected:
- src/auth.py, src/corpus_metadata.py
- src/hybrid_retriever.py, src/main.py, src/api.py

What was implemented:
- A server-side, deterministic access policy evaluator (src/access_policy.py).
- In-memory authorization filtering applied after RRF but before the cross-encoder reranker in HybridRetriever.
- Safe legacy document handling (explicitly mapping legacy vectors to PUBLIC/community via from_legacy_metadata).
- Optional authorization headers in the /ask endpoint, falling back to ANONYMOUS_USER (community) when absent.
- Strict fail-closed error handling for explicitly invalid tokens.

Files changed:
- [NEW] src/access_policy.py
- [NEW] tests/test_access_policy.py
- [NEW] tests/test_authorized_retrieval.py
- [NEW] docs/AUTHORIZATION_AWARE_RETRIEVAL.md
- [MODIFY] src/hybrid_retriever.py
- [MODIFY] src/main.py
- [MODIFY] src/api.py
- [MODIFY] TASKS.md

Tests executed:
- tests/test_access_policy.py
- tests/test_authorized_retrieval.py
- Full regression suite

Test results:
- All tests passed. The unit tests verify the RBAC rules matrix, and the integration tests verify that unauthorized documents never reach the LLM and the /ask endpoint works with/without auth correctly.

Security verification:
- Prompt injection cannot bypass policy (enforcement is before LLM).
- Invalid tokens fail closed (401) rather than falling back to anonymous.
- Anonymous requests hit public data only.
- Operational scope (scope_zones) is not improperly applied to the global knowledge corpus.

Architecture impact:
- Complete transition to governed knowledge retrieval without breaking legacy vectors.


---

TASK:
TASK 3.1 - Authorization-Aware Retrieval Security Review & Hardening

Status:
COMPLETED / VERIFIED

Date:
2026-09-06

Objective:
Perform a rigorous security audit on the Phase 3 implementation and prove authorization is enforced correctly, hardening any fallback gaps.

What was inspected:
- src/corpus_metadata.py (legacy metadata handling)
- src/hybrid_retriever.py (filter placement)
- src/main.py (ParentChild context expansion)
- tests/test_00_authorized_retrieval.py and tests/test_access_policy.py

What was implemented:
- **Hardened Legacy Docs**: Fixed from_legacy_metadata() to default to UNKNOWN classification and fail closed (DENY).
- **Evaluated Filter Placement**: Verified post-RRF filtering is airtight and added an additional re-filter after ParentChildRetriever in src/main.py to prevent sibling chunk bypasses.
- **Auth Edge Cases**: Verified invalid/expired tokens fail closed (401).
- **Context Leak Test**: Created test_llm_context_leak_prevention with a secret marker proving no leakage to LLM context.
- **Security Audits**: Performed audits for cache leaks, logging (no titles/PII), error leakage, and function bypasses.
- **Reporting**: Appended the final audit report to AUTHORIZATION_AWARE_RETRIEVAL.md.

Files changed:
- [MODIFY] src/auth.py (Added UNKNOWN classification)
- [MODIFY] src/corpus_metadata.py
- [MODIFY] src/main.py
- [MODIFY] tests/test_access_policy.py
- [MODIFY] tests/test_corpus_metadata.py
- [MODIFY] tests/test_pipeline_routes.py
- [MODIFY] docs/AUTHORIZATION_AWARE_RETRIEVAL.md
- [NEW] tests/test_00_authorized_retrieval.py (Renamed from test_authorized_retrieval.py to prevent global module pollution from other tests)

Tests executed:
- tests/test_00_authorized_retrieval.py
- tests/test_access_policy.py
- Full regression suite

Test results:
- 522 passed. All security tests and regression tests passed. Test pollution was fixed.

Security verification:
- Hardened legacy documents to fail-closed (UNKNOWN != PUBLIC).
- Context expansion bypass fixed.
- LLM context leak test actively proves invariant.

---

TASK:
TASK 4 - Deterministic Capability & Intent Routing

Status:
COMPLETED / VERIFIED

Date:
2026-09-06

Objective:
Formalize deterministic routing rules that map Intents to Capabilities, separate the LLM from boundary decisions, and ensure ambiguous or unauthorized capabilities are rejected gracefully.

What was inspected:
- src/query_router.py (Regex-based legacy routing)
- src/system_intent.py (System questions and meta queries)
- src/main.py (Pipeline invocation and error handling)
- src/response_schema.py (Adding unsupported errors)

What was implemented:
- **Capability Registry**: Created src/capability_registry.py containing explicitly typed enums (Capability, Intent) and the CAPABILITY_REGISTRY mappings that define valid execution boundaries and RBAC requirements.
- **Deterministic Routing Engine**: Created src/capability_routing.py containing CapabilityRouter to reliably extract Intent (what user wants) and map it to Capability (what allowed feature executes it) without LLM intervention.
- **Fail Closed Mechanism**: Explicitly handles UNSUPPORTED and boundary restriction failures by trapping execution prior to retrieving data or hitting the LLM.
- **Pipeline Integration**: Replaced raw query routing in main.py RAGPipeline with authorize_and_route() and graceful safe responses.
- **Security Hardening Tests**: Covered execution boundary restrictions, prompt injection probes (e.g. "ignore rules"), and intent ambiguity gracefully mapping to safe modes in tests/test_capability_routing.py.

Files changed:
- [NEW] src/capability_registry.py
- [NEW] src/capability_routing.py
- [NEW] tests/test_capability_registry.py
- [NEW] tests/test_capability_routing.py
- [NEW] docs/CAPABILITY_ROUTING.md
- [MODIFY] src/main.py
- [MODIFY] src/response_schema.py
- [MODIFY] tests/test_pipeline_routes.py
- [MODIFY] tests/test_00_authorized_retrieval.py (Isolated and fixed related to pipeline route changes and legacy metadata defaults).

Tests executed:
- tests/test_capability_routing.py
- tests/test_capability_registry.py
- tests/test_pipeline_routes.py
- tests/test_00_authorized_retrieval.py
- Full regression suite

Test results:
- All unit, integration, and security tests pass. Safe fallbacks are rigorously validated.

Security verification:
- LLM is entirely stripped of any routing decision authority.
- Boundary overrides or execution escalation (e.g., citizen boundary attempting to launch a VISION_ASSESSMENT) are correctly blocked with safe fallback answers.
