# ADR 007: Citizen Report Verification Workflow & Audit Trail (Phase 7D)

## Status

Accepted

## Context

Citizen reports enter the system through `POST /reports` and are stored in
`data/structured/reports.db`. Before Phase 7D the lifecycle was:

1. `save_report()` runs a local vision AI assessment but discards its structured fields
   (`assessment`, `evidence`, `confidence`, `limitations`), keeping only a flattened
   narrative string and a risk enum.
2. A report always starts `pending_verification`.
3. `PATCH /reports/{id}` changes `status` to `verified` / `dismissed` / `pending_verification`
   with no record of *who* acted (the `verified_by` column held the role-token string), no
   history, and no transition validation — any status could be set to any other, overwriting
   the prior one.

This made the public-health boundary — AI assessment ≠ human verification ≠ authoritative
surveillance — depend entirely on code discipline, not on data. There was no auditable way to
answer "who verified this, when, and what did they see?".

## Decision

Introduce an additive, auditable verification workflow in `src/reports.py`, using the
Phase 7C provenance model (`src/provenance.py`) as the single vocabulary:

1. **State model.** Keep the externally visible status strings unchanged
   (`pending_verification`, `verified`, `dismissed`). Map them onto the shared
   `VerificationStatus`:
   - `pending_verification` → `PENDING_VERIFICATION`
   - `verified` → `HUMAN_VERIFIED`
   - `dismissed` → `UNVERIFIED` (a disposition, not a positive verification)

2. **Transition rules.** A state change is rejected unless it is an allowed transition:

   | From | To (allowed) |
   |---|---|
   | `pending_verification` | `verified`, `dismissed` |
   | `verified` | `dismissed`, `pending_verification` (re-open) |
   | `dismissed` | `pending_verification` (re-open) |

   No-op transitions (same → same) are rejected. Reversal is explicit and audited.

3. **Audit trail.** An additive `report_events` table records every state change:
   `report_id`, `event_type`, `previous_status`, `new_status`, `actor_type`, `actor_id`,
   `reason`, `timestamp`. Events are written in the same transaction as the status change, so
   no mutation can occur without an event.

4. **Actor identity.** `actor_type`/`actor_id` record *who* acted without storing a credential.
   Citizen submissions record `actor_type="citizen"`, `actor_id="anonymous"` (the system
   deliberately collects no identity). Staff actions record `actor_type="staff"` and
   `actor_id` = the role-token identifier (`"reports_admin_token"`), which is the current
   role, not a secret — the token value itself is never persisted.

5. **AI assessment preservation.** The full structured AI assessment is serialized to an
   immutable JSON snapshot (`ai_assessment_snapshot`) at submission time, alongside the
   flattened narrative/risk for backward compatibility. Verification never touches this
   snapshot. It is not re-assessed, so a later reassessment cannot silently overwrite the
   original.

6. **Authoritative boundary.** Verification maps only to `HUMAN_VERIFIED`. Nothing in this
   workflow emits `authoritative_nmc` or `VerificationStatus.AUTHORITATIVE`; a future NMC
   acceptance step is required to establish that, and is deliberately out of scope.

## Consequences

### Positive

- Every report lifecycle event (submit → verify/dismiss → re-open) is auditable.
- AI structured assessment is preserved as an immutable snapshot, distinct from human decisions.
- Transition validation prevents invalid and no-op mutations.
- An optimistic concurrency guard (`UPDATE … WHERE status = ?`) prevents two verifiers from
  silently racing; a concurrent change is surfaced as a validation error.

### Database

- `citizen_reports` gains one nullable TEXT column, `ai_assessment_snapshot`, via an additive
  `ALTER TABLE` (existing rows get `NULL`).
- A new `report_events` table is created (additive; existing reports are untouched).
- `data/structured/hotspots.db` is never modified.

### API

- `PATCH /reports/{id}` now returns 422 for invalid/no-op transitions instead of silently
  rewriting status.
- New `GET /reports/{id}/events` returns the audit trail (staff-gated).
- Public receipt shape is unchanged; `ai_assessment_snapshot` is staff-only.

## Alternatives considered

- **A generalized event-sourcing framework.** Rejected: overkill for a single SQLite table;
  the requirement is an append-only log, not replay semantics.
- **A full identity/auth system.** Rejected: the existing role-token gate is sufficient for the
  current phase; actor attribution records the role, not a credential.
- **Normalizing AI fields into separate columns.** Rejected: a single JSON snapshot is smaller,
  preserves the exact model output, and avoids over-committing to a schema for fields that may
  change.

## Revisit

- When real verifier identities exist, replace the role-token `actor_id` with a stable verifier
  identifier (still never storing credentials).
- When NMC acceptance is a real workflow, introduce an explicit `authoritative` event that maps
  to `VerificationStatus.AUTHORITATIVE` + `SourceType.AUTHORITATIVE_NMC` — a separate step, never
  implied by `verified`.
