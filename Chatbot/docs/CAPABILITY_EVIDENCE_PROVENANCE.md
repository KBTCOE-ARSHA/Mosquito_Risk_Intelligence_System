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
