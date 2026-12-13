# Verification results · 13 December 2026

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
