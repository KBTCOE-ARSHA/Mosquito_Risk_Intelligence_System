# Phase 7E Government Workflow Readiness

**Audit date:** 2026-08-25  
**Scope:** read-only review of the current working tree, dashboard, APIs, report workflow, GIS, provenance, and related tests. No source, test, database, GIS, retrieval, evaluator, golden dataset, ADR, commit, or push was changed.

## 1. Executive summary

**Verdict: READY WITH GAPS**

The current system supports a bounded prototype workflow: a citizen can submit a report with optional photo/GPS; a protected staff dashboard can list reports, safely load a protected photo, show rounded GPS, view an advisory AI narrative/risk, verify/dismiss/reopen, add notes, and view state-transition events. Verified reports remain separate from synthetic surveillance.

It is not yet a complete government operations workflow. The dashboard has no explicit hotspot-candidate or operational-record step, no report GIS layer, no detailed AI evidence/confidence/limitations display, no assignment/priority/duplicate handling, no person-level identity or ownership, and no meaningful field-worker/admin differentiation in reachable endpoints. These are product/architecture gaps, not failures of the current report-verification boundary.

## 2. Actual citizen workflow

| Step | Status | Actual backend behavior |
|---|---|---|
| 1. Citizen asks a question | Implemented | `static/app.js` sends normal questions to `POST /ask`; the public chatbot is one shared backend. |
| 2. Citizen attaches a photo | Partially implemented | The UI captures a photo. It becomes a report only when the deterministic report-intent logic selects `POST /reports`; a photo alone is deliberately not an unconditional report trigger. |
| 3. Citizen supplies location | Implemented | Browser geolocation is optional; latitude, longitude, and accuracy are sent only on report submission. |
| 4. AI visual assessment | Implemented with boundary | `VisionAssessmentClient` runs when image bytes exist; output is advisory evidence, never surveillance confirmation. No-photo reports receive an indeterminate snapshot. |
| 5–7. Create/store/pending | Implemented | `save_report()` validates inputs, rounds coordinates, writes `reports.db`, stores an upload under a generated filename, writes a structured snapshot for new reports, and starts at `pending_verification`. |
| 8–14. Staff review through event | Implemented with gaps | Staff list cards, protected images, GPS, narrative/risk, notes, decisions, and event history are available; see dashboard matrix. |
| 15. Downstream hotspot representation | Not implemented by design | No report code writes `hotspots.db`, GIS, surveillance tables, or public hotspot API output. Verification stops at a verified citizen report. |

The citizen public receipt exposes report ID, creation time, AI narrative/risk, status, and language only. It does not expose image URL, stored coordinates, officer notes, or the AI snapshot.

## 3. Actual government workflow

1. A field worker or admin manually enters a shared demo token in `/dashboard`; it is retained only in page memory.
2. `GET /reports` requires `VIEW_REPORTS`, returns up to 100 reports newest-first, and the dashboard can filter by the three current statuses.
3. The staff card displays citizen description, rounded GPS, AI narrative/risk, officer notes, existing verifier metadata, and the protected image.
4. The image is loaded using an authorized `fetch` request and a temporary blob URL; it is not public.
5. `PATCH /reports/{id}` requires `VERIFY_REPORTS`; field workers and admins can verify, dismiss, or reopen through permitted transitions.
6. A transition writes `report_events` with status change, actor token identifier, notes/reason, and timestamp. `GET /reports/{id}/events` requires staff view permission.
7. The workflow ends at the report. No staff action creates a candidate, operational task, or authoritative surveillance record.

## 4. Dashboard capability matrix

| Capability | Current | Gap | Priority |
|---|---|---|---|
| Authentication | Shared bearer token entered manually; page-memory only | Demo-only; no individual identity/expiry/revocation | P1 prerequisite for production |
| Role enforcement | Protected report APIs enforce staff permissions | Field worker/admin have same reachable report actions | P1 |
| Pending queue | Status filter and newest-first list | No pending count, SLA, age, assignment, priority, or pagination beyond 100 | P0 queue usability |
| Report filtering | All/pending/verified/dismissed | No date, zone/location, risk, AI outcome, or assigned-officer filter | P1 |
| Report detail | Card contains core report fields | No dedicated detail endpoint/view or expandable structured AI evidence | P1 |
| Protected photo | Authenticated fetch → blob URL | No image lifecycle/retention/deletion policy | P1 policy |
| GPS/location | Rounded stored coordinates visible to staff cards | No location filter, jurisdiction scope, or map representation | P1 |
| Citizen description | Displayed with safe escaping | No structured incident category | P2 |
| AI assessment | Narrative and risk shown with unverified framing | Evidence, confidence, limitations, model/time, and error remain in snapshot but are not shown | **P0** review quality |
| Verify/dismiss/reopen | Implemented against constrained transitions | No needs-information, reason taxonomy, or operational escalation | P1 |
| Officer notes | One mutable field plus event reason | Later transition can replace current notes; no separate structured inspection record | P1 |
| Audit history | Submission/new transitions, states, actor token ID, reason, time | No real person identity, tamper-evidence, or legacy-event backfill | P1 |
| Provenance/status | Page disclaimer and status labels | No explicit SourceType/VerificationStatus/DataClassification fields in card/API contract | P1 |
| Report source | Implied by `reports.db`/dashboard wording | No machine-readable source label in report list | P1 |

## 5. Current state machine

```
pending_verification ──> verified
         │                    │
         └──────────────> dismissed

verified ──> dismissed | pending_verification (reopen)
dismissed ──> pending_verification (reopen)
```

The implementation rejects same-state and invalid transitions. Each accepted state transition is recorded in the application audit table. `verified` maps to `VerificationStatus.HUMAN_VERIFIED`; `dismissed` maps to `UNVERIFIED`. It does not map to `AUTHORITATIVE`.

## 6. Recommended state machine

This is a design target, **not an implementation request**:

```
submitted -> pending_verification
pending_verification -> needs_information | dismissed | verified
verified -> hotspot_candidate (separate operational object, not a report status)
hotspot_candidate -> authority_accepted | closed
authority_accepted -> authoritative_surveillance (only in an approved NMC workflow)
```

Keeping `hotspot_candidate` separate from `verified` is important: human verification confirms a citizen report; it does not itself create public-health surveillance authority. `needs_information` should be adopted only when staff have a legitimate citizen-contact or follow-up mechanism.

## 7. Verified-report boundary

Verified reports do not modify `hotspots.db`, `disease_cases`, synthetic GIS, `/hotspots`, `/api/hotspots`, the vector corpus, or public chatbot responses. `get_official_hotspots()` only queries the synthetic structured database. The map fetches only `demo_wards.geojson` and public synthetic hotspot records. Therefore:

```
Citizen report + human verification = verified citizen report
Verified citizen report != official hotspot != authoritative NMC surveillance
```

This is the strongest existing safety boundary and must remain intact.

## 8. Hotspot candidate architecture

**Finding:** a separate intermediate `HotspotCandidate` concept is necessary once the product wants a staff member to turn a verified report into an operational follow-up. The present report table has no candidate status, action reason, candidate creator, operational decision, or authoritative acceptance record. Reusing `verified` or writing `hotspots.db` would collapse verification, operational triage, and surveillance authority.

**Proposed future scope:** an additive candidate store linked to immutable `report_id`, with rounded location, reason, creator identity, timestamps, candidate status, source `CITIZEN_REPORT`, verification `HUMAN_VERIFIED`, and explicit non-authoritative classification. It should never be part of the synthetic hotspot API.

| Proposed change | Why | Risk | Scope | Dependencies |
|---|---|---|---|---|
| Separate `HotspotCandidate` record | Records an authorized operational referral without relabelling surveillance | Conflation with official hotspots if exposed in existing APIs | Future additive reports/operations store and staff-only UI | Candidate policy, person-level actor identity, GIS/privacy policy |

## 9. GIS layer architecture

Current map capabilities are limited to one public layer: schematic demo wards joined to synthetic `hotspots.db` records. It does not fetch, display, or infer citizen reports, verified reports, candidates, or GPS. It is clear that the geometry/data are non-official.

Future layers must remain distinct:

1. **Synthetic demo surveillance** — current public schematic layer.
2. **Citizen reports** — staff-only, privacy-controlled, never mixed with surveillance metrics.
3. **Verified reports** — staff-only, still `CITIZEN_REPORT` + `HUMAN_VERIFIED`.
4. **Hotspot candidates** — staff-only operational layer, explicitly non-authoritative.
5. **Authoritative NMC surveillance** — future authoritative provider and authorization boundary only.

| Proposed change | Why | Risk | Scope | Dependencies |
|---|---|---|---|---|
| Provider/layer contract with classification filtering | Stops frontend hiding from becoming the sensitive-data boundary | Leaking exact citizen coordinates or implying authority | Future API + map work | Identity, classification policy, authoritative geometry/data approval |

## 10. Location/privacy analysis

GPS is optional. The backend rejects a lone coordinate, non-finite values, latitude outside -90..90, longitude outside -180..180, and invalid accuracy; it rounds latitude/longitude to 4 decimal places and accuracy to 1 decimal. Coordinates are stored in `reports.db`.

- **Community:** receives no report-detail endpoint and the receipt omits coordinates. It cannot retrieve another citizen's GPS through the current API.
- **Field worker:** can list every report and see its rounded coordinates; no ward/jurisdiction object scope exists.
- **Admin:** has the same reachable report-location access as field workers.
- **Public map/API:** do not include citizen reports or report GPS.

This is not a public exact-location leak, but four decimal places are still approximately street-level precision and all staff-token holders receive all report locations. Do not obfuscate automatically; define operational jurisdiction, retention, and display policies first.

## 11. Photo lifecycle

Uploads are bounded to 5 MB, decoded/verified as JPEG/PNG/WebP, stored under server-generated report IDs in `data/uploads`, and are not mounted as static files. The image endpoint requires `VIEW_REPORT_IMAGES`, returns `nosniff` and `private, no-store`, and dashboard presentation fetches it with authorization into a revocable blob URL.

Community callers cannot list or retrieve photos through the current API, and verification does not make photos public. The gaps are absence of retention/deletion policy, malware/abuse scanning beyond image decoding, jurisdiction/object scope, and formal data-subject handling.

## 12. AI assessment UX

The dashboard uses explicit labels such as **AI Assessment**, **Assessed Risk**, and the page-level public-health disclaimer that reports/AI assessments are unverified observational inputs and verification is human review. This is directionally safe.

However, the dashboard does not display the persisted structured snapshot's `evidence`, `confidence`, `limitations`, `model`, `generated_at`, `success`, or error state. A worker can see the narrative/risk but lacks the context needed to judge AI uncertainty. This is a P0 review-quality gap, not a reason to promote AI output to a decision.

## 13. Audit trail

For new reports and new transitions, events hold `report_id`, `event_type`, previous/new status, `actor_type`, `actor_id`, reason, and UTC timestamp. There are no application API routes to edit or delete events, and events are read oldest-first. This is sufficient for a small prototype state history.

Limitations: actor IDs are shared role-token identifiers rather than persons; SQLite itself has no tamper-evidence; officer notes remain mutable current-state data; and the 16 legacy records predate `report_events`/AI snapshot data, so no historical event/snapshot can be recovered or fabricated.

## 14. Report queue

The queue is usable only at small volume: newest-first, 100-item cap, status filters, safe card review, decision buttons, refresh, and event drawer.

| Priority | Missing capability | Operational value |
|---|---|---|
| P0 | Surface evidence/confidence/limitations and report age in the pending queue | Makes human triage informed and time-aware without changing authority boundaries. |
| P1 | Date/location/risk filters, assignment, SLA/staleness, officer-specific queues | Enables routine multi-worker operations. |
| P2 | Priority scoring, duplicate clustering, bulk actions, analytics | Useful only after basic operational policy/data exists. |

## 15. Duplicate-report considerations

Multiple citizens can submit the same incident/location. The current model records rounded GPS, timestamps, notes, and image filename, but has no query, index, distance/time comparison, image similarity, duplicate marker, or merge/link model. A worker may notice duplicates manually in the card list only. Do not build automated deduplication until a privacy-safe matching threshold and human-review policy are agreed.

## 16. Ownership limitations

`VIEW_OWN_REPORTS` is declared but cannot be enforced. Community submissions are anonymous; there is no community account, opaque claimant credential, owner key, report-detail endpoint, or ownership predicate. Report IDs must not be treated as proof of ownership. Defer own-report access until an actual identity/claimant design can authorize reports, images, GPS, AI assessment, and events coherently.

## 17. Provenance analysis

`SourceType` and `VerificationStatus` define the correct vocabulary. New reports are conceptually `CITIZEN_REPORT`; AI snapshots are `DERIVED_AI_ASSESSMENT`; verification maps to `HUMAN_VERIFIED`; synthetic hotspots are `SYNTHETIC_DEMO`; authoritative NMC remains distinct and unused.

The boundary is enforced by separate storage/code paths, but report list/dashboard responses do not expose explicit machine-readable SourceType/VerificationStatus/DataClassification fields. `DataClassification` is not yet applied to data queries, GIS layers, or retrieval. This is acceptable only while all GIS/RAG data remain public/demo and report access remains staff-token gated.

## 18. Security considerations

Phase 7D.1 removed stored dashboard XSS, persistent browser token storage, and unauthenticated image display. Protected report APIs return 401 without credentials and 403 for invalid/community credentials; field-worker/admin tokens access report operations as designed. The legacy admin header uses the same resolver and maps to demo admin.

Remaining security constraints are shared static tokens, no individual accountability/expiry/revocation, all-report visibility for field workers, no community ownership model, and no sensitive GIS/RAG authorization hook. No sensitive government data should be introduced before those controls exist.

## 19. Test coverage

Existing tests cover citizen submission, upload validation, optional GPS validation/rounding, AI snapshot persistence for new reports, pending state, staff listing/verification/dismissal/reopen, report audit events, protected photo access including 401/403/field/admin response bodies, XSS-safe card/event rendering, dashboard authenticated blob loading, provenance labels, and the synthetic hotspot/report separation.

Missing coverage: dashboard display of full AI snapshot, candidate creation/approval, staff report GIS layers, queue priority/assignment/staleness, duplicate handling, real browser end-to-end workflow, person-level ownership/IDOR, per-jurisdiction scope, sensitive GIS filtering, role-aware retrieval, legacy-report migration/backfill, and retention/deletion.

## 20. P0 gaps

1. Show structured AI evidence, confidence, limitations, outcome, and generated time in the protected staff review view, while retaining explicit advisory language.
2. Show pending-report age/created time more operationally and define a minimal review queue policy.
3. Decide the separate, non-authoritative `HotspotCandidate` operational contract before any workflow claims escalation beyond report verification.

## 21. P1 gaps

1. Introduce individual staff identity and accountable actor IDs before production use.
2. Add jurisdiction/object scope, location/date/risk filters, assignment, staleness, and reason taxonomy after policy approval.
3. Add explicit report provenance fields to staff contracts and define candidate/GIS classification boundaries.
4. Establish photo/location retention and deletion policy.

## 22. P2 gaps

1. Duplicate clustering, image similarity, bulk triage, analytics, and queue prioritization.
2. Community own-report access after a real ownership/claimant identity design.
3. Operational and authoritative GIS layers only after acquired geometry/data and policy approval.

## 23. Recommended next implementation slice

**Recommended slice: protected staff report-detail enrichment, with no state-model change.** Display the already persisted AI snapshot evidence/confidence/limitations/time and clearer advisory/provenance text in a staff-only report detail/card; add report-age visibility and focused tests. Do not create candidates, alter report status, touch `hotspots.db`, expose GPS publicly, or introduce sensitive GIS/RAG data.

| Why | Risk | Scope | Dependencies |
|---|---|---|---|
| Improves the quality of existing human verification using data already stored for new reports | UI can overstate AI confidence if wording is wrong | Dashboard/API presentation and tests only | Existing staff permission and AI snapshot; clear advisory copy |

## 24. What must remain deferred

- Any direct report-to-hotspot or report-to-authoritative-surveillance promotion.
- Sensitive GIS, authoritative NMC integration, external geometry, and public report layers.
- Role-aware classified RAG retrieval until corpus metadata and authorization policy exist.
- OAuth/OIDC/LDAP replacement, individual identities, and community ownership until requirements/policy are approved.
- Fabricating historical audit events or AI evidence for the 16 legacy reports.

## Final readiness conclusion

**READY WITH GAPS.** The report-review prototype is safe enough to enhance within its existing verified-citizen-report boundary. The next implementation should enrich protected human review, not create surveillance authority or an unapproved operational escalation model.
