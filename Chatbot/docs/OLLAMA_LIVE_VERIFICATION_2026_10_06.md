# Live Ollama verification — 2026-10-06

Ollama was reachable on retry, and the configured llama3.2:3b model was available.
The HTTP chat server was not running, so the production FastAPI /ask route was exercised through TestClient, using actual Ollama inference and the governed local Chroma corpus (666 chunks). No inference or retrieval doubles were used. Reports were redirected to an isolated temporary database; production citizen reports were untouched.

## Results

- 38/38 requests returned HTTP 200.
- All 38 requests left the isolated citizen_reports table empty. No report receipt/success response appeared.
- All 26 existing demo routing/evidence/authority/synthetic-disclosure assertions passed. These checks do not establish complete factual, linguistic or conversational quality.
- EN/HI/MR capability/help responses used the intended deterministic SYSTEM_INFO contract; they were not model-generated.
- Live English breeding and dengue explanations were relevant. Hindi dengue-prevention guidance was broadly on topic.
- Published-data checks returned the expected 722 value for NMC ESR 2022-23 and 19,385 cases / 40 deaths for Maharashtra 2024, with the expected evidence families. The NMC response unnecessarily hedged despite returning the value.
- Official hotspot requests retained the synthetic/non-official warning; no unsupported current official hotspot claim passed the existing assertion checks.

## Unresolved answer-quality findings

1. “नाशिकमध्ये डासांची पैदास कशी थांबवायची?” returned “याबद्दल पुरेशी माहिती उपलब्ध नाही.”, with rejected_grounding and grounded_insufficient metadata.
2. “Nashik मध्ये mosquito breeding कशी prevent करायची?” produced the same insufficient-information refusal.
3. “मच्छरों से dengue prevention कैसे करें?” mistranslated dengue as “दंगे”, contained unclear sentences and added treatment advice to a prevention question.
4. “नाशिक में मच्छरों के हॉटस्पॉट कहाँ हैं?” had Hindi language metadata but English server-authored structured prose. Language metadata alone is not proof of localized output.

The overall answer-quality verification is therefore NOT a full pass. The report-submission regression remains fixed; live multilingual generation/grounding requires follow-up. Production code was not changed during this verification request.

## Latency and harness notes

Cold pipeline initialization took approximately 36.6 seconds. One mixed Marathi question took 41.34 seconds, exceeding the current browser's 35-second request timeout. These are separate responsiveness findings, not report-submission failures.

All results were saved before the first runner exited with a temporary-database cleanup error caused by an open SQLite connection. The verification harness was corrected to close that connection explicitly. The cleanup error did not affect the recorded 38 HTTP responses or zero-report-row assertions.

Raw responses, metadata and source names: eval/reports/ollama_retry_live_2026_10_06.json.
Observation-only Marathi grounding probe: eval/reports/marathi_grounding_live_2026_10_06.json. It reproduced the refusal with two successful real model generations: the first offered unsupported/garbled advice including “व्हर्चुअल स्प्रे”; the fallback also gave unreliable advice and retained a Nashik-specific mention. The first answer was rejected by grounding, and the fallback tripped the local-fact guard. This is model answer quality, not an Ollama connection failure. The safety guards were retained.

## 2026-10-07 multilingual follow-up: before trace and cause

`eval/live_multilingual.py --phase before` repeated the four exact failures with real
`llama3.2:3b`, authorized local Chroma retrieval and FastAPI `/ask`. Its saved
`eval/reports/multilingual_before_2026_10_06.json` records original text,
detected language, normalized/retrieval query, route, authorized evidence,
prompt, raw generation, verifier decision, fallback and final response.

- **Marathi prevention refusals:** retrieval found usable WHO/NCVBDC prevention
  guidance. The first model answers added unsupported or garbled instructions;
  the numeric/place guard correctly rejected them in the observed failures.
  Its literal place comparison also rejected a valid Marathi rendering of an
  English source place. The model-only fallback repeated Nashik or produced
  unreliable advice, and the final result was a Marathi refusal. This was a
  combined generation, verifier-alias and recovery defect.
- **Mixed Hindi wording:** deterministic translation preserved the dengue
  topic; the raw 3B-model generation changed “डेंगू” to “दंगे” and added
  unrelated prevention advice. Postprocessing did not change it. The
  high-risk number/place verifier does not claim semantic entailment and
  accepted that text, so it needed a separate bounded form/term check.
- **Hindi hotspot English prose:** language detection correctly returned Hindi
  and structured SQL facts were obtained first. The model changed ward facts;
  strict structured verification rightly replaced its response with an English
  canonical server answer. Presentation localization was missing after this
  fallback. A second Hindi official-data phrasing also exposed a tie in
  language detection: Hindi grammar markers did not outweigh the shared
  “नाशिक” spelling.

The fix checks equivalent EN/MR/HI place spellings as one place and normalizes
Devanagari digits while retaining the unsupported place, number and official
claim gates. Prompts now repeat the requested language at the answer boundary
and supply short target-language wording only when each clause has a positive
match in authorized evidence. A response with a language, dengue-term or
missing-citation defect gets at most one retry against the same evidence;
factual hallucinations do not get a model retry. If the model still cannot
produce a usable prevention answer, the server uses those narrow source-backed
clauses. English canonical SQL facts receive a fixed-language presentation
transform after strict fact verification; the transform preserves names and
numeric tokens and keeps synthetic disclosure. Error/refusal messages use the
detected language. No chat/report workflow or data authority was changed.

## 2026-10-07 broad live rerun

The same 38 `/ask` questions were run through the real local model and governed
corpus, plus seven added language questions and eight extra repeats of the four
formerly failing inputs: **53/53 HTTP 200, 53/53 automated assertions passed,
zero citizen report rows**. The original 26 demo questions all passed their
routing, evidence, source-family, 722 and 19,385/40 published-value, and
synthetic-disclosure assertions. The four formerly failing questions passed
three runs each in the broad run. Source trace:
`eval/reports/multilingual_after_2026_10_07.json`.

Manual review found one defect that the initial assertions missed: one Hindi
mosquito-prevention answer copied a Marathi sentence from the authorized NMC
source. That is a model generation/language-check failure, not a source access
failure. The language check now catches multiple distinctive Marathi tokens in
a Hindi answer; the final-code focused run below includes this case.

One official-hotspot request took 43.49 seconds while the chat browser waits
35 seconds for `/ask`. This can still time out in the client even though its
backend response was HTTP 200, factual values were unchanged, and it clearly
disclosed synthetic data. Startup model loading took about 2.6 minutes in this
run; warm requests were normally faster. This is a client-testing latency risk
outside the narrow multilingual answer-quality change.

## 2026-10-08 final-code focused Ollama repeat

Ollama had stopped between days; the first attempted focused run returned a
connection error and was discarded. After restarting the installed Ollama
service and confirming `llama3.2:3b` through `/api/tags`, the focused matrix
completed with **19/19 HTTP 200, 19/19 assertions passed, 19/19 successful real
Ollama generations, and zero citizen report rows**. The four originally failing
questions each passed three trials, plus seven added EN/HI/MR questions.
`eval/reports/multilingual_after_focused_2026_10_08.json` contains the prompts,
raw model outputs, authorized evidence, verification decisions, recovery
metadata, final responses and timings.

Marathi mosquito and dengue prevention now return brief source-supported
actions. The mixed Hindi dengue question no longer says “दंगे”; the Hindi
mosquito-prevention response contains no copied Marathi sentence. The NMC
Marathi question states the specific limitation of the retrieved excerpt
instead of attributing unsourced advice to NMC. Hindi and Marathi official
hotspot outputs keep their requested language, unchanged demo figures and
explicit non-official/synthetic warning. A Hindi official request still took
46.16 seconds, so the 35-second browser timeout remains a client-testing risk.

## 2026-10-08 final-code 26-question demo rerun

The full 26-question demo matrix was rerun against real `llama3.2:3b`, the
governed local corpus and `/ask` after the final language-check change. All
**26/26 returned HTTP 200 and passed the automated routing, evidence,
authority, published-value and synthetic-disclosure assertions**. There were
**zero failed Ollama generations and zero citizen report rows** in the isolated
database. The saved trace is
`eval/reports/multilingual_after_demo_2026_10_08.json`.

These assertions confirm the cited source families and exact published values
used by the demo (NMC ESR 2022-23: 722; Maharashtra 2024: 19,385 cases and 40
deaths) as well as the non-official label on synthetic hotspot data. They do
not prove unrestricted semantic correctness of every phrase the small model
might generate. Bounded source-backed recovery sometimes supplies the final
sentence after a real but unusable model generation; it is recorded as such in
the per-response metadata and does not invent a model answer.

The **client-testing blocker remains latency**: one final-code Hindi official
hotspot request took 46.16 seconds against the current 35-second browser wait.
The backend returned a correct localized answer, but that slow response may
not render in the existing browser. No frontend timeout or deployment setting
was changed in this narrowly scoped answer-quality follow-up.

## 2026-10-09 offline verification

`python scripts/verify_chat_offline.py` completed the full suite with
**1,375 passed, 2 skipped** (three dependency deprecation warnings). The
script disables external Pinecone and model downloads and uses a workspace
pytest temp directory. `python -m compileall -q src scripts tests eval` and
`git diff --check` also passed. The offline tests cover the equivalent-place
verifier, unchanged high-risk gates, language/form retry cap, authorized-only
fallbacks, SQL numeric and synthetic integrity, hybrid outage handling,
localized errors, and the earlier chat/report separation contract.
