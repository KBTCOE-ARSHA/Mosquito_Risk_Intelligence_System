# ARSHA — Nashik Vector Control Assistant (prototype)

ARSHA is a locally hosted prototype for mosquito-borne disease awareness and vector-control
operations in Nashik. It combines a citizen assistant, citizen breeding-site reporting, and a
staff dashboard where human officials verify reports and govern operational hotspots.
Internal identifiers (`mosquito-rag-nashik`, `authoritative_nmc` provenance labels, the API
title) keep their original names for compatibility.

> **Prototype status.** All structured ward figures, zones and map tiles are **synthetic demo
> data** (`src/seed_db.py`, `static/demo_wards.geojson`), not Nashik Municipal Corporation (NMC)
> records or boundaries. Nothing here is production-certified.

---

## Deployment status · 13 December 2026

Local regression checks passed for startup, generation validation, shared Wi-Fi limits, inference capacity and request timing. Live rollout still requires target-host testing. Start with [progress](PROGRESS.md), [open tasks](TASKS.md#remaining-work), [test results](TEST_RESULTS.md) and the [deployment runbook](docs/DEPLOYMENT_RUNBOOK.md).

For a failed chat request, match the browser’s X-Request-ID header to the entry in `logs/ask_timing.jsonl`. See [failure diagnosis](docs/DEPLOYMENT_RUNBOOK.md#diagnosing-post-ask-failures).

## 📌 What it does

1. **Deterministic routing, no LLM planner.** Each question is routed by rules to guideline
   RAG, structured SQL, a hybrid of both, general knowledge, or a system answer.
2. **Governed RAG.** Hybrid retrieval (local Chroma by default, optional Pinecone; dense +
   BM25 + cross-encoder reranking) over 36 tracked public texts in `raw/docs` (WHO, CDC,
   NCVBDC/MoHFW, ICMR-NIMR, Nashik Municipal Corporation, an open-access study, and labelled
   ARSHA project summaries), with per-file provenance in `raw/docs/SOURCES.json`; see
   [`docs/KNOWLEDGE_SOURCES.md`](docs/KNOWLEDGE_SOURCES.md). Chunks are filtered by the
   caller's role *before* the prompt is built, and answers whose numbers or local names are
   not in the retrieved evidence are rejected.
3. **Structured answers from the database.** Deterministic, parameterized, read-only SQL over
   the synthetic surveillance DB; values in answers come from SQLite, not the model, and are
   labelled as demo data.
4. **Text inference** defaults to Ollama `llama3.2:3b` for grounded answers and general knowledge.
   The model must not invent current, official or NMC-specific facts.
5. **Citizen reporting.** Photo + optional GPS submission. An optional local vision model
   (`qwen2.5-vl:3b`) adds an **advisory** assessment; the citizen gets a receipt without
   location, zone or staff data.
6. **Human-governed workflow.** Staff (bearer tokens, SHA-256 hashed at rest, zone-scoped)
   assign jurisdiction, verify reports, propose candidates; only admins accept candidates and
   explicitly promote them to operational hotspots. AI never verifies, accepts or promotes.
7. **Operational GIS.** Staff-only map of promoted hotspots scoped by the jurisdiction
   stored at promotion time; the public operational GIS endpoint returns nothing until an
   explicit publication process exists.
8. **English, Hindi and Marathi questions** via deterministic domain-term translation to
   English before routing.

## ⚠️ Known prototype limitations

- Synthetic data only; no authoritative NMC surveillance data, ward geometry or WGS84
  boundaries. Jurisdiction is assigned by a human dispatcher, not derived from GPS.
- Staff identity is local bearer tokens (no SSO/OIDC); rate limiting and state are
  per-process. Use one worker. SQLite stores operational records, with Chroma or Pinecone for retrieval.
- When text generation fails, RAG answers can fall back to
  extractive guideline text and general questions return limited responses.
- Citizens cannot yet track report status; there are no structured observation fields or
  officer intervention lifecycle (deferred P1 items in `TASKS.md`).
- In the public official sources reviewed on 2026-09-28, no source was found that publishes
  Nashik ward-level hotspot lists, ward case counts, ward larval indices or ward GIS. ARSHA's
  ward-level values are synthetic, while its real Nashik figures are city-wide (NMC
  Environmental Status Reports) and its state figures come from NCVBDC.
- Four legacy corpus files are unofficial ARSHA project summaries, labelled as such. Scanned
  PDF manuals (e.g. the NCVBDC IVM manual) have no text layer and are not in the corpus.
- The 3B local model occasionally gives partial answers or hedges. The grounding check
  blocks unsupported numbers and places but does not prove every sentence is correct.

---

## 🚀 Quick Start (Windows / PowerShell; same commands work in bash)

Prerequisites:

| Item | Needed for | Notes |
|---|---|---|
| Python 3.10+ (verified 3.13) | **required** | `pip install -r requirements.txt` |
| Internet on first bootstrap | **required once** | downloads the `all-MiniLM-L6-v2` embedding model from Hugging Face |
| [Ollama](https://ollama.com) with `llama3.2:3b` | optional (live chat answers) | `ollama pull llama3.2:3b`; without it, answers degrade to limited/deterministic responses |
| Ollama `qwen2.5-vl:3b` | optional (advisory photo assessment) | `ollama pull qwen2.5-vl:3b`; reports are still accepted without it |
| Node.js 18+ and Google Chrome | optional (browser E2E) | `npm ci` |

```bash
cd Chatbot
pip install -r requirements-dev.txt
python scripts/bootstrap.py
python scripts/seed_demo.py
python -m uvicorn src.api:app --host 127.0.0.1 --port 8000
```

- `scripts/bootstrap.py` is idempotent: it creates `data/`, seeds the **synthetic demo**
  surveillance database and initializes the reports/operations SQLite schemas. It also
  (re)builds the local Chroma index whenever a SHA-256 fingerprint of indexed document paths,
  raw bytes, or provenance manifests changes (a rebuild replaces the collection, so chunks are
  never duplicated). If Ollama is running, it pulls the configured `OLLAMA_MODEL`
  when missing and pre-loads it for the configured `OLLAMA_KEEP_ALIVE` period; it
  reports the optional vision model separately. Use a fresh staging volume. Seeding can
  replace tables when checks fail. Keep existing operational data backed up and isolated.
  Add `--require-ollama` during preparation to make failed chat generation stop deployment.
  `--check` is a read-only preflight that fails on a stale index; `--reindex` forces a rebuild.
- `scripts/seed_demo.py` provisions a demo admin and a West/Central-scoped field worker and
  **prints freshly generated bearer tokens** (nothing is stored in the repository). Staff
  endpoints fail closed (503) until at least one staff user exists. For a real first admin
  instead of demo data, set `ADMIN_TOKEN` and run `python -m src.staff_cli bootstrap --name "<name>"`.
- Pinecone is optional; leave `PINECONE_API_KEY` unset to use the local Chroma index.
  Copying `.env.example` to `.env` is optional — the defaults are local.
- See [text provider setup, privacy and readiness](docs/TEXT_PROVIDERS.md) before enabling external processing.
- The text model is selected by configuration: `LLM_PROVIDER=ollama` and
  `OLLAMA_MODEL=llama3.2:3b` by default. `OLLAMA_BASE_URL`, `OLLAMA_TIMEOUT`,
  `OLLAMA_KEEP_ALIVE`, `OLLAMA_MAX_OUTPUT_TOKENS`, `OLLAMA_NUM_CTX`, `OLLAMA_TEMPERATURE`,
  `OLLAMA_RETRY_BUDGET_SECONDS`, and `ASK_INFERENCE_BUDGET_SECONDS` are also
  configurable. Run
  `python eval/benchmark_local_models.py --models llama3.2:3b gemma3:4b`
  to compare already-installed models without editing application code. The
  measured local latency and default-model decision are in
  `docs/LOCAL_INFERENCE_LATENCY_2026_10_10.md`.

Open:

- Citizen assistant (ARSHA): `http://127.0.0.1:8000/ui`
- Staff dashboard: `http://127.0.0.1:8000/dashboard` (paste a staff token)
- Health: `http://127.0.0.1:8000/health/ready` returns 503 until the background pipeline, serving index, synthetic surveillance DB and selected provider checks pass. Compatible mode checks configuration only. Use `/health/live` for process liveness.

---

## 🎤 Live demo run-sheet

```bash
cd Chatbot
python scripts/bootstrap.py
python scripts/seed_demo.py
python -m uvicorn src.api:app --host 127.0.0.1 --port 8000
```

1. For local Ollama chat, run `python scripts/bootstrap.py --require-ollama` during preparation.
   A successful warm-up confirms a completed text response at that moment. The default
   demo mode warns on failure. Read-only `--check` lists models without generating text.
2. **`python scripts/seed_demo.py`:** keep the two printed staff tokens for the dashboard.
3. **Start the server,** then check `http://127.0.0.1:8000/health/ready` until it reports
   `"status":"ready"`. For local Ollama admission run `python scripts/check_chat_ready.py` on the API host and require exit code 0. See [deployment runbook](docs/DEPLOYMENT_RUNBOOK.md) for lazy startup and degraded service.
4. **Optional rehearsal:** with the server running, `python eval/demo_questions.py
   http://127.0.0.1:8000` asks the tested demo questions. It prints each answer's route and
   sources and fails if an answer claims official NMC facts or omits the synthetic-data notice.

Questions tested for the demo (answer source in brackets):
- *What is the life cycle of a mosquito?* / *How long do mosquito eggs take to become adults?* [CDC]
- *What are the symptoms and warning signs of dengue?* [CDC, WHO, NCVBDC]
- *Which Anopheles species transmit malaria in India?* / *How is malaria prevented and treated in India?* [NCVBDC]
- *What is source reduction and how can households do it?* [NCVBDC, WHO]
- *What is insecticide resistance and how is it managed?* [CDC, ICMR-NIMR]
- *What does Nashik Municipal Corporation do to control mosquitoes?* / *What advice does NMC give citizens about dengue?* [NMC]
- *According to the NMC Environmental Status Report, how many dengue cases were there in 2022-23?* [NMC ESR: 722]
- *How many dengue cases were reported in Maharashtra in 2024?* [NCVBDC: 19,385 cases, 40 deaths]
- *Does NMC publish ward-level dengue hotspot data?* [ARSHA note: no]
- *Which wards in Nashik have high risk?* / *What is the Breteau index in Satpur?* [synthetic
  demo database, always labelled "Demo/synthetic data only"]

Source notes: answers name their documents in the evidence panel. Figures from NMC, NCVBDC or
WHO are quoted as those authorities published them. Ward-level Nashik numbers are always
synthetic and labelled. ARSHA does not have current official NMC hotspot data.

## 🧪 Testing

Offline suite (no Ollama, Pinecone, or network needed after bootstrap):
```bash
python -m pytest tests -q -p no:cacheprovider --ignore=tests/test_pinecone_smoke.py
```
`tests/test_pinecone_smoke.py` is a live Pinecone check and needs real credentials.

Critical browser E2E (Playwright + installed Google Chrome; uses its own temporary databases,
deterministic answer/vision fixtures and port 8765, so no Ollama is needed):
```bash
npm ci
npx playwright test
```
