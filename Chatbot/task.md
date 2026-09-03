# Mosquito RAG — Nashik
# Master Engineering Task Plan

**Document type:** Living implementation task tracker  
**Status:** Active  
**Scope:** `Chatbot/` only  
**Rule:** This file is the engineering source of truth for completed, active, blocked, and planned work.

---

# 0. HOW THIS DOCUMENT MUST BE USED

`TASK.md` is a **living document**.

It MUST be read in full before any implementation work begins.

Its companion document **[PRD.md](PRD.md)** MUST also be read in full before implementation. Together they define the complete engineering and product context.

### Pre-implementation reading checklist

Before writing code, modifying files, or proposing changes:

- [ ] Read `task.md` in full (this document)
- [ ] Read `PRD.md` in full
- [ ] Identify the current execution state (§33)
- [ ] Identify which chunk is active and its prerequisites (§29)
- [ ] Review frozen baselines (§6) and non-negotiable rules (§34)
- [ ] Confirm the proposed work does not conflict with completed/verified phases (§4)

**Skipping these steps will lead to reimplementing completed work, violating frozen baselines, or breaking database/security boundaries.**

It MUST be updated whenever a task changes state.

Allowed task states:

- `PLANNED`
- `READY`
- `IN_PROGRESS`
- `BLOCKED`
- `COMPLETED`
- `VERIFIED`
- `DEFERRED`
- `CANCELLED`

A task is NOT `COMPLETED` merely because code was written.

The normal lifecycle is:

```text
PLANNED
   ↓
READY
   ↓
IN_PROGRESS
   ↓
COMPLETED
   ↓
VERIFIED
```

A task should reach `VERIFIED` only after its acceptance criteria and relevant regression tests have been executed.

## Mandatory update rule

After every completed task, update this document with:

1. Status
2. Completion date
3. What changed
4. Files changed
5. Tests executed
6. Test result
7. Security impact
8. Architectural impact
9. Remaining gaps
10. Next task unlocked

Do not erase historical information.

If a task is later changed, append a short update rather than rewriting history.

---

# 1. PROJECT SCOPE

The Mosquito RAG system is a chatbot feature inside the larger college application.

Current repository structure conceptually:

```text
Mosquito_Risk_Intelligence_System/
│
├── Aerial_Intelligence/
├── Backend/
├── Dashboard/
├── Documentation/
├── Ground_Intelligence/
└── Chatbot/                    ← ONLY IMPLEMENTATION SCOPE
```

## Absolute implementation boundary

Current team work is restricted to:

```text
Chatbot/
```

The parent application may be inspected for integration understanding.

Do NOT modify parent application files unless the project scope is explicitly changed and recorded in this document.

---

# 2. PRODUCT TARGET

The final product is:

```text
College Application
        │
        └── Chatbot Feature
                │
                ▼
          Mosquito RAG
                │
        ┌───────┼────────┐
        ↓       ↓        ↓
       RAG     SQL     Vision
        │       │        │
        └───────┼────────┘
                ↓
           Verification
                ↓
       Authorized Operations
```

The current localhost FastAPI application is a development/runtime harness.

It must not be treated as proof that the final product is a standalone application.

---

# 3. ENGINEERING PRINCIPLES

All future tasks must follow these principles.

## 3.1 Models are replaceable

Models are implementation components.

The product value is:

```text
Orchestration
+ Governance
+ Security
+ Domain grounding
+ Verification
+ Provenance
```

Do not design business logic around one specific LLM.

## 3.2 Deterministic routing

Capability selection must remain deterministic and testable.

The LLM must not become the authorization mechanism.

## 3.3 Governed corpus

Future protected knowledge must follow:

```text
Document
 ↓
Classification
 ↓
Access metadata/policy
 ↓
Index
 ↓
Authorized retrieval
 ↓
Reranking
 ↓
Generation
```

A user must not retrieve restricted information simply because the document exists on the server.

## 3.4 Human authority

AI provides advisory evidence.

AI does not:

- verify citizen reports,
- accept hotspot candidates,
- reject hotspot candidates,
- declare official surveillance,
- trigger municipal interventions.

## 3.5 Security is server-side

Frontend hiding is not authorization.

Authorization must be enforced before protected data is returned to the model or client.

## 3.6 Infrastructure must be justified

Do not add Redis, Kafka, Kubernetes, P2P networking, or other infrastructure without a measurable requirement.

## 3.7 Smallest reliable change

Prefer:

```text
small, testable architectural improvement
```

over:

```text
large enterprise abstraction with no current problem to solve
```

---

# 4. CURRENT SYSTEM — COMPLETED BASELINE

The following work has already been completed before this task plan.

These are historical baseline items and should NOT be reimplemented unless a regression is discovered.

---

## PHASE 0 — Core Project Foundation

**Status:** VERIFIED

Completed:

- Initial Mosquito RAG project structure
- FastAPI backend
- local development runtime
- core chatbot interface
- basic configuration
- test foundation

---

## PHASE 1 — Core RAG

**Status:** VERIFIED

Completed:

- document ingestion/indexing foundation
- dense retrieval
- lexical/BM25 retrieval
- hybrid retrieval
- reciprocal rank fusion
- reranking
- local LLM generation

Current conceptual path:

```text
Question
 ↓
Normalization
 ↓
Retrieval
 ├── Dense
 └── BM25
 ↓
RRF
 ↓
Cross Encoder
 ↓
Context
 ↓
Local LLM
```

---

## PHASE 2 — Structured Query Path

**Status:** VERIFIED

Completed:

- query normalization
- intent extraction
- structured SQL generation
- semantic SQL validation
- SQLite-backed structured querying

Core invariant:

> Structured statistics must come from structured data, not invented by the LLM.

---

## PHASE 2.x — Safety and Routing

**Status:** VERIFIED

Completed:

- deterministic query routing
- supported-domain handling
- refusal/out-of-domain behavior
- response schema controls
- semantic SQL validation
- multilingual handling

---

## PHASE 3 — End-to-End / Pinecone

**Status:** VERIFIED

Completed:

- end-to-end RAG integration
- Pinecone production vector index
- vector migration from ChromaDB
- retrieval verification

Current vector index context:

```text
Index: mosquito-rag
Vectors: approximately 1,652
```

---

## PHASE 3.1 — Production Reliability and Security

**Status:** VERIFIED

Completed:

- API reliability improvements
- security hardening
- validation
- regression coverage
- error handling

---

## PHASE 3.4 — Demo Evaluation / Regression

**Status:** VERIFIED

Completed:

- regression evaluation
- benchmark tracking
- UI smoke testing
- response schema validation

---

## PHASE 3.5 — End-to-End Validation

**Status:** VERIFIED

Completed:

- end-to-end validation
- RAG path validation
- structured path validation
- UI/backend interaction validation

---

## PHASE 5.x — Evaluation Program

**Status:** VERIFIED

Completed:

- evaluation experiments
- retrieval evaluation
- multilingual evaluation
- benchmark refinement
- model experiments
- documented limitations

Canonical benchmark evolved from the earlier 25-case set to a 37-case canonical dataset.

Important metric rule:

```text
Lexical grounding ≠ semantic faithfulness
Benchmark pass rate ≠ overall chatbot accuracy
```

---

## PHASE 6 — Prototype / Demo Baseline

**Status:** VERIFIED

Completed:

- integrated prototype
- local model stack
- citizen-facing chatbot
- staff-facing workflows
- demo infrastructure

---

## PHASE 7A — NMC Integration Readiness

**Status:** VERIFIED

Completed:

- integration boundary analysis
- authoritative-data requirements
- NMC-readiness documentation

---

## PHASE 7C — Provenance

**Status:** VERIFIED

Completed:

- provenance model
- evidence tracking
- source distinction

---

## PHASE 7D — Citizen Report Governance + RBAC

**Status:** VERIFIED

Completed:

- citizen report workflow
- staff roles
- permissions
- governance boundaries
- protected operational routes

---

## PHASE 7D.1 — Security Remediation

**Status:** VERIFIED

Completed:

- stored XSS remediation
- authenticated photo retrieval
- blob URL handling
- removal of persisted dashboard credentials
- server-side staff authorization improvements

---

## PHASE 7E — Government Workflow Readiness

**Status:** VERIFIED

Completed:

- government workflow boundary
- human-review requirements
- operational governance

---

## PHASE 7E.1 — Human Review Evidence

**Status:** VERIFIED

Completed:

- AI advisory evidence
- confidence information
- limitations
- provenance
- review timing/state

AI remains advisory.

---

## PHASE 7F / 7F.1 — Hotspot Candidate

**Status:** VERIFIED / PASSED WITH GAPS → subsequently hardened

Completed:

- separate operational candidate object
- immutable `source_report_id`
- candidate lifecycle
- field-worker proposal flow
- administrator decision flow
- candidate audit trail
- separate operations database

Conceptual lifecycle:

```text
pending_operational_review
        ↓
accepted / rejected
        ↓
closed
        ↑
      reopen
```

---

## PHASE 7G — Individual Staff Identity

**Status:** VERIFIED

Completed:

- individual staff identity
- bearer-token resolution
- staff roles
- operational scope
- audit attribution
- authorization controls

---

## PHASE 7I — Staff Operational GIS

**Status:** VERIFIED

Completed:

- staff operational GIS
- scope-aware display
- candidate coordinate resolution
- protected operational access
- public/staff GIS separation

---

# 5. FINAL PRE-FREEZE AUDIT — COMPLETED

**Status:** VERIFIED

The final pre-freeze audit identified and repaired the following issues.

## P0-1 — Citizen `/ask` UI exception

Problem:

```text
getAuthHeaders()
```

was referenced from citizen `app.js` even though it was defined only in the staff dashboard.

Resolution:

- removed the undefined call from the public `/ask` request
- retained public request headers
- preserved voice/photo/GPS warnings

Result:

- citizen `/ask` path no longer throws the client-side `ReferenceError`

---

## P0-2 — Staff demo bootstrap gap

Problem:

- staff identity table could be empty
- demo authentication setup was not sufficiently documented

Resolution:

- deterministic `scripts/seed_demo.py`
- idempotent demo setup
- documented staff CLI/bootstrap process

---

## P0-3 — Missing demo operational state

Problem:

- `operations.db` had no demo candidates/events

Resolution:

Seeder now creates:

- demo admin
- scoped field worker
- verified demo reports
- pending operational candidate
- accepted candidate
- report events
- candidate events

---

## P1-1 — Misleading benchmark terminology

Changed misleading claims such as:

```text
100% benchmark accuracy
```

to precise validation terminology.

---

## P1-2 — Zero-hallucination claim

Removed unsupported:

```text
zero hallucination
```

claims.

Replaced with grounded-querying language and explicit domain-boundary/refusal descriptions.

---

## P1-3 — Lexical overlap misnamed as faithfulness

Corrected metric terminology.

Current label:

```text
Claim Lexical Grounding Score
```

rather than semantic faithfulness.

---

## 25 vs 37 benchmark contradiction

Resolved documentation drift.

Canonical dataset:

```text
37 cases
```

Historical 25-case dataset is retained only as historical evolution.

---

## ADR-008 authorization wording

Corrected inaccurate wording suggesting every endpoint required authentication.

Actual model:

```text
Public citizen endpoints
+
Protected staff operational endpoints
```

---

## Zone mapping

Confirmed nullable `detected_zone` is intentional for live reports where official NMC geometry is unavailable.

---

# 6. CURRENT FREEZE BASELINE

The following must be treated as stable baseline components.

Unless a future task explicitly demonstrates a regression or necessary architectural change, do not modify their behavior.

Primary protected baseline:

```text
RAG retrieval
Hybrid retrieval
RRF
Cross-encoder reranking
Query routing
Structured SQL path
Evaluation methodology
Canonical golden dataset
```

Files requiring particular caution include:

```text
src/hybrid_retriever.py
src/reranker.py
src/vectorstore.py
src/query_router.py
eval/run_eval.py
eval/golden_dataset.json
```

If one of these files must change, the task MUST contain:

- exact reason,
- expected behavioral impact,
- regression tests,
- benchmark comparison,
- rollback plan.

---

# 7. CURRENT VERIFIED TEST BASELINE

Latest reported verification:

## Full pytest

```text
505 passed
1 skipped
2 warnings
```

## UI smoke

```text
70 passed
0 failed
```

## Staff / candidate / GIS / authorization suite

```text
79 passed
0 failed
```

These are historical verification results and must be rerun after changes that could affect the relevant behavior.

---

# 8. DATABASE BOUNDARIES

## `hotspots.db`

Purpose:

```text
Synthetic/demo surveillance data
```

Must NOT become:

- citizen report database
- operational candidate database
- staff identity database

---

## `reports.db`

Contains:

- citizen reports
- report events
- staff identity information
- relevant verification information

---

## `operations.db`

Contains:

- hotspot candidates
- candidate events

Candidate location must be resolved through:

```text
candidate.source_report_id
        ↓
report
        ↓
GPS coordinates
```

Do not duplicate report coordinates into the operational candidate database.

---

# 9. CURRENT MODEL BASELINE

Current baseline:

```text
Text LLM
Llama 3.2 3B

Embeddings
all-MiniLM-L6-v2

Reranker
cross-encoder/ms-marco-MiniLM-L-6-v2

Vision
Qwen2.5-VL 3B
```

Do not replace these as part of architectural work.

A future model replacement requires workload-specific evaluation.

---

# 10. NEW WORK — ARCHITECTURAL EVOLUTION

The next work should gradually introduce the following capabilities without destabilizing the verified baseline:

```text
Existing Mosquito RAG
        ↓
Clear module boundary
        ↓
Stable capability interfaces
        ↓
Deterministic capability routing
        ↓
Replaceable model adapters
        ↓
Governed corpus foundation
        ↓
Task-level orchestration
        ↓
Optional worker abstraction
        ↓
Optional distributed deployment
```

Do NOT jump directly to distributed workers.

---

# 11. CHUNK 1 — PARENT APPLICATION RECONNAISSANCE

**Status:** READY / FIRST NEXT TASK

## Objective

Understand how `Chatbot/` fits into the larger college application.

## Scope

Read-only inspection of:

- parent frontend
- parent backend
- dashboard
- ground intelligence
- aerial intelligence
- application entry points
- routing
- authentication
- APIs
- integration mechanisms

## Required output

Determine:

1. main application entry point
2. frontend framework
3. backend framework
4. frontend/backend communication
5. authentication model
6. navigation model
7. existing module/feature architecture
8. how Chatbot is currently launched
9. whether Chatbot is already integrated
10. what can realistically be integrated while modifying only `Chatbot/`

## Restrictions

Do NOT:

- modify files
- create files
- change dependencies
- change APIs
- change UI
- refactor Chatbot

## Acceptance criteria

A verified architecture map exists showing:

```text
Parent Application
        ↓
Chatbot Feature
        ↓
Chatbot Backend
        ↓
Capabilities
```

with actual files/functions identified.

## Completion record

```text
Status:
Completion date:
Agent:
Findings:
Files changed: NONE
Tests: NONE — read-only task
Remaining unknowns:
Next task:
```

---

# 12. CHUNK 2 — CHATBOT MODULE BOUNDARY

**Status:** PLANNED

## Objective

Define a clean internal boundary for the Chatbot feature without changing behavior.

## Goals

Separate conceptually:

```text
Presentation
    ↓
Chatbot API
    ↓
Orchestration
    ↓
Capabilities
    ↓
Data / Models
```

## Requirements

Identify which current components belong to:

- presentation
- API
- orchestration
- retrieval
- structured data
- vision
- report workflow
- staff operations
- storage

## Restrictions

Do not rewrite the RAG pipeline.

Do not introduce unnecessary abstractions.

## Acceptance criteria

- module boundaries documented
- current behavior unchanged
- no new infrastructure

---

# 13. CHUNK 3 — PARENT ↔ CHATBOT INTEGRATION CONTRACT

**Status:** PLANNED

## Objective

Define how the larger application should consume the Chatbot feature.

Potential forms to evaluate:

```text
embedded frontend
```

or:

```text
parent API → chatbot API
```

or:

```text
parent backend mounts chatbot routes
```

or another repository-supported approach.

## Requirements

Define:

- request contract
- response contract
- errors
- authentication context
- session context
- language
- capability metadata
- security boundary

## Critical constraint

If proper integration requires parent-app modifications, document that as a dependency rather than implementing an unsafe workaround inside `Chatbot/`.

---

# 14. CHUNK 4 — CAPABILITY CONTRACT

**Status:** PLANNED

## Objective

Introduce minimal logical capability interfaces.

Initial conceptual capabilities:

```text
RAGCapability
StructuredDataCapability
VisionCapability
CitizenReportCapability
VerificationCapability
HotspotCandidateCapability
OperationalGISCapability
```

Do not create a class/interface merely for naming purposes.

Each abstraction must solve a concrete maintenance, routing, testing, or replacement problem.

## Acceptance criteria

A capability can be invoked through a stable contract without changing current behavior.

---

# 15. CHUNK 5 — DETERMINISTIC CAPABILITY ROUTER

**Status:** PLANNED

## Objective

Formalize existing routing as a clear capability-selection boundary.

Target:

```text
User Request
      ↓
Normalization
      ↓
Capability Router
      ↓
Capability
```

The router must:

- be deterministic,
- be testable,
- preserve existing routing behavior,
- reject unsupported capabilities safely.

## Acceptance criteria

Existing routing regression tests pass.

No unauthorized capability becomes reachable through routing.

---

# 16. CHUNK 6 — MODEL ADAPTER / REPLACEABILITY LAYER

**Status:** PLANNED

## Objective

Remove unnecessary business-logic coupling to specific model names/providers.

Target concept:

```text
Capability
    ↓
Model Adapter
    ↓
Current Local Model
```

The initial implementation should wrap existing models, not replace them.

## Requirements

The abstraction must allow future:

- model replacement,
- provider replacement,
- CPU/GPU fallback where supported,
- model capability metadata.

## Non-goal

Do not perform a model upgrade as part of this task.

---

# 17. CHUNK 7 — GOVERNED CORPUS FOUNDATION

**Status:** PLANNED

## Objective

Prepare the RAG corpus for future document governance.

Target lifecycle:

```text
Document
 ↓
Classification
 ↓
Metadata
 ↓
Access policy
 ↓
Index
 ↓
Authorized retrieval
```

## Initial implementation should investigate

- document identity
- source provenance
- classification
- access level
- owner/source
- timestamps
- document status
- indexing status

## Critical security requirement

Authorization must be applied before protected context is provided to the LLM.

## Non-goal

Do not pretend the prototype has a production enterprise clearance system if it does not.

---

# 18. CHUNK 8 — AUTHORIZATION-AWARE RETRIEVAL

**Status:** PLANNED

## Objective

Make protected corpus retrieval authorization-aware.

Conceptually:

```text
User
 ↓
Identity
 ↓
Clearance/Access Policy
 ↓
Retriever
 ↓
Only authorized documents
 ↓
Reranker
 ↓
LLM
```

The LLM should never be asked to decide whether a user is allowed to see a document.

## Acceptance criteria

Unauthorized test users cannot retrieve protected corpus content.

Authorized users can retrieve permitted content.

Public content remains available according to policy.

---

# 19. CHUNK 9 — TASK-LEVEL ORCHESTRATION

**Status:** PLANNED

## Objective

Support multi-step workflows without splitting models across machines.

Example:

```text
Inspection Report
 ↓
OCR Capability
 ↓
Vision Capability
 ↓
RAG Capability
 ↓
Reasoning Capability
 ↓
Verification
```

Each step should produce an explicit result.

## Requirements

Track:

- task identity
- step
- capability
- input
- output
- status
- errors
- provenance

## Non-goal

Do not introduce distributed networking yet.

---

# 20. CHUNK 10 — WORKER ABSTRACTION

**Status:** PLANNED / FUTURE

## Objective

Define a worker abstraction that can initially execute locally.

Conceptually:

```text
Worker
 ├── capability
 ├── model
 ├── input contract
 ├── output contract
 └── health/status
```

A local worker may simply be a Python component.

Future:

```text
Local Worker
      ↓
Remote Worker
```

## Acceptance criteria

Worker abstraction does not require network infrastructure.

---

# 21. CHUNK 11 — TRUSTED MULTI-MACHINE WORKER MESH

**Status:** FUTURE ONLY

Possible future design:

```text
Worker A ─┐
Worker B ─┼── Authenticated trusted mesh
Worker C ─┘
```

Requirements when eventually implemented:

- explicit pairing
- identity
- authentication
- authorization
- revocation
- health checks
- secure transport
- task ownership
- auditability

Do NOT implement during the current prototype unless a concrete deployment requirement appears.

---

# 22. CHUNK 12 — SECURE TOOL EXECUTION

**Status:** FUTURE / CONDITIONAL

If future agentic capabilities require tools:

```text
Tool
 ↓
Sandbox
 ↓
Network policy
 ↓
CPU/RAM/time limits
 ↓
Execution
```

Requirements:

- network disabled by default
- filesystem restriction
- CPU limits
- RAM limits
- execution timeout
- explicit tool allowlist
- auditability

Do not add unrestricted host execution.

---

# 23. CHUNK 13 — OBSERVABILITY

**Status:** PLANNED**

Measure before optimizing.

Required measurements may include:

- capability latency
- retrieval latency
- model latency
- total request latency
- failures
- resource usage
- worker health
- task completion
- cache effectiveness if caching is introduced

---

# 24. CHUNK 14 — INFRASTRUCTURE DECISION GATES

**Status:** PLANNED**

Before introducing infrastructure:

```text
Observed problem
 ↓
Measurement
 ↓
Root cause
 ↓
Simplest solution
 ↓
Infrastructure decision
```

Redis is NOT a default requirement.

Kubernetes is NOT a default requirement.

P2P is NOT a default requirement.

Message queues are NOT a default requirement.

Each must have a recorded reason.

---

# 25. CHUNK 15 — TEST AND REGRESSION HARDENING

**Status:** PLANNED**

Every architectural change must preserve:

- RAG behavior
- structured queries
- routing
- multilingual behavior
- response schemas
- citizen reporting
- human verification
- RBAC
- scope authorization
- hotspot lifecycle
- GIS
- database isolation

Tests should be added at the smallest useful layer.

---

# 26. CHUNK 16 — SECURITY VERIFICATION

**Status:** PLANNED**

Verify:

```text
Authentication
 ↓
Authorization
 ↓
Scope
 ↓
Data access
 ↓
Model context
```

Test:

- unauthorized access
- cross-scope access
- direct object access
- protected corpus retrieval
- staff/public boundary
- candidate access
- GIS access
- report access

---

# 27. CHUNK 17 — DEMO INTEGRATION VERIFICATION

**Status:** PLANNED**

Verify the user-visible flow:

```text
College App
 ↓
Chatbot Feature
 ↓
Question
 ↓
Correct Capability
 ↓
Grounded/Structured Response
```

Also verify:

```text
Citizen
 ↓
Report
 ↓
AI advisory evidence
 ↓
Human verification
 ↓
Candidate
 ↓
Authorized staff GIS
```

---

# 28. CHUNK 18 — FINAL ARCHITECTURE REVIEW

**Status:** PLANNED**

Before declaring the architectural evolution complete, verify:

- no unnecessary infrastructure
- no model lock-in
- deterministic routing
- governed retrieval
- server-side authorization
- human decision boundary
- provenance
- auditability
- parent-app integration boundary
- regression safety
- documented limitations

---

# 29. TASK DEPENDENCY GRAPH

```text
CHUNK 1
Parent Application Reconnaissance
        ↓
CHUNK 2
Chatbot Module Boundary
        ↓
CHUNK 3
Integration Contract
        ↓
CHUNK 4
Capability Contract
        ↓
CHUNK 5
Capability Router
        ↓
CHUNK 6
Model Replaceability
        ↓
CHUNK 7
Governed Corpus
        ↓
CHUNK 8
Authorization-Aware Retrieval
        ↓
CHUNK 9
Task-Level Orchestration
        ↓
CHUNK 10
Local Worker Abstraction
        ↓
CHUNK 11
Distributed Workers [FUTURE]
```

Cross-cutting:

```text
Testing
Security
Observability
Documentation
```

must accompany every applicable chunk.

---

# 30. DEFINITION OF DONE

A task is complete only when:

- implementation is finished,
- acceptance criteria are satisfied,
- relevant tests pass,
- security impact is checked,
- documentation is updated,
- `TASK.md` is updated,
- remaining limitations are recorded.

For architecture tasks:

```text
Designed
+
Implemented where applicable
+
Tested
+
Documented
=
DONE
```

---

# 31. CHANGE LOG

## Initial version

**Date:** 2026-09-03

Created the living task plan containing:

- completed Mosquito RAG history,
- current verified baseline,
- final pre-freeze audit results,
- database/model boundaries,
- future capability architecture,
- governed corpus requirements,
- authorization-aware retrieval,
- task-level orchestration,
- future worker architecture,
- parent-app integration,
- security/tool execution direction,
- infrastructure decision gates,
- testing requirements,
- dependency order.

No implementation changes were made by creating this document.

---

# 32. LIVE EXECUTION LOG

This section MUST be updated after each task.

## Task execution record template

```text
### TASK-XXX — <Task Name>

Status: <STATE>
Started:
Completed:
Verified:

Objective:
<what the task was intended to accomplish>

Implementation:
<what actually changed>

Files changed:
- <path>
- <path>

Files intentionally not changed:
- <path>

Tests executed:
- <command>

Results:
- <result>

Security impact:
<none / details>

Architecture impact:
<none / details>

Known limitations:
- <item>

Next unlocked task:
TASK-XXX
```

---

# 33. CURRENT EXECUTION STATE

```text
CURRENT PHASE:
Post-freeze architectural evolution

CURRENT TASK:
CHUNK 1 — Parent Application Architecture Reconnaissance

CURRENT STATUS:
READY

NEXT ACTION:
Read-only inspection of the full parent repository to establish the real integration boundary.

NO CODE CHANGES AUTHORIZED YET.
```

---

# 34. NON-NEGOTIABLE PROJECT RULES

1. Only modify `Chatbot/` under the current project scope.
2. Do not claim integration that has not been verified.
3. Do not claim official NMC data without authoritative evidence.
4. Do not call synthetic data official surveillance.
5. Do not call lexical overlap semantic faithfulness.
6. Do not claim zero hallucinations.
7. Do not let an LLM become an authorization boundary.
8. Do not let AI automatically make operational decisions.
9. Do not duplicate operational coordinates across databases unnecessarily.
10. Do not replace working models without workload-specific evaluation.
11. Do not add infrastructure without a measured reason.
12. Do not refactor frozen components merely for architectural aesthetics.
13. Every meaningful implementation task must update this `TASK.md`.
14. Every completed task must have evidence.
15. Unknowns must be recorded as unknowns rather than guessed.
16. If a proposed feature requires parent-app changes outside `Chatbot/`, record it as an integration dependency.
17. Preserve the distinction between:
    - current,
    - verified,
    - synthetic,
    - planned,
    - unknown.
18. Prefer the smallest reliable implementation that advances the product.

---

# 35. FINAL PRODUCT DIRECTION

The intended long-term architecture is:

```text
                         COLLEGE APPLICATION
                                  │
                                  ▼
                           CHATBOT FEATURE
                                  │
                                  ▼
                         CHATBOT INTERFACE
                                  │
                                  ▼
                       DETERMINISTIC ROUTER
                                  │
             ┌────────────────────┼────────────────────┐
             ▼                    ▼                    ▼
        RAG Capability      Data Capability      Vision Capability
             │                    │                    │
             ▼                    ▼                    ▼
       Governed Corpus       Structured DB       Local Vision Model
             │                    │                    │
             └────────────────────┼────────────────────┘
                                  ▼
                         TASK ORCHESTRATION
                                  │
                                  ▼
                           VERIFICATION
                                  │
                                  ▼
                      AUTHORIZED OPERATIONS
                                  │
                                  ▼
                         OPERATIONAL GIS
```

Future optional evolution:

```text
Logical Capability
       ↓
Local Worker
       ↓
Authenticated Remote Worker
       ↓
Trusted On-Prem Worker Mesh
```

The system should remain useful without the future distributed layer.

The product's durable value is:

```text
Governed domain intelligence
+
Deterministic orchestration
+
Secure data access
+
Human oversight
+
Replaceable local AI
```

not the identity of any particular model or infrastructure technology.
