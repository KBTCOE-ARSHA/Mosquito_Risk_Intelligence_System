# Phase 7D.1 Security Remediation Report

**Date:** 2026-08-25  
**Verdict:** **SECURITY REMEDIATION PASSED WITH DEFERRED GAPS**

## 1. Findings reproduced

The Phase 7D audit findings were reproduced from the pre-fix source:

- `static/dashboard.html` interpolated citizen description, AI assessment/risk, officer notes, verifier fields, GPS-adjacent values, and audit-event fields into `innerHTML`. A public report could therefore store markup such as `<script>alert(1)</script>` or `<img src=x onerror=alert(1)>` for execution when a staff member opened the dashboard.
- The dashboard persisted the shared staff bearer secret in `sessionStorage`; script execution could read it and impersonate staff through same-origin report APIs.
- The dashboard passed `/reports/{id}/image` directly to `<img src>`, but the protected endpoint requires an `Authorization` header that an image element cannot provide.

## 2. Critical fixes and exact files changed

| File | Change |
|---|---|
| `static/dashboard.html` | Escaped all dynamic report and audit-event content, removed inline action handlers, retained credentials only in page memory, and fetches protected images with an authorization header into revocable blob URLs. |
| `static/app.js` | Stopped forwarding a stored staff token when posting a public citizen report. |
| `static/map.html` | Stopped forwarding a stored staff token to the public synthetic hotspot endpoint. |
| `tests/test_dashboard_security.py` | Added renderer XSS and authorized blob-image loading regressions. |
| `tests/test_rbac.py` | Expanded protected-image tests to verify no/invalid/community/field/admin access and image response bytes. |
| `PROGRESS.md`, `CHANGELOG.md`, `TASKS.md` | Corrected Phase 7D/7D.1 status and recorded deferred architecture. |

No retrieval, router, evaluator, golden dataset, database, or hotspot files were modified by this phase.

## 3. XSS root cause and fix

**Root cause:** untrusted stored content reached browser HTML and JavaScript attribute contexts through dashboard template interpolation and inline `onclick`/`onerror` patterns.

**Fix:** `renderReportCard()` and `renderAuditEvents()` now pass every dynamic value through `escapeHtml()`. Status actions use delegated button `data-*` attributes rather than inline JavaScript. Informational/error notices use `textContent`. `tests/test_dashboard_security.py` executes the real renderer functions with script, image-event-handler, SVG-event-handler, textarea-breakout, and audit-event payloads, proving they render as text rather than executable HTML.

`static/app.js` and `static/map.html` were also reviewed. Their relevant user content is escaped before HTML insertion, and Phase 7D.1 removed the unnecessary staff-token reads from those public flows.

## 4. Image authorization root cause and fix

**Root cause:** browser image elements cannot attach the dashboard's bearer token, so direct image URLs returned 401 even for authorized staff.

**Fix:** `loadProtectedImage()` validates the server-generated report-image path, requests it with `fetch(..., { headers: getAuthHeaders(), cache: "no-store" })`, converts the authorized response to an object URL, and assigns that temporary blob URL to the image element. Object URLs are revoked before rerender/logout. The bearer token is never included in a URL, referrer, DOM image source, or public resource.

The API itself remains protected: no token -> 401; invalid or community token -> 403; field worker/admin -> JPEG bytes with `nosniff`. The new dashboard test executes the actual loader with a mocked browser boundary and verifies the authorization header, endpoint, and blob URL behavior.

## 5. Token security, legacy compatibility, and IDOR status

The implementation remains **demo-only** shared-token authentication. Tokens are environment-configured, static, compare in constant time, do not expire, cannot be individually revoked, and identify a role token rather than a person. The dashboard no longer persists them in web storage; they live only in the open dashboard page after manual entry. No frontend sends the legacy `X-Reports-Admin-Token`; the compatibility header is still resolved server-side as admin and does not bypass the same permission resolver.

There is still no community identity, report owner identifier, or own-report read endpoint. `VIEW_OWN_REPORTS` is therefore not implementable safely in the current model and no fake ownership mechanism was added. Field workers retain all-report access by the explicit current demo role policy; jurisdiction/object-level scoping is deferred.

## 6. Historical reports, data boundaries, GIS, and RAG

New reports preserve structured AI snapshots and new events preserve state-transition history. The 16 pre-existing reports have no recoverable historical event or AI-snapshot data; this phase did not fabricate either. No reports or hotspot data were rewritten.

The citizen-report / human-verification / synthetic-hotspot separation remains intact: report code never writes to `hotspots.db`, and hotspots remain synthetic demo surveillance.

GIS is public synthetic demo data only. RAG currently uses only the public corpus. Neither has a sensitive-data authorization boundary yet. Future sensitive data must pass through `identity -> authorization -> permitted GIS/retrieval corpus -> UI/LLM`, never post-retrieval LLM redaction.

## 7. Testing and integrity results

- `tests/test_dashboard_security.py`: **4 passed**.
- `python tests/test_ui_smoke.py`: **41 passed**.
- `tests/test_rbac.py`: **19 passed**.
- `tests/test_reports_api.py tests/test_report_verification.py tests/test_provenance.py tests/test_dashboard_security.py`: **61 passed**.
- Full suite, `python -m pytest tests/ -q -p no:cacheprovider`: **461 passed, 1 skipped, 0 failed** (two third-party deprecation warnings).

Database checksums before and after were identical:

| Database | SHA-256 |
|---|---|
| `data/structured/reports.db` | `B2B6DAE197D11F2E05C6E32000E2A66A4687F94338C3123AA305C125760240BE` |
| `data/structured/hotspots.db` | `AF1D6E5044B46A71B9B34DC14E1FC177EADEB9A05015E645AD147991CD0A21E3` |

The historical read-only inventory remains 16 citizen reports and 992 synthetic hotspot records. The report database still has no historical `report_events` table/snapshot data until the normal additive runtime migration is invoked; this remediation did not alter it.

## 8. Retrieval integrity and deferred work

No Phase 7D.1 edit touched `src/hybrid_retriever.py`, `src/reranker.py`, `src/vectorstore.py`, `src/query_router.py`, `eval/run_eval.py`, or `eval/golden_dataset.json`.

Their existing working-tree differences were investigated before remediation: they add retrieval diagnostics, evaluator/runtime metadata and scoring changes, golden multilingual/structured cases, and plural index routing. They are pre-existing project work, not Phase 7D.1 changes; they remain uncommitted and the historical retrieval baseline cannot be called cleanly frozen against `HEAD` until separately reconciled. No retrieval optimization or evaluation change was made here.

Remaining deferred risks are production IAM, individual verifier attribution, ownership/IDOR enforcement, jurisdiction scopes, sensitive GIS filtering, classified RAG retrieval policy, and non-fabricated handling of legacy reports without original AI/audit records.

## 9. Final verdict

**SECURITY REMEDIATION PASSED WITH DEFERRED GAPS.** The two critical findings are fixed and regression-tested: stored report/event content no longer becomes executable dashboard HTML, and authorized photo review now works without making images public or leaking tokens in URLs. Direct report authorization, the synthetic hotspot boundary, and databases remain intact. The deferred identity, ownership, RAG, and GIS work remains explicitly out of scope and must precede sensitive government-data deployment.
