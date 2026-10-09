# ARSHA chat/report regression fix — 2026-10-06

## Reproduced defect and exact cause

Before production edits, Playwright submitted “नाशिकमध्ये डासांची पैदास कशी थांबवायची?” through the real UI against an isolated FastAPI server and reports database. The expected POST /ask was POST /reports. The screenshot displayed CITIZEN HOTSPOT REPORT, STATUS: PENDING VERIFICATION, and Hotspot Report Submitted Successfully.

The shared askForm submit listener in static/app.js called isReportIntent(query, hasPhoto, hasGps). That function treated any photo/GPS attachment as submission authorization, then matched prefixes and broad EN/HI/MR keywords. “डासांची पैदास” and “stagnant water” matched inside ordinary questions. The citizen-report navigation also wrote “Report: ” into the normal chat composer. /ask itself did not create reports; /reports legitimately persisted the unintended frontend request.

The old test_multimodal_routing.py duplicated an outdated classifier in Python instead of executing the current JavaScript. The report-to-queue tests explicitly expected attachments to authorize reports. Those conflicting assumptions have been replaced by explicit-action contracts and real browser tests.

English “What can you do?” already classified as SYSTEM_INFO when passed unchanged. “What is ARSHA?” was missing. Marathi/Hindi help could be mistranslated into prevention guidance before deterministic classification. Separately, substring language scoring matched Hindi “कम” inside Marathi “नाशिकमध्ये”.

## Final behavior

- Send and Enter always dispatch POST /ask, regardless of text, attachments, or whether the report feature is open.
- The separate Submit citizen report button dispatches multipart POST /reports. Navigation/sample report chips only open the feature; they do not send anything.
- There is no persistent report-mode routing flag. The request receives an explicit boolean from its event source. Completion/cancellation/navigation close the report feature; ordinary chat cannot inherit submission authority.
- Photo/GPS presence alone cannot create a report. Attachment-only chat Send requests no mutation. Preview labels state that attachments are sent only with the report action.
- SYSTEM_INFO recognizes the requested EN/HI/MR help phrases before model translation. A localized, deterministic capability contract describes education/prevention, dengue/malaria/chikungunya, authorized RAG, evidence-backed Nashik/NMC information, synthetic demo hotspot/risk values, supported languages, and separate reporting with human verification.
- Mosquito education uses authorized RAG first and the existing local Ollama fallback for safe general knowledge when authorized evidence cannot answer. Nashik-context prevention can use that fallback; official/current/quantitative/protected/operational requests cannot. Mixed-script domain questions retain deterministic routing rather than passing through unnecessary model translation.
- Structured/provider and hybrid answers retain authoritative values, fact verification, authorized evidence filtering, and server-authored synthetic disclosure. No LLM planner or new report mutation endpoint was added.
- The header uses uppercase ARSHA, bold sans-serif at 1.8rem (1.35rem on mobile), bright green #39ff70 on the existing dark theme.

## Verified examples

| Message | Route and behavior |
| --- | --- |
| What can you do? | SYSTEM_INFO; ARSHA capability/help contract |
| How do mosquitoes breed? | RAG; local-model educational fallback when evidence is absent |
| Are there hotspots in Nashik? | STRUCTURED_SQL/provider; synthetic demo disclosure |
| I saw stagnant water near my home. Is that dangerous? | RAG; prevention/risk guidance, no report |
| नाशिकमध्ये डासांची पैदास कशी थांबवायची? | Marathi RAG/prevention answer, no report |
| तू काय करू शकतोस? | Marathi SYSTEM_INFO/ARSHA help |
| डेंगू से कैसे बचें? | Hindi RAG/prevention answer, no report |
| नाशिक में मच्छरों के हॉटस्पॉट कहाँ हैं? | Hindi STRUCTURED_SQL/provider with demo disclosure |
| Nashik मध्ये mosquito breeding कशी prevent करायची? | Marathi mixed-script RAG |
| मच्छरों से dengue prevention कैसे करें? | Hindi mixed-script RAG |
| Explicit Submit citizen report | /reports; pending_verification; human-only review/promotion |

Offline tests use deterministic inference/retrieval doubles through real production routing; they do not establish live llama3.2:3b answer quality.

## Validation

- Focused routing/chat/report/multilingual/demo/response-quality/human-workflow suites: **283 passed**.
- Playwright: **7 passed**, including all required multilingual messages, request endpoint assertions, unchanged report-row counts, absent success cards, attachment-only Send, text reporting prefixes, chat → report → chat, pending verification, staff cancellation, human review/promotion/GIS, and mobile overflow.
- Existing offline routing-gap evaluation: 102 cases; 69/102 routing matches, 68/102 successful outcomes; zero high-safety failures; existing planner decision NO-GO. This dataset's broader routing gaps remain outside this fix.
- `python -m compileall src scripts tests eval`, `node --check static/app.js`, and `git diff --check`: passed.
- Full offline pytest: **1,361 passed, 2 skipped**, no deselections or module exclusions. Command: `python scripts/verify_chat_offline.py` (using the installed Python 3.13 runtime). The runner clears the Pinecone credential and sets Hugging Face/Transformers offline flags. The earlier import crash did not recur on the final complete run.
- Live Ollama retry (2026-10-06): model available; **38 HTTP-200 answers, zero citizen-report rows, 26/26 demo contract assertions passed**. Overall answer quality is **not a full pass**: two Marathi prevention refusals, poor mixed Hindi wording and English prose for a Hindi structured request. Details: docs/OLLAMA_LIVE_VERIFICATION_2026_10_06.md.

## Files changed for this fix

Production: static/app.js, static/index.html, static/style.css, src/system_intent.py, src/system_responses.py, src/multilingual.py, src/capability_routing.py, src/capability_handlers.py, src/prompt_builder.py.

Regression infrastructure: scripts/verify_chat_offline.py, tests/test_chat_report_separation.py, tests/test_multimodal_routing.py, tests/test_multilingual.py, tests/test_report_submission_to_queue.py, tests/e2e/chat-report-separation.spec.js, tests/e2e/critical-workflows.spec.js, tests/e2e/server.py, tests/e2e/global-setup.js, playwright.config.js, .gitignore.

Documentation: TASKS.md, docs/CHAT_REPORT_REGRESSION_FIX.md. Existing unrelated working edits were preserved.
