# Phase 7F — Hotspot Candidate Workflow Design

**Date:** 2026-08-25  
**Scope:** design only. No candidate data model, database, API, UI, GIS layer, retrieval change, ADR, or test was implemented.

## 1. Executive summary

**Verdict: DESIGN READY**

The current application stops deliberately at a verified citizen report. A separate `HotspotCandidate` is needed only when an authorized staff member wants to record an operational referral for consideration. It must not be represented by report verification, an AI assessment, a synthetic hotspot, or an authoritative NMC surveillance record.

```
citizen report
  -> advisory AI snapshot
  -> human-verified citizen report
  -> manually created hotspot candidate
  -> separately authorized operational decision
  -> possible future authoritative process (not part of candidate workflow)
```

The recommended design is a small, separate operational store keyed by an immutable `source_report_id`; explicit candidate permissions; a separate candidate state machine; source-report revalidation on every material action; and a staff-only API. It preserves the existing public synthetic map and `hotspots.db` boundary.

## 2. Current workflow audit

| Stage | Current behavior | Candidate representation? |
|---|---|---|
| Citizen submission | `POST /reports` accepts text/photo/optional rounded GPS and writes only `reports.db`. | No |
| AI assessment | Local Qwen assessment is persisted as immutable `ai_assessment_snapshot` for new reports; it is advisory. | No |
| Pending report | Every submission starts `pending_verification`. | No |
| Staff verification | Authorized field worker/admin may transition a report to `verified`; the status maps to `human_verified`. | No |
| Dismissal/reopen | Existing constrained report transitions and `report_events` record these actions. | No |
| Hotspots/map | `/hotspots`, `hotspots.db`, and `static/map.html` serve only synthetic demo surveillance and schematic demo wards. | No |

No existing concept safely represents a candidate. The report status means a human decision about the citizen report, not an operational referral. The AI snapshot is evidence, not a decision. `hotspots.db` is synthetic surveillance and cannot receive citizen-derived operational records. Retrieval's internal "candidate" vocabulary refers only to document-ranking candidates and is unrelated.

## 3. Why the candidate concept is needed

A verified report answers: **“Did an authorized human verify this citizen report?”**

A hotspot candidate answers: **“Should this verified report receive a separate operational review as a potential hotspot?”**

Those decisions have different authority, actor permissions, reasons, timestamps, state transitions, visibility, and future downstream consequences. Reusing `verified` would collapse them; writing a verified report into `hotspots.db` would misrepresent it as synthetic or official surveillance.

## 4. Proposed minimum data model

The candidate should reference the report rather than copy report content, photo, coordinates, AI snapshot, or verification evidence. `candidate_id` should be an opaque server-generated UUID (or equivalent high-entropy identifier), never a guessable sequence.

| Field | Purpose | Source / mutability | Authority and sensitivity |
|---|---|---|---|
| `candidate_id` | Stable operational object identity. | Server-generated; immutable. | Operational identifier, not authoritative surveillance. |
| `source_report_id` | Canonical link to exactly one citizen report. | Staff selects a currently verified report at creation; immutable. | Operational; no duplicated citizen content. |
| `status` | Candidate operational decision state. | System-controlled transitions only. | Operational; never a report or NMC status. |
| `created_at`, `created_by` | Accountability for referral creation. | Server-derived; immutable. | Operational metadata. Current prototype actor is role-token ID, not person identity. |
| `creation_reason` | Human rationale for asking for operational review. | Required staff input; append-only through the creation event. | Operational, potentially sensitive free text. |
| `source_verification_status_at_creation` | Records that the source was `human_verified` at creation. | Server-derived; immutable assertion, not a replacement for live source status. | Non-authoritative provenance evidence. |
| `decision_at`, `decision_by`, `decision_reason` | Accountability for an accepted/rejected/closed transition. | Server-derived + required reviewer reason; immutable per event. | Operational, potentially sensitive. |
| `data_classification` | Explicit access classification. | Server-assigned, fixed to `operational` for the current demo policy. | Classification, not provenance or authority. |

Candidate location remains canonical in the source report. A candidate query may join the rounded source location **only after both candidate and source-report authorization pass**. It must not copy the photo, raw AI snapshot, description, or exact coordinates into a second store. Candidate provenance is expressed as source provenance plus candidate state:

```
origin_source_type = citizen_report
source_verification_status_at_creation = human_verified
data_classification = operational
candidate_status = pending_operational_review | accepted | rejected | closed
```

This uses the existing `SourceType`, `VerificationStatus`, and `DataClassification` vocabularies. No new provenance enum is needed: `HotspotCandidate` is an operational object type, not a new origin source. It is never `authoritative_nmc` or `authoritative`.

## 5. Candidate state machine

The minimum useful independent lifecycle is:

```
pending_operational_review --> accepted --> closed
             |                    ^
             v                    |
          rejected ----------------+
```

Allowed transitions:

| From | Allowed to | Meaning |
|---|---|---|
| `pending_operational_review` | `accepted`, `rejected` | Authorized operational decision. |
| `accepted` | `closed` | Operational consideration concluded; not surveillance acceptance. |
| `rejected` | `pending_operational_review` | Explicit re-review with a reason, only after source eligibility is rechecked. |
| `closed` | `pending_operational_review` | Explicit reopening with a reason, only after source eligibility is rechecked. |

Creation always begins at `pending_operational_review`; no report transition creates one automatically. `accepted` means only that a candidate passed the prototype's operational review. It does not create an NMC hotspot, map layer, surveillance record, or public action.

## 6. Permissions and authorization

Candidate operations require explicit permissions added to the existing role-to-permission architecture, rather than role-name checks:

| Permission | Recommended grant | Rationale |
|---|---|---|
| `VIEW_HOTSPOT_CANDIDATES` | Field worker, admin | Staff must be able to inspect operational referrals; community never can. |
| `CREATE_HOTSPOT_CANDIDATE` | Field worker, admin | A field worker who has verified evidence may propose review, but cannot decide it. Admin inherits all permissions under the existing model. |
| `REVIEW_HOTSPOT_CANDIDATE` | Admin only | Separates operational acceptance/rejection from report verification and proposal creation. |

Current demo policy has no jurisdiction or object-scope data, so authorized field workers/admins would receive only role-based access to all candidates. That is acceptable solely for the prototype and must be explicit in the UI/API disclaimers.

Future NMC policy must add individual identities, assigned jurisdiction/ward scope, and object-level checks. For a candidate fetched by ID, the server must: authenticate; check permission and `operational` classification; load the candidate; check that the caller may view its source report/location; and return a non-enumerating not-found result when object scope is not met. The client must never be the authorization layer.

## 7. Location and privacy

### Current demo policy

- Candidate records do not copy coordinates.
- The candidate detail response may include source-report rounded coordinates only for authorized staff who already pass report-view permission.
- Community receives no candidate list/detail, coordinate, photo, AI snapshot, source report, or candidate-derived map output.
- `data_classification = operational` describes the candidate even though the current static role model lets field workers access operational data.

### Future NMC policy

Before any production use, NMC must define jurisdiction, retention, precision, field-device, access-log, and data-subject policies. Candidate detail and candidate GIS must be filtered server-side by assigned jurisdiction and classification. Generalization or coordinate copying must not be assumed until that policy exists.

## 8. AI boundary

Candidate creation is a human action requiring a verified source report and an explicit human-entered reason. The API must not accept AI confidence as a threshold, and no vision/RAG/background process may invoke creation.

AI evidence can be viewed through the source report's existing protected review surface. It may inform a human, but it cannot verify a report, create or accept a candidate, diagnose disease, write `hotspots.db`, or establish NMC authority.

## 9. GIS boundary

The existing public map stays unchanged: synthetic demo wards plus synthetic demo surveillance only. It must neither fetch nor infer reports, verified reports, or candidates.

Future layers remain separate:

1. Public synthetic demo surveillance (current).
2. Staff-only citizen reports (future, privacy controlled).
3. Staff-only verified citizen reports (future, still citizen reports).
4. Staff-only operational hotspot candidates (future, non-authoritative).
5. Authoritative NMC surveillance (separate future provider, policy, and authority).

Candidate visibility is recommended for authorized field workers/admins only, never community. No candidate GIS implementation belongs in the smallest slice.

## 10. API design (future)

Use a separate operational resource namespace; do not extend `/hotspots` and do not add a public `/api` alias merely for candidates.

| Endpoint | Permission / classification | Input and behavior | Output / audit |
|---|---|---|---|
| `POST /hotspot-candidates` | `CREATE_HOTSPOT_CANDIDATE`, operational | `source_report_id`, `creation_reason`; server checks source exists, is currently verified, and is visible to caller. Reject duplicate active candidate for the source. | 201 candidate summary; append `created` candidate event. |
| `GET /hotspot-candidates` | `VIEW_HOTSPOT_CANDIDATES`, operational | Server-side pagination/filtering only; never public. | Candidate summaries without photo/raw AI snapshot; access filtering applied before serialization. |
| `GET /hotspot-candidates/{candidate_id}` | View permission + source-object check | Server resolves source report under the existing staff boundary. | Candidate detail and a deliberately limited source summary; photo remains the existing protected image endpoint. |
| `POST /hotspot-candidates/{candidate_id}/decision` | `REVIEW_HOTSPOT_CANDIDATE`, operational + source recheck | Target state plus required reason; validates candidate transition and source remains verified. | Updated candidate; append decision/reopen/close event. |
| `GET /hotspot-candidates/{candidate_id}/events` | View permission + object check | Read-only, oldest first. | Candidate event history; no credential values. |

Creation must enforce one active candidate per `source_report_id` (for example, a partial unique index on pending/accepted candidates). This prevents duplicate referral of a single report; it is not cross-report duplicate detection. Every response must label candidates as **operational, non-authoritative, and not official surveillance**.

## 11. Audit trail

`report_events` cannot safely represent candidate events: it is a report-specific ledger, uses report state semantics, and must preserve its existing meaning. Candidate records therefore need their own append-only `candidate_events` relation, using the same proven event shape rather than inventing an incompatible audit approach:

```
event_id, candidate_id, event_type, previous_status, new_status,
actor_type, actor_id, reason, timestamp
```

Events include `created`, `accepted`, `rejected`, `closed`, and `reopened`. Each candidate mutation and its event must commit together. A future shared audit writer/helper can eliminate duplicate implementation, but merging events now would weaken the existing report audit contract.

## 12. Duplicate handling

There is no automatic deduplication in this proposal. The first implementation prevents duplicate active candidates from the *same* report. It must not infer that reports near each other describe the same incident.

Future duplicate-assistance design may present staff with non-decisive signals such as rounded location proximity, time window, detected zone/ward, and report-text/image similarity. Thresholds, merging, or automatic closure require privacy and operational policy and are P2 work.

## 13. Lifecycle when the source report changes

| Source/candidate condition | Required behavior |
|---|---|
| Source report is dismissed after creation | Candidate stays historically auditable, but its detail is marked **source no longer verified** and no acceptance/review transition is allowed until the source is verified again. Do not silently relabel it as surveillance. |
| Source report is reopened | Candidate remains blocked because reopened means `pending_verification`, not verified. |
| Source report is verified again | An authorized reviewer may explicitly reopen/review the existing candidate with a reason. |
| Candidate is rejected | The source report remains verified; rejection concerns operational referral only. Explicit re-review remains possible after source recheck. |
| Candidate is accepted | It remains a non-authoritative candidate. It cannot update `hotspots.db`, `/hotspots`, public GIS, RAG, or NMC data. |
| Candidate is closed | It is an operational conclusion, preserved with reason/event; it can only be explicitly reopened after source recheck. |

The first implementation should re-read the source status during candidate decision actions. A later integration can add a cross-store source-invalidation event, but it must not bypass candidate audit or convert source dismissal into an authoritative claim.

## 14. Security threat model

| Threat | Current protection | Required candidate protection | Severity |
|---|---|---|---|
| Community creates a candidate | No candidate endpoint exists. | Server-side create permission; no community grant. | High |
| Community reads a candidate | No candidate endpoint/layer exists. | Server-side view permission and operational classification; no public list/detail/map. | High |
| Field worker makes admin-only decision | No candidate mutation exists. | Separate review permission granted only to admin. | High |
| Guessed candidate ID | No candidate IDs exist. | Opaque IDs, auth before lookup, object/source checks, non-enumerating inaccessible response. | High |
| Candidate leaks source location | Reports are staff-gated; map excludes reports. | Do not copy coordinates; authorize source join; no public GIS. | High |
| Candidate bypasses photo protection | Existing image endpoint is staff-gated. | Never return image bytes or a public image URL from candidate APIs; reuse existing endpoint checks. | High |
| Unauthorized state change | No candidate state exists. | Transition table, review permission, source recheck, optimistic update, append-only event. | High |
| AI auto-creates candidate | No such automation exists. | Explicit manual endpoint/reason only; no confidence threshold/background hook. | High |
| Candidate enters `hotspots.db` | Separate report/hotspot stores today. | Separate operations store; no hotspot imports or writes; hash regression test. | High |
| Candidate appears on public map | Map explicitly contains no citizen reports. | Do not modify public map; a future operational map must be separately authorized. | High |
| Candidate is mistaken for surveillance | Existing provenance/disclaimers distinguish demo data. | Fixed non-authoritative labels and no `/hotspots` inclusion. | Medium |

Existing Phase 7D.1 controls still apply: escape untrusted text at the rendering boundary, keep tokens in page memory only, use authenticated protected-image fetches, and never trust a hidden UI control for authorization.

## 15. Database strategy and migration

### Recommended store

Create a future `data/structured/operations.db`, separate from both `reports.db` (citizen evidence) and `hotspots.db` (synthetic demo surveillance). It should contain only `hotspot_candidates` and `candidate_events`.

This preserves the three domain boundaries and makes it difficult to accidentally expose operations through existing report/hotspot queries. SQLite cannot enforce a foreign key across separate database files, so application code must validate the referenced report exists and is verified at creation/decision time. The immutable `source_report_id` remains the canonical link.

### Future schema/migration

1. Add idempotent `init_operations_db()` that creates only the two additive operations tables and indexes.
2. Do not alter existing `reports.db` or `hotspots.db`; do not migrate historic reports.
3. Create candidates only through the authorized service after source validation.
4. Use a transaction per operation-store mutation: candidate row plus candidate event commit together.
5. Add a partial unique index for active candidate states per source report, if SQLite version/support is verified.
6. Rollback consists of disabling the new endpoints/UI and retaining the separate operation DB for audit; do not delete operational records as rollback.

Pre-implementation tests must prove byte-identical `reports.db` and `hotspots.db` hashes/row counts before and after candidate operations.

## 16. Test plan (future)

- Community/invalid/unauthenticated callers cannot create, list, read, decide, or read events.
- Field worker can create/view only within current/future object scope, but cannot decide.
- Admin can review only legal transitions; same-state, illegal, and stale-source actions fail closed.
- Candidate creation rejects missing, unverified, dismissed, reopened, inaccessible, and duplicate-active source reports.
- Candidate identifier guessing cannot reveal candidate/source/location information.
- Candidate details do not return a public photo URL, raw source image, or unscoped location.
- Candidate provenance is `citizen_report` origin + `human_verified` creation assertion + `operational` classification, never authoritative NMC.
- Candidate events are append-only and record actor/reason/timestamp/old-new state.
- Verification behavior and report events remain unchanged.
- AI confidence cannot create or accept a candidate; no automatic path exists.
- Candidate operations never modify `hotspots.db`, `/hotspots`, public map data, retrieval code, RAG output, or synthetic hotspot counts.
- Dashboard rendering escapes candidate reason/event content and preserves Phase 7D.1 token/image protections.

## 17. ADR recommendation

**ADR REQUIRED — ADR 009, Hotspot Candidate Operational Boundary.**

This is an architectural decision: it adds a new data domain/store, lifecycle, permissions, audit stream, cross-store source relationship, classification boundary, and explicit distinction between operational review and surveillance. ADR 007 and ADR 008 do not decide these concerns. The ADR must be approved before implementation and must record the non-authoritative boundary, storage choice, permissions, state machine, and GIS/API exclusion.

## 18. Smallest implementation slice (after ADR approval)

1. Approve ADR 009.
2. Add the three explicit permissions and role grants described above.
3. Add isolated `operations.db` initialization, candidate/events service, source-status rechecks, and constrained transitions.
4. Add only staff-protected create/list/detail/decision/events APIs with no candidate map, public API, image duplication, or automatic trigger.
5. Add comprehensive authorization, state, audit, provenance, source-lifecycle, and database-boundary tests.
6. Add a minimal staff dashboard action/view only after API tests pass; preserve the Phase 7D.1 rendering/image/token protections.

## 19. Explicit non-goals

- No implementation in Phase 7F.
- No change to `reports.db`, `hotspots.db`, `/hotspots`, synthetic GIS, or public map.
- No candidate-to-hotspot promotion, NMC integration, authoritative data, or public disclosure.
- No AI threshold, automated candidate creation, disease diagnosis, or automatic operational acceptance.
- No retrieval, router, RAG, model, evaluator, golden-dataset, or retrieval-baseline changes.
- No enterprise identity, real-person attribution, ward assignment, retention policy, or policy inference.
- No automatic duplicate detection, clustering, merging, or GIS geometry acquisition.

## 20. P0/P1/P2 roadmap

| Priority | Work | Prerequisite / boundary |
|---|---|---|
| P0 | ADR 009; separate operational candidate store; explicit permissions; staff-only API; candidate audit; source revalidation; regression tests. | Must keep reports/hotspots/map/retrieval untouched and candidates non-authoritative. |
| P1 | Individual identity, jurisdiction/object scope, candidate queue/filtering, retention/deletion policy, accountable operational review UX. | NMC policy and identity integration; server-side scope enforcement. |
| P2 | Staff-only operational GIS, duplicate-assistance signals, assignments, notifications, candidate analytics, authoritative handoff integration. | Approved privacy/GIS/operational policy and a separate authoritative-provider contract. |
