# Local Ollama verification after the browser fixes

13 December 2026 · Windows · llama3.2:3b · local Chrome

## Latest Python regression after dependency migration

**1,705 passed, 0 failures, 0 errors, 1 skipped, 0 warnings** across 1,706 tests. Pytest exited 0 in 388.46 seconds. The JUnit totals agree. All 185 checked source and test files matched the workspace.

| Previous finding | Resolution and coverage |
|---|---|
| Evaluation report compatibility skipped | The test now runs the actual evaluator with one offline case and checks the generated JSON against the existing consumer contract, including retrieval metrics and the added runtime metadata. It also checks archived JSON when present. No historical JSON was available for a direct comparison. |
| Live Pinecone smoke test skipped | No PINECONE_API_KEY was configured. The live check remains unchanged and skipped. A separate offline test passed for backend selection, existing-index reuse and default-namespace counts. No remote index was accessed or verified. |
| langchain-community deprecation | Replaced the deprecated package with langchain-chroma 1.2.0 and langchain-huggingface 1.3.0 in the tested lock. The basic loader now uses pypdf and UTF-8 text reading. The standalone chain uses the existing Ollama client. No warning filters were added. |

The three additional tests cover offline Pinecone behavior, document loading and the standalone chain. A separate check used cached all-MiniLM-L6-v2 weights to embed one sample document, persist the Chroma collection, reopen it and retrieve the expected text.

The run used a clean Python 3.13.2 environment under chatbot with the updated Windows development lock. The dependency check passed for all 146 installed packages. Existing environments need the updated requirements before running this revision. The suite used synthetic SQLite data and offline model settings. The live Ollama and browser results below predate this migration.

Command used was `python -m pytest tests -q -ra --tb=short --junitxml=regression.xml`. See the [pytest log](../.pytest_tmp/v13/maintenance/suite/regression.log), [JUnit results](../.pytest_tmp/v13/maintenance/suite/regression.xml) and [retrieval check](../.pytest_tmp/v13/maintenance/probe.log).

## Earlier live Ollama and browser verification

The earlier run passed all 51 browser tests in 7.2 minutes with exit code 0. All 11 multilingual prompts passed. The live citizen workflow displayed a source, and the reload regression confirmed path filtering and duplicate removal. The separate live general-answer test required a generation attempt and a rendered answer mentioning Paris. The application recorded 27 successful model calls across admission and browser testing.

## Earlier Python regression before dependency migration

**1,701 passed, 0 failed, 0 errors, 2 skipped** out of 1,703 tests. Pytest exited 0 in 196.01 seconds. The JUnit totals agree. One deprecation warning came from the langchain-community import in src/vectorstore.py.

The first run passed 1,700 tests with one failure and two skips. The Node harness in tests/test_ui_sanitization.py extracted the history functions without their new publicSourceLabels dependency. The harness now includes that helper and checks the exact saved labels, including a public document filename and exclusion of a private path. All 22 sanitization tests passed before the full rerun. No production code changed during this follow-up.

Two checks were skipped in that run. The evaluation compatibility test found no historical eval_results JSON files. The optional live Pinecone smoke test had no configured PINECONE_API_KEY.

The full run used Python 3.13.2 and pytest 9.2.0 in the locked Windows environment. A fresh chatbot copy used synthetic SQLite records, empty dotenv and offline model settings. Hashes matched all 184 checked source and test files. The earlier live Ollama and browser results are separate. The focused Python counts overlap the full suite.

The command was `python -m pytest tests -q -ra --tb=short --junitxml=regression.xml`. Local evidence includes the [final pytest log](../.pytest_tmp/v13/postfix-final/regression.log), [JUnit results](../.pytest_tmp/v13/postfix-final/regression.xml) and [initial failure log](../.pytest_tmp/v13/postfix-suite/regression.log).

## Live admission and focused regression results

Strict bootstrap passed with the current 682-chunk index and a completed model warm-up. The isolated preflight copy warned about optional browser tools. Playwright ran from chatbot/node_modules. The unchanged check_chat_ready.py exited 0. Readiness and all four response contracts passed.

| Route | HTTP | Elapsed | Model calls |
| --- | ---: | ---: | ---: |
| Conversation | 200 | 233 ms | 0 |
| Structured SQL | 200 | 56 ms | 0 |
| Retrieval | 200 | 4,641 ms | 1 |
| General | 200 | 2,352 ms | 1 |

The seven focused Python modules passed 135 tests with one dependency deprecation warning. The first collection attempt lacked the eval package in the temporary copy. The rerun included it.

## Changes and limits

- The renderer and saved history use the same filter for document labels. Known corpus paths yield a filename. Arbitrary paths and chunk identifiers remain hidden.
- Narrow English water questions can recover a cited response when the model fails verification or goes off topic and the authorized context contains matching evidence. The fallback depends on the indexed wording. Marathi checks recognize the inflected form पाण्या as well as पाणी.
- The test copy used real chat inference, synthetic structured data and isolated report storage. Photo screening, delayed role changes and intentional network failures retained fixtures. The live smoke assertions replaced canned fixture text. The 51 cases comprise 49 existing scenarios, one source regression and one live-only generation check.
- The first attempt used a 15-second Playwright action timeout and timed out on two responses. The final run used a fresh instance with a 60-second action timeout and a 720-second test budget for multi-request workflows. Application deadlines were unchanged. File hashes matched the workspace for all three production files.

Evidence under .pytest_tmp/v13 includes fix-final/admission.log, fix-final/browser.log, fix-final/logs/ask_timing.jsonl, fix-preflight/strict.log and fix-unit/unit.log.
