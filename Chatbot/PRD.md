# Mosquito RAG — Nashik
# Product Requirements Document (PRD)

**Document status:** Draft — Product/Architecture Baseline  
**Scope:** `Chatbot/` component inside the larger college application  
**Primary audience:** Engineering team, technical reviewers, project judges, future municipal/NMC stakeholders  
**Implementation constraint:** Only files inside `Chatbot/` may be modified by the current team scope.

> **⛔ Mandatory companion document:** This PRD defines *what* the product must do. Its engineering companion **[TASKS.md](TASKS.md)** defines *how* work is tracked, which phases are completed/frozen, the chunk execution order, and non-negotiable project rules. **Both documents MUST be read in full before any implementation work begins.**

---

## 1. Executive Summary

Mosquito RAG — Nashik is a governed local-AI chatbot and mosquito/vector-control decision-support component embedded within a larger college application.

The chatbot is not intended to be a standalone product in its final form. Its current localhost FastAPI application is a development and testing harness. The product target is a chatbot feature that can be surfaced inside the larger application in a manner similar to a feature embedded inside a consumer application.

The system combines:

- grounded document retrieval,
- deterministic structured-data querying,
- multilingual interaction,
- citizen photo/GPS reporting,
- local AI visual screening,
- human verification,
- role-based access control,
- individual staff identity,
- operational scope,
- hotspot candidate governance,
- staff-only operational GIS,
- auditability,
- evaluation/regression testing,
- and a replaceable local-model architecture.

The central product principle is:

> **Models are replaceable components; orchestration, governance, security, verification, and domain grounding are the product.**

The system must never imply that AI-generated assessments are official municipal decisions or that synthetic/demo data is official NMC surveillance.

---

# 2. Product Vision

Create a trustworthy local AI assistant for mosquito/vector-control intelligence that can:

1. answer grounded knowledge questions,
2. answer deterministic structured surveillance questions,
3. accept citizen observations,
4. use local AI for advisory visual screening,
5. provide evidence to authorized human reviewers,
6. support governed hotspot-candidate workflows,
7. expose operational information only to authorized staff,
8. provide an operational GIS view to authorized staff,
9. maintain provenance and audit trails,
10. remain deployable on constrained/on-premise hardware,
11. allow future model replacement without redesigning the product.

The product should prioritize **trustworthiness and governance over model novelty**.

---

# 3. Product Positioning

## 3.1 What the product is

A governed local AI decision-support feature for mosquito/vector-control intelligence.

## 3.2 What the product is not

It is not:

- an autonomous mosquito-control authority,
- an official NMC surveillance system,
- a replacement for municipal staff,
- a diagnostic medical system,
- a system that automatically declares official hotspots,
- a generic unrestricted AI agent,
- a foundation-model training project,
- a claim of zero hallucinations,
- a claim of perfect semantic faithfulness,
- or a production municipal deployment.

---

# 4. Current Product Context

The project has been migrated into the larger college repository.

Conceptually:

```text
Mosquito_Risk_Intelligence_System/
│
├── Aerial_Intelligence/
├── Backend/
├── Dashboard/
├── Documentation/
├── Ground_Intelligence/
└── Chatbot/                  ← Current development scope
```

The current implementation scope is restricted to:

```text
Chatbot/
```

The parent application may be inspected to understand integration requirements, but current implementation changes must remain inside `Chatbot/`.

The final user experience should be:

```text
                    COLLEGE APPLICATION
                           │
                           ├── Aerial Intelligence
                           ├── Ground Intelligence
                           ├── Dashboard / Other Features
                           │
                           └── Chatbot Feature
                                  │
                                  ▼
                            Mosquito RAG
```

The standalone localhost interface is therefore a development harness, not the final product boundary.

---

# 5. Target Users

## 5.1 Community/Citizen User

Can:

- ask mosquito/vector-control questions,
- interact in supported languages,
- receive grounded knowledge answers,
- ask supported structured surveillance questions,
- submit a mosquito-related observation,
- provide a photo where supported,
- provide GPS/location information where supported,
- receive appropriate safety/context messaging.

Cannot:

- access staff-only operational data,
- access citizen reports belonging to other users,
- access hotspot candidates,
- access staff-only GIS,
- make operational decisions.

## 5.2 Field Worker

Can, subject to authorization and scope:

- access permitted operational information,
- review assigned citizen reports,
- review advisory AI evidence,
- propose hotspot candidates,
- perform permitted operational workflow actions.

Cannot:

- override authorization,
- access information outside scope,
- turn AI output into an authoritative decision,
- independently accept/reject a candidate where the workflow requires administrator authority.

## 5.3 Administrator

Can, subject to explicit permissions:

- review operational reports,
- review candidate proposals,
- accept/reject operational candidates,
- inspect operational GIS,
- inspect relevant audit history,
- perform administrative workflow actions.

---

# 6. Core Governance Model

The following objects must remain conceptually distinct:

```text
Citizen Report
      ≠
AI Assessment
      ≠
Verified Report
      ≠
Hotspot Candidate
      ≠
Official NMC Surveillance
```

The operational flow is:

```text
Citizen
  ↓
Photo + GPS / observation
  ↓
AI advisory assessment
  ↓
Citizen Report
  ↓
Human verification
  ↓
Verified Report
  ↓
Hotspot Candidate
  ↓
Authorized operational decision
  ↓
Staff-only GIS
```

AI is advisory.

Humans verify.

Authorized staff decide.

AI must not:

- verify reports,
- automatically create operational candidates,
- accept candidates,
- reject candidates,
- trigger interventions.

---

# 7. Product Architecture Principles

## 7.1 Deterministic Capability Routing

The system should use deterministic routing to identify the appropriate capability for a request.

Conceptually:

```text
User Request
    ↓
Normalization
    ↓
Deterministic Capability Router
    ↓
┌───────────────┬─────────────────┬────────────────┐
│ RAG           │ Structured Data │ Report/Vision  │
│ Capability    │ Capability      │ Capability     │
└───────────────┴─────────────────┴────────────────┘
```

The router is responsible for selecting the appropriate processing path.

The router must not become an LLM-driven security boundary.

---

# 8. Capability Architecture

The product should evolve toward logical capabilities rather than prematurely distributed microservices.

Initial conceptual capabilities:

```text
Chatbot
│
├── RAG Capability
├── Structured Data Capability
├── Vision Capability
├── Citizen Report Capability
├── Verification/Evidence Capability
├── Hotspot Candidate Capability
└── Operational GIS Capability
```

A capability may initially be implemented as a local module.

The architecture must allow a capability to become a separate worker in the future without forcing the current prototype into a distributed deployment.

---

# 9. Replaceable Model Architecture

Models are implementation components, not product identity.

Current frozen baseline:

```text
Text LLM:
Llama 3.2 3B

Embedding:
sentence-transformers/all-MiniLM-L6-v2

Reranker:
cross-encoder/ms-marco-MiniLM-L-6-v2

Vision:
Qwen2.5-VL 3B
```

These remain the current demo baseline.

Future model changes must be evaluated using the project's own workload rather than generic benchmark scores alone.

Future evaluation dimensions include:

- English,
- Hindi,
- Marathi,
- transliterated Hindi/Marathi,
- mosquito/vector-control terminology,
- structured queries,
- RAG queries,
- refusal cases,
- multilingual-to-English retrieval,
- answer correctness,
- Recall@1/3/5,
- MRR,
- routing accuracy,
- claim grounding,
- latency,
- RAM/VRAM,
- schema adherence.

A model upgrade must demonstrate meaningful improvement on the actual Mosquito RAG workload before replacing the baseline.

---

# 10. Governed Knowledge Corpus

The knowledge corpus is a core product asset.

The intended future ingestion lifecycle is:

```text
Source Document
      ↓
Document Ingestion
      ↓
Classification
      ↓
Metadata / Access Policy
      ↓
Chunking
      ↓
Index
      ↓
Authorization-Aware Retrieval
      ↓
Reranking
      ↓
Grounded Generation
      ↓
Verification / Response
```

The principle is:

> A user must not gain access to a document merely because the document exists on the server.

Where protected corpora are introduced, authorization should be enforced at the data-access/retrieval boundary.

The LLM must not be trusted as the primary access-control mechanism.

### Current-state limitation

The current prototype does not imply that it already has a complete enterprise document-classification and clearance system.

This is a planned capability that becomes increasingly important when authoritative or sensitive NMC/operational documents are introduced.

---

# 11. RAG Requirements

The RAG capability must preserve the current grounded retrieval architecture.

Current conceptual flow:

```text
User Question
    ↓
Query Normalization
    ↓
Query Router
    ↓
Hybrid Retrieval
    ├── Dense Retrieval
    └── BM25
    ↓
RRF
    ↓
Cross-Encoder Reranking
    ↓
Context Selection
    ↓
Local LLM
    ↓
Grounded Response
```

The system must not represent retrieval quality as equivalent to answer correctness.

The following metrics must remain clearly distinguished:

- Recall@1/3/5
- MRR
- routing accuracy
- answer correctness
- claim lexical grounding
- latency

Lexical overlap must not be labeled as semantic faithfulness.

The system must not claim zero hallucinations.

---

# 12. Structured Data Requirements

Structured questions must use deterministic structured-data processing rather than relying on LLM-generated statistics.

Conceptually:

```text
User Question
    ↓
Normalization
    ↓
Intent Extraction
    ↓
SQL Generation
    ↓
Semantic SQL Validation
    ↓
SQLite
    ↓
Structured Result
```

The LLM must not invent structured surveillance statistics.

The current `hotspots.db` boundary remains:

- synthetic/demo surveillance data,
- not official NMC data,
- used for public/demo structured queries and public GIS.

---

# 13. Database Boundaries

The system maintains distinct database responsibilities.

## 13.1 `hotspots.db`

Contains:

- synthetic/demo surveillance data.

Must not contain:

- citizen reports,
- operational hotspot candidates,
- staff identity information.

It is not official NMC surveillance.

## 13.2 `reports.db`

Contains:

- citizen reports,
- report events,
- staff identity data,
- relevant verification history.

## 13.3 `operations.db`

Contains:

- hotspot candidates,
- candidate events,
- operational candidate state.

Candidate coordinates must remain dynamically resolved:

```text
Candidate
   ↓
source_report_id
   ↓
Citizen Report
   ↓
Latitude / Longitude
```

Candidate coordinates must not be duplicated into `operations.db`.

Candidates must not be inserted into `hotspots.db`.

---

# 14. Citizen Reporting Requirements

A citizen may submit an observation containing:

- text/description,
- photograph,
- GPS/location where available,
- relevant metadata.

The system should create a governed citizen report.

The AI assessment is advisory and must remain distinguishable from verification.

The citizen submission path must not infer authoritative municipal jurisdiction without authoritative geometry.

---

# 15. Vision Requirements

The vision model provides advisory screening.

Conceptually:

```text
Photo
 ↓
Local Vision Model
 ↓
AI Advisory Assessment
 ↓
Evidence
 ↓
Human Review
```

The AI output should include appropriate limitations and provenance.

The vision model must not:

- certify mosquito species,
- certify an official vector-control finding,
- verify a citizen report,
- automatically create a hotspot candidate,
- trigger municipal intervention.

---

# 16. Human Verification

Human verification is a mandatory governance boundary for operational workflows.

The review package should make relevant evidence available to an authorized reviewer, including where applicable:

- citizen submission,
- AI advisory assessment,
- confidence,
- limitations,
- provenance,
- timestamps,
- prior workflow state.

The reviewer makes the authoritative verification decision within the prototype's defined governance model.

---

# 17. Hotspot Candidate Requirements

A hotspot candidate is an operational object separate from a citizen report.

A candidate references:

```text
source_report_id
```

It does not duplicate:

- report photo,
- GPS,
- AI snapshot.

Candidate lifecycle:

```text
pending_operational_review
        ↓
accepted / rejected
        ↓
closed
        ↑
      reopen
```

Field Worker:

```text
proposes
```

Administrator:

```text
decides
```

Candidate:

```text
non-authoritative operational object
```

A candidate must never be represented as official NMC surveillance.

---

# 18. Staff Identity and Authorization

Roles:

```text
COMMUNITY
FIELD_WORKER
ADMIN
```

The prototype uses:

- individual staff identity,
- hashed bearer tokens,
- token revocation,
- explicit permissions,
- server-side scope authorization,
- UserContext,
- object-level authorization,
- accountable audit attribution.

Authorization must be enforced server-side.

Client-side UI hiding is not a security boundary.

The architecture must not be redesigned into enterprise OIDC/SAML/etc. without actual NMC infrastructure requirements.

Future production identity improvements may include:

- token expiry/refresh,
- MFA,
- NMC identity provider integration.

---

# 19. Operational Scope

Staff access must be restricted according to identity, role, permission, and operational scope.

Conceptually:

```text
Authenticated Staff
       ↓
Identity
       ↓
Role
       ↓
Permission
       ↓
Operational Scope
       ↓
Authorized Resource
```

A staff user must not gain access to an object merely because they know its identifier.

Object-level authorization is required where appropriate.

---

# 20. GIS Requirements

## Public GIS

The public GIS may expose synthetic/demo surveillance.

It must not expose:

- citizen reports,
- hotspot candidates,
- operational information,
- staff-only information,
- unverified authoritative municipal boundaries.

## Operational GIS

The operational GIS is staff-only.

It must:

- enforce server-side authorization,
- respect staff scope,
- display authorized operational candidates,
- resolve candidate coordinates through source reports,
- preserve provenance.

Current GIS geometry should be clearly identified as synthetic/schematic where it is not authoritative.

---

# 21. NMC Data Boundary

Current surveillance data is synthetic.

Current public GIS geometry is schematic/demo geometry.

Known official information may be used only where independently verified, such as the current known administrative facts.

The product must never claim:

- official NMC surveillance,
- official NMC boundaries,
- NMC deployment,
- NMC partnership,
- authoritative municipal data,

unless actual evidence supports the statement.

The system should clearly distinguish:

```text
VERIFIED
SYNTHETIC
PLANNED
UNKNOWN
```

---

# 22. Multilingual Requirements

The chatbot should support:

- English,
- Hindi,
- Marathi,
- transliterated Hindi/Marathi where supported by the current pipeline.

Multilingual behavior should be evaluated at both:

1. understanding/routing,
2. retrieval/answer generation.

A query in an Indian language may need to retrieve English-language source material while preserving a useful response language.

---

# 23. Voice and Browser Interaction

Where supported by the existing browser implementation, the product may provide:

- speech input,
- speech output,
- photo upload,
- GPS/location interaction.

Browser features must degrade gracefully when unavailable.

Browser warnings should not falsely imply backend failure.

---

# 24. Security Principles

Security must be platform-enforced.

The system must not rely on:

```text
LLM instruction:
"Do not reveal restricted data."
```

as the security boundary.

Instead:

```text
Request
 ↓
Authentication
 ↓
Authorization
 ↓
Scope
 ↓
Data Access
 ↓
Model
```

The model should receive only information it is authorized to process.

Future tool/agent execution, if introduced, should use explicit sandboxing and resource controls rather than unrestricted host execution.

---

# 25. Future Worker Architecture

The system may eventually distribute capabilities across machines.

Conceptually:

```text
                Chatbot Orchestrator
                        │
          ┌─────────────┼─────────────┐
          ↓             ↓             ↓
      RAG Worker    Vision Worker  Data Worker
          │             │             │
       Machine A     Machine B      Machine C
```

A task should be assigned to a complete worker/model rather than splitting a single model across machines.

Example:

```text
Inspection Report
      ↓
OCR Worker
      ↓
Vision Worker
      ↓
RAG Worker
      ↓
Reasoning Worker
      ↓
Verifier
```

However:

- distributed workers are future architecture,
- P2P trust/membership is future architecture,
- worker pairing/revocation is future architecture,
- networked worker orchestration is not required for the current prototype.

The current system should remain locally deployable.

---

# 26. Infrastructure Philosophy

Infrastructure must be justified by measurable requirements.

Do not add Redis, Kafka, Kubernetes, message queues, or other infrastructure merely because they are commonly used in production systems.

Decision rule:

```text
Problem
 ↓
Measure
 ↓
Identify bottleneck
 ↓
Evaluate simplest solution
 ↓
Add infrastructure only if justified
```

For the current prototype, existing local/durable state and the current databases/services are preferred unless evidence shows a concrete limitation.

---

# 27. Performance Requirements

The system should remain viable on constrained local/on-premise hardware.

Current target environment includes hardware such as:

- RTX 2050 4 GB GPU,
- 16 GB RAM,
- CPU fallback where practical.

Performance must be measured rather than assumed.

Important measurements:

- end-to-end latency,
- retrieval latency,
- model latency,
- RAM usage,
- VRAM usage,
- concurrency where relevant,
- failure/recovery behavior.

Current reported P50 latency is approximately 4.63 seconds for the existing benchmark context.

Performance improvements must not sacrifice governance or answer correctness merely to reduce latency.

---

# 28. Observability and Auditability

Operational actions must be attributable.

Audit records should capture appropriate:

- actor identity,
- action,
- object,
- timestamp,
- state transition,
- relevant provenance.

The audit trail should allow reviewers to answer:

```text
Who?
Did what?
To which object?
When?
From which prior state?
With what resulting state?
```

AI advisory output should remain distinguishable from human decisions.

---

# 29. Evaluation Requirements

The project must maintain one canonical evaluation snapshot.

Current canonical benchmark context:

- 37 cases.

Metrics must have explicit definitions.

At minimum track:

- Recall@1
- Recall@3
- Recall@5
- MRR
- routing accuracy
- answer correctness
- claim lexical grounding
- latency
- schema adherence where applicable

Do not report:

```text
Recall@5 = 100%
```

as:

```text
Chatbot accuracy = 100%
```

Do not report lexical overlap as:

```text
semantic faithfulness
```

Do not claim:

```text
zero hallucinations
```

unless a future methodology can genuinely support a carefully scoped claim.

---

# 30. Testing Requirements

The system must maintain automated regression coverage across:

- RAG,
- structured queries,
- routing,
- multilingual behavior,
- response schemas,
- API behavior,
- UI smoke tests,
- staff identity,
- RBAC,
- scope authorization,
- report verification,
- hotspot candidate lifecycle,
- operational GIS,
- database boundaries.

Current reported baseline:

```text
505 pytest passed
1 skipped

70 UI smoke tests passed
```

These numbers are evidence of the reported test runs, not a guarantee of complete product correctness.

Critical workflows must also be manually exercised before a demo freeze.

---

# 31. Integration With the Larger College Application

The Chatbot must ultimately behave as a feature inside the parent application.

The integration architecture should define a stable boundary between:

```text
Parent Application
        ↓
Chatbot Feature
        ↓
Chatbot API / Interface
        ↓
Capabilities
```

The current standalone localhost interface may remain as a development harness.

The final integration must consider:

- frontend navigation,
- embedding,
- API routing,
- authentication,
- CORS/security,
- configuration,
- deployment,
- session/user context,
- error handling,
- response contracts.

Because the current team scope allows modifications only inside `Chatbot/`, parent-application modifications must not be assumed to be available.

If proper integration requires changes outside `Chatbot/`, this must be documented as an integration dependency rather than hidden through an unsafe workaround.

---

# 32. User Experience Requirements

The chatbot should feel like a native feature of the larger application rather than a separate unrelated website.

The interface should support:

- clear conversation flow,
- obvious capability behavior,
- multilingual interaction,
- photo/report workflows,
- appropriate loading/error states,
- understandable provenance where useful,
- clear distinction between public and staff experiences,
- safe handling of unavailable browser features.

The UI must never expose operational information merely because a user can manipulate frontend requests.

---

# 33. Data Provenance Requirements

Important information should have traceable provenance.

The system should be able to distinguish:

```text
Source document
↓
Retrieved evidence
↓
Generated response
```

and:

```text
Citizen observation
↓
AI assessment
↓
Human verification
↓
Operational candidate
```

Provenance must not be fabricated.

---

# 34. Failure and Refusal Requirements

The system must refuse or safely constrain requests when:

- the request is outside the supported domain,
- required data is unavailable,
- authorization is insufficient,
- evidence is insufficient,
- an operation is not permitted,
- authoritative municipal information is unavailable.

Refusal behavior should be explicit and honest rather than generating plausible unsupported information.

---

# 35. Non-Functional Requirements

## Reliability

Existing behavior must remain regression-tested.

## Security

Authorization must be server-side.

## Privacy

Citizen and operational data must remain within their intended boundaries.

## Auditability

Operational actions must be attributable.

## Maintainability

Capabilities should be modular enough to allow future model replacement.

## Portability

The prototype should remain deployable locally/on-premise.

## Explainability

Responses and operational evidence should expose relevant provenance and limitations where appropriate.

## Extensibility

Future capabilities should be addable without rewriting the core chatbot.

---

# 36. Explicit Non-Goals

The current project does NOT aim to implement:

- official NMC integration,
- authoritative municipal GIS,
- authoritative GPS-to-jurisdiction mapping,
- enterprise identity provider integration,
- MFA,
- token refresh infrastructure,
- citizen ownership/IDOR redesign beyond current prototype scope,
- data retention/deletion policy implementation,
- duplicate detection,
- classification-aware retrieval as a complete enterprise system,
- distributed P2P worker mesh,
- Kubernetes deployment,
- mandatory Redis,
- foundation-model training,
- fine-tuning,
- automatic municipal intervention,
- autonomous hotspot declaration.

These may be future work when actual requirements and authoritative infrastructure become available.

---

# 37. Future Evolution

The product may evolve through these conceptual layers:

```text
CURRENT
Local governed chatbot
        ↓
CAPABILITY ARCHITECTURE
Replaceable logical workers
        ↓
GOVERNED CORPUS
Classification + retrieval authorization
        ↓
TASK ORCHESTRATION
Multi-step evidence workflows
        ↓
DISTRIBUTED WORKERS
Multiple local/on-prem machines
        ↓
AUTHORITATIVE NMC INTEGRATION
Real municipal data + identity + GIS
```

Each step requires evidence and requirements before implementation.

---

# 38. Architectural Decision Rules

When considering a new feature, ask:

### Rule 1
Does it solve a concrete problem?

### Rule 2
Can it be implemented without destabilizing the current baseline?

### Rule 3
Does it preserve security boundaries?

### Rule 4
Does it preserve the distinction between AI advice and human authority?

### Rule 5
Does it preserve database boundaries?

### Rule 6
Does it preserve provenance?

### Rule 7
Can the model be replaced later without redesigning the product?

### Rule 8
Does the feature belong inside `Chatbot/` under the current implementation scope?

### Rule 9
Can the benefit be measured?

### Rule 10
Is additional infrastructure actually necessary?

If the answer to these questions is unclear, investigate before implementing.

---

# 39. Acceptance Criteria — Product Level

The product is considered ready for a prototype/demo freeze when:

1. Citizen chatbot workflows function through the intended user interface.
2. RAG answers are grounded in the intended corpus.
3. Structured queries use deterministic data processing.
4. AI visual assessment remains advisory.
5. Human verification controls operational verification.
6. Hotspot candidates remain separate from official surveillance.
7. Staff authorization is enforced server-side.
8. Operational scope is enforced.
9. Public GIS does not expose operational data.
10. Staff GIS is authorization-protected.
11. Database boundaries remain intact.
12. Audit events identify responsible staff actors.
13. Evaluation metrics are honestly labeled.
14. Synthetic data is clearly identified.
15. NMC claims are limited to verified evidence.
16. Automated tests pass.
17. Critical end-to-end demo workflows are manually verified.
18. The system can be integrated into the parent application without turning the Chatbot into an architecturally independent product.

---

# 40. Current Implementation Philosophy

The project should prefer:

```text
Small reliable change
        >
Large impressive refactor
```

and:

```text
Measured requirement
        >
Technology fashion
```

and:

```text
Governance
        >
Model novelty
```

and:

```text
Evidence
        >
Assumption
```

The project should never make the system sound more complete than the evidence supports.

---

# 41. Product Success Definition

The project succeeds if it demonstrates that a local AI system can combine:

```text
                 LOCAL AI
                    │
        ┌───────────┼───────────┐
        ↓           ↓           ↓
      RAG          SQL        Vision
        │           │           │
        └───────────┼───────────┘
                    ↓
             GOVERNED ROUTING
                    ↓
              VERIFICATION
                    ↓
             HUMAN DECISION
                    ↓
          AUTHORIZED OPERATIONS
```

while preserving:

- grounded knowledge,
- deterministic structured answers,
- security,
- authorization,
- provenance,
- human oversight,
- operational boundaries,
- replaceable models,
- local/on-premise deployment,
- and honest claims.

The product's differentiator is therefore not simply the choice of LLM.

It is the **governed system surrounding the models**.

---

# 42. Source-of-Truth Status

This PRD is a product-level requirements baseline.

Implementation tasks should be derived from it.

If implementation conflicts with this document, the conflict must be identified explicitly rather than silently changing behavior.

Requirements should be classified as:

- **VERIFIED** — supported by current implementation/evidence.
- **CURRENT** — intended current requirement.
- **PLANNED** — future capability.
- **SYNTHETIC** — demo/test data or geometry.
- **UNKNOWN** — not yet established.

The project must not silently convert planned functionality into claimed current functionality.
