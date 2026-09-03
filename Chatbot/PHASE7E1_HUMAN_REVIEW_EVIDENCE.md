# Phase 7E.1 — Human Review Evidence Completion

**Date:** 2026-08-25  
**Scope:** P0 protected staff-review enrichment only.

## Objective

Allow an authorized reviewer to inspect the complete, already-persisted AI assessment for a citizen report and to understand queue timing, without changing decision authority or creating any downstream operational object.

## Current implementation

The staff-only `GET /reports` representation now includes presentation metadata derived from the existing provenance model:

- `source_type`: `citizen_report`
- `verification_status`: derived from the existing report status (`pending_verification`, `human_verified`, or `unverified`)
- `data_classification`: `null`, because no classification has been assigned to citizen reports in this prototype

The dashboard renders, for staff with the existing `VIEW_REPORTS` permission:

- report ID, submitted timestamp, location, citizen description, and the already-protected photo;
- current review status, officer notes, allowed review controls, and existing audit events;
- the stored `ai_assessment_snapshot` evidence, confidence, and limitations in a distinct **AI Assessment — Advisory** section;
- pending age derived at render time from `created_at`; verified and dismissed reports instead show elapsed review timing.

No endpoint was added. The existing protected report-list endpoint remains the sole staff delivery path for this information. Photos continue to use authenticated fetches and in-memory blob URLs.

## AI and review boundary

```
AI assessment (advisory) != human verification != official surveillance
```

The dashboard explicitly states that AI-generated screening supports human review and is neither verification nor official surveillance. Confidence retains its model-output meaning and is not an official confidence value. No AI output can verify a report, create a hotspot, modify `hotspots.db`, diagnose disease, or create surveillance data.

## Historical reports

New reports already persist the canonical JSON assessment snapshot. Historical rows that lack it remain unchanged and display **“AI assessment unavailable for this historical report.”** The UI makes clear that no assessment was inferred or backfilled.

## Future hotspot-candidate contract (design only)

No candidate system is implemented in this phase. A future, separately approved candidate must be an additive record that references its immutable source report and distinguishes all of the following:

| Record | Required distinction |
|---|---|
| Citizen report | Original public submission; `citizen_report`; may be pending verification |
| Verified citizen report | Human review outcome; still a citizen report, not surveillance |
| Hotspot candidate | Separate staff operational referral linked to `source_report_id`, with candidate ID, rounded location, creator, timestamps, reason/evidence, status, provenance, and verification relationship |
| Authoritative NMC surveillance | Separate authorized source/process; never inferred from a report or candidate |

Any future candidate must retain `source_report_id`, must not replace the report, must not write `hotspots.db`, and must not appear in the synthetic public hotspot API.

## Explicit non-goals

- No `HotspotCandidate` table, API, state, promotion flow, or `hotspots.db` write.
- No NMC integration, sensitive GIS, enterprise authentication, ownership, assignment, or jurisdiction work.
- No AI model, Qwen, confidence-semantic, retrieval, router, evaluator, or golden-dataset change.
- No historical snapshot/event fabrication and no database-schema change for this phase.

## Security and validation

- Staff report data and AI snapshots remain behind existing staff authorization; unauthenticated/community access to `GET /reports` remains blocked.
- Protected photos retain authorization, `nosniff`, no-store response behavior, and authenticated blob rendering.
- Dashboard rendering continues to escape report, snapshot, and audit content; no inline handlers or browser token persistence were introduced.
- Focused automated coverage verifies staff visibility/preservation of evidence, confidence, and limitations; honest legacy absence; report-age behavior; community blocking; image authorization; XSS escaping; verification behavior; and provenance labels.

Validation results:

- Focused review/security suite: **69 passed**.
- Full suite fallback: **464 passed, 1 skipped, 2 warnings** with `python -m pytest tests/ -q -p no:cacheprovider`.
- UI smoke: **43 passed** (including `/dashboard` response and advisory boundary checks).
- The required `pytest tests/ -q --basetemp=.pytest_temp/phase_7e1` command was attempted first. It stopped in collection because the known order-dependent `sys.modules` mock leakage made `tests/test_additive_hybrid_retrieval.py` unable to import `src`; the workspace also denied writes to `.pytest_cache`. The cache-provider fallback completed successfully.
- `reports.db`: SHA-256 `B2B6DAE197D11F2E05C6E32000E2A66A4687F94338C3123AA305C125760240BE`, **16** rows before and after.
- `hotspots.db`: SHA-256 `AF1D6E5044B46A71B9B34DC14E1FC177EADEB9A05015E645AD147991CD0A21E3`, **992** rows before and after.
- The six frozen retrieval/evaluation files retained their recorded SHA-256 checksums.
