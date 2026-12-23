# Text inference and release checks

Run from Chatbot. Use the [Windows environment procedure](DEPLOYMENT_RUNBOOK.md#release-environment)
and run `python scripts/check_retrieval_imports.py` in the same interpreter as the server.
The check imports both LangChain integrations without creating a store or downloading weights.
It does not check index contents, model weights or accounts.

## Selecting a provider

Set process variables before starting the server. Process variables take precedence
over the ignored local settings file. Restart after changes. Do not set secrets in
browser code, shell history, Git, benchmark arguments or issue reports.

Local defaults use `LLM_PROVIDER=ollama`, `OLLAMA_MODEL=llama3.2:3b` and
`OLLAMA_BASE_URL=http://127.0.0.1:11434`. Leave `ALLOW_EXTERNAL_TEXT=false`.
Remote Ollama requires HTTPS and the external opt-in. Ollama photo assessment
is limited to loopback. A report can still be submitted for human review without it.

For a compatible service that accepts bearer authentication and non-streaming
chat completions, configure the server with these placeholders.

```dotenv
LLM_PROVIDER=compatible
ALLOW_EXTERNAL_TEXT=true
LLM_BASE_URL=https://provider.example/v1
LLM_MODEL=accepted-model-id
LLM_API_KEY=<inject-from-server-secret-manager>
```

Use the trusted API root without credentials, query parameters or fragments.
The client appends `/chat/completions`, sends one user message with `max_tokens`
and `temperature`, rejects redirects and accepts a completed `stop` response.
There is no vendor discovery, automatic provider switch or paid retry.
A provider requiring another payload or finish reason needs separate validation.
Use server credentials distinct from staff tokens.

## Privacy and authorization

Enabling external text processing permits public general questions and authorized
community RAG prompts with explicitly public documents. Questions can contain
personal details entered by citizens. Warn users before enabling this setting.
Staff prompts, report photos, structured and hybrid requests, unclassified
translations and standalone chain prompts cannot use external generation.
Deterministic SQL and bounded document recovery can still run. Vector retrieval
is configured separately. Leave Pinecone unset for a local index. Review identity,
retrieval and provider data policies separately.

The standalone citizen history preference defaults to saving on this device.
Entries expire 30 days after creation when history next loads or saves. Older
entries without dates start that interval on migration. Disable saving to remove
stored history and continue in memory. Clear removes the current history.
Staff conversations stay in memory. Server hints, admission and rate limiting
are process-local. Run one worker for these guarantees.

## Diagnostics

- `GET /health/live` checks the process. `GET /health/ready` checks the pipeline,
  retrieval, structured storage and selected text provider. Read
  `text_provider.check`. Compatible mode uses `configuration_only` and does
  not verify credentials, quota, model access or outbound connectivity.
  The legacy `ollama` field is null when Ollama is not selected.
- Invalid configuration leaves liveness available. Check `metadata.provider_error`
  on a generation-related 503. Configuration, credentials, quota and model errors
  need operator attention. A provider credential error does not expire staff access.
  Respect `Retry-After` when present. Preserve status codes, response type,
  cookies and request IDs through any reverse proxy.
- `python scripts/check_chat_ready.py` sends representative questions on a ready
  local service. External generation requires `--allow-external` and may incur charges.
  Use only with an approved account. Do not run live benchmarks as health probes.
- Compatible capacity defaults to two workers (`LLM_MAX_CONCURRENT`). Ollama
  and vision share `INFERENCE_MAX_CONCURRENT`. The HTTP wait is bounded by
  `ASK_INFERENCE_BUDGET_SECONDS` (55 by default). The transport timeout limits
  inactivity. A running worker can outlive the HTTP response and retains its slot.
- Per-call timing uses a hashed model identifier. Set both
  `LLM_INPUT_USD_PER_MILLION` and `LLM_OUTPUT_USD_PER_MILLION` for the selected
  hosted model. Missing counts or rates mean unknown cost. Estimates exclude
  charges outside reported token usage. Ollama has zero metered API cost here.
- Citation checks validate prompt positions and screen claims against the cited
  subset. Lexical checks do not establish semantic truth, particularly in translation.
  Review answers before any operational use.

## Report recovery

A client can supply a random UUID v4 in `Idempotency-Key` on `POST /reports`.
The same key can be supplied in the idempotency_key form field for gateways
that filter custom headers. Conflicting keys return 409. Reuse a key only for
an unchanged submission after uncertain delivery. The service
stores a hashed key and payload fingerprint with the report transaction. Matching
retries return the original submission receipt. A changed payload returns 409.
The standalone client keeps retry keys in memory when browser UUID generation is
available. Reloading loses that key. Simultaneous uploads can repeat vision work
before the transaction, but only one report and submission event are committed.
Retry within 24 hours. The next keyed submission prunes expired mappings.
Later submissions create new reports. Report and event retention is separate. Historical snapshots are unchanged.
New vision snapshots distinguish admission, attempted transport and confirmed
output. A timeout cannot establish whether the server completed inference.

## Offline acceptance record (23 December 2026)

At 28f420c, 789 tests passed across the 52 release modules below. A clean
Windows CPython 3.13.2 installation matched all 146 locked versions. Both
retrieval imports and `pip check` passed. Run from Chatbot with the QA
environment activated.

```powershell
$env:PYTHON_DOTENV_DISABLED = '1'
$env:HF_HUB_OFFLINE = '1'
$env:ARSHA_TEST_PYTHON = (Get-Command python).Source
$env:ARSHA_LOG_DIR = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
$modules = @"
inference_setup external_policy compatible_client provider_routes citation_scope
usage_reporting reports_upgrade api_reliability bootstrap_ollama capability_registry
query_normalizer query_router query_router_comprehensive capability_routing chat_admission
chat_report_separation answer_verification localized_answer_recovery pipeline_routes capability_evidence
multilingual_contract multilingual_help_recovery multilingual_operators_f07 inference_capacity latency_model
local_server_fixes ollama_readiness_f11 security_hardening observability request_timing
vision_assessment report_submission_to_queue report_verification report_async workflow_evidence_contract
evidence_semantics rate_limiting retrieval_failure_status_f12 conversation_context response_schema_formatter
general_capability application_help integration_adapters integration_boundary access_policy
policy_engine capability_contracts capability_orchestrator dashboard_security provenance safe_general_fallback ui_sanitization
"@
$paths = ($modules -split '\s+' | Where-Object { $_ } | ForEach-Object { "tests/test_$_.py" })
python -B -m pytest -q -p no:cacheprovider --tb=short @paths
.\node_modules\.bin\playwright.cmd test --output "$env:ARSHA_LOG_DIR\browser"
```

The broader offline run passed all 1,768 tests in 102 modules, including
the release subset. It used an isolated Chatbot snapshot with a copy of `data/structured/hotspots.db`
and excluded the live Pinecone smoke module. Without that dataset, the
same 85 tests failed on both 793f65b and 28f420c. Keep report and operations
databases isolated from production when running the full suite.

All 57 Chrome tests passed. The embedded test loads the real dashboard and follows
its chat link in an iframe with the parent page's sandbox flags. A simulated
503 with Retry-After precedes a successful answer. The Python route tests use
mocked transports. Citation and attribute tests cover specific unsupported
claims and invalid references. The verifier cannot establish entailment for
every paraphrase.

The isolated parent React build processed 1,620 modules. Five gateway checks
and 12 direct proxy checks passed. Four original frontend routing configurations
failed because they expected a literal trailing question mark. Node 22.17.1
`fetch` sent `/ui` for `/ui?` even to a loopback HTTP echo server without Vite.
The test compares the backend URL against the original string. All five tests
passed with the empty query normalized in the diagnostic expectation. The
original frontend tests remain unchanged. Preserve nonempty query parameters.

Live credentials, provider responses, model weights, production databases
and deployed proxy behavior remain unverified.
