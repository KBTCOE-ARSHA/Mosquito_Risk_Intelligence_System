# Capability Evidence & Provenance Contract

**Task 7 — Mosquito RAG Nashik**

## Overview

This document describes the typed, immutable evidence and provenance contract
established by Task 7. The contract ensures every capability execution carries
enough structured context to answer:

- **Who** requested this? → `UserContext` in `CapabilityExecutionContext`
- **Which capability** executed? → `Capability` enum in execution context
- **Under which policy decision?** → Immutable `PolicyDecision` in execution context
- **What data/evidence was used?** → Typed `Evidence` items with `source_id`, `source_kind`, `verification_status`
- **What source/provenance supports the result?** → `SourceType` and `VerificationStatus` from `src/provenance.py`
- **Is this model-generated or authoritative?** → `is_model_generated` flag on every `Evidence` item

## Architecture

```
CapabilityOrchestrator
    │
    ├─ PolicyEngine.evaluate_capability()
    │       │
    │       └─ PolicyDecision (frozen)
    │
    ├─ CapabilityExecutionContext (frozen)
    │       ├── request_id
    │       ├── capability
    │       ├── intent
    │       ├── user_context
    │       ├── policy_decision  ← immutable, cannot be elevated
    │       └── created_at
    │
    └─ Handler.execute(request)
            │
            └─ CapabilityResult
                    ├── response_payload  (existing UnifiedResponse.to_dict())
                    └── evidence          (new Tuple[Evidence, ...])
                            ├── Evidence(DOCUMENT_CHUNK, ...)
                            ├── Evidence(STRUCTURED_QUERY_RESULT, ...)
                            └── Evidence(AI_ASSESSMENT, is_model_generated=True)
```

## Evidence Types

| EvidenceType | Description | source_kind | Handlers |
|---|---|---|---|
| `DOCUMENT_CHUNK` | RAG-retrieved document chunk | `REFERENCE_DOCUMENT` | RAG, Hybrid |
| `STRUCTURED_QUERY_RESULT` | SQL query result | `SYNTHETIC_DEMO` | SQL, Hybrid |
| `CITIZEN_REPORT` | Citizen-submitted field report | `CITIZEN_REPORT` | Workflow |
| `HOTSPOT_CANDIDATE` | Operationally derived candidate | `CITIZEN_REPORT` | Workflow |
| `GIS_DATA` | Geospatial operational data | `CITIZEN_REPORT` | Workflow |
| `AI_ASSESSMENT` | LLM/vision model output | `DERIVED_AI_ASSESSMENT` | All (model output) |
| `SYSTEM_METADATA` | System capability info | `SYSTEM_METADATA` | SystemInfo |

## Model Output Distinction

Every `Evidence` item carries an `is_model_generated: bool` flag.

- LLM-generated synthesis is always `is_model_generated=True`
- Authoritative evidence (documents, database records) is `is_model_generated=False`
- The masquerading invariant prevents creating `Evidence` with
  `source_kind=DERIVED_AI_ASSESSMENT` and `is_model_generated=False`

## Authorization Filtering

`EvidenceCollection.filter_by_classification(max_classification)` returns a new
collection containing only evidence items at or below the caller's classification
level. Items with `UNKNOWN` classification are always excluded (fail-closed).

| Role | Max Classification | Sees |
|---|---|---|
| Community | PUBLIC | Public documents, model output |
| Field Worker | OPERATIONAL | + citizen reports, candidates, GIS |
| Admin | AUTHORITATIVE | Everything |

## Per-Capability Evidence Patterns

### RAG (Knowledge Questions)
- `Evidence.for_document_chunk(...)` for each retrieved document chunk
- `Evidence.for_model_output(...)` for the LLM synthesis

### Structured SQL (Surveillance Queries)
- `Evidence.for_structured_query(source_id="hotspots.db", ...)` for the SQL result
- `Evidence.for_model_output(...)` for the LLM synthesis

### Hybrid (Combined RAG + SQL)
- `Evidence.for_document_chunk(...)` for each RAG chunk (distinguishable)
- `Evidence.for_structured_query(...)` for the SQL component (distinguishable)
- `Evidence.for_model_output(...)` for the combined LLM synthesis

### System Info
- `Evidence.for_system_metadata()` — deterministic, not model-generated

## Integration with Existing Contracts

The evidence contract is **additive**. No existing API responses, handler
signatures, or frontend contracts are modified:

- `CapabilityResult.response_payload` continues to carry `UnifiedResponse.to_dict()`
- `ResponseMetadata.data_provenance` continues to carry the top-level provenance label
- `SourceEntry` in `response_payload.sources` is unchanged
- The new `CapabilityResult.evidence` field is `Optional[Tuple[Evidence, ...]]`

## Reused Vocabulary

All provenance vocabulary is reused from existing modules:

- `SourceType` from `src/provenance.py`
- `VerificationStatus` from `src/provenance.py`
- `DataClassification` from `src/auth.py`
- `PolicyDecision` from `src/policy_engine.py`
- `Capability`, `Intent` from `src/capability_registry.py`
- `UserContext` from `src/auth.py`

## Files

| File | Role |
|---|---|
| `src/evidence.py` | Core evidence types and execution context |
| `src/capability_contracts.py` | `CapabilityResult.evidence` field |
| `src/capability_orchestrator.py` | Execution context construction |
| `src/capability_handlers.py` | Evidence attachment in handlers |
| `tests/test_capability_evidence.py` | Comprehensive test suite |

---

## Workflow Evidence Surface (Task 9B)

The six workflow endpoints expose the *same* `Evidence` vocabulary as the
conversational `/ask` path, without being routed through
`CapabilityOrchestrator`. Architecture is unchanged (Option B):

```
Workflow Endpoint -> Workflow Domain Logic -> Policy / Execution Context
                  -> Evidence / Provenance -> Authorization-filtered Response
```

### Pipeline

`src/evidence.py::build_workflow_evidence()` performs, in this mandatory order:

1. build the full internal evidence set,
2. filter by the caller's maximum classification
   (`max_classification_for_role()`, derived from `auth.ROLE_MAX_CLASSIFICATION`),
3. serialize.

**Evidence is DATA, never AUTHORIZATION.** Nothing in the evidence layer grants
access. Each endpoint is authorized by `PolicyEngine` first; evidence is then
derived from already-authorized state and filtered again before serialization.

### Per-endpoint surface

| Endpoint | Capability | Evidence emitted (internal, pre-filter) |
|---|---|---|
| `POST /reports` | `CITIZEN_REPORT` | citizen report (OPERATIONAL, filtered out for the citizen) + AI model marker (PUBLIC, only when a photo was analysed) |
| `PATCH /reports/{id}` | `CITIZEN_REPORT` | citizen report + vision assessment (both OPERATIONAL) |
| `POST /hotspot-candidates` | `HOTSPOT_CANDIDATE` | candidate + source citizen report |
| `POST /hotspot-candidates/{id}/decision` | `HOTSPOT_CANDIDATE` | candidate + source citizen report |
| `GET /hotspot-candidates/{id}` | `HOTSPOT_CANDIDATE` | candidate + source citizen report |
| `GET /operational/hotspot-candidates/gis` | `OPERATIONAL_GIS` | one `gis_data` item per **already-authorized** zone |

Vision assessment has no endpoint of its own — it executes inside report intake,
so its evidence appears on the report surfaces above.

### Provenance invariants preserved

- `AI_GENERATED != HUMAN_VERIFIED` — `Evidence.for_vision_assessment()` is always
  `is_model_generated=True` with `verification_status=UNVERIFIED`. Verifying a
  report never back-propagates `HUMAN_VERIFIED` onto the AI assessment.
- `CITIZEN_REPORT != OFFICIAL_SURVEILLANCE` — candidate evidence keeps
  `source_kind=CITIZEN_REPORT` and classification `OPERATIONAL`. It is never
  `AUTHORITATIVE_NMC` and never `VerificationStatus.AUTHORITATIVE`.
- `SYNTHETIC != OFFICIAL` — synthetic demo data keeps `SYNTHETIC_DEMO` /
  `VerificationStatus.SYNTHETIC` and is not emitted on workflow surfaces.
- `UNKNOWN != OFFICIAL` — `UNKNOWN` classification is ordered `-1` and is always
  dropped by `filter_by_classification` (fail-closed).

`CANDIDATE_STATUS_TO_VERIFICATION` (`src/operations.py`) maps an accepted or
closed candidate to `HUMAN_VERIFIED`. This means **only** "a human officer
reviewed this candidate record" — it does not confer official status, which is
why `source_kind` stays `CITIZEN_REPORT`.

### Execution context

`CapabilityExecutionContext` carries the real `PolicyDecision` that authorized
the request. `POST /reports` is genuinely unauthenticated — no `PolicyEngine`
decision governs it — so its `policy_decision` is `None` rather than a
fabricated decision.
