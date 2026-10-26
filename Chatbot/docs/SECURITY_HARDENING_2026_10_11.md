# Reproduced security hardening — 2026-10-11

Scope: current TASKS.md §18 item 7. No deployment, commits, architecture change,
new identity protocol, or new hotspot API adapter.

## Source inspection

| Surface | Implementing source and evidence |
| --- | --- |
| Application logs | `main.write_log`, all `capability_handlers` callers, `request_timing`, API errors/readiness, `vision`, `reports`; also auth/access/policy/orchestrator/retrieval logging and DB/CLI diagnostics |
| Uploads | `api._read_validated_photo`, `create_citizen_report`, `reports.validate_image_bytes`, `save_report`, `vision._prepare_image_base64` |
| Inputs | API request models, Form/Query/path parameters and identity dependencies; report/operation domain validation; `rate_limit` |
| Expensive work | `llm.generate`, vision HTTP call, retry budget in `capability_handlers`, request timing budget, API threadpool boundaries, vector/retrieval initialization, `hotspot_provider` |
| Context/session | `auth`, `identity_provider`, `conversation_context`, `/ask`, `/auth/session`, `static/app.js`, inline dashboard script; existing Python and browser security tests |

## Confirmed paths and minimum fixes

1. Pipeline handlers passed questions, normalized questions, complete model prompts,
   raw model answers and formatted answers into JSONL logging. Authorized RAG
   prompts therefore persisted protected evidence, and questions could persist
   precise chat coordinates or pasted secrets. The common writer now allows only
   operational fields (route, status-like flags, timing, token/cost/retrieval metrics).
   It keeps UUID request correlation; arbitrary client IDs are omitted.
2. Timing and API error logs accepted arbitrary client request IDs, allowing private
   text to bypass otherwise content-free traces. Logged IDs now accept UUIDs only.
   Normal custom IDs remain supported in API responses, within the new size bound.
3. Vision failures logged upstream response bodies, exception text and configured
   URLs; generic vision/report exceptions also entered persisted AI snapshots.
   Text-model error results included upstream bodies, URLs or exception text.
   Narrow boundary changes retain HTTP status/error category/type, not content.
   A separate failing test reproduced credential-bearing URLs in pipeline startup
   output; the unavailable warning now omits the URL.
4. `save_report` validated/decoded images but wrote original upload bytes. A synthetic
   JPEG with owner, orientation and GPS EXIF retained these tags on disk. The existing
   worker path now applies EXIF orientation and re-encodes a fresh pixel image before
   vision assessment and persistence. JPEG, PNG and WebP persisted-artifact tests
   verify absence of EXIF; transparency and explicit submitted report GPS survive.
   Processed output also remains within the existing 5 MiB storage limit.
5. Chat question, language and request ID had no upper bounds. They now allow 4,000,
   16 and 128 characters respectively. Report notes already had a 2,000-character
   domain bound; applying it to Form validation rejects invalid notes before photo
   decode. Report language receives the same small outer bound.
6. Upload byte validation ran after multipart parsing/spooling; there was no total
   body bound, and JSON ignored extras could likewise be arbitrarily large. A small
   ASGI boundary now checks actual bytes before parsing: 6 MiB for report submission
   (5 MiB image plus framing), 64 KiB for other POST/PUT/PATCH bodies. Both declared
   and chunked/understated lengths are covered. Oversized requests return 413.
   Existing public rate limiting remains outside this boundary and runs first.

## Already-safe behavior left in place

- Upload filename/extension/MIME agreement, 5 MiB compressed-byte limit, Pillow
  verify/load, decompression warning/error rejection, server-generated names,
  protected image authorization and database/image rollback. The existing Pillow
  pixel threshold remains unchanged; warning and error paths are tested with a
  deliberately lowered threshold without allocating a real bomb.
- Report notes/language validation, finite WGS84 values and accuracy bounds;
  finite chat GPS and 0–50 km radius contract, bounded conversation ID, pagination,
  staff workflow reasons and parameterized identifiers/queries. No new quotas.
- Text requests have a finite inactivity timeout (50-second default), vision has
  its finite timeout, and failed model calls do not trigger the form retry. The
  existing remaining inference budget and single retry policy remain intact.
  Provider errors fail closed; `HTTPHotspotProvider` makes no HTTP calls at all.
- API image decode, report transaction/vision work and chat pipeline stay in the
  worker pool. No new global semaphore or cancellation-triggered replacement work.
- Conversation store retains at most 256 entries and four compact hints each,
  15-minute idle TTL capped by verified session expiry, HMAC binding to identity,
  credential, role, scope and session, and authentication before access. It stores
  no transcript, answers, raw credentials, GPS, RAG chunks or hotspot records.
- Browser explicit logout/role/credential changes and auth failures clear protected
  state; request epochs suppress stale responses. New chat drops the server ID.
  Backend revocation/expiry and role/scope changes cannot reuse another binding.
- Access/policy logging records decision metadata rather than protected chunks.
  Staff CLI token display is intentional provisioning output, not request logging.
  Report/audit persistence is intentional workflow evidence, separate from chat logs.

## Verification

- Initial executable reproduction: **15 failed, 1 passed** before implementation.
  Separate startup URL reproduction: **1 failed** before its omission fix.
- First focused post-fix run: **37 passed** (new tests, vision, conversation).
- Expanded non-HTTP matrix: **234 passed, 1 deselected**; the deselected parent
  session HTTP case was subsequently included in the affected HTTP-capable matrix.
- Affected reports/uploads/async/rate-limit HTTP suites: **34 passed** outside sandbox.
- Final security/scope/staff/report-review/promotion/jurisdiction/latency matrix:
  **184 passed**, including all **24** tests in `test_security_hardening.py`.
- Existing full headless Chrome/Playwright suite: **10 passed (5.4m)**.
- Final parent/local authentication and evidence-verification matrix: **49 passed**,
  including the previously excluded parent-session HTTP case.
- `python -m compileall -q src scripts tests eval` and `git diff --check`: passed.
  No JavaScript changed.

Completed pytest matrices (run with `-q` and separate workspace-local `--basetemp`):

- 234: security_hardening, conversation_context, location_chat, domain_boundary,
  application_help, hotspot_provider, pipeline_routes, multilingual, access_policy,
  vision_assessment, identity_provider, auth_provider_boundary (all filenames have
  `tests/test_` prefix and `.py` suffix). Excluded only
  `parent_staff_session_works_without_local_provisioning` in this sandbox run.
- 34: reports_api, report_async, rate_limiting.
- 184: security_hardening, scope_authorization, staff_identity, report_verification,
  report_human_review, candidate_promotion, operational_jurisdiction_snapshot,
  latency_model. This final matrix ran outside sandbox and included the later
  startup-output and HTTP-bounds regressions. Counts overlap across matrices.
- 49: identity_provider, auth_provider_boundary, answer_verification,
  structured_engine_verification, safe_general_fallback; no exclusions.

Browser invocation used `node node_modules/@playwright/test/cli.js test`, explicit
`ARSHA_TEST_PYTHON`, and workspace test dependency paths in `PYTHONPATH`.

Runtime: Python 3.13.2. The installed FastAPI lacked Starlette. Restored Starlette
1.7.0 and its dependencies only under ignored `.test-deps/security`, then added that
directory to the test process import path. No global dependency changes or tracked
requirements edits. Sandbox HTTP runs stalled; outside-sandbox affected HTTP tests
passed. A sandbox PyTorch preload diagnostic exited with native code 3221225477.
Full offline attempts with/without preloading did not complete; they were stopped
during initialization/collection without a full-suite result. An intermediate
expanded affected run reached over two-thirds with no reported failures before
its 90-second diagnostic cutoff; the remaining matrix subsequently passed in
83.12 seconds. These incomplete attempts are not counted as successful runs or
classified as application security defects.

## Remaining limits

These fixes affect **new writes/uploads only**. Existing log files and images have
not been deleted or migrated. Deployment/proxy access logs and third-party HTTP
debug logging are not configured by this patch; clients must still never send
credentials in URLs. Request limits apply after the server accepts HTTP framing;
they are not transport-level connection/header/slow-client limits.
Operator-invoked evaluation/retrieval scripts intentionally print or export their
selected questions/evidence; those artifacts are not made public-safe by this
application-log change. Framework upload spooling may temporarily hold original
bytes until the upload is closed; final application image artifacts are sanitized.

Requests' finite timeout is an inactivity limit, not a hard wall-clock deadline
against a continuously trickling upstream response. Running worker work is not
forcibly terminated when a browser aborts. No such resource-holding exploit was
executably reproduced here, so no new worker architecture/timeout mechanism was
introduced. Embedding/reranking and trusted future parent adapters have no new
hard deadline; a real adapter needs its actual contract and tests.

Conversation state remains process-local. Logout/new chat abandon IDs rather than
revoking credentials or eagerly deleting hints; unused entries expire or evict.
An unchanged still-valid credential can deliberately reuse its own old ID until
expiry. Anonymous IDs are public possession handles. Unannounced parent role/scope
changes are rechecked on requests; this is not a push-revocation browser service.
No production security certification is claimed.
