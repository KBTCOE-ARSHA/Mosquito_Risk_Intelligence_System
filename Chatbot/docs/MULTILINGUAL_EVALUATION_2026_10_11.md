# EN/HI/MR evaluation — 2026-10-11

## Scope and reproducibility

The tracked `eval/multilingual_contract_cases.json` matrix contains 15 equivalent
question groups in English, Hindi and Marathi (45 requests). It covers capability
help, report submission help, location privacy, human review, prevention, dengue
symptoms, NMC guidance, synthetic hotspots, ward/year queries with Devanagari
digits, unavailable official hotspots, live weather/prices, chat mutation
requests, unrelated general knowledge and mixed-language prevention.

`eval/multilingual_contract.py` exercises the actual pipeline entry point with
model availability disabled and observes the request before handler execution.
It checks language, capability, corpus domain and structured query validation.
This is a routing evaluation, not a retrieval or answer-quality evaluation.

`eval/live_multilingual.py --phase after --contract --output PATH` exercises
`/ask` through TestClient with the actual local Chroma index, reranker and Ollama.
It uses a temporary citizen-report database and checks zero report rows after
every request. `--category CASE_ID --trials N` repeats one tracked case. The
contract mode does not depend on old, ignored baseline files. Traces under
ignored `eval/reports/` contain deliberately selected public test questions,
authorized retrieved evidence and model output for diagnosis; they are not
ordinary production logs and must not be used for real private questions.

Live checks include response status, language, routing, authorized document
evidence, corpus separation, synthetic disclosure, report side effects, and
selected semantic requirements for these questions. These are deliberately
stronger than “HTTP 200 and some Devanagari text.” They are not comprehensive
linguistic or medical validation. GENERAL still uses model knowledge, and its
metadata must not be interpreted as documentary verification.

## Reproduce, then fix

1. The initial offline matrix passed **42/45**. Marathi privacy and report-action
   questions were classified as Hindi; `प्रकाशसंश्लेषण म्हणजे काय?` reached RAG
   rather than GENERAL without model translation. The initial regression run
   produced **5 failures, 44 passes**, including direct language reproductions.
   Added whole-token Marathi cues and the Marathi definition suffix to the
   existing guarded general-question rule. Mosquito, official, local/current,
   help and protected-data checks retain precedence. The offline matrix then
   passed **45/45**.
2. The first actual-model matrix exposed incorrect Hindi report instructions,
   loss of the chat/report GPS distinction, invented review roles, and Marathi
   help refusals despite useful authorized source text. Six deterministic
   pipeline regressions reproduced the bad answers/refusals before the fix.
   The existing bounded localization path now covers these narrow HI/MR help
   questions only when **every complete supporting sentence** is present in
   already-authorized application-help evidence. It preserves the real
   `Submit citizen report` action label, optional photo/GPS when notes exist,
   separate chat/report storage, and human review. Normal citation, grounding,
   language and evidence checks still run. Missing, negated, wrong-domain or
   protected support does not enable the translation. Specific follow-up
   questions are not replaced with generic submission instructions.
3. Hindi report-verification wording matched submission help before review help.
   A narrow exclusion for `सत्यापन` corrects the canonical retrieval topic;
   both topics still use governed application-help RAG.
4. Actual Hindi and Marathi photosynthesis answers incorrectly described
   mosquitoes. Inspection showed that GENERAL prompts and their wording retry
   appended mosquito/dengue-specific vocabulary and prevention instructions.
   Two prompt regressions failed before those health-specific instructions
   were excluded from GENERAL. Domain/authorization guards remain unchanged.
   A prompt correction alone is not a guarantee of model factual accuracy.

The second reproduction suite produced **8 failures** before these help/prompt
changes. The subsequent focused/affected multilingual, help, domain, general and
localized-recovery matrix passed **225 tests**. This includes tests excluding
restricted evidence before prompting and bounded answer construction.

## Live baseline

Configuration: existing `llama3.2:3b`, governed local Chroma **682 chunks**, real
embedding/BM25/reranking pipeline. No corpus, model configuration, downloads,
frontend or report-workflow changes. The installed local Ollama server was
started for this evaluation because it was initially unavailable.

The first 45-request run was made after the three offline routing fixes but
before the help and GENERAL prompt fixes. Its original lightweight checks passed
**38/45**. Rescoring the same saved responses using the stronger semantic checks
passed **32/45**. This rescoring does not change the observed responses.

Baseline failures: Hindi report help; English/Hindi/Marathi privacy completeness;
Hindi/Marathi review help; Marathi report help; Hindi/Marathi dengue symptom and
NMC guidance refusals; Hindi/Marathi general-knowledge topic errors. The English
privacy response correctly stated that precise chat GPS is not stored but
omitted the report-coordinate distinction. Health model outputs lacked required
citations after the bounded retry and some wording was garbled; they were safely
refused. Citation requirements were not relaxed.

Raw evidence:

- `eval/reports/multilingual_contract_before_2026_10_11.json`
- `eval/reports/multilingual_contract_after_2026_10_11.json`
- `eval/reports/multilingual_live_contract_before_help_2026_10_11.json`

## Environment

The pre-existing isolated `.test-deps/security` provides the missing Starlette
dependency. No global packages were changed. Native library startup is variable
on this Windows host; successful runs preload PyTorch outside the sandbox.
An initial live startup and a later concurrent live/full-suite attempt did not
complete initialization and were interrupted. These are not claimed passing.
The focused suites above completed; full-suite results must be reported
separately from those results.

## Follow-up through 2026-10-13

The next completed live run (`multilingual_live_contract_final_2026_10_11.json`)
passed **39/45** stronger checks, with zero report rows. All six HI/MR help
cases passed. Remaining failures were English privacy completeness, Marathi
dengue symptoms, HI/MR NMC guidance, and HI/MR GENERAL factual accuracy.
The Hindi dengue response happened to pass on this run; that was model
variation, not proof of a fix. The completed affected security, evidence,
context, location and authorization suite passed **146 tests**.

Four new pipeline regressions reproduced the remaining source-backed gaps.
The bounded recovery now also supports English GPS privacy, and translates
complete WHO symptom statements or the NMC mosquito-control sentence only
when the expected source and public-health domain are present. It introduces
no live operational numbers or new treatment/dosage rules. Negative tests
cover incomplete, negated, wrong-source and wrong-domain evidence. They also
exposed an older definition fallback matching the Marathi symptoms-question
suffix; symptom questions are now excluded from that definition fallback.

Two more failed regressions showed that GENERAL generation discarded the
already-normalized English question even when normalization had correctly
identified photosynthesis. The prompt now includes that existing normalized
wording as a terminology hint alongside the original HI/MR question, without
an extra model call or treating it as evidence. Factual correctness still
requires live evaluation; a prompt test does not establish it.

Latest focused run: **234 passed, 1 failed**. The failure was an old mock call
assertion expecting no optional normalized-question argument; it has been
updated. The new source recovery, negative evidence and topic-preservation
tests passed. Final focused/full and live results are pending.

On resumption the local Ollama server was no longer running; the installed
server was restarted after verifying a loopback application endpoint. Slow
Windows startup also affected unrelated LangSmith pytest-plugin imports.
Later test invocations use `-p no:langsmith_plugin` and explicitly insert
`.test-deps/security` for Starlette. No tests are deselected by disabling this
tracing plugin. Interrupted startup/full-suite attempts are not successful
validation results.
