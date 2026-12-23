# ARSHA deployment runbook

Scope is the Chatbot service only. Run commands from Chatbot. Use an isolated staging release and a dedicated origin. The college environment, external identity, public DNS, TLS, proxy, Linux and device permissions require independent acceptance. Do not send production content to staging.

## Provider choice

The preparation and generation checks below assume loopback Ollama. For hosted text
see [provider configuration and acceptance](TEXT_PROVIDERS.md). External calls may
incur charges. Dashboard authentication and optional photo analysis are separate.

## Release environment

The Windows locks target x86-64 CPython 3.13.2 and the selected wheel hashes only. Keep requirements.txt and requirements-dev.txt as the direct dependency lists. Resolve updates in a clean environment and retest the full release. Chroma and LangChain are required by this build. Pinecone is installed but used only when configured. Embedding and reranking run on CPU. The Ollama daemon manages its own hardware. GPU-specific wheels and Linux require separate validation.

In PowerShell, run from an isolated release directory. Install the development lock instead of the runtime lock in the QA environment. Use the same interpreter for Playwright and pytest.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r requirements-win-py313.lock
python -m pip check
# QA only
python -m pip install --require-hashes -r requirements-dev-win-py313.lock
$env:ARSHA_TEST_PYTHON = (Get-Command python).Source
npm ci
python scripts/deployment_audit.py unit browser edges
python -B scripts/https_concurrency.py
```

The tested clean lock installation used uv 0.11.19 and a wheel directory with the exact distributions. For a connected release machine the pip hash commands above are the equivalent installation procedure. To reproduce the offline verification in PowerShell, provision the wheel directory first on an approved connected Windows machine.

```powershell
python -m pip download --only-binary=:all: --require-hashes -r requirements-dev-win-py313.lock -d wheels
uv venv --python 3.13 .release
uv pip install --python .release/Scripts/python.exe --no-index --find-links wheels --require-hashes -r requirements-win-py313.lock
uv pip check --python .release/Scripts/python.exe
# QA copy only
uv pip install --python .release/Scripts/python.exe --no-index --find-links wheels --require-hashes -r requirements-dev-win-py313.lock
uv pip check --python .release/Scripts/python.exe
```

Linux candidate commands are unexecuted. Use a separate release environment and resolve a platform lock before rollout.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip check
npm ci
python scripts/deployment_audit.py unit browser edges
```

## Deadline relationships

| Boundary | Default | Meaning |
|---|---|---|
| Browser chat / report | 60 / 35 s | Includes response body. A lost report receipt requires staff confirmation before a new submission. |
| Readiness / session in browser | 5 / 10 s | Next health poll 15 s after completion. |
| Readiness dependency | 3 s | Concurrent probes share outstanding work. Ollama tag request has a 10 s client timeout. |
| API chat | 55 s | Budget from ingress checked before work and generation. Two shared slots, immediate 503 with Retry-After 5 when occupied. |
| Ollama text | 3 s connect, 50 s read | Each capped by remaining budget. Read timeout is an inactivity limit. An active call can outlive the browser. |
| Optional vision | 15 s | Advisory assessment. Retain human verification. |
| Bootstrap inventory / generation | 5 / 300 s | Preparation only. Keep generation off periodic health checks. |
| Example proxy send / read | 75 s each | Verify actual edge settings. Never replay a POST automatically. |

Stage only on a **new release copy**. An embedding change now invalidates the fingerprint. Older fingerprints need one controlled rebuild. Never rebuild an active index. Preparation may seed synthetic data or replace Chroma collections. Use the managed enhanced directory and leave CHROMA_PERSIST_DIR unset. Preserve the old release, storage snapshot, matching assets, configuration and index for rollback. Allow scratch space for preflight to open a temporary copy of Chroma. Keep the source index quiescent during copying.

```sh
# After provisioning models and source manifests, new staging copy only
python scripts/bootstrap.py --require-ollama
# Inventory only, no preparation
python scripts/bootstrap.py --check
python -m uvicorn src.api:app --host 127.0.0.1 --port 8000 --workers 1
# Second shell with the same environment
python scripts/check_chat_ready.py --port 8000
```

A zero inventory exit can include Ollama warnings. Require strict preparation and admission separately. Preload sentence-transformers/all-MiniLM-L6-v2 and cross-encoder/ms-marco-MiniLM-L-6-v2 under the service identity. Use the same HF_HOME during preparation and service. A failed preload can leave liveness green. Preserve request IDs, HTTP codes and stage durations for diagnosis. Release only after [target acceptance](DEPLOYMENT_VERIFICATION.md#target-acceptance).

## Prepare

1. Use a nonprivileged service account, persistent writable storage and a supported Python with SQLite. Bootstrap enforces Python ≥3.10. Audit tooling used Windows, Python 3.13.2, FastAPI 0.141.1, Pydantic 2.13.4, Uvicorn 0.34.3, Chroma 1.5.9, sentence-transformers 5.6.1, Node 22.17.1 and Playwright 1.63.0 with installed Chrome. See the release locks above for the separate clean install. No measured minimum RAM, GPU, disk or CPU specification exists here. Budget for resident Python, CPU embedding and cross-encoder, all BM25 documents, model weights and context, concurrent requests, uploads, logs and two copies of the index for rollback. Test on target hardware under peak traffic before opening access.
2. Use the release environment above. Install Google Chrome for QA.
3. Set the service working directory here. Supply configuration before import through the service manager or a restricted Chatbot/.env based on .env.example. Keep credentials out of images, command lines and logs. Use an explicit production environment and single origin. Leave PINECONE_API_KEY unset for local storage. Use default paths unless the application, ingestion and preflight have all been verified against the same target. Keep SQL data synthetic and labelled. Never point seeding at an authoritative DB.
4. Install Ollama on a private host. Start the daemon, use `ollama pull llama3.2:3b` there and optionally `ollama pull qwen2.5-vl:3b` for advisory vision. Set LLM_PROVIDER=ollama and OLLAMA_MODEL to the installed exact tag. Default OLLAMA_BASE_URL is http://127.0.0.1:11434 for shared network namespaces. For separate containers set a private reachable service URL including scheme and port. Test /api/tags from the API namespace and verify actual generation. Do not publish the daemon. The bootstrap CLI pull operates where the CLI points, which may differ from the API URL. Prestage both CPU model caches under the runtime account. First ingestion or API preload may need approved outbound access. Rehearse offline with HF_HUB_OFFLINE=1 after provisioning.
5. Provision governed documents and source manifests in raw/docs and dataset/knowledge. On a **new empty staging volume** run `python scripts/bootstrap.py --check` to inventory gaps, then `python scripts/bootstrap.py --require-ollama` and repeat `--check`. Require nonempty synthetic hotspots, reports and operations schemas, a current fingerprint, matching source set and positive runtime vector count. Require exit code 0 from preparation. The strict flag requires a completed nonempty chat generation. Vision remains optional. Read-only `--check` skips generation and cannot be combined with the strict flag. Bootstrap can seed when row checks fail. src/seed_db.py:41–44 drops tables and src/enhanced_ingest.py:260–265 clears collections during rebuild. Never rebuild in a shared directory or against live storage. For changed embeddings or stale content run `python scripts/bootstrap.py --reindex` on a dedicated offline copy. Check retrieval of known authorized evidence as well as counts. Pinecone mode skips local index checks and requires separately validated ingestion, index dimensions, credentials, connectivity and governance.
6. Persist data/structured/{hotspots,reports,operations}.db including staff state in reports.db, data/uploads, data/processed/chroma_enhanced with fingerprint, the governed corpus, model caches and restricted logs or ARSHA_LOG_DIR. Keep database directories writable for journals and temporary files. Verify service-account create/read/write and backup restore using staging data. Do not expose these paths through static serving. scripts/seed_demo.py provisions demo staff and workflow records and prints credentials. Omit it on a real server. Use the controlled initial admin process in README.md with protected secret injection and verify least privilege and jurisdiction separately.

## Start and route

Start storage and model services first, prepare and verify artifacts, then start one supervised worker. Use `python -m uvicorn src.api:app --host 127.0.0.1 --port 8000 --workers 1` behind a same-host proxy. For direct private network testing bind the intended interface, or 0.0.0.0 only with network access restricted. Browse the server hostname at /ui. Loopback is local to the machine using it. The root returns JSON. Do not use reload in service.

Use a dedicated HTTPS hostname with transparent root routing. Example Nginx template for same-host staging, **externally unverified**, inside the TLS virtual host with site-managed certificates. Adjust timings from target data. This example assumes Nginx is the sole edge and the app trusts only the local proxy.

```nginx
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $remote_addr;
    client_max_body_size 6m;
    proxy_read_timeout 75s;
    proxy_send_timeout 75s;
    proxy_intercept_errors off;
    proxy_cache off;
}
```

Verify trusted peer handling with the actual ASGI launcher. Preserve Authorization, multipart boundaries, status, Content-Type and Retry-After. Avoid automatic POST retries and SPA fallback. Revalidate HTML, JS and CSS together on release. Keep APIs uncached. A longer proxy timeout alone cannot extend browser deadlines. Do not rely on an /arsha/ strip rule alone. If the visible UI has a prefix, all referenced origin-root routes must still belong to this app. Avoid unrelated root route collisions. Cross-origin API consumers need explicit CORS_ORIGINS and their own URL construction. Test real HTTPS microphone, camera and GPS prompts, denial and text-only operation in supported browsers and embedding contexts.

## Regression checks after a restart

* With two open browser profiles on one network, restart the worker and wait for a readiness poll. Confirm separate allowances without reloading. Verify that a stale cookie also renews on a rejected POST.
* In Pinecone mode, readiness requires vectors in the serving default namespace and a nonblank result for a filtered public_health query. An index with only untagged legacy records needs a governed reindex on a staging copy. Each fresh probe performs a real retrieval query. Check latency and query volume under load.
* Hold a report response open. Confirm Clear, history deletion and role changes are unavailable until the response completes. Switch conversations and verify the original receipt or recovery notice. Clear a completed conversation and verify that a new request omits the old conversation ID and refresh cannot restore its messages.
* During a staff SQLite write, verify that liveness and ordinary chat still respond. Confirm partial or empty Ollama replies record an unsuccessful generation.

## Acceptance and recovery

The chat page checks readiness immediately, with a five-second deadline through JSON parsing. Each tab waits 15 seconds after completion or failure before starting another poll. A timeout updates the status indicator and leaves chat available. Staff verification on both pages has a ten-second deadline. On timeout the user can retry manually. Closing the chat role dialog or changing its selection or token cancels pending verification.

* Use /health/live for process life only. For traffic admission require /health/ready (or its /health alias) to return HTTP 200. It requires a completed pipeline, positive live vector count, the configured Ollama tag and a readable, nonempty hotspots table with the serving columns. Check `pipeline_loaded` and `structured_data_ready` separately when diagnosing 503. Independent checks run concurrently with a three-second wait per dependency. Use a five-second external probe timeout. A timed-out synchronous operation can continue, so overlapping polls share the outstanding check.
* With default preload, ordinary pipeline requests receive a retryable 503 during initialization. Location and clarification shortcuts and the report workflow remain separate. After a failed build, a readiness poll or ordinary ask can trigger another background attempt after 15 seconds. With `ARSHA_PRELOAD_PIPELINE=0`, intentionally warm the private instance with a synthetic greeting via POST /ask before polling readiness. Allow time for cold model initialization. Health checks alone will not build a lazy pipeline.
* After readiness succeeds, run `python scripts/check_chat_ready.py --port 8000` on the API host with the instance still out of rotation. Require exit code 0 and recheck readiness before opening traffic. This one-shot gate sends four anonymous synthetic chat requests and checks greeting, labelled demo SQL, governed application-help evidence and general generation. It consumes normal request quota. Do not run it on every health poll. It prints only the failed stage or a success summary. If it fails, keep traffic closed and verify the indicated dependency. Model tag presence alone cannot prove inference. Check the full health corpus in staging separately.
* After startup, a dependency outage returns 503 on readiness. Direct requests can still use available deterministic routes and existing fallback paths. Keep the public routing gate in place. Do not restart-loop on a dependency outage. Restart after replacing an empty index to refresh the in-memory retrieval state.
* With a clean browser verify /ui, /static/app.js and /static/style.css have the intended MIME types. Test the eleven synthetic cases in tests/deployment_browser.cjs on staging. Verify one POST per action, nonblank visible replies in the right language, correct demo notice and official-data limitation, follow-up, refresh, New Chat, no stale cross-role answer, retry and enabled controls. Verify anonymous session, restricted staff access and report-only submission using disposable records. Inspect only status, sanitized IDs, timings and types. Do not export raw HAR or chat storage.
* If no POST appears, check asset path, JS errors, storage permissions and form initialization. If the edge sees it but the API does not, check host, upstream route, method, redirects, size and timeout. HTML 200 suggests a fallback. For 400/422 check schema and lengths. For 401/403 verify identity and scope. For 413 check both limits. For 429 wait for Retry-After and check shared peer addressing. For 502/504 compare edge duration with backend completion. For 503 inspect readiness, exact model tag, vector count and safe error type. For 500 inspect startup, permissions, cache availability and serialization. For JSON 200 with missing UI output check sanitized answer, active conversation, body completion and asset version.
* Drain before restart. In-flight work can finish after a disconnect. Reconcile report receipts with authorized staff before resubmission. Conversation hints and quotas reset on process replacement. Verify persistent counts, test retrieval, then reopen gradually. If regression occurs, stop routing, preserve sanitized diagnostics, restore the previous matched code, UI, environment, caches and index. Restore SQLite and uploads from a consistent stopped snapshot only with an approved plan for intervening writes. Verify schema compatibility, health and smoke tests before reopening. Never reset databases as a troubleshooting step.

## Shared networks and model capacity

Run one API worker. Limits and the anonymous quota cookie key are process-local. Restart after changing the environment. The defaults below are starting values for staging.

* A visit to /ui or /static/index.html sets a session-only HttpOnly cookie named arsha_quota. It groups tabs for rate limiting only. Browser profiles get 30 asks and 10 reports per 60 seconds by default. Configure PUBLIC_ASK_RATE_LIMIT_REQUESTS, PUBLIC_REPORTS_RATE_LIMIT_REQUESTS and PUBLIC_RATE_LIMIT_WINDOW_SECONDS. Clients without a valid cookie share one fallback allowance per observed IP. After a restart, open tabs renew a stale cookie on the next readiness poll or chat/report POST, including a 429. The first POST before renewal still uses the shared fallback allowance.
* All browsers and fallback clients behind the same observed IP also share PUBLIC_NETWORK_ASK_REQUESTS (300) and PUBLIC_NETWORK_REPORT_REQUESTS (100) in that window. Preserve the actual peer at the proxy. Keep the UI private and uncached. A 429 includes Retry-After in seconds. The counters cover submitted attempts including busy responses. A quota rejection does not debit either counter.
* INFERENCE_MAX_CONCURRENT defaults to 2 across ordinary chat pipeline work and optional vision generation. Excess chat requests return 503 with metadata.error_type inference_busy and Retry-After 5. Let the user retry manually. Busy photo assessment falls back to indeterminate and the report remains eligible for human review. A disconnected client can leave work running until completion. The slot remains occupied during that work. Expired chat work skips pipeline startup. The inference budget does not interrupt an already running synchronous operation.
* Before rollout, test several independent browser profiles on the same Wi-Fi, including a refresh, a burst above capacity, a photo report and recovery. Compare successful responses, 429, busy 503, model memory, and time to visible answer under realistic load. Reduce slots to 1 if the model server serializes requests or runs out of memory. Increase only after measuring headroom. Extra workers multiply quotas, model memory and slots.

## Diagnosing POST /ask failures

Match the response header X-Request-ID to request_id in logs/ask_timing.jsonl (or the ARSHA_LOG_DIR directory). Use the UTC timestamp as well if the client reuses a UUID. The API generates a UUID when the supplied identifier is missing or unsuitable for logs. The file is written after response handling, so a record may appear shortly after the HTTP response.

* status records the HTTP status at response start. If a request ends before headers it can be null, or 500 for an unhandled server error. Check failure and response_complete as well. A 200 with response_interrupted means the body failed after headers. A true completion flag means the application handed the final body to the server. Confirm browser receipt separately with proxy and client evidence.
* stages_ms.response_start measures elapsed time to headers. total_ms includes application ingress through the final body or interruption, excluding the log write. The stage timings can overlap.
* response_validation indicates an invalid server result. request_validation indicates invalid client input. Distinguish rate_limited (429) and inference_busy (503) from pipeline_not_ready, retrieval_failed and llm_unavailable. Use only IDs, times, stages and error categories for support.
