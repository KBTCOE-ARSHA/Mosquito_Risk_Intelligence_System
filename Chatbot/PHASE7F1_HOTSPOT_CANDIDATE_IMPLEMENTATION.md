# Phase 7F.1 — Hotspot Candidate Implementation

**Date:** 2026-08-26  
**Verdict:** **PHASE 7F.1 PASSED WITH GAPS**

## Implementation summary

Implemented the approved backend vertical slice for non-authoritative operational hotspot candidates. A candidate is created only by an authorized human from a currently human-verified citizen report; it stores only an immutable `source_report_id` link and operational review metadata.

No candidate is created automatically by AI, verification, report submission, or any background process. No candidate enters synthetic surveillance, public GIS, or retrieval.

## Architecture and database

- New service: `src/operations.py`.
- New isolated store: `data/structured/operations.db`.
- Tables: `hotspot_candidates` and append-only `candidate_events` only (plus SQLite's internal sequence table).
- Initial operational database state: **0 candidates, 0 events**.
- Candidate data contains no source photo, GPS/location, citizen description, or AI assessment snapshot. The canonical report remains in `reports.db`.
- `reports.db` and `hotspots.db` are neither initialized nor written by the candidate service's source-status read.

Candidate fields are: opaque `candidate_id`, immutable `source_report_id`, constrained `status`, creation/review timestamps and actor identifiers, human-entered creation/review reasons, `citizen_report` origin, `human_verified` creation assertion, and `operational` classification.

## API and authorization

All endpoints are server-side protected; no public candidate API was added:

| Endpoint | Permission |
|---|---|
| `POST /hotspot-candidates` | `CREATE_HOTSPOT_CANDIDATE` |
| `GET /hotspot-candidates` | `VIEW_HOTSPOT_CANDIDATES` |
| `GET /hotspot-candidates/{id}` | `VIEW_HOTSPOT_CANDIDATES` |
| `POST /hotspot-candidates/{id}/decision` | `REVIEW_HOTSPOT_CANDIDATE` |
| `GET /hotspot-candidates/{id}/events` | `VIEW_HOTSPOT_CANDIDATES` |

Each candidate dependency additionally requires `VIEW_REPORTS` and `DataClassification.OPERATIONAL` access, explicitly rechecking the source-report authorization boundary under the current demo's all-staff scope. Field workers can view/propose; admins inherit those permissions and alone can accept, reject, close, or reopen.

Community has none of the three candidate permissions. Opaque IDs are not authorization: every detail/event/decision request is permission checked before candidate data is read, and candidate source existence/status is rechecked.

## State machine and lifecycle

```
pending_operational_review -> accepted -> closed
              |                         
              -> rejected -> pending_operational_review
closed -> pending_operational_review
```

Every transition requires an explicit reason, validates old-to-new state, uses an optimistic status guard, and writes an event in the same operations-store transaction. Candidate decisions recheck the source report is still `verified`; dismissed/reopened/pending source reports block decisions without deleting or falsifying candidate history.

## Audit and provenance

Candidate events record candidate ID, event type, prior/new status, staff actor ID (never a bearer secret), reason, and timestamp. Implemented events are `candidate_created`, `candidate_accepted`, `candidate_rejected`, `candidate_reopened`, and `candidate_closed`.

Candidate provenance is deliberately non-authoritative:

```
source_type = citizen_report
source_verification_status = human_verified
data_classification = operational
```

Candidate acceptance is only an operational decision; it never emits `authoritative_nmc`, `authoritative`, a hotspot record, or surveillance data.

## Security and public-boundary result

- Community/invalid callers receive 401/403 for candidate create/list/detail/decision paths.
- Candidate responses omit source location, photo/image URL, and AI snapshot.
- The existing protected source-image endpoint remains the only image path.
- `/hotspots`, `/api/hotspots`, and `static/map.html` remain synthetic/public-demo only and contain no candidate route/data.
- Existing dashboard XSS and protected-image regressions remain covered by the full suite; no dashboard/map code was changed.
- ADR 009 is accepted: [ADR 009](adr/009-hotspot-candidate-workflow.md).

## Validation

| Command | Result |
|---|---|
| `pytest tests/test_hotspot_candidates.py -q` | **12 passed** (cache ACL warning only) |
| `pytest tests/test_rbac.py tests/test_reports_api.py tests/test_report_verification.py -q` | **64 passed** (cache ACL warning only) |
| `pytest tests/ -q --basetemp=.pytest_temp/phase_7f1` | Collection blocked by the known test-order `sys.modules` leakage (`ModuleNotFoundError: src` in `test_additive_hybrid_retrieval`) plus `.pytest_cache` ACL warning. |
| `python -m pytest tests/ -q -p no:cacheprovider` fallback | **476 passed, 1 skipped, 2 warnings** |
| `python tests/test_ui_smoke.py` | **43 passed** |

`git diff --check` still reports two trailing-whitespace lines in the pre-existing `eval/reports/EVALUATION_REPORT.md`. The Phase 7F.1 paths are clean under scoped `git diff --check`.

## Database and retrieval integrity

| Artifact | Before | After |
|---|---:|---:|
| `reports.db` SHA-256 | `B2B6DAE197D11F2E05C6E32000E2A66A4687F94338C3123AA305C125760240BE` | unchanged |
| `reports.db` rows | 16 | 16 |
| `hotspots.db` SHA-256 | `AF1D6E5044B46A71B9B34DC14E1FC177EADEB9A05015E645AD147991CD0A21E3` | unchanged |
| `hotspots.db` rows | 992 | 992 |

The frozen retrieval/evaluation file hashes are unchanged:

- `src/hybrid_retriever.py`: `18DA46C4F078A96AE41075D5E24AA83C092A02AEAFE16715AA22CCF0916216F4`
- `src/reranker.py`: `463C08A6B16B385160157FC4826825598F8C738420DA3AB44A0515AFE53D3505`
- `src/vectorstore.py`: `093CA0D5F315F4CC3B1A869E976B65C36D4F5B0E48BB81BBE66D3FE33458685A`
- `src/query_router.py`: `2E4FA9883EB51B48151CBD11DB47EC1207E2B7179D4626C96A2AC68D9C034BF8`
- `eval/run_eval.py`: `0F8609C3CBC0F497101D29BC2C1B8583F2A669A6FEA7E93F2D4742D8455E135C`
- `eval/golden_dataset.json`: `FB9929DF89B034834364BC405168578855350C3813E8CB4CFB2A7393854849FB`

## Known gaps and next phase

This is a demo-only backend slice. It intentionally defers individual staff identity, jurisdiction/object scope, retention policy, candidate UI, candidate GIS, duplicate assistance, notifications, and any authoritative NMC process. The current role-wide source-report check is an explicit prototype boundary, not production object authorization.

Recommended next phase: a staff-only candidate review UI only after identity/jurisdiction policy is approved, while retaining no public candidate GIS and no candidate-to-surveillance promotion.
