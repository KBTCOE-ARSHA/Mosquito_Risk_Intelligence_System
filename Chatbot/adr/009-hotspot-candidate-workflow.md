# ADR 009: Hotspot Candidate Operational Workflow (Phase 7F.1)

## Status

Accepted (Phase 7F.1)

## Context

The system already distinguishes citizen reports, advisory AI assessments, human verification, and synthetic demo surveillance. A human-verified citizen report is still not an operational referral and must not become an official hotspot merely because it was verified.

The required operational bridge is a `HotspotCandidate`: an authorized staff proposal for a separately reviewed potential hotspot. No existing object safely carries that meaning. Reusing report status would conflate human verification with operational review; writing to `hotspots.db` would mislabel operational data as synthetic surveillance and expose it through the public demo API/map.

## Decision

### Separate operational object and source relationship

Create `HotspotCandidate` as an operational object with immutable `source_report_id`. The source report remains canonical: candidates do not copy photo bytes, GPS, citizen description, or `ai_assessment_snapshot`.

Candidate creation requires a source report that exists and is currently `verified`; AI output alone, pending reports, dismissed reports, and automatic triggers are ineligible.

### State machine

```
pending_operational_review -> accepted -> closed
              |                         
              -> rejected -> pending_operational_review
closed -> pending_operational_review
```

All transitions are constrained and reasoned. Reopening is explicit. Candidate review rechecks that the source report remains verified; a dismissed or reopened source blocks new candidate decisions until it is verified again.

### Permissions and authorization

Add explicit permissions to the existing Role → Permission → API dependency model:

- `VIEW_HOTSPOT_CANDIDATES`: field worker and admin.
- `CREATE_HOTSPOT_CANDIDATE`: field worker and admin.
- `REVIEW_HOTSPOT_CANDIDATE`: admin only.

Candidate endpoints also require source-report view permission. The current demo has no jurisdiction/object scope, so this is role-based source access; future identity/jurisdiction policy must replace it with a real object predicate. Community receives none of the candidate permissions.

### Provenance and classification

Candidate records use the established vocabulary without a new provenance enum:

```
source_type = citizen_report
source_verification_status = human_verified
data_classification = operational
```

Candidate `status` is an operational state and never maps to `authoritative`, `authoritative_nmc`, or a report status.

### Database isolation and audit

Persist candidates and their append-only `candidate_events` in `data/structured/operations.db`. Do not alter `reports.db` or `hotspots.db`. Cross-file SQLite foreign keys are unavailable, so source existence/status is checked in application code during creation and decisions.

`candidate_events` uses the established report-event shape (`what`, prior/new state, who, when, why) but remains a separate ledger because `report_events` is report-specific and must retain its existing semantics.

### API and GIS boundary

Expose only staff-protected `/hotspot-candidates` create/list/detail/decision/event endpoints. No candidate endpoint is added to `/hotspots` or `/api/hotspots`; neither the public map nor any public GIS asset changes. Candidate responses exclude source image, location, and AI snapshot.

## Consequences

- A verified citizen report can be proposed for operational review without becoming surveillance data.
- Candidate actions have an auditable, constrained lifecycle.
- Field workers can propose but cannot make the admin operational decision.
- Candidate data remains operational and staff-only under the current demo policy.
- `hotspots.db`, public synthetic API/map, and retrieval are unaffected.

## Alternatives considered

- **Add a report status such as `hotspot_candidate`.** Rejected: collapses verification and operational review.
- **Write candidates to `hotspots.db`.** Rejected: the database/API are synthetic public demo surveillance, not operational data.
- **Store candidates in `reports.db`.** Rejected: mixes citizen evidence and operational objects and makes accidental report serialization more likely.
- **Create candidates automatically from AI confidence.** Rejected: AI assessment is advisory and cannot create or accept an operational record.
- **Allow field workers to accept candidates.** Rejected: separation of proposal and operational decision is safer in the current role model.
- **Use `report_events` for candidate events.** Rejected: event semantics and ownership are report-specific; a separate table preserves both audit domains.

## Explicit non-goals

- No official NMC surveillance, NMC integration, candidate-to-hotspot promotion, or authoritative acceptance.
- No change to `hotspots.db`, `/hotspots`, `/api/hotspots`, public GIS, `static/map.html`, or demo wards.
- No candidate GIS layer, duplicate detection, geographic thresholds, or copied coordinates.
- No AI threshold/automation, disease diagnosis, report migration, or automatic candidate creation for historical reports.
- No retrieval, model, router, evaluator, or golden-dataset change.
- No enterprise identity, jurisdiction policy, or retention policy.

## Revisit

- Replace shared token identifiers with individual municipal identity before production use.
- Add server-side jurisdiction/object scope before exposing candidates beyond the demo's all-staff policy.
- Define retention, location precision, candidate GIS, and duplicate-assistance policy before those features exist.
- Define a distinct, approved authoritative-provider workflow before any candidate can inform NMC surveillance.
