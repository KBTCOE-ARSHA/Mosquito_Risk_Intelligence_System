# Deployment investigation archive

**Updated 13 December 2026.** This file preserves the initial findings, investigation plan and follow-up observations in chronological order. Line numbers and open issues refer to the versions tested. Use the [current checklist](../TASKS.md), [test results](../TEST_RESULTS.md) and [runbook](DEPLOYMENT_RUNBOOK.md) for decisions today.

The original refresh, report replay, generation validation and timing failures have local regression coverage. Shared-network and inference limits have been implemented. Target capacity, proxy behavior and production dependencies remain unverified. No evidence establishes the original college incident’s cause.

- [Initial audit](#initial-audit)
- [Original fix plan](#original-fix-plan)
- [Follow-up audit before the later fixes](#follow-up-audit)

## College incident clarification · 13 December 2026

The operator reported one active user during the incident and a stopped server at follow-up. The supplied public UI was `https://images-nice-concord-tender.trycloudflare.com/ui`. The follow-up browser service could not access that address and returned no HTTP status. No public chat requests or concurrent traffic were sent.

Prioritize a single-user replay on the active tunnel. Check UI and asset loading, readiness, the first question after startup, a repeated question after refresh and the matching request timings. If one question fails, record whether a POST appeared, the returned status, elapsed time and X-Request-ID. Avoid recording message bodies and credentials. The [local concurrency results](../TEST_RESULTS.md) describe a separate capacity exercise. There is no evidence of competing users, a 429 or an inference capacity rejection during this incident.

## Initial audit

12 December 2026 · Chatbot only · **NOT READY FOR DEPLOYMENT**

## Historical decision

A returning citizen can load the page and lose the ability to send. Chrome stopped at static/app.js:1723 when replaying saved history, before registration of Enter or form handlers. A working backend cannot compensate for that. Independent failures included invisible successful messages, a disabled composer after a partial response, loss on conversation change and readiness returning 200 without a pipeline. A controlled malformed backend result yielded HTTP 500 while ask timing reported 200. The [original fix plan](#original-fix-plan) gives exact source references, priorities and regression gates. Follow the [runbook](DEPLOYMENT_RUNBOOK.md) in isolated staging only.

**Confirmed defects** comprise four P0 (D00–03), five P1 (D04–07, D17), one P2 (D14) and zero P3. Nine are reproduced defects and D05 is a confirmed code-level defect. Other plan entries are configuration-dependent risks (D08, D10, D11, D13, D15) or infrastructure-dependent risks (D09, D12, D16). A risk can have a reproduced trigger while still depending on deployment choices. Test observations marked correct below are existing behaviour verified as correct within the specified test envelope. Incident attribution remains an unverified hypothesis throughout.

### Incident hypotheses in investigation order

1. **Saved history startup crash** — best fit for works-once then no request. Check whether affected users had refreshed or returned to an existing citizen chat and whether the deployed build had this initialization order.
2. **Origin or route mismatch** — prefix-only service or separate UI host loses scripts or posts to the wrong server. Compare the visible URL, edge routes, MIME and upstream request counts.
3. **Cold start, generation or queue exceeded an outer deadline** — first measured live generation took 35.28 s. Preload and edge timeouts are separate. Compare boot, load, upstream completion and client cancellation timestamps.
4. **Unavailable or incomplete dependencies** — fresh preflight failed four requirements. Check model namespace and tag, offline caches, SQLite, collection and fingerprint from the deployed service account.
5. **Returned reply mishandled** — HTML, empty JSON, interrupted body or navigation can produce a misleading error, a blank or a lost turn. Compare status, type, bytes delivered and selected conversation without collecting content.

Shared-address throttling is another plausible contributor during bursts. No original host was contacted. No deployment topology, failure frequency, code revision or historical cause is established. Request the deployed revision and asset hashes, origin/path and proxy rewrite rules, TLS and redirects, limits and timeouts, process command/CWD, worker count, startup sequence, model placement and versions, resource and queue graphs, storage mounts, client/browser versions, timestamps with time zones, sanitized edge and application outcomes, readiness history and reports of refresh versus first visit. Exclude bodies, authorization, cookies, exact GPS, personal identifiers and environment values.

## Executable architecture

```mermaid
flowchart TD
 A["GET /ui, /static JS and CSS"] --> B["DOM, role, storage, history, listeners"]
 B --> C["Enter or Send, pending guard, user row, deadline"]
 C --> D["Same-origin POST /ask JSON"]
 B --> E["Explicit report only, POST /reports multipart"]
 D --> F["Optional reverse proxy, Uvicorn, CORS, quota, byte bounds"]
 E --> F
 F --> G["FastAPI and Pydantic"]
 G --> H["Verified identity then conversation hints"]
 G --> I["Report validation, optional vision, SQLite and receipt"]
 H --> J["Location or clarification shortcut"]
 H --> K["Thread pool, pipeline lock, language, normalization, deterministic routing and policy"]
 K --> L["System or conversational"]
 K --> M["Structured provider and read-only SQLite"]
 K --> N["Authorized dense and BM25, RRF, rerank, adjacent chunks"]
 K --> O["General generation"]
 M --> P["Deterministic facts, optional synthesis or hybrid"]
 N --> P
 P --> Q["Ollama when needed, verification or limited fallback"]
 O --> Q
 Q --> R["Filtered evidence, provenance, localization"]
 L --> R
 R --> S["Record hints, response validation and JSON"]
 J --> S
 S --> T["Proxy, browser status, body, ownership, sanitize and render"]
 I --> T
 T --> U["Selected citizen history locally, staff memory only"]
```

README.md:64–108 and ARCHITECTURE.md describe installation and the retrieval path. The API uses src/main.py:1399–1505,1525–1650 and capability_orchestrator.py, beyond the three routes summarized in docs/CHATBOT_INTEGRATION_CONTRACT.md:129–144. src/rag_chain.py:27–39 is a separate helper, outside this HTTP path. Static mounting is conditional on the directory existing. The API resolves its project root and .env at import (src/api.py:36–40,432–434). Some modules also call load_dotenv(). Start from Chatbot so src imports resolve. Recreate the process after configuration changes. No binding is established by importing the ASGI app.

### Dependency inventory and failure boundaries

| Layer | Required components and limits |
|---|---|
| Delivery | Browser DOM, form requestSubmit, fetch, AbortController, JSON, FormData, localStorage, sessionStorage, JS and CSS. Google fonts are optional and blocked in diagnostics. SpeechRecognition, camera, photo picker and geolocation depend on browser, permission and secure origin. No frontend build or external JS runtime required. Proxy, DNS, TLS and external host integration are externally unverified. |
| Server | Python ≥3.10, FastAPI ≥0.111, Uvicorn standard ≥0.30, Pydantic ≥2, Starlette/AnyIO, python-multipart, python-dotenv, requests, Pillow ≥10, SQLite and writable temp space. requirements.txt is not a reproducible platform lock. |
| Data and retrieval | pandas, numpy, rank-bm25, pypdf, langchain, langchain-core (imported), community and text splitters, chromadb, sentence-transformers with torch/transformers and local model caches, pinecone ≥5 for remote mode. Governed source manifests, index, SQLite and uploads are separate release artifacts. |
| Model | Ollama HTTP tags and generate, default llama3.2:3b and optional qwen2.5-vl:3b. Model load, scheduling and retention are external. API pipeline preload does not issue a generation. |
| Verification | requirements-dev.txt adds pytest ≥8 and httpx ≥0.27. package.json and package-lock support Playwright and installed Chrome. Additional diagnostic dependency psutil. No original credentials, production DB, historical logs or user inputs were used. |

**Existing behaviour verified as correct, with limits.** Authentication precedes hint use. The client supplies no role grant. A server-issued ID can only recover identity-bound hints. Location, clarification and report handling can bypass pipeline generation. System and conversational handlers and synthetic SQL rendering are deterministic after initialization (capability_handlers.py:55–185,615–645). SQL opens the existing database read-only (db.py:147–155). Missing SQL prevents dependable structured data. A general request needs Ollama and may yield 503. Ordinary general knowledge such as Q9 is supported. Official-current claims cannot be inferred from demo records. Absence of an answer to an official-data question must not be remedied with fabricated data.

RAG uses dense and BM25 fusion (hybrid_retriever.py:79–115,154–259), CPU reranking and authorized neighbor expansion (parent_child_retriever.py:39–58). The handler rechecks authorization/domain, allows constrained general fallback only where permitted, otherwise returns insufficient evidence. It verifies grounded language and can recover from bounded evidence. Hybrid combines provider facts and authorized retrieval with verification (capability_handlers.py:950–1175,1341–1584). A failing dependency differs from a valid empty search. Retrieval failure may yield 503. Empty results can yield a limited 200. A failed constructor can block even greetings because the pipeline eagerly constructs embeddings, BM25 and reranker. No assumption of independent availability is safe until initialization succeeds. Staff provider outages remain separate from anonymous public reports. Vision outage can produce an inconclusive advisory result. No production permissions or model logic changed.

## API and browser compatibility

| Route · src/api.py | Contract and test result |
|---|---|
| GET / · 644–656 | 200 JSON service metadata and root-relative links. No UI redirect. |
| GET /ui · 625–631 | 200 text/html. Missing file yields 404 by inspection. /static/app.js 200 application/javascript and style.css 200 text/css. |
| GET /health/live · 680–688 | 200 JSON process status, service and version. Independent of models. |
| GET /health/ready · 690–735 and GET /health · 738–741 | Both 503 JSON in degraded test. Count and exact tag availability determine 200. pipeline_loaded is informational. UI polls every 15 s, interprets connected-only as limited and missing retrieval as unavailable. No submission gate. |
| GET /auth/session · 437–448,659–677 | Anonymous 200 JSON. Verified role, permissions, authentication and access mode. Invalid/expired credentials 401, provider unavailable 503 by code. Independent checks on each request. |
| POST /ask · 149–181,744–891 | JSON question 1–4000, whitespace 400, missing/overlength 422, language ≤16 default auto, optional request_id and conversation_id ≤128, location with finite bounded latitude/longitude and radius (0,50]. Oversized body 413. JSON answer string, sources list, metadata object, optional capability, filtered evidence, conversation ID, reset/use flags. Pipeline dependency errors can carry canonical answers with 503, unhandled exceptions 500, quota 429. |
| POST /reports · 901–958 | Explicit multipart user_query ≤2000, language ≤16, optional photo, latitude, longitude and location_accuracy. Synthetic text receipt 200, validation 422. Separate workflow evidence. 6 MiB body including framing, 5 MiB image, other mutations 64 KiB (request_bounds.py:10–35, reports.py:41). |

**Existing behaviour verified as correct.** Enter and Send both transmitted synthetic questions, alternating in the probe. Shift+Enter bypasses the submit branch. Empty and duplicate in-flight sends are guarded. Explicit report is independent. static/app.js:133–142,786–793,1215–1255,1294–1342 sends JSON Content-Type, language and any active server ID, staff bearer only for staff. No client request UUID or chat location is sent. GPS/photo belong to explicit report multipart. The shared textarea lacks endpoint-specific length limits (index.html:235–240), making validation UX significant. Role change invalidates stale IDs. The server can record hints before the UI receives a response. Stored citizen history removes staff, precise coordinates, photo data and server IDs, but retains public text locally. Limit shared-device exposure. No automatic retry. The error chip triggers a new form submit. CSS styles rich content and disabled state (style.css:835–860,1193). Rendering escapes markup before lightweight formatting and suppresses technical fragments, then uses provenance metadata for demo notices. This is no guarantee against empty post-sanitization output.

### Chrome response matrix

Real static assets and browser. Responses below intercepted at /ask except the stalled body served over a local HTTP proxy. All completed cases returned to enabled input with no typing indicator. The response matrix checks presentation, not the cause of each server error.

| Input | Observed result | Classification |
|---|---|---|
| 200 JSON, delayed 500 ms JSON | Visible bold text, literal HTML test produced zero i elements. Retry after disconnection rendered valid answer | Existing behaviour verified as correct |
| 200 {} and 200 empty answer | Both blank, formatted element not visible | Reproduced defect D02 |
| 200 HTML, malformed JSON, 204 | Visible network error despite completed HTTP | Reproduced defect D07 |
| 400, 401, 403, 404 | Each showed injected error text with retry | Existing behaviour verified as correct for citizen display |
| 422 structured array | Visible [object Object] | Reproduced defect D07 |
| 429, 500, 502, 503, 504 | Each showed error text. No Retry-After handling | Existing behaviour verified as correct for display, D07 for guidance |
| Connection reset and internet disconnected | Visible network error with recovery, simulated via Playwright abort | Existing behaviour verified as correct |
| Headers then partial JSON | Input still disabled after browser clock advanced 61 s. Releasing body recovered input | Reproduced defect D01 |
| Storage denied on startup | SecurityError, zero conversation entries | Reproduced defect D06 |
| Reload existing history | ReferenceError at app.js:1723, zero restored answers, Enter left input untouched | Reproduced defect D00 |
| New Chat during delayed answer | Empty new chat. Returning to old chat ended on user row | Reproduced defect D04 |

The final fixture run counted 27 error-level console events including intentionally blocked fonts, injected failures and degraded health. Count is not an independent defect count. No browser traces or screenshots retained. Form preparation between disabling controls and entering try is also outside finally (app.js:1255–1294). Move it within the guarded operation when addressing D01. The report branch clears its timer equally early. A stalled report was not timed separately.

## Deployment experiments and timeout budget

| Scenario | Evidence and boundary |
|---|---|
| A direct | Local Uvicorn on 127.0.0.1 with ephemeral ports served real HTML, assets, JSON and multipart. External binding/firewall unverified. |
| B transparent proxy | Node loopback forwarder preserved UI and Q2 JSON 200. /ask/ returned 307 directly. Avoid redirect dependence. Real TLS, buffering and upstream gateway timeouts unverified. |
| C prefix | /arsha/ui with prefix-only forwarding left zero conversation entries. Root assets missed the proxy rule. Static paths and fetch paths must both resolve. D08. |
| D split | UI origin lacking /ask displayed 404. Simulated two-origin routing. Direct preflight returned 200 for configured default and 400 for other origin. CORS cannot retarget fetch. |
| E/F model | Same-host real Ollama verified. Missing-tag fixture reported unavailable, installed tag available, 400 ms delay exceeded 100 ms test inference timeout. Namespace isolation, actual container DNS and daemon restart externally unverified. |
| G startup | Fixture process launch to live 16.43 s, first greeting after health 0.11 s. Real retrieval attempt reached live in 17.8 s but readiness exceeded a 90 s client deadline. Controlled count/tag fixture returned ready 200 with pipeline_loaded false. These are separate experiments. |
| H restart | Stopped isolated process and launched another on same data. Live after 19.95 s, prior conversation reset true, report count remained one. No multi-host or coordinated rolling restart. |
| I Linux | Externally unverified. Validate case sensitivity, paths, native wheels, CPU torch, file ownership, journaling, cache location and offline restart on target. |

| Stage | Effective limit and reference |
|---|---|
| Browser ask/report | AbortController 60/35 s to headers only, static/app.js:1287–1313,1344. Existing browser clock test crosses 35 and aborts at 60 for ask. Body unbounded. |
| Health/session | 15 s polling interval, no explicit client deadline, app.js:170–212,455. |
| Edge, ingress, queue | No deployed proxy configuration in scope. No endpoint-wide processing or threadpool queue deadline shown. Middleware buffers bounded bytes. |
| Initialization | Pipeline/store locks, embedding cache fallback, BM25, CPU reranker loading and retrieval have no common app deadline. Ollama tag check 10 s, bootstrap tags 5 s and warm-up 300 s (llm.py:119–139, bootstrap.py:264–300). |
| Generation | Default 50 s requests timeout capped by remaining 55 s from request timing start. 20 s elapsed eligibility for a successful first call needing form retry, not additive time. Defaults 8192 context, 512 output, temperature 0.1, keep-alive 60m. llm.py:61–97,203–218 and capability_handlers.py:45–50,264,818,1122. Network timeout is not an end-to-end stopwatch. |
| Reranking | Process lock serializes CPU prediction including queue wait, no explicit timeout (reranker.py:25–64). |
| DB and vision | SQLite busy waits 30 s, not a query deadline (db.py:155, reports.py:31, operations.py:24, auth.py:268). Vision timeout 15 s (vision.py:45–52). Upload, processing and lock waits can exceed report budget. |

**D09 infrastructure-dependent risk.** The five-second nominal gap does not cover arbitrary waits, pre-trace ingress, post-generation verification or delivery. In tests/deployment_edges.py a 200 ms HTTP client abandoned a 600 ms worker and the completion event still fired. No evidence that browser cancellation cancels inference. The API moves pipeline and report work to threads. Authentication, context handling and local trace writes still run on the request path. A blanket increase in workers duplicates resident models and BM25 state. Conversation store is per-process, locked, 256 entries, four hints, 15-minute maximum TTL. Quotas are process-local, 30 asks and 10 reports per 60 s per observed peer by default, 10,000 keys. After 30 asks from loopback the next got 429 with Retry-After 59. Actual proxy peer attribution unverified.

## Evidence and repeatability

Run from Chatbot after preparing QA tools as in the runbook. Scripts create disposable child copies with an empty .env, a restricted environment, local temporary paths and offline Hugging Face mode. They do not copy production databases. Keep-environment dependencies include installed Python packages, Chrome, Node modules and local caches. Only live and audit_model intentionally use the local Ollama daemon. Avoid concurrent audit runs on constrained hosts.

```text
python scripts/deployment_audit.py check
python scripts/deployment_audit.py unit
python scripts/deployment_audit.py browser
python scripts/deployment_audit.py edges
python scripts/deployment_audit.py fixture
python scripts/deployment_audit.py probe
python scripts/deployment_audit.py live
python -I scripts/audit_model.py
```

These are diagnostic characterizations. A zero exit on a probe means the scenario ran, never automatic release approval. Compare results to expected outcomes in the fix plan. The fresh check intentionally exits 1. Fixture replaces vector retrieval and model HTTP responses while retaining real Uvicorn, API, router, SQL and browser. Probe uses offline cached embeddings and an Ollama HTTP fixture. Live uses an isolated app-help-only index and real local text generation, with two OpenMP threads and 2m model retention for the experiment. No live vision inference. The unit copy adds two public source fixtures required by multilingual tests. No original .env was read. The local daemon tag was verified separately after an initial sandbox connection timeout.

### Boot and storage findings

**D11 configuration-dependent risk.** Fresh bootstrap --check exited 1. Python and required imports passed, hotspots, reports, operations and retrieval failed. Model, staff and local E2E tool checks warned. The staged copy uses the original local Node modules from its parent Chatbot. prepare_structured(False) cleared all three schema checks in a separate fresh run. A separate offline ingest built 12 Chroma vectors from the supplied app-help subset using cached models. A 90 s readiness timeout interrupted the initial probe. Do not infer the original index size. No full corpus rebuild, network download, live staff provisioning, permission-denied volume or Pinecone operation was performed.

src/vectorstore.py:45–70,265–288 selects a nonblank Pinecone key first. Construction can create a missing 384-dimensional index (86–105). Otherwise local Chroma prefers enhanced over base, with a CHROMA_PERSIST_DIR override that can itself be redirected when ending in chroma. Bootstrap checks the enhanced directory, sums collections and compares source sets and a content/manifest fingerprint. Counts alone cannot prove serving collection, model compatibility, policy completeness or freshness. Fingerprint removal precedes rebuild and enhanced_ingest.py:260–265 deletes collections. Use isolated volumes. A running pipeline does not switch to a rebuilt index automatically (api.py:227–250). Cached CPU embeddings and cross-encoder are attempted first, then model hub loading. No guarantee of first-run offline availability. Copying source and launching Uvicorn is insufficient.

### Executed suites and controls

| Run | Observed outcome |
|---|---|
| pytest in fresh staging copy | 1,563 passed, 92 failed, 2 skipped, 3 warnings. Repeated same totals. Tests depend on generated state. |
| pytest after synthetic DB initialization | 1,648 passed, 7 failed, 2 skipped, 3 warnings. Remaining failures in test_multilingual_help_recovery.py depended on WHO and NMC source fixtures omitted from the copy. |
| pytest after adding both required public reference files | **1,655 passed, 2 skipped, 3 warnings**, exit 0. Skip reasons and warning details were not retained by the content filter. No tests were edited to change assertions. |
| Existing Playwright configuration | **10 passed** in each of two runs. Real FastAPI with deterministic chat and visual fixtures. Includes staff transition, workflow, mobile UI, report separation, timeout and server-ID reuse. |
| Additional Chrome fixture | Completed browser matrix, direct and proxy tests, restart and load. Early diagnostics stalled on reload when the form failed to send. Revised probe measures the failure then clears only its temporary browser state to continue. Initial absent reranker stub caused five artificial 500s. Final empty-store fixture uses the actual empty-candidate rerank path. Those earlier 500s are excluded. |
| Additional HTTP edges | Repeated ready-without-pipeline, abandoned request completing, response validation 500, recovery 200, redirect 307 and preflight 200/400. A mocked 503 generation response was reported OK by prepare_ollama(False), reproduced defect D17. |
| Real local model and Chrome | All eleven synthetic turns reached live API timing. See below. Full health-corpus answer accuracy, external availability and model concurrency remain unverified. |

### Eleven browser cases and live measurements

Numbers match tests/deployment_browser.cjs in the requested order. The final empty-store/missing-model fixture verified exact question transmission, application/json and a visible nonempty result for each case, including the Q9 error. Q2 onward included a conversation ID. Live columns are separate, taken from content-free ask_timing.jsonl during real Chrome → Uvicorn → cached CPU retrieval → local Ollama testing. Live status is the handler status, subject to D14. The live run's original console filter omitted detailed DOM results. Do not treat these timings as independent proof of live answer accuracy or delivery. The app-help-only corpus cannot validate health-document grounding. No user question or answer text is reproduced.

| Case | Fixture result | Live route and status | Handler ms | Generation ms / model load ms |
|---|---|---|---:|---|
| Q1 greeting | 200 | conversational 200 | 2.08 | none |
| Q2 capabilities | 200 | system 200 | 4.82 | none |
| Q3 breeding prevention | 200 | rag 200 | 35324.34 | 35275.54 / 30999.26 |
| Q4 symptoms | 200 | rag 200 | 9889.89 | 9859.96 / 6992.09 |
| Q5 control | 200 | rag 200 | 10170.72 | 10139.29 / 6971.22 |
| Q6 demo listing | 200, demo wording visible | structured 200 | 170.25 | none |
| Q7 comparative follow-up | 200 clarification | route unset 200 | 0.65 | none |
| Q8 official current count | 200 structured, demo/limitation wording | structured 200 | 84.17 | none |
| Q9 general science | 503 | general 200 | 8170.32 | 8163.58 / 5160.02 |
| Q10 Hindi | 200 | rag 200 | 12246.79 | 12215.06 / 7733.07 |
| Q11 Marathi | 200 | rag 200 | 32.90 | none |

**Existing behaviour verified as correct.** Q7 had context_used false and no reset in the fixture. Unscoped listings do not create a reusable scoped set (conversation_context.py:162–186,211–228). Clarification avoids widening the prior scope. Q9 is general knowledge by design. Q11 recorded no generation. The label check searched visible text for demo or synthetic, not factual completeness. Prior to Q1 a direct greeting took 451.3 ms on the live path. Q2 through the transparent proxy recorded 3.13 ms server time. Model generation succeeded on five of five observed model calls, with substantial repeated load duration. No inference queue depth or stable warm-state claim is possible.

A separate real /api/generate probe with the default tag, 8192 context and a 16-token cap returned 200 and nonempty output in 34,299 ms. Model-reported load 33,948 ms, evaluation 78 ms. Host CPU sampled 55.9%, model size reported 3,235 MiB including 2,190 MiB reported VRAM. The next sample stopped below the 3,000 MiB available-memory guard. This is a test stop rule, not a hardware minimum. No CPU-only text model, sustained concurrency, daemon restart, or cold-versus-warm benchmark series was established.

### Bounded concurrency

Final fixture run, single worker, real concurrent loopback POSTs, independent requests to the deterministic synthetic SQL listing. No model calls intended. One burst per level. CPU is process CPU over the burst where 100% represents one logical CPU. RSS is a post-burst sample, not peak. Each success is HTTP 200. No request exceeded the 60 s client limit.

| Concurrent | Success / error / timeout | Median ms | Max ms | CPU % | RSS MiB |
|---:|---|---:|---:|---:|---:|
| 1 | 100% / 0% / 0% | 103.6 | 103.6 | 59.8 | 108 |
| 2 | 100% / 0% / 0% | 92.85 | 109.1 | 70.9 | 108 |
| 5 | 100% / 0% / 0% | 194.2 | 325.2 | 90.8 | 112 |
| 10 | 100% / 0% / 0% | 445.85 | 624.8 | 239.9 | 116 |

Recovery 200 in 109.7 ms. No visible DB busy failures in these reads. No lock wait instrumentation, simultaneous report writes or meaningful per-level p95 with n ≤10. The earlier fixture also returned 18/18 HTTP 200 with medians 91.8, 86.35, 266.9 and 428.7 ms. Desktop contention and concurrent audit activity make these observations unsuitable for sizing. No additional workers recommended.

## Observability and acceptance

src/main.py:72–98 allowlists pipeline metrics. src/request_timing.py:15–36,40–112 accepts UUID-only trace identifiers and writes stage durations, route, model call metrics, rejection count, status and total. The final restart fixture produced 43 timing rows across both servers. api.py:751–787 starts tracing after validation and identity, backdating to authentication start. It writes in finally before framework response validation or network delivery. In the controlled test a timed-out request and an invalid result both logged 200, although the latter was HTTP 500. The next request recovered. This is D14.

| Operator question | Current evidence and gap | Minimal improvement |
|---|---|---|
| Did the UI initialize or submit? | Browser errors and Network tab only. No API trace for missing JS, validation or pre-route rejects | Content-free startup marker, asset revision, submit event and UUID echoed in response headers |
| Edge or app failure? | HTTP type/status and access logs may separate routing and validation. No shared ID guaranteed | Join edge, middleware and browser with validated UUID, duration, route template, byte count and final status |
| Missing model, retrieval or data? | Ready shows count and availability. Tag absence and unreachable share a failure. Startup logs alone cannot prove usability | Independent safe codes for model transport, missing tag, failed generation, empty store, missing SQL and preload failure |
| Slow inference or resource exhaustion? | Stage metrics and load time help. No queue, RSS trend, I/O pressure or exhaustion signal | Sample pending workers, model queues, free memory, DB waits, cancellation and service restarts |
| Did rendering finish? | Neither timing nor status proves body delivery, ownership or visible text | Separate headers, parsed, rendered, discarded and aborted outcomes. Report safe reason codes only |

Use bounded readiness and a synthetic end-to-end check after every release. Preserve authorization, verified evidence, synthetic labels, language, conversation ownership and separation of chat and official workflows. Acceptance still requires target-host HTTPS, storage restoration, real governed RAG and a repeatable latency/throughput test under representative demand.

## Original fix plan

At the time of this plan all work was open. References use the audited source lines under Chatbot. Estimates are engineering days including tests, excluding procurement, training and target-host access. Each row gives the component and cause, a reproducible check with actual symptom, expected behavior and smallest proposed change, regression gate and prerequisite. R = reproduced defect, C = confirmed code-level defect, K = configuration-dependent risk, I = infrastructure-dependent risk. Confidence concerns the mechanism only. Historical attribution is unknown.

### P0 — prevents reliable operation

| ID · class · confidence | Component and cause | Reproduce → actual | Expected and minimal change | Regression · dependency · days |
|---|---|---|---|---|
| D00 R high | History startup, static/app.js:630–650,706–713,786,1215,1714–1724,1741. Replay reads a lexical constant before initialization | Save one citizen answer then reload /ui → ReferenceError, empty answer history and no working Enter handler | Initialize provenance constants before replay. Isolate per-record errors without removing demo labels or clearing valid history | Chrome reload plain and labelled answers, send again and check original messages, staff isolation · none · 0.5 |
| D01 R high | Body consumption, static/app.js:1287–1292,1313–1325,1344–1360,1371–1384. Deadline cleared at headers | Flush 200 headers with partial JSON and stall → spinner removed, pending input can wait indefinitely | Keep the request-specific timer through parsing, clear in finally and recover controls on cancellation. Distinguish unknown report outcome | Stall both bodies beyond 60/35 s then accept a fresh request · proxy fixture · 1 |
| D02 R high | Answer contract, src/api.py:172–181, static/app.js:1359–1365,1669–1710,1732–1779. Success accepts missing or sanitized-empty text | Return {} or empty answer → empty bubble can be recorded | Validate media type, object and nonblank displayed answer before saving. Give a safe retryable response error without weakening sanitization | Empty, whitespace, stripped-only, malformed, HTML, 204 and valid localized answers · D01 · 1 |
| D03 R high | Admission, src/api.py:253–264,366–384,704–729, src/main.py:1414–1444. Positive count and model tag are sufficient | Hold pipeline initialization with populated store and installed tag → ready predicate true even with pipeline_loaded false, asks wait or fail | Gate full traffic on completed initialization and bounded checks of required data. Preserve liveness and explicitly defined limited service | Delayed and failed preload plus missing SQL, lazy mode and recovery · supervisor and bootstrap · 2 |

### P1 — intermittent or degraded operation

| ID · class · confidence | Component and cause | Reproduce → actual | Expected and minimal change | Regression · dependency · days |
|---|---|---|---|---|
| D04 R high | Conversation ownership, static/app.js:629–673,1252–1254,1346–1379 | Switch or start New Chat during a delayed success → request discarded. Failure catch can appear in the new chat | Associate results with the submitting conversation and current identity generation. Render only if selected. Drop deleted or revoked threads | Switch away and back on success, failure, delete and role change · D00 · 1.5 |
| D05 C high | Report receipt, static/app.js:1313–1328,1354–1357,1375–1379,1818–1833,1161–1175 | Switch during report or retry failed report → receipt uses active chat, generic retry submits chat or does nothing without text | Bind receipt to originating thread, retain report-specific recovery, require explicit confirmation and reconciliation before resubmission | Delayed receipt, failure, text-free attachment, no implicit POST · D04 and report workflow · 1.5 |
| D06 R high | Storage, static/app.js:117–130,133–142,553–580 | Deny storage before navigation → uncaught access before submit binding | Guard reads, writes and removals. Offer memory-only citizen mode, fail closed for staff and disclose missing persistence | Denied local/session and quota exhaustion, no staff leakage · D00 · 1 |
| D07 R high | Error presentation, static/app.js:1350–1357,1371–1379,1609–1618 | Return validation array or 200 HTML → object string or network label | Map status and safe validation categories to localized messages. Handle protocol errors separately, honor Retry-After and omit internal details | All status cases plus proxy HTML and malformed JSON · D02 · 1 |
| D08 K high | Origin layout, static/index.html:11,122,132,551, static/app.js:172,455,1307,1332, src/api.py:644–656 | Mount only /arsha/ or split hosts → missing assets or requests sent to UI origin | Use a dedicated root origin today. If required, generate trusted base-aware links and routes together | Direct, transparent, prefix, split and redirects with MIME checks · edge ownership · 0.5 for routing, 2 for base support |
| D09 I high | End-to-end budget, src/llm.py:89–97,203–218, src/reranker.py:62–64, src/api.py:848–851, static/app.js:1287 | Queue cold work plus generation → no whole-request deadline, browser can abandon ongoing work | Admit bounded work, propagate remaining time to stages and reserve response margin. Measure before changing client and proxy limits | Cold/slow, disconnected client, saturated queue and recovery · D03 and target load tests · 3 |
| D10 K high | Model placement, src/llm.py:28–42,119–139, scripts/bootstrap.py:278–300 | Use default loopback across namespaces or omit tag → no generation. Warm-up reports OK even on HTTP failure | Verify service URL from worker and require successful generation response in preflight. Retain safe fallback | Missing tag, HTTP error, timeout, restart and restored generation · private daemon · 1 |
| D11 K high | Data preparation, scripts/bootstrap.py:68–74,95–121,207–255, src/vectorstore.py:265–288 | Fresh copy or different active path → missing data. Summed collections can differ from serving collection | Prepare dedicated staging artifacts, compare resolved serving collection and count and fingerprint embedding configuration | Empty, wrong collection, stale embedding, missing cache and offline restart · governed sources · 2 |
| D12 I high | Shared quota, src/api.py:402–420, src/rate_limit.py:23–37 | Multiple users share ASGI peer → 31st ask within minute may receive 429 | Validate trusted proxy client attribution and size fair quotas from measured traffic. Preserve abuse controls | Distinct and shared peers, window recovery and Retry-After · ingress owner · 1 |
| D13 K high | Process state, src/conversation_context.py:22–25,82–131, src/api.py:376–383, static/app.js:542–550,1338–1364 | Restart or alternate workers → old hints unavailable. Reload omits server ID | Use one worker initially. Show resets, retain identity binding and minimize persisted context. Design shared expiring state and quotas only if scaling | Two processes, expiry, role transitions and restart · memory measurements · 1 for UX, 4+ for shared state |
| D17 R high | Warm-up, scripts/bootstrap.py:291–300. POST return value ignored | tests/deployment_edges.py supplies an installed tag and HTTP 503 → warm-up OK | Check status and generation payload before reporting success. Preserve separate optional-service warnings | Reject 503, malformed and error bodies, accept valid completion · local HTTP fixture · 0.5 |

### P2 — diagnostics and maintainability

| ID · class · confidence | Component and cause | Reproduce → actual | Expected and minimal change | Regression · dependency · days |
|---|---|---|---|---|
| D14 R high | Timing coverage, src/api.py:751–787,855–891, src/request_timing.py:15–20,54–81, static/app.js:1332–1342 | Compare 422 or response validation failure to traces → no trace or status finalized too early | Generate safe UUID at ingress, return it on all paths, measure final ASGI status and browser completion without bodies | Correlate rejected, cancelled, serialized and failed cases with privacy assertions · ingress logging · 2 |
| D15 K medium | Release skew, static/index.html:11,551, src/api.py:625–631 | Retain old JS across API upgrade → fixed query tags have no automatic version negotiation. Actual incompatibility unverified | Fingerprint builds and revalidate shell with coordinated rollback | Mixed-version and cached refresh smoke · release pipeline · 1 |

### P3 — optional optimization

| ID · class · confidence | Component and cause | Reproduce → actual | Expected and minimal change | Regression · dependency · days |
|---|---|---|---|---|
| D16 I medium | Probe cost, static/app.js:170–212, src/api.py:326–341,704–711 | Slow dependency with many open tabs → each polls counts and tags every 15 s without an in-flight guard | Coalesce bounded probes and skip overlapping polls, keep stale results visibly dated | Slow probes and recovery across tabs · D03, traffic metrics · 1 |

Implement D00 first, then D01–D03. In parallel with release preparation validate D08, D10, D11 and D17. Resolve D04–D07 before user trials. Use D14 to measure D09, D12 and D13 under target conditions. Close D15 before rolling upgrades. Optimize D16 only after measurement. No change may weaken policy, citizen/staff boundaries, provenance, fallback or explicit report intent.

## Follow-up audit

**Hold an unrestricted rollout.** The dedicated-origin design is suitable for staging once a real answer succeeds. The college incident remains unattributed. This review covers the Chatbot source and local synthetic cases only. The earlier DEPLOYMENT_AUDIT.md describes a different code state.

### Five incident hypotheses

| Area | Current verdict | Evidence and remaining action |
|---|---|---|
| 1. Refresh | Original ordering fixed. Two startup failures remain. | static/app.js:118 now initializes demo provenance before replay at 732. A mocked DOM registered submit with a saved assistant response. Denying storage at 122 or replaying a saved report with numeric status at 1517 prevented registration. |
| 2. Routing | Conditional on infrastructure | static/index.html:11,551 and static/app.js:177,467,1371,1391 still target the origin root. The dedicated host in DEPLOYMENT_RUNBOOK.md fits this design. Forwarding only /arsha/ breaks it. Serve /ui, verify JS and CSS MIME types and confirm POST /ask reaches the same service without redirects. /ask/ returned 307 locally. Revalidate HTML and version assets on release. |
| 3. Startup and latency | Improved, no end-to-end guarantee | src/api.py:368–408,723–763,906–923 preloads, bounds readiness waits and responds 503 while starting. With preload disabled, a readiness-only deployment can wait forever without private warm-up. src/llm.py:203–218 caps inference using remaining time. Queueing, retrieval and delivery can consume the 60 s browser window. A 600 ms synthetic worker finished after a 200 ms client timeout. |
| 4. Dependencies | Better readiness, false warm-up success | Readiness now requires pipeline, nonempty retrieval, structured schema with data and an installed Ollama tag. src/db.py:161, src/api.py:310–365,762 and src/llm.py:118–137. Count alone cannot establish freshness. Tags cannot establish generation. Bootstrap treats absent Ollama as a warning and ignored a simulated HTTP 503 on generation. |
| 5. Response handling | Main fixes present in source | static/app.js:1245–1268,1305–1445,1796–1848 keeps the timer through body processing, checks response type and rendered text, tracks the originating conversation and restores controls in finally. Browser coverage exists in tests/e2e/chat-report-separation.spec.js. Full browser behavior still needs verification. |

### Prioritized remaining work

1. **High, startup.** Guard all storage access including role and token cleanup. Default to citizen and in-memory history if unavailable. Validate persisted fields before rendering and skip a malformed entry without losing valid conversations. Register input handlers independently of replay. Test denied storage, quota errors and malformed report status with Enter and click after refresh.
2. **High, release checks.** In scripts/bootstrap.py:278–300 validate the HTTP status and completed generation payload before printing OK. Fail the full-service release gate if generation is unavailable. Require bootstrap freshness, readiness and a real model-backed synthetic question with a usable answer. Confirm a failed generation blocks release even when tags are available.
3. **High for campus bursts.** src/api.py:427–443 and src/rate_limit.py:25–36 share 30 asks and 10 reports per 60 seconds per observed address per process. Verify the actual peer seen behind the proxy and campus NAT. Simulate simultaneous students, measure 429s and expose Retry-After in the UI. Bound queued inference and discard expired work before starting another expensive step. Measure cold and warm tail latency through the actual gateway, including the separate 35 s report deadline.
4. **Medium, misleading telemetry.** src/api.py:954–960 writes timing before FastAPI response validation. The malformed result probe produced HTTP 500 and timing 200. Capture the final ASGI response status and correlate with the request trace. Include validation failures in monitoring. The next valid request recovered with 200.
5. **Medium, UI availability.** static/app.js:177,217,467 polls every 15 seconds and checks staff sessions without explicit browser deadlines. Prevent overlapping polls and stale status updates. Test stalled headers and dropped connections.
6. **Medium, continuity.** static/app.js:555–562 omits the server conversation ID when persisting history. After refresh, visible messages can outlive follow-up context. Explain resets in the UI and test a reference question after refresh or worker restart. Keep the documented single worker until shared context and quota behavior are addressed.

### Verification record

- 82 passed, one dependency deprecation warning. Isolated disposable copy with empty app environment file, offline model settings and loopback fixture configuration. Pytest modules under tests/ with test_ prefix were api_reliability, chat_admission, ollama_readiness_f11, ui_client_polish, ui_smoke, bootstrap_freshness, latency_model, local_server_fixes and retrieval_failure_status_f12.
- python scripts/deployment_audit.py edges exited 0. This characterization script prints some defects without failing on them. Observed warmup503 OK, readiness 503 without pipeline then 200 with fixtures, abandoned work completion, serialization mismatch and recovery.
- node --check static/app.js passed. A Node VM with stub DOM and storage exercised initialization only. This does not establish actual browser rendering or network delivery.
- No production environment values, real model generation, live index verification, external proxy, TLS, browser E2E, load test or college logs were used. No application changes were made.

### Release decision

Repeat the browser matrix on the intended HTTPS origin with clean and returning profiles. Verify each initialization failure above, malformed and stalled response recovery, conversation switching and report confirmation. Restart with each required dependency absent and restored. Confirm readiness transitions, genuine generation, retrieval from the expected corpus and successful report storage in staging. Compare gateway status and timing logs during a representative shared-address burst. Record the deployed revision and asset versions before attributing the historical incident.
