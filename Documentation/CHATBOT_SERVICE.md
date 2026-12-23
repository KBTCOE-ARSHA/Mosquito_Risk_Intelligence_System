# Optional Chatbot service integration

Implementation snapshot: 26 October 2026, Asia/Calcutta. This supersedes the earlier direct Vite-to-Chatbot routing in the same day's integration notes. No deployment was performed.

## Local dashboard with Ubuntu storage — 27 October 2026

For the current development setup, keep Ubuntu as the persistent LunchBox/storage service and run React and Chatbot on Windows. Set these server-only values in the existing `frontend/.env.local`, preserving map settings:

```dotenv
STORAGE_API_TARGET=http://127.0.0.1:8091
CHATBOT_LOCAL_TARGET=http://127.0.0.1:8000
```

Start the private storage tunnel in a separate terminal:

```powershell
ssh -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L 8091:127.0.0.1:8091 kbt-server
```

Keep the existing Chatbot running on 8000 (see its README); start `npm run dev` from `frontend/`. Vite restarts when its environment file changes; otherwise restart it manually. `/api/*` still reaches Ubuntu storage with `/api` removed. Legacy Chatbot paths go directly to the configured local Chatbot origin without rewriting. Assistant polling uses `/health/live` and checks `status: alive`, so it remains independent of the storage tunnel. Staff authentication and storage operator credentials remain separate. Enter the existing operator token in LunchBox; never add it to frontend environment settings.

This override applies only to Vite dev/preview. Leave `CHATBOT_LOCAL_TARGET` empty to retain the main-backend adapter described below. There is no automatic fallback or server deployment. `/api/chatbot/status` remains a main-backend adapter endpoint and is not used by the local Assistant. The obsolete `CHATBOT_API_TARGET` remains ignored.

Verify `http://localhost:5173/ui`, `/health/live`, and `/api/health` separately. A closed storage tunnel affects LunchBox/private evidence but does not prevent local Assistant use. An unavailable Chatbot retains the existing retry/navigation behavior. No local PostgreSQL copy, production database migration, dataset import or model training is needed for this split setup.

### Deferred work flags

- **Combined deployment:** deploy/configure the main-backend adapter and private service networking before removing the local override. Container/remote loopback addresses refer to that runtime, not the Windows machine. Review Caddy routing independently.
- **Startup reliability:** the tunnel, Chatbot/Ollama and Vite currently have separate lifetimes; supervised startup and monitoring remain future work.
- **Aerial AI:** Ubuntu is the intended compute/storage host, but an operational aerial inference service and reviewed model release are not established by this connection fix. Preserve dataset approval/training restrictions.
- **Private aerial workflow:** migration/import and persistence validation remain separate gates; a healthy storage endpoint does not establish those routes are ready.
- **Product/data integration:** Overview demo records, separate staff identities, case synchronization and model-answer quality remain tracked limitations.

## Request flow and configuration (backend-adapter mode)

React → Vite dev/preview → main storage/application backend → Chatbot. The main backend adapter is [chatbot_gateway.py](../backend/chatbot_gateway.py), included by [app.py](../backend/app.py). It does not contact Chatbot at startup and does not participate in storage `/health`.

- Frontend server setting: `STORAGE_API_TARGET=http://127.0.0.1:8091` in `frontend/.env.local`; restart Vite after changes.
- Main backend setting: `CHATBOT_BASE_URL=http://127.0.0.1:8000` in its process/container environment; restart that backend after changes. Use an HTTP(S) origin without credentials or a path. `CHATBOT_API_TARGET` in the frontend is obsolete and ignored.
- `/api/*` goes to the main backend with `/api` stripped. Existing Chatbot paths (`/ui`, `/dashboard`, `/static/*`, `/ask`, `/auth/*`, `/reports*`, `/hotspot-candidates*`, `/operational/*`, `/public/*`, `/hotspots`, `/health*`) go to main backend `/chatbot` plus their original path.
- The backend forwards only allowlisted Chatbot paths to its fixed upstream. `/api/chatbot/status` checks Chatbot `/health/live`, which does not initialize models. This is process availability, not proof of retrieval/model readiness.

Run Chatbot using [its local setup](../Chatbot/README.md). To exercise the complete chain locally, run the updated main backend with its normal private storage environment (`EVIDENCE_ROOT`, `OPERATOR_TOKEN`, `DATABASE_URL`), install its locked requirements, set `CHATBOT_BASE_URL` as needed, then from `backend/` run `python -m uvicorn app:app --host 127.0.0.1 --port 8091`. Do not simultaneously bind that port with the Ubuntu SSH tunnel; use a different local backend port and update `STORAGE_API_TARGET` if retaining the tunnel. Starting the backend does not run migrations or import data. Retain normal private database/evidence configuration; no Chatbot database access is added to storage.

The already deployed Ubuntu pilot has not received this adapter. If Vite points at that older server, Chatbot requests may return 404 and the frontend will show unavailable, even if a Chatbot is running on your Windows machine. A backend running on Ubuntu must reach Chatbot from Ubuntu; `127.0.0.1` refers to the backend's own host/container. Docker configuration includes the optional setting but does not create a shared network or deploy Chatbot.

## Failure containment

Assistant `/assistant` is native React chat as of 29 October; its failure behavior is described below. Staff review `/staff-review` embeds only the standalone staff console, after an HTML availability check. Its initial request times out after seven seconds; while open, `/health/live` is checked every 15 seconds (directly in local mode or through the adapter). A failed staff check removes its iframe and in-memory session; retry opens a new session. Navigation aborts pending checks and clears timers. Earlier dated citizen-iframe repairs below describe the retained standalone client.

The adapter permits at most four concurrent upstream requests per backend worker and rejects excess requests immediately. Connection timeout is two seconds; UI/liveness calls have a four-second total deadline, other calls a 65-second total deadline. Slow calls use asynchronous I/O and do not hold a database connection or run on the storage endpoint thread pool. Uploads have a ten-second deadline and 16 MiB body limit; responses have a 20 MiB limit.

Three upstream transport/5xx failures open a circuit for 20 seconds. Requests then fail immediately; after cooldown one probe is allowed, and success restores service. There are no automatic retries of writes. Failed/overloaded calls produce a bounded 503 response without upstream URLs or tracebacks. Caller-specific 401/403/404 responses remain intact. HTTP redirects are not followed.

This contains dependency failures; it does not make a shared host immune to resource exhaustion. Model/container CPU and memory limits, production routing, logging/monitoring and host capacity remain deployment work. Storage, maps, LunchBox and aerial cases do not call Chatbot as part of their workflows or startup. Features that depend on the main backend will still be unavailable if that backend itself fails.

## Identity and data boundaries

Only the current request's explicit authorization/legacy staff header is forwarded. The adapter adds no operator token, service-wide staff identity or role conversion. It does not forward browser cookies or retain upstream cookies across callers. Chatbot continues to authorize every protected action using its own staff identity. Responses are not cached; evidence/provenance on successful and caller-error responses is retained.

Staff review handles Chatbot citizen reports and candidates, not aerial field cases. Shared application accounts and synchronization remain unimplemented. The Chatbot's standalone UI, SQLite stores, retrieval index and model runtime remain independent.

## Native Assistant page — 29 October 2026

`frontend/src/pages/AssistantPage.tsx` owns the `/assistant` conversation UI; `frontend/src/assistant/chat.ts` validates API replies and saved tab history. There is no citizen iframe or dependency on fetching `/ui` to initialize native chat. Staff review is now in `frontend/src/pages/StaffReviewPage.tsx`, retaining its separate authorization and iframe checks.

- Text questions use `POST /ask` with `question` (up to 4,000 characters), automatic language, a request UUID and the selected conversation's opaque server ID when available. Requests include no staff/operator credential. New chat starts without the previous context ID. Enter sends, Shift+Enter inserts a newline, and composition Enter is ignored.
- Public chat history and selected conversation are saved in tab `sessionStorage` under `arsha_frontend_chats_v1`. Up to 20 chats are retained; Clear all chats removes that tab's native history. Storage failure leaves chat usable in memory with a warning. Older standalone local history is neither imported nor deleted. Closing the tab normally ends this history; the browser's session-restore behavior may retain it.
- `/health/live` checks process availability at initialization and every 15 seconds with a seven-second timeout. It does not establish model/retrieval readiness. Failure shows a reconnect action and keeps messages/composer visible. A timed-out health check requires manual retry; other failures continue polling.
- Replies have a 70-second browser deadline, beyond the adapter's 65-second deadline. Stop, switching chats, New chat and unmount abort the browser request; late responses cannot populate a different conversation. Aborting a browser request does not guarantee that server inference stops. Reload never automatically resends a question; an interrupted reply has explicit retry. Retries reuse the displayed question without adding a duplicate user message.
- External JSON is received as `unknown` and validated. Answers render through React text nodes; model HTML is never injected. Public document labels/pages appear in expandable Sources; internal path/chunk labels are omitted. Synthetic provenance retains a visible demo disclosure, and `conversation_reset` explicitly asks the user to restate expired context. No UI change extends the server's 15-minute/process-local context lifetime.
- This page is public text chat. Citizen reporting, uploads, voice and staff authentication remain available through standalone `/ui` and `/dashboard`; chat itself does not submit reports. Model/retrieval correctness and shared operational identity remain separate work. No runtime, dependency, database, training or deployment change is implied.

Executed on 29 October 2026 from `frontend/`: `npm run typecheck`, `npm run lint` and `npm run build` passed; `npm test` passed all **55** normal tests, including eight native-page cases and nine standalone-client regression cases. Desktop (1440px), mobile (390px) and a short mobile viewport (390×667) were inspected. Checks cover send/empty/IME, history and selected-context reload, New chat/cancellation, service loss/polling, timeouts/retry, invalid replies, safe formatting, provenance/context disclosures, blocked storage, staff fallback and continued navigation. Standalone-client browser tests now use an isolated iframe harness, retaining coverage of that client's history/report controls without coupling the native page to its DOM.

`npm run test:routing` passed all four dev/preview × adapter/local subtests (five reported including parent). The initial sandbox run could not connect to local sockets (`EACCES`); the passing run used approved access to isolated localhost stub servers. After simplifying the extracted staff component, typecheck/lint/build passed again and `npm test -- tests/assistant.spec.ts` passed all eight focused cases. That follow-up initially stalled during sandbox server startup and was stopped; its passing run used approved localhost access. `git diff --check` passed with existing line-ending notices. Local documentation paths were checked. No live Chatbot/model, real report submission, backend persistence, deployment, migration or training was exercised for this page change; browser APIs are mocked and HTTP routing uses stubs. Earlier validation records below remain historical.

## Deployment scope

The incoming [ARSHA Caddy stack](../deploy/DEPLOYMENT.md) still routes directly to Chatbot and has no private storage upstream. It does not implement this combined architecture. A reviewed deployment must route application APIs and legacy Chatbot paths to the main backend adapter, while keeping Chatbot internal. Do not expose the Ubuntu pilot to make the existing Caddy file appear connected. No deployment, migration, import or production resource change was run here.

## Validation

From `frontend/`: `npm run typecheck`, `npm run lint`, `npm run build`, `npm test`, then `npm run test:routing`. The routing test uses real HTTP through Vite dev/preview to a local main-backend stub; it verifies rewrites, query strings, methods and caller authorization. Browser tests exercise service refusal, 503 responses, hanging requests, retry, service loss after connection, continued navigation and desktop/mobile layouts.

With locked backend dependencies installed, from the repository root: `python -m unittest discover -s backend/tests -v`. Tests exercise adapter transport/auth/provenance, circuit recovery, overload/timeouts, upstream errors and actual main-app routes with a stub database. They do not validate real persistence, shared login, model quality or production resource isolation.

Executed on 26 October 2026: frontend typecheck/lint/build passed; all 38 normal Playwright tests passed; dev and preview HTTP routing checks passed; all six Python adapter tests passed. Desktop/mobile unavailable screenshots were inspected. The Python tests used local Python 3.14 with the existing `tmp/aerial-backend-deps` path plus installed HTTP client dependencies; the Python 3.12 backend container was not built or deployed. Normal backend testing in a clean environment requires `backend/requirements.lock.txt`. The real-HTTP test uses a local stub server; main-app database calls are stubbed. No live Chatbot, model, PostGIS persistence, migration or deployment was tested.


### Executed local validation — 27 October 2026

- `npm run typecheck`, `npm run lint`, `npm run build`: passed. Lint rerun after final test edits passed.
- `npm test`: 38 passed. After extending the liveness test to check healthy polling before service loss, `npm test -- tests/assistant.spec.ts`: all 5 passed.
- `npm run test:routing`: all four dev/preview × adapter/local subtests passed (5 reported including parent). Initial sandbox attempts could not reach local sockets; passing HTTP/browser checks ran outside that restriction.
- `git diff --check`: passed (existing line-ending notices only).
- Live read-only checks: Ubuntu storage health passed over SSH and through dashboard `/api/health`; local `/ui`, `/dashboard`, `/health/live` returned 200. Assistant stayed embedded after real 15-second polling; desktop/mobile inspected with no outer-page horizontal overflow.
- The Chatbot and Ollama processes were stopped when checked during this work and were restarted with existing configuration. Final `/health/ready` returned 200 with retrieval connected and Ollama available. A model-identity question through dashboard `/ask` returned 200 and an answer; broad generated-answer quality was not evaluated.
- A temporary adaptation of `tools/check-lunchbox-live.mjs` reused the running dashboard/tunnel: actual campus inventory, absence of field observations, labelled retained simulations, desktop/mobile layout and disconnect passed. Credential stayed in process memory; no records were created. No deployment, migration, dataset import, training or dependency changes were performed.

Current services were started as background processes; they are not installed as supervised startup services. After a reboot, follow the local setup above and the Chatbot README; also start `ollama serve` if Ollama is not already running. Do not start duplicate listeners/tunnels on occupied ports.

## Chat interaction repair — 27 October 2026

Restoring a saved assistant message called `demoDataNote` before `SYNTHETIC_DEMO_PROVENANCE` was initialized. That exception interrupted startup before Send/Enter handlers were attached. Native form submission then navigated the iframe to a dashboard fallback, producing the repeated embedded workspace reported by the user. Reproduced in an isolated Chrome profile on the running local app.

Client constants and handlers now initialize before history restoration, with an early submit navigation guard. New Chat/history selection invalidates and aborts pending work; request timers retain their own controller so an old timer cannot abort a new chat. Clear starts a new conversation with no inherited server context while retaining prior history. Enter submits once, Shift+Enter inserts a newline, and IME composition Enter is left to the input method. Mobile CSS no longer hides Clear or dedicated report controls. The script/style cache versions changed. The parent rejects React root HTML during availability checks and iframe navigation; iframe form permission remains required for the JavaScript submit event.

Fresh checks: `npm run typecheck`, `npm run lint`, `npm run build`, all **43** `npm test` cases, and all four dev/preview × adapter/local `npm run test:routing` subtests passed. New browser checks serve the real Chatbot HTML/JS/CSS with intercepted APIs and cover desktop/mobile Send, saved-history reload, Enter/Shift+Enter, context reset, pending cancellation, empty input, IME, service error/retry and React fallback rejection. Desktop/mobile screenshots were inspected. `tmp/ci-chatbot-minimal/Scripts/python.exe -m pytest tests/test_ui_sanitization.py tests/test_voice_error_ux.py -q` from `Chatbot/` (using the corresponding relative executable path) passed **30** checks. Broader Python client/report collection was blocked by missing `requests` and `fastapi` in that environment; no dependencies were changed.

A live isolated Chrome check at `http://localhost:5174/assistant` restored saved answers and sent a model-identity question: `/ask` returned 200, the answer rendered, no page errors occurred, and only the parent plus `/ui` frame remained. This checks the reported interaction path, not general answer quality or operational report persistence. Existing user history was not deleted; no deployment or database change was performed. Reload the Assistant page to load the updated client.

## Refresh and context follow-up — 27 October 2026

**23 December branch reconciliation:** This section is a historical record of the older standalone client. The reconciled standalone `Chatbot/` runtime uses `dev` at `a23b241`, which restores sanitized visible history but does not persist server conversation IDs, keeps in-flight replies with their originating conversations, and never auto-resubmits a pending request after reload. The native React Assistant remains unchanged. See [the current Chatbot conversation contract](../Chatbot/docs/CONVERSATION_CONTEXT.md).

The initial repair above fixed the startup exception but did not establish conversation continuity: serialized public history dropped `serverConversationId`, and reload always selected the newest chat rather than the currently selected one. The user explicitly requested resuming the current chat with context. The follow-up preserves the public server ID with sanitized citizen history and the selected chat ID in tab session storage. Staff conversations and IDs remain memory-only. Existing 15-minute server expiry, restart resets and authorization boundaries are unchanged; the UI discloses missing/expired context. Older saved transcripts cannot recover an ID that was never stored and require the topic to be restated once.

Send is disabled for empty/whitespace input and during startup; direct form submission is also guarded. Interrupted requests are recorded before sending and shown after reload, with an explicit retry for chat. Reports are not automatically retried because a missing receipt does not prove the server rejected the report. The history drawer now scrolls without its footer blocking older chats. Vite recognizes query strings at Chatbot route boundaries, including `/ui?`, which previously returned the React app.

The exact unrelated advice from the user's screenshot was reproduced from live `POST /ask` for `Hello Arsha`: the addressed greeting had fallen through to RAG. The narrow greeting classifier now accepts the assistant's trailing name while substantive health questions retain their normal route. The subsequent live check returned `CONVERSATIONAL` and a greeting. The empty-send action made no request, availability polling remained healthy, and an NMC mosquito-control question followed by refresh and `Does that include fogging?` retained the same server ID with `context_used:true` and `conversation_reset:false`. This verifies context transport/resolution, not general answer accuracy.

Fresh validation for this follow-up:

- From `frontend/`, `npm test`: **52 passed** in the shared working tree, including 9 real-static-client interaction cases. `npm run typecheck`, `npm run lint`, `npm run build`: passed. `npm run test:routing`: all four dev/preview × adapter/local cases passed, including query-bearing Chatbot paths.
- From `Chatbot/`, `python -m pytest tests/test_conversation_recovery.py tests/test_conversation_context.py tests/test_ui_sanitization.py tests/test_ui_client_polish.py tests/test_chat_report_separation.py tests/test_voice_error_ux.py -q`: **97 passed**. Used the installed Python 3.14 runtime with the repo-pinned pytest 8.4.2 installed only under ignored `tmp/chatbot-test-deps`; a temporary test-only import shim selected this repository's `tests` directory instead of an unrelated installed `tests` package. Existing LangChain deprecation warning remains.
- Standalone browser checks: `node ../frontend/node_modules/@playwright/test/cli.js test --config playwright.config.js` from `Chatbot/`: **10 passed**, with `NODE_PATH` pointing to frontend dependencies and `ARSHA_TEST_PYTHON` to the installed Python runtime. The same temporary Python test paths were used. The harness creates isolated temporary databases and replaces inference. The ordinary module npm command resolved an unrelated global CLI in this machine's incomplete module npm installation; no npm dependency upgrade was made.
- Desktop/mobile output inspected; `git diff --check` passed. The live check used a fresh Chrome profile and did not delete the user's history.

At investigation time, ports 5174 and 8000 had no listeners. The local dashboard on 5174 and Chatbot on 8000 were restarted with the existing configuration, and the Chatbot process was restarted again to activate the Python greeting change. They remain background development processes, not supervised services. No production deployment, schema migration or model/data rebuild was part of this repair.
