# Live Ollama verification on 13 December 2026

Ollama was already running on loopback. Its inventory included llama3.2:3b (2,019,393,189 bytes). A direct generation returned Paris and completed. The strict bootstrap passed including generation and confirmed 682 indexed chunks from 40 files. It warned about optional browser tooling in the separate bootstrap copy. Playwright ran from the chatbot installation.

## Admission

The unchanged scripts/check_chat_ready.py passed on port 18963. Readiness reported the pipeline and structured data loaded. All four responses were HTTP 200. Times include model loading.

| Route | Time | Ollama calls |
| --- | ---: | ---: |
| Conversation | 100 ms | 0 |
| Structured SQL | 47 ms | 0 |
| Retrieval | 25.10 s | 1 |
| General | 2.82 s | 1 |

## Browser results

The first run recorded 45 passes, two failures and three serial cases left unrun. A focused run covered the remaining three successfully. Across both runs, 47 of 49 adapted existing cases passed. The extra live general-knowledge case also passed, checking a generation attempt and a rendered answer containing Paris. The server timing log recorded 29 successful model calls including admission, replay and diagnostics. A successful call does not guarantee answer quality.

- Multilingual chat failed on the second prompt. Two verifier rejections preceded an insufficient-information response to “How do mosquitoes breed?” The same prompt passed a separate replay. All 11 replay cases matched language and capability. Nine matched the expected answer fragment. A stagnant-water question received an off-topic answer. The mixed Marathi prompt produced पाण्याची instead of the literal पाणी. Report counts and submission checks passed on replay.
- The citizen smoke test rendered prevention guidance but timed out waiting for Sources. A repeat API request returned four source objects with document, chunk_id and page, plus five evidence entries. The renderer in static/app.js reads strings, title or source. None of the four labels qualified. A repair should supply safe public display names while preserving path filtering.

## Scope and evidence

Disposable copies under .pytest_tmp/v13 used synthetic data, an empty dotenv file, local retrieval caches and the locked interpreter. The live13 copy removed the canned chat handler, used the running test server and replaced fixed offline answer and citation expectations with live content and visible source checks. The delayed role-switch response was simulated in the browser. Photo assessment, some readiness checks, network faults and other intercepted responses remained fixtures. The runner allowed 720 seconds per test for multiple generations. Application deadlines were unchanged. No production code or tracked test files were edited.

Local evidence is in live13/admission.log, browser.log, remaining.log, replay.log, source-check.json and logs/ask_timing.jsonl under .pytest_tmp/v13, with bootstrap output in livepreflight/strict.log. The temporary server shut down after verification. The existing Ollama service was left running.
