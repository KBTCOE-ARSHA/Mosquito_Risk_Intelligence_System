# Phase 7D Completion Security Audit

**Audit date:** 2026-08-25  
**Scope:** read-only review of the Phase 7D working tree, documentation, tests, and the two SQLite files. No source, test, retrieval, golden dataset, or database changes were made.

## 1. Executive verdict

**Verdict: FAIL**

The report-service authorization checks are materially better than the former single token gate: protected report APIs reject missing and invalid credentials, field-worker and admin tokens map to distinct permission bundles, the report state machine is constrained, and verified reports do not flow into `hotspots.db`. However, this is not a complete or secure implementation of the stated Phase 7D architecture.

The staff dashboard renders citizen-controlled report fields with `innerHTML` without escaping and keeps a shared bearer token in `sessionStorage`. A citizen can submit stored markup which will execute when staff view that report, allowing the active staff token and report/GPS data to be used from the same origin. This defeats the intended authorization boundary. In addition, the claimed role-aware access model is only wired to four report routes; public RAG/GIS endpoints do not receive a `UserContext`, data classifications are not enforced at a data boundary, and `VIEW_OWN_REPORTS` is not implemented.

## 2. Actual implemented architecture

`src/auth.py` defines `Role`, `Permission`, `DataClassification`, a static role-to-permission map, and a frozen `UserContext`. `Authorization: Bearer <shared token>` maps to field worker or admin; no/invalid token maps to anonymous community. The legacy `X-Reports-Admin-Token` is accepted and maps to admin.

`src/api.py` applies a staff dependency to report listing, image retrieval, state changes, and audit-event retrieval. Report submission is public. `/ask`, `/hotspots`, `/api/hotspots`, UI pages, static GIS, and health routes do not take a `UserContext`. `src/reports.py` keeps reports in `reports.db`, validates optional GPS and uploads, persists a structured AI snapshot for new reports, and records new state transitions in `report_events`.

There is one chatbot application (`/ui` and `/ask`), but its backend does not vary by role. The dashboard is a separate staff HTML view, served publicly at `/dashboard`; sensitive data is obtained from gated APIs.

## 3. Permission matrix (actual enforcement)

| Capability / endpoint | Community | Field worker | Admin | Actual enforcement |
|---|---:|---:|---:|---|
| Ask public / `/ask` | Allowed | Allowed | Allowed | Public route; `ASK_PUBLIC` and `ASK_OPERATIONAL` are not checked. |
| Submit report / `POST /reports` | Allowed | Allowed | Allowed | Public route; appropriate for anonymous reporting. |
| View own reports | Declared | Declared | Declared | **Not implemented**: no authenticated citizen identity or own-report endpoint. |
| List all reports / `GET /reports` | 401/403 | Allowed | Allowed | `VIEW_REPORTS` dependency; staff receive all reports. |
| Report image / `GET /reports/{id}/image` | 401/403 | Allowed | Allowed | `VIEW_REPORT_IMAGES` dependency; no per-object or ward scope. |
| Change state / `PATCH /reports/{id}` | 401/403 | Allowed | Allowed | `VERIFY_REPORTS` dependency. `MANAGE_REPORTS` is never required. |
| Audit events / `GET /reports/{id}/events` | 401/403 | Allowed | Allowed | `VIEW_REPORTS` dependency. |
| Public demo GIS / map + `/hotspots` | Allowed | Allowed | Allowed | Public synthetic demo data; `VIEW_PUBLIC_GIS` is not checked. |
| Operational GIS | Not present | Not present | Not present | Permission exists but no endpoint/data boundary implements it. |
| Sensitive/authoritative data or user management | Not present | Not present | Not present | Permissions exist but no corresponding endpoint or data filter exists. |

Roles are bundles of explicit permissions, but only three operational report permissions are used by server endpoints. `DataClassification` is a model only; no API, database query, retriever, or static resource authorizes it.

## 4. Authentication analysis

**Classification: DEMO-SAFE only; not production-ready.**

Identity is a fixed token identifier (`anonymous`, `field_worker_token`, or `reports_admin_token`), not a person. Tokens come from `ADMIN_TOKEN`/`REPORTS_ADMIN_TOKEN` and `FIELD_WORKER_TOKEN` environment variables and are compared with `secrets.compare_digest`, which is good for comparison timing. They are shared static bearer secrets, have no signed claims, expiry, issuer/audience validation, rotation/revocation mechanism, per-user identity, session management, MFA, or strength policy.

An arbitrary role header cannot forge a role: only an exact configured secret grants it. But any holder of the admin secret, including a script or a stolen browser `sessionStorage` value, is admin. The legacy `X-Reports-Admin-Token` remains accepted and grants the same full admin context as the admin bearer token. It is a compatibility path, not a distinct lower-privilege role.

## 5. API authorization and object authorization

For the four protected report APIs, no credentials return 401, an invalid supplied token returns 403, and a valid field-worker/admin token passes the required report permission. Existing tests exercise these cases for listing, image access, status changes, and events. No protected endpoint was found where client-side hiding is the sole server-side control.

There is no community `GET /reports/{id}` endpoint, so a community user cannot use a guessed report ID to retrieve a report, image, GPS, AI snapshot, or event history through the current API. This is an absence of the feature, not an implementation of `VIEW_OWN_REPORTS`. The submitted receipt contains a report ID but there is no ownership credential, persisted owner, or object-level authorization check. If an own-report endpoint is added without a separate citizen identity and ownership record, it will create an IDOR risk.

Field workers and admins can access any report, image, GPS and events. That is role authorization, not object or jurisdiction-level authorization. It may be acceptable for the demo, but cannot satisfy future least-privilege municipal deployment.

## 6. Citizen report workflow, AI boundary, and verification

Workflow verified in code:

`POST /reports` accepts notes, optional GPS and an optional validated JPEG/PNG/WebP; GPS must be a finite latitude/longitude pair within range and is rounded (4 decimal places; accuracy 1 decimal). The report is saved separately from `hotspots.db` as `pending_verification`. A vision result is serialized into `ai_assessment_snapshot` for newly saved reports, including assessment, risk, evidence, confidence, limitations, model, time, outcome, and error. The public receipt withholds GPS, image path, notes, and snapshot.

The state machine is:

`pending_verification -> verified | dismissed`; `verified -> dismissed | pending_verification`; `dismissed -> pending_verification`.

Only field workers/admins can transition state. The update path does not overwrite the AI snapshot. Each newly recorded submission/transition has report ID, event type, previous/new status, actor type/ID, reason (officer notes), and timestamp. `verified_by` is a shared-token label, not a human identity. A verified report means human review of a citizen report (`human_verified`), not official NMC surveillance.

No code path writes reports into `hotspots.db`; `/hotspots` only queries the synthetic structured database. This preserves `CITIZEN_REPORT != AI_ASSESSMENT != HUMAN_VERIFIED_REPORT != AUTHORITATIVE_NMC` in current behavior.

## 7. Audit-trail and database integrity

The current report code creates `report_events` and additively adds `ai_assessment_snapshot` on `init_reports_db()`. It has no API delete/update route for events, so the application workflow is append-only.

The **on-disk** `data/structured/reports.db` was read using SQLite read-only mode. It contains 16 `citizen_reports`, but has neither `report_events` nor `ai_assessment_snapshot`; its existing columns include `updated_at`, `verified_at`, and `verified_by`. Running the additive migration later will preserve the rows, but it cannot reconstruct historical AI evidence or decision events. Historical verification history is therefore already absent.

`data/structured/hotspots.db` remains a separate database with 992 `hotspots` rows and the synthetic schema documented in `CLAUDE.md`; it contains no report/GPS/AI columns. This boundary is intact.

## 8. GIS, RAG, dashboard, and provenance

The map fetches public `/static/demo_wards.geojson` and public `/hotspots`; it forwards a session token but the hotspot endpoint ignores it. Both sources are clearly labelled synthetic/schematic and contain no citizen reports or coordinates. There is no sensitive GIS API to test, so there is no server-side filtering implementation for future sensitive layers. The current behavior is safe only because the GIS is public demo data.

RAG retrieval (`RAGPipeline.answer`, `HybridRetriever`, vector store, reranker, parent/child layer) receives no user identity or data-classification filter. The current four-document corpus is described as public, so this does not currently expose a classified corpus. A future sensitive document would enter the same corpus without a pre-retrieval authorization boundary. The LLM is not used for authorization today, but the required future chain is not implemented: `identity -> permissions -> retrieval policy -> authorized corpus/filter -> retrieval -> LLM`.

`SourceType` and `VerificationStatus` are consistently used for the primary provenance labels and report-status mapping. `DataClassification` is not connected to provenance or any data access path. The dashboard accurately states that verification does not create a hotspot, but it does not render the full structured AI evidence/limitations even though the list API returns the snapshot.

The dashboard HTML itself is public; that alone is acceptable because its report/event APIs are gated. It is not safe in practice because it stores a staff bearer token in `sessionStorage` and injects report/user text into `innerHTML`.

## 9. Security threat table

| Threat | Current protection/result | Severity / remaining gap |
|---|---|---|
| 1. Community calls protected API | Missing token 401; invalid token 403; no data returned. | Low for current report routes. |
| 2. Community guesses another report ID | No community detail/image/event endpoint exists. | Medium: `VIEW_OWN_REPORTS` is absent; future endpoint needs ownership checks. |
| 3. Community forges admin token | Role text alone fails; exact shared secret succeeds. | High: static bearer token, no expiry/revocation; dashboard XSS can steal it. |
| 4. Community accesses sensitive GIS | No sensitive GIS source/API exists. Demo tiles/hotspots are public. | Medium: no future server filtering boundary. |
| 5. Community accesses sensitive RAG document | Current corpus public. | High for future integration: no role-aware retrieval filtering. |
| 6. Field worker performs admin-only operation | No admin-only operational endpoint exists; existing report actions are intentionally shared. | Medium: `MANAGE_REPORTS`, `MANAGE_USERS`, and sensitive-data permissions are unimplemented. |
| 7. Unauthorized user verifies report | Staff verify dependency requires valid field/admin token. | Low at direct API; High if staff token is stolen through dashboard XSS. |
| 8. Unauthorized user accesses image | API requires staff permission; `/static/uploads` is unavailable. | High workflow gap: dashboard `<img>` cannot attach bearer header, so in-browser review fails. |
| 9. Unauthorized user accesses GPS | GPS withheld from public receipt and exposed only in staff list API. | Medium: all field workers see all GPS; no jurisdiction/object scope. |
| 10. AI becomes official hotspot | No write path from reports to hotspots. | Low; boundary is correctly preserved. |
| 11. Frontend exposes backend-filtered data | Map has only public synthetic data. Dashboard API gating works, but dashboard has stored XSS and no output escaping. | **Critical** for dashboard staff token/data. |
| 12. Legacy token bypasses RBAC | Legacy header goes through the same resolver but maps directly to admin. | High demo-only compatibility credential; no independent audit identity. |

## 10. Findings

### F-01 — Critical — Stored XSS in the staff dashboard

**Evidence:** `static/dashboard.html` builds report cards with `reportsList.innerHTML = reports.map(...)`; it interpolates `user_query`, `ai_visual_assessment`, `admin_notes`, GPS-adjacent content, and events without an escaping helper. Public `POST /reports` accepts citizen-provided `user_query`. The dashboard stores its field-worker/admin bearer token in `sessionStorage`.

**Impact:** A malicious report can execute script/markup when viewed by staff. Script in the same origin can read `sessionStorage`, call report APIs as the staff member, retrieve report images/GPS/events, and change report status. This is an authorization-boundary bypass, not merely a display defect.

**Recommendation:** Render untrusted report and event values with `textContent`/DOM nodes or a vetted sanitizer; remove bearer tokens from JavaScript-accessible storage and adopt safer session/auth design before any non-demo deployment. Add API-to-dashboard XSS regression tests.

### F-02 — High — Dashboard cannot display its protected report images

**Evidence:** The list response supplies `/reports/{id}/image`, but `dashboard.html` uses it directly in `<img src="...">`. The image endpoint requires `Authorization: Bearer`; an image element cannot attach the token stored in `sessionStorage`.

**Impact:** The advertised staff photo-review workflow does not work in the dashboard with either bearer or legacy-header authentication. Manual direct API calls can work, but the dashboard cannot reliably support human image verification.

**Recommendation:** Use a secure authenticated image-delivery design and test it in a real browser; do not weaken the endpoint to make the image public.

### F-03 — High — RBAC/data-classification model is only partially enforced

**Evidence:** `resolve_user()` is defined but unused by `/ask`, `/hotspots`, `/api/hotspots`, UI/map, and health endpoints. `VIEW_OWN_REPORTS`, `VIEW_PUBLIC_GIS`, `VIEW_OPERATIONAL_GIS`, `ASK_PUBLIC`, `ASK_OPERATIONAL`, `MANAGE_REPORTS`, `VIEW_SENSITIVE_DATA`, and `MANAGE_USERS` are not used to protect a route or retrieval/data query. `DataClassification` has no enforcement call site.

**Impact:** The implementation does not provide role-based data access beyond the four report APIs, contrary to ADR 008 and status documents. Future sensitive operational/GIS/RAG data would have no tested enforcement boundary.

**Recommendation:** Treat the present model as a report-API prototype, not complete RBAC. Before sensitive data is introduced, attach identity/permissions to the actual API, GIS, data-query, and retrieval boundaries and test each permission end-to-end.

### F-04 — High — Existing report records lack migrated audit history and AI snapshots

**Evidence:** Read-only inspection found 16 existing reports, no `report_events` table, and no `ai_assessment_snapshot` column. `init_reports_db()` adds the table/column but has no backfill.

**Impact:** Existing reports keep basic state but cannot reconstruct original AI evidence or meaningful state history. A claim that all stored reports have the new governance/audit guarantees is false.

**Recommendation:** Plan and verify an approved migration/backfill strategy before relying on historical reports for governance; label pre-Phase-7D records as lacking historical evidence/audit data. Do not invent missing audit events.

### F-05 — Medium — No citizen identity, ownership model, or `VIEW_OWN_REPORTS` implementation

**Evidence:** Anonymous submissions are recorded with event actor `anonymous`; there is no owner ID, community authentication, report-detail endpoint, or ownership predicate. `VIEW_OWN_REPORTS` exists only in the permission map.

**Impact:** The stated own-report capability is neither available nor provable. Adding it naively based on a guessable report ID would create IDOR.

**Recommendation:** When the feature is required, introduce a privacy-preserving claimant/owner credential or authenticated identity and enforce it at report, image, GPS, AI, and event object boundaries.

### F-06 — Medium — Shared staff tokens do not provide accountable human verification

**Evidence:** All admin tokens produce `reports_admin_token`; all field-worker tokens produce `field_worker_token`. `verified_by` and event `actor_id` record those identifiers.

**Impact:** Audit events show a role-token, not the human who reviewed a report. Token leakage cannot be attributed or selectively revoked.

**Recommendation:** Keep this explicitly demo-only and replace with NMC-managed user identity, token expiry/rotation/revocation, and person-level audit attribution.

### F-07 — Medium — Documentation overstates Phase 7D and regression isolation

**Evidence:** `ADR 008` and `PROGRESS.md` say server-side RBAC is enforced on every endpoint, but most routes do not receive `UserContext`; `PROGRESS.md`, `CHANGELOG.md`, and `TASKS.md` call Phase 7D complete. The working tree differs from the frozen baseline in `hybrid_retriever.py`, `reranker.py`, `query_router.py`, `eval/run_eval.py`, and `eval/golden_dataset.json`.

**Impact:** Stakeholders may believe that full role-aware RAG/GIS enforcement and frozen retrieval/evaluation baseline have been independently verified when neither is true.

**Recommendation:** Correct completion claims after remediation, and record a separate approved baseline for any intended retrieval/evaluator changes.

## 11. Documentation consistency

The requested `PHASE7D_RBAC_CITIZEN_GOVERNANCE_ANALYSIS.md` is not present in the working tree; only `PHASE7_NMC_INTEGRATION_READINESS.md` was available as the Phase 7 planning analysis. ADR 005, ADR 006, ADR 007, ADR 008, `PROGRESS.md`, `CHANGELOG.md`, and `TASKS.md` were reviewed.

ADR 008 accurately describes shared-token authentication as non-production-grade, the lack of document-level retrieval filtering, and lack of per-ward scoping. Its assertions that every API endpoint gets a `UserContext` and that server-side RBAC is enforced on every endpoint are not borne out by `api.py`. `PROGRESS.md`, `CHANGELOG.md`, and `TASKS.md` likewise overstate Phase 7D as complete and role-aware across UI/GIS, despite no role-specific GIS/API behavior and the dashboard security/workflow defects above.

## 12. Test-quality and regression analysis

The dedicated tests do prove useful direct API properties: missing/invalid staff credentials, staff list/image/update access, state transitions, AI snapshot persistence for *new* reports, audit event content, GPS validation, upload validation, and no direct report-to-hotspot mutation. They do not test:

- stored XSS or safe dashboard rendering;
- browser-authenticated dashboard image display;
- `VIEW_OWN_REPORTS`/IDOR with two community principals;
- token expiry/revocation/strength, or per-person attribution;
- any admin-only route (none exists);
- operational/sensitive GIS access;
- role-aware RAG retrieval or classified-corpus exclusion;
- legacy token against every sensitive route; or
- migration/backfill of the existing reports database.

An independent run of `test_rbac.py`, `test_report_verification.py`, `test_reports_api.py`, and `test_hotspots_api.py` could not validate the claimed 457-pass baseline: pytest's `tmp_path` setup was denied write access for both project and temporary `--basetemp` locations, producing 62 setup errors. The 16 `test_hotspots_api.py` tests that do not need `tmp_path` passed. This is an environment/ACL limitation, not evidence that the 62 tests fail; the claimed 457/1 result was not independently reproduced.

Regression comparison against `HEAD` fails the requested frozen-baseline condition. `vectorstore.py` is unchanged, but the other relevant worktree files differ: `hybrid_retriever.py` (+38/-1), `reranker.py` (+16/-2), `query_router.py` (+22/-2), `run_eval.py` (+216/-11), and `golden_dataset.json` (+224/-1). Current SHA-256 values were recorded as:

| File | SHA-256 |
|---|---|
| `src/hybrid_retriever.py` | `18DA46C4F078A96AE41075D5E24AA83C092A02AEAFE16715AA22CCF0916216F4` |
| `src/reranker.py` | `463C08A6B16B385160157FC4826825598F8C738420DA3AB44A0515AFE53D3505` |
| `src/vectorstore.py` | `093CA0D5F315F4CC3B1A869E976B65C36D4F5B0E48BB81BBE66D3FE33458685A` |
| `src/query_router.py` | `2E4FA9883EB51B48151CBD11DB47EC1207E2B7179D4626C96A2AC68D9C034BF8` |
| `eval/run_eval.py` | `0F8609C3CBC0F497101D29BC2C1B8583F2A669A6FEA7E93F2D4742D8455E135C` |
| `eval/golden_dataset.json` | `FB9929DF89B034834364BC405168578855350C3813E8CB4CFB2A7393854849FB` |

The current code changes appear diagnostics/evaluation/router related rather than RBAC changes, but their existence means the Phase 7D audit cannot certify that retrieval and the golden dataset remained frozen. No retrieval optimization was run.

## 13. Recommended fixes and deferrals

**Required before Phase 7D can pass:** resolve F-01; make the dashboard able to safely perform protected image review; align documentation with actual implementation; decide whether Phase 7D is report-governance-only or implement enforced role/data policies at the stated boundaries; and address existing-record migration status.

**Can remain deferred while the system is explicitly demo-only:** OIDC/SAML/LDAP integration, individual municipal identities, jurisdiction scoping, authoritative NMC/GIS data ingestion, and classified RAG filtering. These must become prerequisites before any sensitive government data or production staff workflow is enabled.

## 14. Final conclusion

**FAIL.** The code correctly keeps citizen reports, AI assessments, human verification, and synthetic surveillance separate, and direct report API authorization is present. Nevertheless, stored dashboard XSS can compromise the shared staff credential, dashboard photo review is not functional with its own authentication model, historical governance data is incomplete, and claimed cross-system RBAC/RAG/GIS enforcement is not implemented. The Phase 7D completion claim should not be accepted until these findings are addressed and independently tested.
