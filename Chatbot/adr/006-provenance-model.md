# ADR 006: First-Class Provenance Model (Phase 7C)

## Status

Accepted

## Context

Provenance — the statement of *where a piece of information came from* and *how much it has been
verified* — is the load-bearing invariant of this project. The non-negotiable boundary is:

> authoritative reference information ≠ synthetic demo surveillance ≠ citizen reports ≠
> authoritative NMC surveillance

Before Phase 7C this boundary was enforced by scattered string literals, not by a model:

| File | Literal(s) | Purpose |
|---|---|---|
| `src/response_schema.py` | `"synthetic_demo_surveillance_database"`, `"reference_guideline_corpus"`, `"system_capabilities_metadata"` | `metadata.data_provenance` on `/ask` |
| `src/db.py` | `"synthetic_demo_surveillance_database"` | `source` field on `/hotspots` |
| `src/api.py` | `Literal["synthetic_demo_surveillance_database"]` | Pydantic response schema + default |
| `scripts/gen_demo_wards.py` | `"not_official": True`, `"nmc_derived": False`, `"SYNTHETIC — generated for demonstration"` | demo GIS provenance flags |
| `static/app.js` | `"synthetic_demo_surveillance_database"` | frontend demo-data notice gate |
| `src/reports.py` | (none — `status` doubles as verification state) | citizen-report verification |

The same string is duplicated in four places and must be kept in sync by hand. The Phase 7A
audit (see `PHASE7_NMC_INTEGRATION_READINESS.md`) identified this as the P0 gap: adding a fifth
source ("authoritative NMC") would otherwise mean touching every call site and risking
drift that could relabel synthetic data as official.

The citizen-report `status` column (`pending_verification` / `verified` / `dismissed`) conflates
two orthogonal concepts: the *source type* of a report (always `citizen_report`) and its
*verification status* (which changes over its lifecycle).

## Decision

Introduce `src/provenance.py` as the single source of truth for two independent dimensions:

1. **`SourceType`** — where information came from:
   `reference_document`, `synthetic_demo`, `citizen_report`, `authoritative_nmc`,
   `derived_ai_assessment`, `system_metadata`.

2. **`VerificationStatus`** — how much it has been verified:
   `synthetic`, `unverified`, `pending_verification`, `human_verified`, `authoritative`.

The module also holds the canonical external labels, which are reproduced **byte-for-byte**
from the pre-refactor literals:

```
SYNTHETIC_DEMO_SURVEILLANCE_DATABASE = "synthetic_demo_surveillance_database"
REFERENCE_GUIDELINE_CORPUS           = "reference_guideline_corpus"
SYSTEM_CAPABILITIES_METADATA         = "system_capabilities_metadata"
```

`src/response_schema.py` re-imports these constants and re-exports them under their existing
`PROVENANCE_SYNTHETIC_DEMO` / `PROVENANCE_REFERENCE_CORPUS` / `PROVENANCE_SYSTEM_METADATA` names,
so existing callers and tests keep their imports. `src/db.py` and `src/api.py` import the
canonical constant instead of re-stating the literal.

The two dimensions are deliberately **not** merged. A citizen report
(`SourceType.CITIZEN_REPORT`) may be `VerificationStatus.PENDING_VERIFICATION`; a demo value
(`SourceType.SYNTHETIC_DEMO`) is always `VerificationStatus.SYNTHETIC`; an authoritative NMC
record is `SourceType.AUTHORITATIVE_NMC` + `VerificationStatus.AUTHORITATIVE`. No enum member
value is shared between the two dimensions.

## Consequences

### Backward compatibility (unchanged)

- Every externally emitted provenance string is byte-identical before and after.
- No API JSON, frontend label, GIS metadata, or report status value changed.
- No database migration; no columns added; `hotspots.db` and `reports.db` remain byte-identical.

### Positive

- One internal source of truth for provenance labels, eliminating the four-way duplication.
- The source-type / verification-status distinction is now explicit, which is the prerequisite
  for the future citizen-verification workflow (7D) and authoritative NMC ingestion (7F).
- Forward-reference categories (`citizen_report`, `authoritative_nmc`, `derived_ai_assessment`)
  are modelled but not yet emitted — nothing returns them today.

### Deferred (deliberately out of scope)

- The `reports.db` `status` column is **not** migrated to `VerificationStatus`; it is left
  unchanged. That mapping happens in Phase 7D (citizen verification workflow).
- No source-type or verification-status column is added to any database table.
- NMC authoritative data is **not** assumed or wired in; `authoritative_nmc` remains a
  forward-reference label only.

## Revisit

- In Phase 7D, when the citizen-report `status` column is extended (add `rejected`,
  `needs_more_information`) and an audit trail is added, map those states onto
  `VerificationStatus` explicitly.
- In Phase 7F, when authoritative NMC data is ingested, `SourceType.AUTHORITATIVE_NMC` and
  `VerificationStatus.AUTHORITATIVE` become live rather than forward-reference.
