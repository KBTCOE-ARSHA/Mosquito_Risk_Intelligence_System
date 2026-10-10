# Local inference latency and model flexibility — 2026-10-10

## Reproduced bottleneck and fix

The original final-code live trace for the Hindi official-hotspot `/ask`
request was **46.16 s** end to end: one `llama3.2:3b` call used **46,078.35
ms**, SQLite/provider used **21.79 ms**, and the rest of the request used
about **43.73 ms**. The discarded generation consumed **4,095 prompt tokens
and 1,024 output tokens**. The strict fact/provenance layer then returned its
canonical synthetic answer. This is measured generation waste, not SQL delay.

A fresh pre-change repeat took **28.80 s**: model **28,553.01 ms**, provider
**65.92 ms**, same canonical fallback. Its raw model text wrongly named
unverified official hotspots and was discarded. The saved trace is
`eval/reports/latency_before_hi_official_2026_10_09.json`.

The synthetic STRUCTURED_SQL path now returns its already verified and
localized server answer directly. A post-change repeat took **0.15 s** from
TestClient, with **zero model calls**; timing stages show provider **60.31
ms**, deterministic answer construction **25.79 ms**, language normalization
**9.59 ms**, routing **10.59 ms**, and total `/ask` **131.11 ms**. The
answer, all numeric values, human/official boundary and demo/synthetic notice
were unchanged. The trace is
`eval/reports/latency_after_hi_official_2026_10_09.json`.

The new `logs/ask_timing.jsonl` records safe stage durations, request IDs,
route, status, model-call counts, token counts and Ollama durations. It contains
no question, prompt, response or identity text. Stages may overlap or nest;
they should not be summed to reconstruct total latency. It covers auth,
language normalization, routing, provider, dense search, BM25, reranking,
prompt building, generation, verification, bounded fallback and total time.

## Model work and retry policy

| Path | Model calls after change | Reason |
| --- | ---: | --- |
| SYSTEM_INFO / conversational | 0 | Deterministic contract. |
| Synthetic STRUCTURED_SQL | 0 (was 1) | Canonical facts and disclosure already complete. |
| Other STRUCTURED_SQL provider | Up to 1 | Model wording remains checked against authoritative values. |
| RAG | Usually 1, at most 2 | One same-evidence language/form retry only while under the 20 s retry budget; no factual or timeout retry. A safe model-only fallback is possible only for an on-topic refusal with budget left or after no authorized documents were found. |
| HYBRID | 1 | Combines SQL facts and authorized documents; SQL numbers remain canonical. |
| GENERAL | 1, at most 2 for language/form | Optional pre-existing self-review can add one more when explicitly enabled. |

An uncommon untranslated Marathi/Hindi query without a recognized domain
entity may use one separate model call for query translation before routing;
the content-free trace labels it `translation_generation`. The representative
matrix questions used deterministic normalization and incurred no such call.

Configuration is centralized in `TextModelProfile`: `LLM_PROVIDER=ollama`,
`OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_TIMEOUT` (default 50 s),
`OLLAMA_KEEP_ALIVE` (60 min), `OLLAMA_MAX_OUTPUT_TOKENS` (1024), and
`OLLAMA_TEMPERATURE` (0.1). A request-scoped `ASK_INFERENCE_BUDGET_SECONDS`
(55 s) caps each generation, including a second wording attempt, to the
remaining chat budget. Business routing and verification use the text
client interface without model-name branches. The default remains
`llama3.2:3b`; the vision path is unchanged. A 60 s finite browser wait
allows a 50 s backend generation plus routing/retrieval margin; this is a UX
safeguard, not the structured-path speedup.

## Installed-model comparison

`eval/benchmark_local_models.py` used the same eight non-destructive `/ask`
questions per model, one pipeline, local Ollama and authorized corpus. Tests
included EN/HI/MR RAG, demo structured, official-data limitation, a general
domain question (routed RAG because evidence exists), the formerly slow Hindi
case, and an unrelated GENERAL boundary. TTFT is unavailable from the current
non-streaming API. RAM/VRAM was not reported because a reliable per-request
measurement was unavailable. Raw results:
`eval/reports/model_benchmark.json`.

| Installed model | Matrix | Warm RAG examples | Model-dependent failures | Decision |
| --- | ---: | --- | ---: | --- |
| `llama3.2:3b` | 8/8 | EN 8.39 s; HI 8.35 s; MR 10.00 s | 0/6 | Keep default: fastest measured with existing 19/26 quality evidence. |
| `gemma3:4b` | 8/8 | EN 11.86 s; HI 11.15 s; MR 11.56 s | 0/6 | Compatible, slower on this hardware/sample. |
| `qwen3.5:4b-q4_K_M` | 2/8 | Model-dependent requests around 53 s | 6/6 | Do not select: all generation attempts exceeded the 50 s limit; two deterministic SQL requests still passed. |

The first Qwen warm-up took **42.32 s**, including **28.08 s** reported model
load. Gemma warm-up took **28.89 s**, including **26.16 s** load. Baseline
warm-up was already warm in this run (2.92 s, 0.55 s reported load). The
Qwen trace originally counted fallback HTTP 200 responses as passes; the
saved result now flags failed model generations separately. `llama3.2:3b`
warm RAG completion measured roughly 28–31 output tokens/s, while Gemma
measured roughly 15. Qwen's short warm-up measured 10.55 tokens/s; timed-out
RAG calls have no reliable rate.

For a controlled baseline cold/warm test, `ollama stop llama3.2:3b` unloaded
the model, then `eval/model_warmth.py` sent the same short prompt three times.
First request **14.78 s** with **12.07 s load**; warm repeats **3.22 s** and
**3.26 s** with about **0.55–0.60 s** reported load overhead. This is separate
from Python pipeline initialization, which varied around **71–158 s** across
measured new processes while local embedding/reranker models loaded. Bootstrap
still warms the chosen text model and now uses configured keep-alive.

## 1/5/10 concurrency baseline

The current default model answered the same grounded Breteau Index query at
1, 5 and 10 concurrent `/ask` requests, with no report mutation. The saved
trace is `eval/reports/concurrency_baseline.json`. Percentiles use nearest
rank, so p95 equals the maximum for these small samples.

| Concurrency | Success | p50 | p95 | >35 s | >60 s | 429/5xx | Model calls |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1/1 | 9.37 s | 9.37 s | 0 | 0 | 0 | 1 |
| 5 | 5/5 | 18.87 s | 26.24 s | 0 | 0 | 0 | 5 |
| 10 | 10/10 | 28.28 s | 52.43 s | 4 | 0 | 0 | 10 |

At ten requests, reranking rose from **1.57 s** in the single-request case to
roughly **8.6–9.4 s** per request. Ollama HTTP duration reached **42.48 s**
while some model evaluation durations stayed near 3.6 s, indicating queue or
shared-resource wait. There is no explicit app inference semaphore today; in
this measured 10-request sample every request succeeded below 60 s. A new
rejecting bound would have turned successful requests into failures without
evidence of throughput benefit, so no queue service or semaphore was added.

## Verification status and limits

The first post-optimization 53-case live run passed 52/53. One repeated
English prevention answer used a malformed model citation and the tightened
retry policy returned an insufficient-information refusal, despite authorized
prevention evidence. Source-backed English recovery was added with the same
positive evidence matches already used for Hindi/Marathi; its focused offline
regression test passed. The full final-code live rerun is saved separately as
`eval/reports/latency_after_final_2026_10_10.json`.

Final-code live multilingual/demo regression passed **53/53**, with zero report
rows. Focused offline tests passed **66/66**; the full offline suite passed
**1,384** with **2 skipped**. Full Playwright passed **8/8**, including the
chat/report/chat state transition and a fake-clock check that chat waits past
35 seconds and aborts at 60 seconds. The first full offline run exposed eight
stale assertions for the intentional no-model synthetic SQL path and no-retry
factual rejection. They were updated; authoritative SQL still tests model
fact verification. `python -m compileall -q src scripts tests eval`,
`node --check static/app.js`, and `git diff --check` passed. Small-sample
model scores are not a quality guarantee
for unseen questions. The deterministic SQL fast path addresses the original
46.16-second case; cold pipeline startup and 10-request contention remain
hardware-bound client-testing considerations.
