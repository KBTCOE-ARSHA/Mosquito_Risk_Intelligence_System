# Verification results · 13 December 2026

## Independent execution · Windows 11 x64 build 26300

The sections below this execution record are historical. All counts are separate overlapping runs. PowerShell used disposable copies under Chatbot/.pytest_tmp/v13, empty dotenv, HF_HUB_OFFLINE=1 for tests, telemetry off, synthetic SQLite from scripts.bootstrap.prepare_structured(False), and loopback only for application requests. No Git history or parent repository metadata was inspected. The installed baseline used Python 3.13.2, SQLite 3.45.3, FastAPI 0.141.1, Starlette 0.46.2, Pydantic 2.13.4, Uvicorn 0.34.3, pytest 8.4.2, torch 2.13.0, sentence-transformers 5.6.1, Chroma 1.5.9, LangChain 1.3.14, community 0.4.2, core 1.5.3, splitters 1.1.2, Node 22.17.1, npm 11.5.2, Playwright 1.63.0 and Chrome 158.0.8127.109. Ollama daemon version unavailable.

| Command in disposable copy | Outcome | Exit |
|---|---|---|
| python -m pytest tests -q -rs --tb=short, baseline | 1,684 passed, 10 failed, 0 errors, 2 skipped, 3 deprecation warnings | 1 |
| python -m pytest -q, eight deployment modules listed below | 88 passed, 1 warning | 0 |
| node node_modules/@playwright/test/cli.js test, baseline | 44 passed | 0 |
| Additional Chrome replay against unmodified UI | HTTP 422 and literal object placeholder reproduced | 0 |
| python -m pytest -q, authorization retrieval, integration boundary, observability, async reports and rate limits | 53 passed, 1 warning after fixture repairs | 0 |
| python -m pytest tests/test_report_async.py tests/test_report_async.py tests/test_rate_limiting.py -q | 22 passed, 1 warning | 0 |
| Playwright -g D07 before adding interrupted-stream case | 4 passed | 0 |
| python -m pytest -q, deployment modules plus test_latency_model.py and test_security_hardening.py | 127 passed, 1 warning | 0 |
| python -B scripts/deployment_audit.py edges | worker completed after timeout, serialization 500 matched log, recovery 200 | 0 |
| python -B scripts/https_concurrency.py | 30 requests matched timing rows, TLS 1.3 | 0 |
| npm ci --no-audit --no-fund in clean copy | 3 packages installed | 0 |
| python scripts/check_chat_ready.py --port 18961 | failed readiness with inactive Ollama | 1 |
| python -m pytest tests -q -ra --tb=short, installed baseline interpreter after repairs | 1,699 passed, 0 failed, 0 errors, 2 skipped, 1 warning in 417.85 s | 0 |
| Same suite with the Windows development lock | 1,699 passed, 0 failed, 0 errors, 2 skipped, 1 warning in 523.03 s | 0 |
| Fresh tests before isolation repair, six modules including async reports | 58 passed and 4 setup errors from the missing limiter | 1 |
| Locked repeated report, rate and timing fixture group | 25 passed, 1 warning | 0 |
| python -m pytest tests/test_report_async.py -q | 5 passed, 1 warning | 0 |
| python -m pytest -q tests/test_report_human_review.py tests/test_dashboard_security.py tests/test_local_server_fixes.py tests/test_ui_smoke.py after staff receipt change | 97 passed, 1 warning | 0 |
| python scripts/bootstrap.py --require-ollama in disposable copy | Rebuilt 682 chunks from 40 files. Failed Ollama tag inventory | 1 |
| python scripts/bootstrap.py --check after preparation | Imports, database and retrieval passed. Warnings for Ollama, staff and browser tooling in this copy | 0 |
| node node_modules/@playwright/test/cli.js test after staff receipt change | 49 passed, 0 failed or skipped in 17.5 min including slow runner teardown | 0 |

A repeat with --reporter=list passed all 49 and exited 0 in 12.0 min. An additional supervised diagnostic recorded 49 individual passes but reached its 360 s process cap during teardown (launcher 124). No aggregate count includes this run. Budget separately for test-runner shutdown.

The full Python runs used copies staged before the final staff receipt edit. The 97-test group and browser run included that edit. An intermediate wider suite passed 1,698 with one obsolete static 503 assertion and two skips. The local-server module then passed 11 checks. The first Chrome rerun after correcting duplicate live-region locators had 47 passes, one report verification timeout, and one serial test left unrun. A second run reproduced it. A targeted launch overlapped an occupied test port and was discarded. The final run used a separate loopback port. No application or test deadlines were increased. The final Chrome count includes the intercepted cases, real FastAPI routes with offline dependencies and local failure servers. The HTTPS proxy replay below is separate.

### Installation and real retrieval

Windows CPython 3.13.2 in a clean venv, python -m pip install -r requirements.txt and python -m pip check succeeded. Required imports, synthetic initialization, TestClient liveness and UI returned successfully. The intentionally unprepared instance returned readiness 503 and rejected an excessive question with 422. A second fresh environment used [offline hash installation](docs/DEPLOYMENT_RUNBOOK.md#release-environment). Both uv pip check invocations passed for 138 runtime and 145 development packages. Locked FastAPI 0.168.0, Starlette 1.10.0, Pydantic 2.14.4, Uvicorn 0.56.0, Chroma 1.5.9, torch 2.15.0, sentence-transformers 6.3.0, transformers 5.27.1, LangChain 1.6.0 and pytest 9.2.0 were resolved from downloaded wheels. The browser used the project Playwright runner. An independent npm ci copy also ran the browser tests. No cross-platform or GPU claim is made.

An additional isolated TestClient run used the rebuilt index, actual offline model weights and the locked interpreter. The cold lazy SQL request took 76.51 s, well beyond the browser deadline. The next reporting and mosquito questions took 2.54 and 2.62 s. All three passed scripts/check_chat_ready.py valid_reply for the corresponding capability and returned 200. These direct checks do not replace the failed live admission gate. No representative model throughput or reliable peak RAM measurement is available.

Initial deployment modules under tests are test_api_reliability.py, test_bootstrap_freshness.py, test_bootstrap_ollama.py, test_chat_admission.py, test_inference_capacity.py, test_rate_limiting.py, test_request_timing.py and test_ollama_readiness_f11.py. Baseline skips were absent historical evaluation reports and unconfigured optional Pinecone. Warnings included LangChain community, Chroma and embedding deprecations. Early intermediate runs exposed the obsolete UI smoke assertion (collection exit 3), stale timeout code in a concurrently refreshed test copy, and text locators matching the accessible announcer. Use a single immutable copy per run. Initial sandbox name resolution failed for pip, npm and Hugging Face. Authorized network retries fetched dependencies into the disposable workspace.

### HTTPS and capacity

One Uvicorn worker, 10 HTTPX sessions on one IP, two shared slots and 750 ms simulated overlap with offline answers. Each 200 was checked for capability, language and expected answer fragment. Each busy response returned 503, inference_busy and Retry-After 5. No unexpected responses, timeouts or 429s in this exercise. Quotas were tested separately. The 18 valid responses include nine explicit retries. Median 799.5 ms, maximum 1,398 ms. The 12 busy responses took 11–76 ms. Liveness took 3–11 ms. Samples per wave are too small for capacity planning.

| Initial clients | Valid | Busy | Successful ms |
|---|---|---|---|
| 1 | 1 | 0 | 1398 |
| 2 | 2 | 0 | 792, 792 |
| 3 | 2 | 1 | 800, 799 |
| 5 | 2 | 3 | 784, 811 |
| 10 | 2 | 8 | 807, 807 |

### Local proxy replay

Disposable Node HTTPS proxy, Chrome, Uvicorn, copied local Chroma, actual MiniLM embedding and reranking, seeded SQLite, Ollama unavailable. First observed pipeline-loaded times were 92.773 s and 230.138 s after launch, including polling and concurrent installation load. Neither was full readiness. Single samples for greeting, SQL, Hindi and Marathi capability replies took 746, 251, 149 and 103 ms. Application help and mosquito queries returned 5 and 6 evidence entries in 26,163 and 25,264 ms. The general query failed with 503 in 21,161 ms. All three model attempts failed. These observations preceded the connection bound. One post-restart capability reply took 424 ms. See [verification](docs/DEPLOYMENT_VERIFICATION.md) for post-change timing and durability limits.


## Historical local checks

These are separate local runs with overlapping coverage. Counts describe each run individually.

| Change | Verification | Outcome |
|---|---|---|
| Browser startup | Saved history, storage denial, quota exhaustion and malformed reports | 5 Chrome and 43 Python checks passed after seeding the disposable test database |
| Ollama bootstrap | Simulated generation, readiness and index freshness | 41 Python checks passed. HTTP 503 produced a warning in demo mode and a failure in strict mode |
| Shared networks and capacity | Browser isolation, network caps, occupied slots, cancellation, recovery and retry hints | 98 Python and 7 Chrome checks passed |
| HTTP timing | Request validation, rate limiting, dependency failures, response validation, interrupted bodies and failed log writes | 61 Python checks passed. Uvicorn returned and recorded 500 for a malformed response, followed by a successful 200 |
| Browser deadlines | Stalled headers and JSON bodies, polling recovery, sign-in retry, dialog cancellation and existing chat/report deadlines | 12 Chrome and 63 Python checks passed |

Chrome used mocked responses and a local HTTP fixture. The Python runs used isolated copies and fixtures. The complete suite and live benchmark were not rerun as part of this verification. The [staging checks](docs/DEPLOYMENT_RUNBOOK.md#acceptance-and-recovery) still require the deployed origin, live model, real retrieval, persistent storage and representative traffic.

## Local HTTPS concurrency · 13 December 2026

Run `python -B scripts/https_concurrency.py` from Chatbot with the development dependencies and `cryptography` installed. The harness uses an isolated source copy, temporary certificate trusted only by the test client, synthetic SQLite data and a single Uvicorn process on loopback. It uses ten HTTPX cookie jars on one IP. The TLS 1.3 handshake, certificate and hostname verification, secure session cookies, UI and JS/CSS delivery succeeded.

| Simultaneous chat requests | HTTP 200 | Busy 503 | Observed response time |
|---|---:|---:|---|
| 1 | 1 | 0 | 1,217 ms |
| 2 | 2 | 0 | 784–788 ms |
| 3 | 2 | 1 | 843–844 ms for successes, 13 ms for busy |
| Third user's retry after 5 seconds | 1 | 0 | 770 ms |
| 10 | 2 | 8 | 791–793 ms for successes, 49–70 ms for busy |
| 4 successive pairs after waiting 5 seconds | 8 | 0 | 780–897 ms |

All 25 POST /ask outcomes matched request IDs and status codes in the timing log. Successful replies passed capability, language and text checks. Each busy response included Retry-After 5. The test driver retried the busy requests. The UI leaves retries to the user. Liveness returned 200 throughout, with a maximum observed client time of 98 ms.

Two overlapping targeted Python runs passed 106 and 115 checks respectively, each with one warning. Coverage included generation failures, database worker dispatch, stale quota renewal, report workflows and simulated Pinecone namespace and evidence checks. Chrome passed all 40 cases in chat-report-separation.spec.js including pending report controls and Clear followed by a new question and reload. No active public staging URL was available.

The offline dependencies and 750 ms artificial delay exercise concurrency controls. These times do not predict Ollama performance. Readiness correctly returned 503 in this offline setup. Public TLS, proxy routing, real inference, browser rendering and sustained campus traffic still require target-host verification.

## Historical 37-case benchmark

> **Historical snapshot (2026-08-22).** These live-LLM benchmark numbers predate the
> Phase 7 workflow and stabilization work and have not been re-run. Current local checks appear above.

**Benchmark Dataset**: `eval/golden_dataset.json` (v2.1, 37 canonical cases)  
**Evaluation Date**: 2026-08-22  
**Runtime**: Local Ollama `llama3.2:3b` | Embeddings `all-MiniLM-L6-v2` | Reranker `cross-encoder/ms-marco-MiniLM-L-6-v2`

## Summary Metrics

- **Routing Accuracy**: **100.00%** (37/37 intents classified correctly)
- **Ground Truth Answer Match**: **91.89%** (34/37 exact entity/numeric/refusal matches)
- **Structured Value & Entity Match**: **96.30%** (calculated metrics and SQL filters)
- **Retrieval Document Hit Rate**: **100.00%** (12/12 guideline target docs found)
- **Retrieval MRR**: **0.8542**
- **Retrieval Recall@1 / Recall@3 / Recall@5**: **75.00% / 91.67% / 100.00%**
- **Claim Lexical Grounding Score**: **96.72%** (sentence token overlap >=60% against retrieved context)
- **Average Cost per Query**: **$0.00** (local Ollama execution)
- **P50 Latency**: **5.08s** | **P95 Latency**: **10.51s**

## Metric Scope & Measurement Disclaimers

1. **Claim Lexical Grounding**: Measures lexical token overlap between generated answer sentences and retrieved prompt context. This is a deterministic lexical heuristic; it does **not** constitute proof of zero semantic hallucination.
2. **Retrieval Recall & Routing**: Recall@k and routing accuracy measure retrieval hit rate and intent classifier performance, not overall end-to-end chatbot accuracy.
3. **Synthetic Data Provenance**: Structured and hybrid query metrics evaluate retrieval against `data/structured/hotspots.db`, which is synthetic/demonstration data generated by `src/seed_db.py`, not official Nashik Municipal Corporation surveillance records.
