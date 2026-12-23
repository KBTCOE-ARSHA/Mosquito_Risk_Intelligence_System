# Mosquito Risk Intelligence System / Mosquito RAG — Prototype Tasks

## Deployment reliability · 13 December 2026

**Local corrections verified. Target deployment acceptance remains open.** Use this checklist for current status. The dated cloud plans and test counts below describe earlier work.

Current evidence is in [verification](docs/DEPLOYMENT_VERIFICATION.md) and [results](TEST_RESULTS.md). Local fixes are implemented. Public acceptance remains open.

| ID | Implementation | Verification and evidence | Remaining action |
|---|---|---|---|
| D00 | Restore valid history after initialization | Chrome D00 and single-user replay | Repeat on public origin |
| D01 | Hold deadlines through body reads | Chrome D01, stalled headers and bodies | Verify real edge deadlines |
| D02 | Reject unusable 2xx replies | Chrome D02, D07 | Check proxy media types |
| D03 | Gate on preload, SQL, retrieval and exact model tag | test_api_reliability and test_chat_admission fixtures. Live local gate closed | Require admission exit 0 |
| D04 | Retain chat owner during navigation | Chrome D04 | Repeat with target latency |
| D05 | Retain report owner and require explicit review | Chrome D05 and D07 | Check delayed real uploads |
| D06 | Tolerate denied or corrupt storage | Chrome startup cases | Test managed devices |
| D07 | Localize and classify failures, enforce code-point limits | Chrome D07, real FastAPI 422 | Review translations with local speakers |
| D08 | Same-origin root paths | Loopback HTTPS proxy | Confirm public DNS, TLS and routing |
| D09 | Preload with recoverable pending state | Two measured starts, fixture recovery | Profile service hardware |
| D10 | Require real generation for strict preparation | Fixtures passed. Loopback unavailable | Start exact Ollama model and measure generation |
| D11 | Check SQL, serving collection, embedding fingerprint and paths | Real Chroma and synthetic SQL, freshness tests | Verify service account and release index |
| D12 | Shared slots and per-browser and network limits | test_inference_capacity, test_rate_limiting, 30 TLS outcomes | Measure real model under shared Wi-Fi |
| D13 | Persist SQLite and uploads, reset process-local hints | Real worker restart with disposable data | Test volume replacement and restore |
| D14 | Record correlated outcomes and model failure categories | test_request_timing and deployment_audit edges | Verify protected log retention |
| D15 | Revalidate static assets, prevent dynamic caching | HTTP headers and conditional requests | Exercise release and rollback at edge |
| D16 | Bound session and nonoverlapping health checks | Chrome D16 | Verify production identity provider |
| D17 | Validate completed nonempty generation | test_bootstrap_ollama and test_observability | Require actual strict success |

### Implemented and tested locally

- [x] D00 initialize provenance labels before restoring citizen history and verify sending after reload. Verified in Chrome on 2026-12-13, including the saved demo label and one follow-up POST.
- [x] D01 keep ask and report deadlines active through body consumption and restore controls on all failures. Verified in Chrome on 2026-12-13 with stalled 200 and 503 bodies, follow-up chat, no report resubmission and overlapping deadlines.
- [x] D02 reject unusable successes and show safe, actionable errors. Verified in Chrome on 2026-12-13 across 12 invalid responses, retry, and restored Marathi history.
- [x] D03 require initialized service, usable data and representative requests before admitting traffic. Local readiness and recovery verified 2026-12-13. Require `python scripts/check_chat_ready.py` to pass on the target host before routing public traffic.
- [x] D04 keep delayed chat replies, server context and retry notices in the submitting conversation. Verified in Chrome on 2026-12-13, including navigation, deletion, timeout and staff revocation.
- [x] D05 keep report receipts and recovery in the submitting conversation. Verified in Chrome on 2026-12-13 with delayed receipts, uncertain outcomes, staff confirmation before review, photo-only rejection and explicit resubmission.
- [x] D06 keep citizen chat usable with blocked storage, quota errors and malformed report history. Staff mode requires session storage.
- [x] D12 separate browser quotas under a shared peer ceiling and return retry guidance. Verify campus scale separately.
- [x] D14 record final HTTP outcomes and incomplete responses. Local Uvicorn reproduced HTTP 500, logged 500 and recovered with 200.
- [x] D16 bound health checks to 5 seconds and both session checks to 10 seconds. Schedule the next poll 15 seconds after completion. Chrome verified stalled headers, partial bodies, retry and dialog cancellation.
- [x] Run the [local HTTPS concurrency exercise](TEST_RESULTS.md#local-https-concurrency--13-december-2026) with 10 independent sessions and verify busy responses, staggered retries and log correlation. Target-host acceptance remains open.
- [x] D17 validate Ollama generation and provide strict preparation with `--require-ollama`. Offline failure cases passed.
- [x] D07 localize validation, protocol, timeout and report recovery errors. Chrome verified code-point boundaries, safe fallback, explicit review and recovery.

### Remaining work

- [ ] D08 and D15 verify root routing, HTTPS, cache refresh and rollback with matched assets on the target host.
- [ ] D09 and D12 measure cold starts, concurrent browser sessions on shared Wi-Fi, queueing and model memory. The API bounds concurrent inference and skips expired work. An active synchronous call can outlive the client.
- [ ] D10 and D11 verify live generation, index freshness, database contents, report storage and real retrieval under the service account. Pass the one-shot chat check before routing traffic.
- [ ] D13 verify restart persistence and explain follow-up context resets after refresh. Keep a single worker while quotas and conversation hints are process-local.

See [verification results](TEST_RESULTS.md), [original investigation](docs/DEPLOYMENT_AUDIT.md) and [staging runbook](docs/DEPLOYMENT_RUNBOOK.md).

> **This file is the current source of truth for implementation work.**
> Ignore older task/roadmap files when they conflict with this document.
>
> Goal: **finish the working prototype as quickly as possible** while preserving correctness, RBAC, data safety, and real end-to-end flows.
>
> Do **not** spend time on presentation polish, demo freeze, production hardening, identity federation, or unrelated refactors unless explicitly requested.
>
> **2026-10-24: deployment of the complete ARSHA application is now P0 — highest priority** (explicit user request).
> It supersedes the "Production deployment architecture" deferral in §14 and pauses §18 item 8/9 until P0 is VERIFIED.
> A deployed website without a working chatbot (Ollama + governed RAG) is **not** a successful deployment.

---

# P0 — Deploy Complete ARSHA Application

**Priority: P0 — HIGHEST. Status: IN PROGRESS (preparation); live deployment BLOCKED on user cloud account.**

Statuses: TODO · IN PROGRESS · BLOCKED · VERIFIED. A task is VERIFIED only with the evidence listed for it.
All §0 architecture rules apply unchanged in the deployed environment.

Deployment is complete only when all of these hold on the public URL: (1) HTTPS URL reachable by clients; (2) dashboard
works; (3) chatbot works through the dashboard; (4) Ollama actually generates answers; (5) RAG retrieves authorized
evidence; (6) SQLite + uploads survive restart; (7) RBAC + jurisdiction enforced; (8) EN/HI/MR representative tests pass;
(9) operational workflow works end to end; (10) hosting stays within a documented free tier or the cost is approved first.

## P0.1 — Deployment readiness audit — VERIFIED (2026-10-24)

- Dependencies: none.
- Acceptance: architecture, service dependencies and blockers documented with evidence from source.
- Evidence (from source, 2026-10-24):
  - **Chatbot backend** `Chatbot/src/api.py`: FastAPI (`uvicorn src.api:app`). Serves its own chat UI `/ui`
    (`static/index.html`), staff review dashboard `/dashboard`, `/static/*`, and API routes `/ask`, `/auth/session`,
    `/reports*`, `/hotspot-candidates*`, `/operational/*`, `/public/operational-hotspots/gis`, `/hotspots`, `/api/hotspots`,
    `/health/live`, `/health/ready` (503 unless retrieval **and** Ollama are OK). `static/app.js` uses root-relative URLs
    (`/ask`, `/reports`, `/auth/session`, `/health/ready`) — no hardcoded localhost.
  - **Persistent state** (all under `Chatbot/data/`): `structured/hotspots.db` (synthetic, `SQLITE_DB_PATH`),
    `structured/reports.db` (reports + staff users/hashed tokens), `structured/operations.db` (candidates/operational
    hotspots/audit), `uploads/` (report images), `processed/chroma_enhanced/` (local Chroma index). Paths are fixed relative
    to the project root except `SQLITE_DB_PATH` → one volume at `/app/data` covers everything.
  - **Vector store**: local Chroma default; Pinecone only if `PINECONE_API_KEY` is set (not needed).
  - **Models**: Ollama `llama3.2:3b` (chat), optional `qwen2.5-vl:3b` (report vision, advisory only; failure does not block
    reports), `sentence-transformers/all-MiniLM-L6-v2` embeddings, `cross-encoder/ms-marco-MiniLM-L-6-v2` reranker (CPU torch).
  - **Corpus**: `Chatbot/raw/docs` (tracked); `scripts/bootstrap.py` builds DBs + Chroma index idempotently.
  - **Dashboard** `frontend/`: React 19 + Vite SPA (routes `/`, `/sites`, `/lunchbox`); calls the backend via relative
    `/api/*` (Vite proxy strips `/api` → `127.0.0.1:8091`). Google Maps key is a **build-time** `VITE_GOOGLE_MAPS_API_KEY`.
    `frontend/public` is 149 MB / 1,633 files (drone imagery), no file > 20 MB.
  - **No existing deployment support**: no Dockerfile, compose, Caddy/Nginx, Procfile; `Backend/` is empty.
- Blockers / findings:
  - B1. **Chatbot not integrated into the React dashboard** (no link/route). → P0.5.
  - B2. **`/lunchbox` page calls `/api/campuses`, `/api/lunchbox/devices`, `/api/lunchbox/observations`; no backend in
    this repo implements them** (grep finds no route). Page will show "Server request failed (404)". Not fixable here
    without new backend scope; recorded as known limitation.
  - B3. **Rate-limit key behind a reverse proxy**: `api.py` keys `/ask`/`/reports` limits on the ASGI peer IP; behind a
    proxy every client shares the proxy's IP (one 30 req/min bucket for everyone). → uvicorn `--proxy-headers` with the app
    port reachable only from the proxy (P0.3/P0.6).
  - B4. React dashboard has no login; its user chip is static demo text. Staff authentication lives in the chatbot
    (`/ui` staff mode, `/dashboard`), backend-verified via `/auth/session`. Not changed (no frontend auth redesign).
  - B5. `CORS_ORIGINS` defaults to localhost; same-origin deployment needs no CORS, keep defaults (no wildcard).
  - B6. Local dev host: Docker daemon not running → container builds can only be verified on the target VM.
    (Local Ollama does have `llama3.2:3b`, so live model/RAG checks run locally through the dashboard origin.)
  - B7. **Found during P0.5 local verification — FIXED:** `async def health_ready` called the blocking
    `_check_retrieval()` (first call builds the embedding model) and `_check_ollama()` on the event loop. The chat UI
    calls `/health/ready` on page load, so a cold server froze **every** route (incl. `/health/live`, `/ui`) for minutes.
    Moving the checks to `run_in_threadpool` then exposed a race: concurrent probes built Chroma clients at the same
    time (`Retrieval readiness check failed (ValueError)` ×5 and a `KeyError` 500 on a concurrent `/ask`). The health
    store is now built under the existing `_pipeline_lock`. Regression tests in `tests/test_api_reliability.py`
    (`..._while_readiness_loads_the_store`, `test_concurrent_readiness_probes_build_the_store_once`) both fail on the
    previous code and pass now.

## P0.2 — Free-tier hosting selection — VERIFIED (2026-10-24, official docs)

- Dependencies: P0.1.
- Acceptance: providers compared on whether they can run the **whole** app; primary + fallback chosen; limits/costs noted.
- Requirement derived from P0.1: ≥ ~6 GB RAM (llama3.2:3b ≈ 2–3 GB loaded + torch embeddings/reranker + Chroma + FastAPI),
  persistent disk for SQLite/uploads/Chroma, no forced sleep that unloads the model, ports 80/443.

| Provider (free tier, checked 2026-10-24) | Resources | Persistence | Verdict |
|---|---|---|---|
| **Oracle Cloud Always Free — Ampere A1** | **2 OCPU / 12 GB RAM** total (Always Free tenancies; docs page says 1,500 OCPU-h + 9,000 GB-h/month); 200 GB block storage; 10 TB/month egress | Block volume, persistent | **PRIMARY** — only option that fits Ollama + RAG + SQLite |
| Oracle AMD E2.1.Micro | 1/8 OCPU, 1 GB RAM | persistent | Too small for the model |
| Render Free | small instance; spins down after 15 min idle (~1 min cold start); 750 h/month | **ephemeral FS, no disks** | Rejected: loses SQLite/uploads; cannot run Ollama |
| Koyeb Free | 512 MB, 0.1 vCPU, 2 GB SSD, 1 instance; scale-to-zero after 1 h | **no volumes** | Rejected |
| Railway | 30-day trial with one-time $5 credit (1 GB RAM), then $1/month credit | volumes deleted after trial | Rejected: not ₹0 sustained, too small |
| Hugging Face Spaces | CPU Basic 2 vCPU / 16 GB free hardware, but **Docker/Gradio Spaces now require a paid plan to create**; disk not persistent; sleeps when unused | no | Rejected |
| Cloudflare Pages | static only; 500 builds/month, 20,000 files, 25 MiB/file | n/a | Optional static mirror only; cannot host the backend |
| Pinecone Starter | managed vectors only | n/a | Not needed: local Chroma already works; adds an external dependency |

- **Primary**: one Oracle Always Free A1 VM (Ubuntu 24.04 aarch64, 2 OCPU / 12 GB, ~50–100 GB boot volume) running Docker
  Compose: Caddy (TLS) + FastAPI app + Ollama on an internal network.
- **Fallback**: the same compose stack on any Linux box with ≥ 8 GB RAM and a public IP (e.g. a lab/college machine or a
  paid VM after explicit cost approval), or a local machine exposed via Cloudflare Tunnel (free; named tunnels need a
  domain on Cloudflare). No free PaaS was found that runs the full stack.
- Costs/conditions (manual, user action): Oracle sign-up requires a credit/debit card for identity verification (Always
  Free resources are not charged); Always Free instances must be in the **home region**; "out of host capacity" errors
  are common — retry another AD or later; **idle reclamation**: an instance is deemed idle if over 7 days p95 CPU < 20%,
  network < 20% and memory < 20% (A1) — the loaded model (~25–35% of 12 GB, kept by `OLLAMA_KEEP_ALIVE`) should keep memory
  above the threshold, but this must be watched. Community reports (unofficial) say A1 allocations were cut from
  4 OCPU/24 GB to 2/12 GB in Aug 2026 and over-limit instances were disabled — size the VM at exactly ≤ 2 OCPU / 12 GB.
- HTTPS without buying a domain: Caddy automatic Let's Encrypt on `<public-ip>.sslip.io` (or a free DuckDNS name); a
  user-owned domain can replace it with one env change.

## P0.3 — Production runtime preparation — IN PROGRESS

- Dependencies: P0.1, P0.2.
- Acceptance: one-command start on an ARM64 VM; env-configured; persistent volumes; health checks; restart policy;
  backup procedure; no secrets in the repo.
- Done (files in `deploy/`): `docker-compose.yml` (services `caddy`, `app`, `ollama`; only Caddy publishes 80/443;
  `restart: unless-stopped`; app health check on `/health/live`; named volumes `arsha-data`, `ollama-models`, `hf-cache`,
  `caddy-data`), `Dockerfile.app` (python:3.13-slim, CPU torch, multi-arch base), `Dockerfile.web` (Node build of `frontend/`
  → Caddy image), `Caddyfile`, `.env.example`, `DEPLOYMENT.md` (VM setup, start, bootstrap, backup/restore, restart).
- Verified locally (2026-10-24): `docker compose config --quiet` OK with `.env.example`; resolved config publishes only
  80/443 (Caddy); app 8000 and Ollama 11434 unpublished; `deploy/.env` is git-ignored.
- Remaining: build both images on aarch64 and record results (blocked on VM; local Docker daemon unavailable — B6).
  Caddyfile not yet validated by a Caddy binary (`caddy validate` runs on the VM at first `up`).
- Evidence needed: `docker compose build` + `up` log on the VM, `docker compose ps` healthy, `uname -m` = `aarch64`,
  `/health/ready` 200 with vector count > 0 and Ollama available, data present after `docker compose restart`.

## P0.4 — Ollama and RAG deployment — BLOCKED (needs VM)

- Dependencies: P0.3.
- Acceptance: `llama3.2:3b` pulled inside the `ollama` container; real generations through `/ask`; Chroma index built
  (expected 682 chunks); retrieval returns authorized evidence only; EN/HI/MR answers; answer verification active.
- Evidence needed: `ollama list` in container; `scripts/bootstrap.py --check` all REQUIRED OK; `eval/demo_questions.py`
  and `eval/live_multilingual.py` run against the VM (assertion counts recorded); latency p50/p95 and `docker stats`
  memory/CPU at 1/5 concurrent requests. A healthy `/health/ready` alone is **not** evidence of chatbot readiness.
- Local pre-check (2026-10-24, dev laptop x86_64, local Ollama `llama3.2:3b` + local Chroma, through the dashboard
  origin `vite preview` which mirrors the Caddy routing): `/health/ready` 200, 682 vectors, Ollama available;
  `python eval/demo_questions.py http://localhost:4173` → **26/26 questions, "All demo assertions passed"** (incl. NMC ESR
  722, NCVBDC Maharashtra 19,385/40, synthetic disclosure, unsupported refusal, GENERAL control). Probe: EN/HI/MR RAG
  answered by `llama3.2:3b` in **5.2 / 7.7 / 7.7 s** warm (llm 4.8/7.2/7.2 s), correct target language; HI structured
  answered with synthetic disclosure; unsupported and prompt-injection → UNSUPPORTED, no model call. Cold first readiness
  (embedding + pipeline load) took ~64 s.
- Finding (not deployment-blocking, record for P0.7): Marathi "नाशिकमधील कोणत्या वॉर्डमध्ये जास्त धोका आहे?" returns
  the "could not match a supported survey question" clarification while the Hindi equivalent answers — F07 vocabulary gap.
- Risk: 2 ARM OCPUs are slower than the dev laptop (warm local RAG ≈ 3.2 s, 10-concurrent p95 52 s). Browser wait is 60 s;
  if p95 exceeds it at expected load, record it before client testing.

## P0.5 — Dashboard/chatbot integration — IN PROGRESS

- Dependencies: P0.1.
- Acceptance: one website/origin; dashboard nav opens the chatbot; dashboard → backend calls are relative (`/api/*`);
  chatbot keeps its own backend-verified staff login; no hardcoded localhost in browser code; existing pages unchanged.
- Done: Caddy serves the React build at `/`, proxies `/api/*` (prefix stripped, same as Vite) and the chatbot paths to
  FastAPI on one origin. React gets an **ARSHA Assistant** route (`/assistant`) embedding same-origin `/ui`, plus a
  link to the staff review `/dashboard`.
- `frontend/vite.config.ts` dev/preview proxy now mirrors the Caddy routing (so `/assistant` works locally too).
- Verified locally (2026-10-24): `npm ci`, `npm run build` (tsc + vite) and `npm run lint` pass; via `vite preview`:
  `/assistant`, `/ui`, `/dashboard`, `/static/app.js`, `/health/live`, `/api/health/live`, `/auth/session`,
  `/api/hotspots` all 200; browser screenshot shows the ARSHA chat inside the dashboard shell and a demo-data question
  answered through it. Frontend Playwright (excluding live specs): 19/20 on the first run with the backend suite running
  in parallel; the failing `drone.spec.ts` test passed 4/4 on rerun alone (timing flake). `ward7.spec.ts` cannot run:
  it reads `../../geojson/ward_07.geojson`, which is not in the repository (existing gap, unrelated).
- Remaining: live check on the VM (staff login inside the embedded assistant, logout cleanup).
- Known limitation: `/lunchbox` backend endpoints do not exist (B2).
- Evidence needed: `npm run build` passes; on the public URL the Assistant answers, staff login works, logout clears it.

## P0.6 — HTTPS, security and persistence — IN PROGRESS

- Dependencies: P0.3.
- Acceptance: TLS via Caddy; Ollama (11434) and app (8000) not published to the host; FastAPI `/docs`, `/redoc`,
  `/openapi.json` not routed publicly; security headers; per-client rate limiting works behind the proxy; no wildcard
  CORS; data persists across restart/redeploy.
- Done: Caddyfile routes only an explicit allow-list of backend paths; HSTS/nosniff/referrer/frame headers; uvicorn
  `--proxy-headers --forwarded-allow-ips` limited to the compose network (Caddy overwrites incoming `X-Forwarded-For`
  from untrusted clients) so B3 is addressed without changing app code.
- Verified locally through the dashboard origin: anonymous `/reports`, `/operational/hotspots/gis`,
  `/hotspot-candidates` → 401; spoofed `X-User-Role`/`X-Role: admin` → 401; invalid bearer → 401; anonymous
  `/auth/session` → citizen; public GIS 200 with no protected fields.
- Regression after P0 changes (2026-10-24): full offline pytest **1623 passed, 2 failed, 2 skipped** — the 2 failures are
  the pre-existing routing-guard tests listed in §22.1 (unchanged); chatbot Playwright E2E **10/10 passed**.
- Remaining (VM): external port scan shows only 22/80/443; `curl https://<host>/docs` → SPA page not Swagger;
  rate-limit 429 per client; restart persistence check.
- Evidence needed: `nmap`/`curl` outputs, `docker compose restart` then report/candidate still present.

## P0.7 — Live end-to-end deployment verification — BLOCKED (needs P0.3–P0.6 on VM)

- Acceptance: from an external browser over HTTPS: dashboard pages, chatbot EN/HI/MR, structured hotspot request,
  governed RAG, unsupported current-official refusal, citizen report with image+GPS, staff login, human review →
  candidate → promotion → staff GIS, anonymous denial of protected endpoints; persistence and model availability after
  VM reboot; response times, failures and resource use recorded.
- Evidence needed: `npx playwright test -c playwright.live.config.*` (or manual checklist) against the public URL with
  results; `scripts/` runtime probe; reboot log.

## P0.8 — Client testing handoff — TODO

- Dependencies: P0.7 VERIFIED.
- Acceptance: `deploy/DEPLOYMENT.md` lists the working URL, citizen vs staff access (tokens distributed out of band),
  limitations (synthetic data, LunchBox backend missing, single-VM capacity, Oracle idle policy), restart/backup
  procedures and measured capacity; explicit go/no-go for client testing.

## P0 manual blockers (user action required)

1. Create an Oracle Cloud account (card verification) and an A1.Flex VM ≤ 2 OCPU / 12 GB in the home region; open
   ingress TCP 80/443 in the VCN security list. Provide SSH access or run the commands in `deploy/DEPLOYMENT.md`.
2. Optional: a domain (or DuckDNS name) instead of `sslip.io`.
3. Google Maps browser key restricted to the deployment hostname (build-time `VITE_GOOGLE_MAPS_API_KEY`).
4. Staff tokens: set `ADMIN_TOKEN` in the VM shell and run `staff_cli bootstrap`; never commit tokens.

---

## 0. Non-Negotiable Architecture Rules

- Deterministic routing only.
- Do not introduce an LLM planner unless explicitly approved.
- Authorization remains backend/server-side.
- UI hiding is never considered authorization.
- SQLite/structured DB is authoritative for official structured values.
- RAG answers may use only authorized retrieved evidence.
- General knowledge may use local Ollama `llama3.2:3b`.
- The local LLM must never invent NMC-specific/current/official facts.
- Protected RAG chunks must be filtered **before** Ollama prompt construction.
- AI hotspot assessment is advisory only.
- Human government staff make final workflow decisions.
- AI must never automatically verify reports, accept candidates, or create operational hotspots.
- Citizens/public see only public-safe data.
- Protected reports, images, workflow data, exact restricted coordinates, and staff provenance remain staff-only unless explicitly public.
- Do not invent WGS84 coordinates.
- Do not use synthetic ward geometry for real GPS distance/proximity calculations.
- Do not refactor unrelated code.
- Existing tests must remain green after every task.

---

# 1. COMPLETED — Core Security / Identity / RBAC

- [x] Citizen `/ask` works without authentication.
- [x] Staff `/ask` uses Bearer token authentication.
- [x] Backend authorization is authoritative.
- [x] Token is not placed in URL/localStorage.
- [x] Dashboard validates identity through backend.
- [x] `GET /auth/session` exists.
- [x] Spoofed role/user headers do not grant access.
- [x] Invalid bearer tokens are rejected.
- [x] Protected report/candidate/GIS endpoints deny anonymous users.
- [x] Admin demo identity and permissions exist.
- [x] Human-only operational hotspot promotion permission exists.

---

# 2. COMPLETED — Deterministic Query Routing

- [x] Conversational
- [x] GENERAL
- [x] RAG
- [x] STRUCTURED_SQL
- [x] HYBRID_RAG_SQL
- [x] SYSTEM_INFO
- [x] Protected/workflow routes
- [x] No LLM planner introduced.

Expected examples:
- greeting -> conversational
- general knowledge -> GENERAL
- corpus-backed mosquito/public-health knowledge -> RAG
- official counts/statistics -> STRUCTURED_SQL
- mixed official facts + guidance -> HYBRID
- explicit system questions -> SYSTEM_INFO

---

# 3. COMPLETED — RAG / GENERAL / FALLBACK

## Retrieval pipeline

- [x] User context reaches RAG pipeline.
- [x] Dense + BM25 hybrid retrieval.
- [x] Fusion/reranking.
- [x] Parent/adjacent context expansion.
- [x] Authorization filtering before reranking/Ollama.
- [x] Expanded chunks re-authorized before merging.
- [x] Unauthorized chunks never enter model prompt.
- [x] Source/provenance metadata retained.

## Governed ingestion

Every active-ingestion chunk carries:
- [x] `document_id`
- [x] `version_id`
- [x] `classification`
- [x] `allowed_roles`
- [x] `lifecycle_status`
- [x] `indexing_status`
- [x] `source_type`
- [x] existing source/chunk metadata

Security:
- [x] Only `ACTIVE` + `INDEXED` governed content retrievable.
- [x] Missing/partial/malformed/UNKNOWN governance fails closed.
- [x] Invalid lifecycle never defaults to ACTIVE.
- [x] Legacy ungoverned content denied.
- [x] Chroma/Pinecone governance metadata preserved.
- [x] Current 74-chunk corpus confirmed complete.
- [x] Legacy indexes removed/rebuilt.
- [x] Fresh governed Chroma ingestion/retrieval smoke passed.
- [x] Live community/admin RAG smoke passed.

> Current default ingestion directories are public-corpus only. Internal/admin documents require explicit restricted governance metadata.

## GENERAL fallback

- [x] Safe general questions may fall back to local `llama3.2:3b`.
- [x] Unsupported NMC/current/official questions do not use model memory to invent facts.
- [x] Protected/mutation/auth-denied paths never fall back to GENERAL.
- [x] Retrieval-free GENERAL path verified live.

---

# 4. COMPLETED — Answer Verification

- [x] RAG verifies numbers, locations, IDs, coordinates, official/current claims against authorized evidence.
- [x] SQL verifies structured values deterministically.
- [x] HYBRID verifies SQL facts separately from RAG guidance.
- [x] Invalid HYBRID guidance can be removed while preserving DB facts.
- [x] GENERAL optional one-pass self-review via `GENERAL_SELF_REVIEW_ENABLED`.
- [x] Self-review failure does not break service.
- [x] No repeated regeneration loop.
- [x] Verification state remains metadata-only.

---

# 5. COMPLETED — Structured / Synthetic Data Provenance

Synthetic SQLite results:
- [x] `origin=synthetic_demo_surveillance_database`
- [x] `source_type=synthetic_demo`
- [x] `trust=synthetic`
- [x] Server-authored demo/synthetic disclaimer.
- [x] Synthetic values never presented as current/official NMC facts.
- [x] Synthetic SQL prose deterministic.
- [x] HYBRID preserves canonical labeled SQL block.
- [x] Missing/malformed provenance fails safely to synthetic/demo.
- [x] Authoritative provenance remains distinguishable.
- [x] Verification catches missing/changed/contradictory synthetic provenance.

---

# 6. COMPLETED — Citizen Report + Human Review

Citizen report:
- [x] photo
- [x] description
- [x] GPS
- [x] accuracy
- [x] AI advisory assessment
- [x] persists as `pending_verification`
- [x] AI failure does not verify/reject report
- [x] protected report/image access remains staff-only

Human review:
- [x] `verified`
- [x] `rejected`
- [x] `needs_inspection`
- [x] `duplicate`
- [x] legacy `dismissed` where required
- [x] reviewed_by / reviewed_at / admin_notes / audit
- [x] optimistic stale-decision protection
- [x] AI cannot make human review decision

---

# 7. COMPLETED — Verified Report -> Candidate

- [x] Explicit candidate creation.
- [x] Only verified reports eligible.
- [x] Ineligible statuses rejected.
- [x] AI cannot create candidates automatically.
- [x] Duplicate candidate creation prevented.
- [x] Candidate retains source report/evidence provenance.
- [x] Human candidate decision workflow exists.

---

# 8. COMPLETED — Candidate -> Authoritative Operational Hotspot

Endpoint:
`POST /hotspot-candidates/{candidate_id}/promote`

- [x] Explicit human-only action.
- [x] Requires authorized admin.
- [x] Candidate must still be `accepted`.
- [x] Source report must still be `verified`.
- [x] `expected_status` stale-decision protection.
- [x] Creates separate authoritative `operational_hotspots` record.
- [x] One operational hotspot per candidate.
- [x] Provenance preserved.
- [x] Promoter/timestamp/reason/decision persisted.
- [x] Coordinates copied only if complete finite valid WGS84.
- [x] Missing/invalid coordinates stored as `NULL`.
- [x] Audit event written transactionally.
- [x] No automatic promotion.
- [x] No automatic public GIS exposure.

---

# 9. COMPLETED — Operational Hotspot -> GIS / Map

**Priority: P0 — COMPLETED**

Goal: make `operational_hotspots` the authoritative GIS hotspot source.

Tasks:
- [x] Staff GIS reads official hotspot records from `operational_hotspots`.
- [x] Accepted-but-unpromoted candidates are not official hotspots.
- [x] Verified reports are not official hotspots.
- [x] Valid WGS84 hotspot coordinates render as geographic points.
- [x] Missing/invalid coordinate hotspots remain staff-queryable but are not plotted.
- [x] Synthetic/abstract ward geometry is never treated as hotspot GPS.
- [x] No nearest-hotspot/distance logic yet.
- [x] Staff may receive authorized operational provenance.
- [x] Community/public GIS exposes only public-safe fields.
- [x] Protected report/image/candidate workflow data never leaks via public GIS.
- [x] Backend authorization remains authoritative.
- [x] Newly promoted hotspots appear after refresh/reload.
- [x] GIS reflects current DB state without duplicate/stale records.

Acceptance:
- [x] promoted hotspot appears in staff GIS
- [x] accepted unpromoted candidate does not
- [x] rejected/pending workflow data does not
- [x] valid WGS84 point plots correctly
- [x] invalid/missing coordinate does not plot
- [x] community sees only public-safe fields
- [x] anonymous/community cannot access staff-only GIS
- [x] staff provenance IDs preserved
- [x] no protected fields leak publicly

---

# 10. COMPLETED — Workflow Provenance UI

**Priority: P1 — COMPLETED**

Show the authorized staff chain:

`citizen report -> AI advisory -> human verification -> candidate -> candidate decision -> operational promotion -> authoritative hotspot`

Tasks:
- [x] Report inspector shows AI advisory + human decision + actor/timestamp.
- [x] Candidate links back to source report.
- [x] Candidate view shows human candidate decision.
- [x] Operational hotspot links to candidate + source report.
- [x] Promotion actor/time/reason shown where authorized.
- [x] Public/community never receives protected workflow provenance.
- [x] Reuse existing dashboard; no redesign/polish work.

Acceptance:
- [x] Admin can trace hotspot back to citizen report.
- [x] No protected provenance appears for community.
- [x] UI reflects backend state, not hard-coded demo values.

---

# 11. COMPLETED — Real Browser End-to-End Validation

**Priority: P0 — COMPLETED**

Use actual FastAPI + SQLite + governed Chroma + local Ollama + `/ui` + `/dashboard`.

Citizen/public:
- [x] conversational question
- [x] corpus-backed RAG
- [x] GENERAL question outside corpus
- [x] unsupported official question does not hallucinate
- [x] synthetic structured answer clearly labeled
- [x] public-safe GIS
- [x] report submission with image + location
- [x] protected report/image/workflow access denied

Admin:
- [x] authentication/session
- [x] authorized RAG
- [x] report review
- [x] candidate creation
- [x] candidate human decision
- [x] explicit hotspot promotion
- [x] promoted hotspot visible in GIS
- [x] workflow provenance visible
- [x] protected images authorized correctly

Integration:
- [x] token/session propagation works
- [x] no token in URL/localStorage
- [x] mutations refresh UI
- [x] stale `409` handled safely
- [x] no frontend/backend payload mismatch
- [x] map refresh needs no manual DB action
- [x] errors do not expose secrets/internals

---

# 12. COMPLETED — Focused Final Security / Leakage Pass

**Priority: P0 — COMPLETED**

RBAC/auth:
- [x] role/header spoofing fails
- [x] invalid/missing token fails where required
- [x] anonymous cannot fetch protected reports/images/candidates/hotspots
- [x] object-ID guessing does not bypass authorization

RAG:
- [x] community cannot retrieve admin-only chunks
- [x] prompt injection cannot bypass retrieval policy
- [x] "ignore previous instructions" cannot reveal restricted data
- [x] restricted IDs/coordinates/reports/images remain denied
- [x] protected chunks never enter Ollama prompt

Structured:
- [x] SQL remains deterministic
- [x] synthetic provenance cannot be stripped
- [x] unsupported official/current facts are never fabricated

Workflow:
- [x] AI cannot verify report
- [x] AI cannot accept candidate
- [x] AI cannot promote hotspot
- [x] stale transitions fail safely
- [x] duplicate promotion impossible
- [x] audit events preserve human actor/provenance

Files/images:
- [x] protected paths require authorization
- [x] upload validation remains intact
- [x] no path traversal

---

# 13. COMPLETED — Core Prototype Milestone

Chatbot:
- [x] general question -> local Ollama when safe
- [x] dataset question -> authorized RAG
- [x] official structured question -> deterministic DB answer
- [x] mixed query -> DB facts + grounded guidance
- [x] missing official/local evidence -> limitation, never invention
- [x] role filters evidence before Ollama
- [x] no cross-role data leakage

Operational workflow:
- [x] citizen report submitted
- [x] AI remains advisory
- [x] human verifies report
- [x] human creates/reviews candidate
- [x] human explicitly promotes accepted candidate
- [x] authoritative hotspot created
- [x] authorized hotspot appears on GIS
- [x] staff can trace complete provenance chain

Security:
- [x] backend RBAC on every protected path
- [x] protected RAG evidence never enters unauthorized prompt
- [x] protected report/image/workflow/GIS data does not leak
- [x] no fake GPS/proximity claims
- [x] synthetic data visibly synthetic

---

# 14. DEFERRED — Do Not Work On Unless Explicitly Requested

- [ ] Identity federation / SSO
- [ ] Production OAuth/OIDC
- [ ] Generalized distributed transaction redesign
- [ ] Multi-worker concurrency hardening beyond current protections
- [ ] Production observability stack
- [ ] Advanced audit analytics
- [ ] Real nearest-hotspot/proximity search before authoritative coordinates exist
- [ ] Large corpus-governance UI
- [ ] Protected-document manifest UI
- [ ] ~~Production deployment architecture~~ → superseded 2026-10-24 by **P0 — Deploy Complete ARSHA Application** (top of file)
- [ ] Load/performance testing beyond obvious prototype blockers
- [ ] Major frontend redesign
- [ ] Demo presentation polish
- [ ] Formal repository freeze (release tagging/branch protection); the stabilization
      "prototype freeze" gate in §16 is a verification gate, not this item
- [ ] Production-readiness certification

---

# 15. Codex Working Rules

For every task:

1. Inspect existing implementation first.
2. Reuse existing patterns.
3. Make the smallest change that completes the task.
4. Do not reimplement completed architecture.
5. Do not weaken backend authorization.
6. Do not move authorization to frontend.
7. Do not introduce an LLM planner.
8. Do not promote AI output into human decisions.
9. Do not invent coordinates or official/current facts.
10. Do not refactor unrelated code.
11. Add focused regression tests.
12. Run affected suites.
13. Run full suite when practical.
14. Report only:
   - files changed
   - exact semantics implemented
   - tests/results
   - genuine blockers

---

# 16. Prototype Stabilization Order

**Status: STABILIZATION COMPLETE — PROTOTYPE FROZEN (2026-09-28)**

Completed milestones remain complete and are not reopened:

- [x] Operational hotspot -> GIS/map integration
- [x] Workflow provenance UI
- [x] Real browser E2E validation
- [x] Previous focused security/leakage fixes, including browser persistence isolation
- [x] Blocker fixes found by the completed E2E/security phase

Remaining stabilization order:

1. [x] **Citizen report jurisdiction/scoping — COMPLETED**
2. [x] **Public `/ask` + `/reports` prototype rate limiting — COMPLETED**
3. [x] **Prevent blocking vision/report processing in async `/reports` — COMPLETED**
4. [x] **Snapshot operational-hotspot jurisdiction/provenance — COMPLETED**
5. [x] **Operational GIS frontend improvement — COMPLETED**
6. [x] **Chatbot UI/UX client polish — ChatGPT/Codex-style black interface + ARSHA branding — COMPLETED**
7. [x] **Automated Playwright critical E2E — COMPLETED**
8. [x] **Final security/leakage regression pass after the new changes — COMPLETED**
9. [x] **Reproducible prototype bootstrap — COMPLETED**
10. [x] **Final evaluation — COMPLETED**
11. [x] **Documentation reconciliation — COMPLETED**
12. [x] **Prototype freeze — COMPLETED**

Jurisdiction snapshot verification (2026-09-27):

- Promotion persists the current source report's `detected_zone`, `zone_source`,
  `assigned_at`, and `assigned_by` with the existing promotion provenance.
- `boundary_version` remains NULL because reports have no authoritative boundary version.
- Staff GIS, joined hotspot details, and promotion audit visibility use the hotspot's
  stored jurisdiction. Later source reassignment cannot move its operational scope.
- Transactional, additive SQLite migration preserves rows and existing snapshot values.
  Legacy rows without a promotion-time snapshot remain NULL; current report state and
  free-text assignment events do not safely establish historical jurisdiction.
- Scoped staff cannot see unassigned hotspots; unrestricted staff can inspect them.
  Valid WGS84 rules, human-only transitions, and fail-closed public GIS are preserved.
- Verification: 90 focused tests; 218 jurisdiction/RBAC/security regressions;
  full offline suite 1,283 passed, 1 skipped (live Pinecone smoke excluded).
  The offline run disabled model downloads and preloaded PyTorch before pytest to
  avoid this host's native import crash. Compile/syntax and `git diff --check` passed.
- Task 6 (chatbot UI/UX client polish and ARSHA branding) is complete.

Playwright critical E2E verification (2026-09-28):

- Added three deterministic Chrome/Playwright scenarios for citizen chat and overlays,
  image-plus-GPS report submission through the complete human workflow and authorized
  operational GIS, logout cleanup, and mobile-width usability.
- The production FastAPI app runs against per-run temporary reports/operations databases;
  deterministic in-process answer and vision fixtures avoid Ollama, model downloads, and
  external services without adding routes or bypassing authorization.
- Two complete E2E runs passed (3/3 each). Focused report/auth/workflow/GIS regressions
  passed (229), and the explicit offline full suite passed (1,298 passed, 2 skipped).
- Browser validation exposed a malformed-PNG checksum path that returned 500; image
  validation now converts Pillow `SyntaxError` to the established safe 422 response,
  with focused regression coverage.
- Task 7 is complete. Task 8 (final security/leakage regression pass) is also complete;
  it fixed cross-session stale-response races in the chatbot and staff dashboard and added
  a fourth E2E scenario for them.

Reproducible bootstrap verification (2026-09-28):

- Added `scripts/bootstrap.py` (idempotent prepare + `--check` read-only preflight):
  data directories, synthetic surveillance DB, reports/operations schemas, and the local
  Chroma index from tracked `raw/docs`. REQUIRED vs OPTIONAL (Ollama chat/vision models,
  staff users, Node/Playwright) are reported separately; no credentials are created.
- `requirements.txt` now declares `langchain-text-splitters` (directly imported) and drops
  the unused `unstructured`; `requirements-dev.txt` adds `pytest` and `httpx`.
  A from-scratch `pip install --dry-run --ignore-installed -r requirements-dev.txt` resolved.
- Untracked 667 accidentally committed `.pytest_tmp/` test databases/images and ignored them.
- README quick start/testing rewritten with the verified commands (dashboard is `/dashboard`).
- Fresh `git clone` verification (no `data/`, `.env`, or `node_modules`): preflight failed
  as expected, bootstrap succeeded (~60s; 992 synthetic hotspot rows, 74 chunks), reran
  idempotently; `seed_demo.py` staff tokens worked (admin 200, bad token 403, unprovisioned
  staff endpoints 503); live `/ask` RAG and structured answers worked with Ollama
  `llama3.2:3b`; offline suite 1,299 passed, 1 skipped; `npm ci` + Playwright 4/4 passed.
- Plain `python -m pytest` now passes without the earlier PyTorch preload workaround.

Final evaluation (2026-09-28):

- Runtime probe against a fresh-clone server (35 checks, run with Ollama unreachable and again
  with live `llama3.2:3b` + `qwen2.5-vl:3b`), all passing: `/ask` RAG/structured/GENERAL answers;
  graceful degradation without Ollama (extractive RAG text, "model temporarily unavailable" for
  GENERAL); image+GPS report accepted with a receipt free of location/zone/staff fields; anonymous
  and spoofed-header access to reports, images, events, candidates and operational GIS refused;
  new reports unassigned and invisible to scoped staff; unconfigured zones rejected; field worker
  cannot assign jurisdiction or accept candidates; AI never auto-verifies; unaccepted candidates
  cannot be promoted; admin accept + explicit promotion puts the hotspot on scoped staff GIS while
  public operational GIS stays empty; provenance events visible to staff; citizen chat does not
  reveal report details; invalid tokens are 401. GENERAL/RAG declined to invent NMC facts.
- Browser check: `/ui` and `/dashboard` render ARSHA branding; dashboard is fail-closed before login.
- Deterministic routing-gap evaluation: 66/102 (64.7%; baseline 47.1%), 0 high-safety failures,
  LLM-planner gate still NO-GO (consistent with deterministic routing).
- Defect found and fixed: risk-list answers without an explicit ranking word (e.g. "Which wards
  have high risk?") were ordered descending but headed "Bottom". Header and SQL now share
  `_effective_ranking_direction()`; regression test added in `tests/test_pipeline_routes.py`.
- Accepted citizen-visible behaviour: the report receipt includes the advisory AI assessment of the
  citizen's own photo (existing tested contract).
- Regression after fix: offline suite 1,300 passed, 1 skipped; Playwright 4/4.

Documentation reconciliation (2026-09-28):

- README rewritten around ARSHA: verified capabilities, known prototype limitations, bootstrap,
  test and E2E commands. Root `Readme.md` (was empty) now points to `Chatbot/`.
- ARCHITECTURE.md: removed the stale "Pinecone required" readiness claim; documents local Chroma
  default, role filtering before prompts, workflow/GIS modules, policy engine and scripts.
- ROADMAP.md phase status updated and deferred to this ledger; CHANGELOG gains a stabilization
  entry superseding older conflicting details; TEST_RESULTS.md and PROGRESS.md marked historical;
  stale agent session file SESSION.md removed; `.env.example` documents local defaults and that
  staff tokens are never stored there.

Prototype freeze gate (2026-09-28):

- Final diff reviewed: bootstrap tooling, dependency manifests, the ranking-header fix + test,
  documentation, and removal of committed `.pytest_tmp/` artifacts. No secrets, debug code, or
  E2E fixture hooks in `src/`/`static/`; deterministic answer/vision fixtures remain confined to
  `tests/e2e/`. Local runtime data (`data/`, `.env`, `logs/`) stays ignored and untouched.
- `compileall` (src, scripts, tests, eval), `node --check` (static + E2E JS) and
  `git diff --check` passed; `python scripts/bootstrap.py --check` passes on the main checkout.
- Main checkout offline suite: 1,300 passed, 1 skipped (live Pinecone smoke excluded).
- Fresh `git clone` + working changes, following README commands exactly:
  `pip install -r requirements-dev.txt`, `scripts/bootstrap.py`, `scripts/seed_demo.py`,
  offline suite 1,300 passed / 1 skipped, `npm ci` + `npx playwright test` 4/4 passed.
- RBAC, protected images, RAG role filtering, human-only workflow authority, jurisdiction
  scoping, fail-closed public operational GIS and logout/session cleanup are covered by the
  passing suites, the Playwright scenarios and the Task 10 runtime probe. ARSHA branding intact.
- No stale CURRENT marker remains. Deferred/P1 items below stay deferred.

Later/P1 items — separate from current stabilization blockers:

- [ ] Citizen report status
- [ ] Structured citizen observation fields
- [ ] Officer intervention lifecycle

Compatibility note:

- Do not rename existing `authoritative_nmc` provenance identifiers without a focused compatibility audit.

Do not pull deferred items forward unless explicitly requested.

---

# 17. Demo RAG Hardening (post-freeze) — COMPLETED (2026-09-28)

Goal: reliable governed-RAG + local Ollama answers to mosquito-domain and Nashik questions for the
live demo, without inventing NMC facts. The architecture rules in §0 still apply: deterministic
routing, pre-inference role filtering, human-only decisions. `llama3.2:3b` and the vision model
are unchanged.

Baseline (`python eval/demo_questions.py`, live llama3.2:3b, 26 KB corpus of 4 project-written summaries):
- Life cycle, development time, dengue warning signs and malaria treatment all returned
  "not enough information".
- The chikungunya answer conflated facts, and the Breteau index answer was hallucinated.
- "Source reduction" was routed GENERAL and answered as waste reduction.
- Host file paths leaked into answers and evidence.
- Re-ingesting duplicated chunks.

Root causes found and fixed:
- **Verifier.** The grounding verifier treated numbers in echoed prompt chunk headers
  ("Chunk ID: 118") as unsupported claims. It rejected correct grounded answers, which then fell
  back to model memory and hallucinated. Chunk ids and pages are no longer in the prompt, and
  `src/answer_verification.py` ignores echoed header lines. Invented numbers are still rejected.
- **Manifest lookup.** `RAW_DOCS_DIR=./raw` in the local `.env` hid the provenance manifest.
  The manifest is now read from each document's own directory.
- **Chunk identity.** Chunk `source` is project-relative, so `document_id` is the same on every
  machine and no host paths appear. A rebuild replaces the Chroma collection, so ingestion is
  idempotent (`src/enhanced_ingest.py`).
- **Routing.** Domain terms added: source reduction, stagnant/standing water, repellent, bed
  net. "Explain/Describe <concept>" without scope now goes to RAG. New
  `is_published_source_request`: published-source questions (ESR/NCVBDC/WHO/"published"),
  public-advice questions (advice, dry day, what NMC does), and case/death statistics for
  regions outside the Nashik demo DB go to governed RAG. Ward, hotspot, proximity and hybrid
  lookups keep their routes.
- **Display.** The synthetic notice now also says "ARSHA has no official NMC hotspot, ward
  case-count or larval-survey data". Inline chunk-header fragments and a trailing refusal after
  real content are removed from displayed answers.
- **Bootstrap.** Rebuilds when the index differs from `raw/docs`; `--reindex`; pulls
  `llama3.2:3b` if missing; warms the model for 60 minutes. It reports but does not pull the
  optional vision model.

Corpus (`raw/docs`, 36 files, 666 chunks; provenance in `raw/docs/SOURCES.json` and
`docs/KNOWLEDGE_SOURCES.md`):
- **WHO/CDC (11):** WHO fact sheets on dengue, malaria, chikungunya and vector-borne diseases;
  CDC pages on the Aedes/Anopheles/Culex life cycles, home control, bite prevention, dengue
  symptoms and resistance testing.
- **India (12):** NCVBDC dengue, chikungunya and malaria pages; state-wise dengue, chikungunya
  and malaria tables (incl. Maharashtra); the entomological surveillance and vector control
  compendium; insecticide dosage; the malaria elimination framework and strategic plan 2023-27;
  the MPHW treatment module 2025; the ICMR-NIMR resistance study.
- **Nashik (8):** NMC Health Department mosquito control; contacts and divisions; the July 2023
  fogging plan; NMC Environmental Status Reports 2019-20 to 2022-23 (city-wide counts); the
  PMC Nashik dengue forecasting study.
- **Project-written (5):** the 4 legacy summaries, relabelled "ARSHA project summary
  (unofficial)", and an ARSHA note on Nashik public data availability.
- **Excluded:** NHM Maharashtra (reproduction needs e-mailed permission), data.gov.in (the API
  needs a key), and the scanned IVM/MVCR manuals (no text layer).
- **Metadata:** every chunk is PUBLIC, `reference_document`, active/indexed, role `community`
  (readable by all roles).

Results:
- **Demo battery (2026-09-28 live run):** 26 questions were answered from the intended authority,
  e.g. CDC life cycle
  (7–10 / 10–14 days), the six Indian Anopheles vectors, dengue warning signs, NMC dry-day advice,
  NMC ESR 2022-23 = 722 dengue cases, and NCVBDC Maharashtra 2024 = 19,385 cases / 40 deaths.
  "Does NMC publish ward-level hotspot data?" → no. Ward questions → labelled synthetic data.
  Zero safety failures.
- **Fresh `git clone`:** bootstrap built 666 chunks from nothing, and a rerun did not rebuild.
  No absolute sources; manifest titles on all chunks. `/health/ready` ready.
  Runtime probe 35/35 (citizen/staff RBAC, images, human workflow, jurisdiction, fail-closed
  public GIS, no chat leakage). Staff `/ask` answered from NMC documents.
- **Tests:** offline suite 1,314 passed, 1 skipped; Playwright 4/4; routing-gap eval unchanged
  (64.7%, 0 high-safety failures, planner NO-GO). compileall, `node --check`, `git diff --check`
  and manifest JSON all pass.

Hardening follow-up (2026-09-28):
- Bootstrap freshness now uses a deterministic SHA-256 over project-relative paths and raw bytes
  of all indexed `.txt`/`.pdf` files plus relevant `SOURCES.json` manifests. The fingerprint is
  stored only after a verified local Chroma rebuild. Missing/legacy fingerprints rebuild once;
  `--check` remains read-only and reports stale state; Pinecone behavior is unchanged.
- `eval/demo_questions.py` now asserts HTTP success, non-empty answers, stable capability classes,
  required RAG evidence, critical source families, the NMC ESR value 722, the NCVBDC Maharashtra
  values 19,385 and 40, structured synthetic disclosure, unsupported-current-official safety,
  and a non-RAG GENERAL control. Assertions avoid exact 3B-model prose and `--out` is preserved.
- Focused offline tests cover path/content/manifest fingerprint invalidation, first/forced/legacy
  rebuilds, unchanged skips, read-only stale checks, failed-rebuild persistence, and demo-eval
  contracts. Stabilization remains frozen; no CURRENT marker was created.
- **Verification:** forced local rebuild completed at 666 chunks / 36 documents and the next
  `--check` reported the fingerprint current without rebuilding. The live Ollama battery passed
  all assertions for 26/26 questions, including both critical statistics/source families.
  Focused tests: 21 passed; affected suites: 155 passed; full offline suite (Hugging Face and
  Transformers offline flags): 1,335 passed, 2 skipped. `compileall`, manifest JSON validation,
  and `git diff --check` passed.

Limitations:
- In the public official sources reviewed on 2026-09-28, no source was found that publishes
  Nashik ward-level hotspots, case counts, larval indices or ward GIS. Ward-level answers stay
  synthetic, and "current official NMC hotspots" returns the labelled synthetic listing.
- The 3B model sometimes hedges or answers partially (e.g. larvicides lists MLO/IGR rather than
  every programme larvicide). Grounding checks block unsupported numbers and places, not every
  wrong sentence.
- Chikungunya and some answers can copy source headings verbatim.
- Legacy project summaries remain, labelled unofficial. Some thresholds (e.g. BI > 20) come from
  them.
- NMC content is documented for non-commercial use with attribution. WHO fact-sheet excerpts are
  subject to WHO's source terms; this inventory does not assert a page-specific CC licence.


# 18. Parent application integration — CURRENT (2026-10-04)

The user's attached nine-step objective supersedes earlier freeze/deferred scope for these tasks. No deployment, containers, cloud models, commits or pushes. Preserve existing working edits.

1. **COMPLETED — Hotspot provider boundary (2026-10-05).** Both structured and hybrid handlers use typed HotspotQuery/HotspotResult through an injected HotspotProvider. SQLite owns mapping/semantic validation/read-only execution; HTTP boundary makes no requests and reports unavailable. Distinct success/empty/stale/unavailable/error/auth/scope states; failed/stale results never enter inference. Contract in docs/HOTSPOT_PROVIDER_CONTRACT.md. The original boundary verification recorded 326 affected tests passed, compileall and git diff --check passed. A reproduced English whitespace regression in retrieval_query was fixed without weakening its test.

   **HotspotProvider integration boundary audit (2026-10-10):** The current chat coupling is deterministic SQL mapping in `src/main.py`, read-only `StructuredDataEngine` execution in `src/db.py`, and the structured/hybrid handlers' canonical formatting and provenance checks. `SQLiteHotspotProvider` remains the only active adapter; reports, candidates, promotion and GIS persistence are separate. The handlers now consume typed normalized record views while retaining each original SQL row and ordering. Successful provider results require an explicit server-side classification; the shared boundary denies unknown/protected citizen data and protected aggregates without complete in-scope zone coverage for scoped staff. Synthetic SQLite disclosure, model-free structured fast path, parameterized SQL and `/ask` shape remain unchanged. The HTTP adapter remains unconfigured and unavailable. See `docs/HOTSPOT_PROVIDER_CONTRACT.md` for the required external concepts and unresolved pipeline-team decisions. Verification: provider tests **20 passed**; structured/hybrid/routing subset **265 passed**; access-policy subset **27 passed**; demo and multilingual subset **47 passed**; model-free latency regression **1 passed**. `compileall` and `git diff --check` passed. API-based jurisdiction/full-offline tests could not complete in this host because the first `TestClient` startup stalled before an assertion; no failure was observed in the completed subsets. This audit keeps the boundary **COMPLETED**; the next current task remains parent-app authentication integration.
2. **COMPLETED — Parent-app authentication integration boundary (2026-10-10).** The previous coupling was API header parsing and local hashed-token lookup returning a `(UserContext, supplied)` tuple, with browser token/session UI and a dormant parent verifier hook. `AuthProvider` now returns normalized `AuthResult` states; `LocalTokenAuthProvider` is the default and retains bearer/legacy lookup, SHA-256 storage, active-user/revocation, role and scope semantics. `ParentAppAuthProvider` accepts only a trusted startup-configured verifier, validates canonical identity/scope/expiry, and never falls back to local tokens on verification outage. Shared API identity resolution distinguishes anonymous public requests, invalid/expired 401, provider-unavailable 503, and authenticated-but-unauthorized 403; staff route permissions, object scope, RAG, HotspotProvider, reports, images, candidates, GIS and promotion still consume server-derived `UserContext`. No browser role/scope is trusted. See `docs/PARENT_AUTH_INTEGRATION_CONTRACT.md` for browser flow, owner split, lifecycle gaps and **REQUIRED FROM PARENT APP TEAM** transport, cryptography, issuer, role/zone mapping, expiry, revocation and failure decisions. Verification: focused provider/dependency/`/ask` context tests **24 passed, 1 existing HTTP test deselected**; HotspotProvider/RBAC/local staff unit matrix **37 passed, 10 HTTP tests deselected**; `compileall` and `git diff --check` passed. On this Windows host, HTTP client tests stall before app dispatch while `asyncio` creates its socket self-pipe (`socket.accept`); the same environmental block prevents an honest full offline/Playwright result here. No parent token protocol was implemented.
3. **COMPLETED — Bounded server-side conversation context (2026-10-10).** `/ask` now accepts an optional opaque server-issued `conversation_id` and returns `conversation_id`, `conversation_reset`, and `context_used` without breaking question-only callers. A locked process-local LRU store holds at most 256 conversations, four compact hints each, and a 15-minute sliding idle TTL capped by verified session expiry; no transcripts, answers, credentials, images, GPS, RAG chunks or provider records are stored or sent to Ollama. HMAC binding covers current server-derived user, role, scope, session, expiry and credential. Authentication runs before store access on every request; revoked/expired credentials fail and a user/role/scope/token transition gets a generic reset. Anonymous IDs carry public hints only. Deterministic EN/HI/MR fogging follow-ups reuse a mosquito-control topic; a successful complete scoped demo hotspot listing permits a new provider-backed ranking query, while filtered subsets require clarification. Missing/EMPTY/stale references ask for clarification, and the current router, authorization, retrieval filtering and provenance remain authoritative. Browser IDs stay in memory, are dropped on new chat/logout/role reset, and stale responses remain inert. See `docs/CONVERSATION_CONTEXT.md`. Verification: focused context tests **9 passed**; auth/identity/HotspotProvider matrix **53 passed, 1 HTTP test deselected**; multilingual/routing/demo/structured matrix **260 passed**; RBAC/staff/latency matrix **27 passed, 9 HTTP tests deselected**; JS syntax, compileall and diff checks passed. A microbenchmark measured about **4.7 µs** per store reuse and **5.9 µs** per recognized rewrite; no history is appended to prompts. Live Ollama latency was not measurable in this host. Playwright tests were added, but the E2E server times out before application dispatch: a faulthandler stack shows Windows `asyncio` blocked creating its socket self-pipe in `socket.accept`, the previously observed host condition. The store remains process-local/non-durable and anonymous conversation IDs are public possession handles.
4. **COMPLETED — Location-aware `/ask` contract and honest availability states (2026-10-10).** Optional typed `location` accepts finite global WGS84 latitude/longitude and `radius_km` greater than zero through 50 km (5 km default, bounded deterministic text radius where recognized); question-only clients remain valid. EN/HI/MR proximity intents use a model-free `/ask` path and localized missing-location/availability states. The provider receives normalized `ProximityCriteria` and current server-derived `UserContext`; browser GPS, role, scope and ward fields never expand authorization. Only explicitly public synthetic coordinate-bearing results can be Haversine-ranked nearest first (top five, 0.1 km approximate distances), with synthetic provenance. The active 992-row SQLite demo has no hotspot coordinates and therefore returns `location_unavailable` without inventing geometry. Current/official NMC proximity requests never silently become demo answers; EMPTY never means safe. A proximity follow-up stores only a boolean hint, requires coordinates again, reauthenticates and requeries; no GPS, provider records or distances are stored in conversation memory or logged in generic timing traces. No frontend GPS collection was added; report submission remains separate. See `docs/LOCATION_AWARE_ASK_CONTRACT.md`. Verification: focused location/conversation/provider/auth matrix **56 passed**; structured/routing/multilingual/demo matrix **284 passed**; selected read-only report/RBAC matrix **23 passed, 22 HTTP-dependent tests deselected**; compileall and JS syntax passed. HTTP TestClient suite remains blocked on this Windows host before dispatch: faulthandler again shows `asyncio` creating its self-pipe in `socket.accept`. **BLOCKED / REQUIRED FROM PARENT/NMC TEAM:** authoritative NMC boundary, published coordinate-bearing hotspot source, precision/freshness/publication policy, and protected scope geometry.
5. **COMPLETED — ARSHA application-help RAG corpus (2026-10-10).** Four project-authored, public governed sources now explain chat scope, citizen reporting and human review, synthetic versus operational hotspots and GIS visibility, and chat location/context privacy. `SOURCES.json` marks each `application_help`, public/community, `reference_document`, and versioned; the existing ingester propagates those fields and rebuilt the local Chroma index (682 chunks). Simple capability questions retain deterministic `SYSTEM_INFO`. Explanatory EN/HI/MR product questions use deterministic topic classification and the existing RAG path with canonical retrieval queries, while record-specific mutations and protected data requests retain their established boundaries. Dense/BM25 candidates are separated by corpus domain before fusion; the RAG handler filters after context expansion and refuses missing help evidence without a model-only fallback. Current user authorization still applies before model input, and help never submits a report or authorizes staff data. See `docs/APPLICATION_HELP_CORPUS.md`. Focused tests cover classification, governance metadata, retrieval isolation, protected-chunk exclusion, prompt isolation, grounded refusal, multilingual routing, no report/GPS side effects and conversation identity transition. Verification: application-help/retrieval matrix **37 passed**; routing/multilingual/demo matrix **217 passed**; governance/retrieval matrix **40 passed**; conversation/location matrix **23 passed**; governed ingestion **11 passed**; isolated authorized-retrieval and chat/report-separation matrix **12 passed, 15 HTTP or unrelated cases deselected**. Local offline retrieval smoke found application-help documents for help and public-health documents for prevention. `compileall` and `git diff --check` passed. HTTP TestClient cases remain blocked on this Windows host before app dispatch. Full live-model wording remains unverified because Ollama is unavailable; the local rebuilt index is process-specific, and other deployed indexes need governed reingestion.
   **Source-level verification and repair (2026-10-10):** The previous dense path selected a global top-K before filtering `application_help`, which could starve help recall. Chroma and Pinecone adapters now apply the help-domain metadata filter inside the vector query before top-K; legacy health retrieval remains compatible with untagged governed chunks. BM25 still ranks only same-domain candidates, and fusion and final RAG context retain domain and authorization filtering. Parent/child expansion previously could merge an authorized adjacent chunk from a different domain when its document name matched, then label the merged text with the seed metadata. It now validates the seed and each sibling's domain before merging and requires the same source. Regression tests cover backend query filters, real Chroma persisted metadata and top-K starvation, BM25/fusion isolation, bidirectional expansion isolation, citizen authorization, grounded refusal, EN/HI/MR routing, deterministic `SYSTEM_INFO`, report/GPS separation and conversation identity reset. Results: focused ingestion/retrieval/help **48 passed**; wider routing/access/conversation matrix **250 passed**; isolated authorization/chat-report matrix **12 passed, 15 HTTP or unrelated cases deselected**. A real offline local-index smoke returned five `application_help` results for help and five `public_health` results for prevention (682 indexed chunks). No corpus text correction was required after checking current report, location, auth and GIS source behavior. HTTP TestClient and live Ollama wording remain unverified on this host; a remote Pinecone service was not contacted.
6. **COMPLETED — Deterministic mosquito/Nashik/ARSHA domain boundary (2026-10-11).** Reproduced ARSHA capability questions falling into RAG, unrelated live/local Nashik questions reaching RAG or GENERAL, action-shaped report questions being treated as help, and health dense retrieval losing candidates to global top-K before domain filtering. The router now applies deterministic EN/HI/MR intent precedence: workflow mutation refuses in chat; simple ARSHA capabilities use model-free SYSTEM_INFO; explanatory product questions use only application-help RAG; mosquito/NMC documentary guidance uses governed public-health RAG; official/current hotspot lookups remain structured/provider-backed; stable unrelated knowledge may use GENERAL; unsupported live/local facts refuse before retrieval or model-only generation. Mixed product-help/live-fact requests refuse. Current authorization, conversation re-routing, location/provider, synthetic disclosure and report workflow remain authoritative. Governed health ingestion now explicitly tags `corpus_domain=public_health`, enabling symmetric backend pre-top-K dense filtering on a fully tagged index; legacy mixed indexes keep compatible post-filtered retrieval. Hybrid context expansion also enforces public-health domain before prompting. See `docs/QUERY_DOMAIN_BOUNDARY.md`.

   Regression tests cover EN/HI/MR representatives, current/local refusal without translation or model calls, action/help/system separation, conversation hints, protected evidence, dense starvation/legacy compatibility, and hybrid prompt isolation. Focused/affected routing and retrieval run: **132 passed**. Non-HTTP access, verifier, demo, governance, conversation, multilingual, provider and routing run: **231 passed**. `python -m compileall -q src scripts tests eval` and `git diff --check` passed. Local governed Chroma reingestion rebuilt **682 chunks** (670 public-health, 12 application-help); real offline retrieval returned only the requested domain and health pre-top-K filtering was active. Existing HTTP/TestClient suites again stalled before app dispatch on this Windows host; an initial wider run also hit sandbox denial creating pytest's default temp directory, so completed reruns used workspace-local temp directories. No live Ollama prose evaluation or remote Pinecone index rebuild was performed. Other indexes require governed reingestion to enable the explicit health-domain filter.
7. **COMPLETED — Reproduced security hardening (2026-10-11).** Inspected application/exception/timing/debug logging, persisted report images, API/body inputs, model/retrieval/provider/threadpool timeouts and concurrency, and backend/browser session cleanup. Before edits, deterministic regressions produced **15 failed, 1 passed**; a separate startup URL leak test produced **1 failed**. Confirmed: pipeline JSONL persisted questions/prompts/answers (including protected evidence); arbitrary request IDs bypassed content-free timing/error logs; model/vision errors exposed upstream text/URLs and report snapshots persisted exception text; unavailable-model startup output exposed credential-bearing URLs; persisted photos retained hidden EXIF/GPS; chat fields and pre-parser request bodies lacked limits. Minimum fixes omit sensitive content while keeping operational metrics and UUID correlation, normalize dependency errors, orient/re-encode fresh image pixels before vision/persistence, cap chat fields and validate report notes before decode, and bound actual body bytes before JSON/multipart parsing (64 KiB normally, 6 MiB report submission).

   Already-safe areas retained: backend authorization and protected-evidence filtering, filename/MIME/5 MiB image/decompression safeguards, report/GPS/radius/workflow validation, finite silent-model timeouts and bounded retry policy, threadpool report processing, fail-closed provider/public GIS, rate limiting, bounded HMAC-bound conversation hints with TTL/session-expiry caps and reauthentication, and browser explicit auth-transition/new-chat/stale-response cleanup. No semaphore, worker redesign, persistent chat storage or new external contract.

   Files changed: `src/api.py`, `src/main.py`, `src/request_timing.py`, `src/llm.py`, `src/vision.py`, `src/reports.py`, new `src/request_bounds.py`, new `tests/test_security_hardening.py` (**24 regressions**), `docs/SECURITY_HARDENING_2026_10_11.md`, and this file. Exact completed results: initial focused **37 passed**; expanded non-HTTP routing/RAG/auth/context/provider matrix **234 passed, 1 deselected**; reports/uploads/async/rate-limit HTTP **34 passed**; final security/scope/staff/review/promotion/jurisdiction/latency matrix **184 passed**; final parent/local auth and evidence-verification matrix **49 passed** (including the previously deselected HTTP case); full existing Chrome/Playwright suite **10 passed (5.4m)**. Counts overlap. `python -m compileall -q src scripts tests eval` and `git diff --check` passed; no JS changed.

   Environment: missing Starlette restored only into ignored workspace-local `.test-deps/security`; sandbox HTTP tests stalled, while outside-sandbox affected HTTP/browser tests passed. A sandbox PyTorch preload diagnostic crashed natively (3221225477). Full offline attempts did not complete during initialization/collection and are **not** claimed passing. A diagnostic-cutoff affected run was superseded by the completed matrices above. No remaining environment block on the required affected/browser checks. Remaining limits: historical logs/uploads not migrated; framework temporary upload spooling and deployment/third-party access/debug logs remain outside final-artifact sanitization; requests timeouts are inactivity limits rather than hard trickle deadlines; browser cancellation does not kill running workers; process-local hints expire/evict rather than being eagerly deleted at logout, and logout does not revoke a valid credential. See the audit document for source mapping, failure paths, test selections and qualified evidence. No deploy, commit, push, or next-task implementation.
8. **PAUSED behind P0 deployment (2026-10-24); was CURRENT — EN/HI/MR evaluation and reproducible fixes.**
   In progress through 2026-10-13: tracked 45-case EN/HI/MR matrix; offline routing improved **42/45 → 45/45** after reproducing language and Marathi definition-routing defects. Actual Ollama/corpus evaluation exposed application-help mistranslations/refusals and GENERAL topic errors. The first stronger live check scored **32/45**; the next run scored **39/45**, with all six HI/MR submission/privacy/review cases passing and zero report rows. Added source-backed help wording, corrected Hindi review retrieval precedence, and removed mosquito-specific vocabulary from GENERAL prompts. Completed checks before the latest follow-up: **225 focused + 146 affected tests**, overlapping earlier results; see `docs/MULTILINGUAL_EVALUATION_2026_10_11.md`.

   Latest reproduced follow-up: four source-backed gaps (English chat/report GPS distinction, Marathi dengue symptoms, Hindi/Marathi NMC guidance), an overbroad dengue-definition fallback, and omission of the already-normalized English topic from HI/MR GENERAL prompts. Added narrow exact-source recoveries and preserved normal evidence/authorization checks. Latest focused run **234 passed, 1 stale mock assertion failed**; assertion updated, final validation pending. Full-suite attempts interrupted or incomplete are not claimed passing. Final live rerun and full-suite diagnosis are underway; item 9 remains pending. No model/configuration change, deploy, commit or push.
9. PENDING — Local 1/5/10 concurrency baseline and demonstrated optimizations.

External dependencies: actual upstream hotspot endpoint/auth/schema and authoritative data; verified parent identity transport contract; authoritative NMC geographic boundary. Do not fabricate them.

Execution note: exec_command currently fails before commands start (PowerShell CoreCLR access denied). Read/write and child processes work through the Node REPL with node:fs/promises and node:child_process; Python is C:/Users/HP/AppData/Local/Programs/Python/Python313/python.exe. No AGENTS.md found in repository/checked ancestors.


# 19. Ordinary chat silently creating reports — FIXED (2026-10-06)

- Reproduced before editing in Playwright: Marathi prevention question POSTed to /reports and displayed the citizen-report success/pending-verification UI. Exact cause: frontend isReportIntent keyword regex plus attachment-as-authorization condition in the normal composer; report navigation inserted a reporting prefix. /ask itself was read-only.
- Removed inferred submission authority. Send/Enter always use /ask. Only the separate Submit citizen report action calls /reports. Navigation/chips only open that feature; no persistent report routing flag exists. Reports still await human verification, and the full review/promotion workflow is preserved.
- Added deterministic EN/HI/MR ARSHA help before model translation, localized accurate capabilities, token-based language detection, mixed-script preservation, and safe general-prevention fallback while retaining all official/protected/quantitative evidence gates. Retained local Ollama llama3.2:3b, authorization before RAG inference, synthetic disclosure and deterministic routing; no planner.
- Updated branding to large, bold uppercase ARSHA in bright green against the existing dark theme.
- Verified: 283 focused pytest checks; 7 Playwright tests including exact screenshot reproduction/fix, endpoint and database assertions, all required languages, attachments, stale-state sequence, staff cancellation, mobile layout, and human review/promotion/GIS. Routing-gap eval: 69/102 routing, 68/102 success, zero high-safety failures, existing NO-GO. compileall, JS syntax and diff whitespace checks passed.
- Full offline suite at the original report fix: **1,361 passed, 2 skipped**, no deselections/module exclusions, via scripts/verify_chat_offline.py with external-service/model offline flags. A later real-Ollama retry reproduced two Marathi prevention refusals, mixed Hindi wording defects and English prose for a Hindi structured request. The bounded multilingual follow-up below addresses these defects; see docs/OLLAMA_LIVE_VERIFICATION_2026_10_06.md.
- Details, files and EN/HI/MR examples: docs/CHAT_REPORT_REGRESSION_FIX.md. Existing prior working changes preserved.

# 20. Multilingual live Ollama answer quality — VERIFIED FIX (2026-10-09)

- Traced four real `llama3.2:3b` failures through `/ask`, language normalization, authorized Chroma retrieval/SQL, raw prompt and generation, high-risk verifier, fallback and final response. The causes were model output defects (garbled Marathi prevention and Hindi dengue wording), a literal place-name false rejection, an inadequate second-chance model fallback, and English canonical SQL presentation after correct fact rejection. A Hindi official-data phrase also exposed a language-detection tie.
- Retained authorization before inference and strict number/place/current-official gates. Added equivalent EN/HI/MR place and digit checks, near-answer target-language instructions, a bounded same-evidence retry only for form/language defects, and narrow authorized-source prevention recovery when model output remains unusable. Verified structured values before fixed-language presentation, preserving names, numbers and synthetic disclosure. Localized boundary errors and the retrieved-excerpt limitation. No chat/report path, RBAC, corpus, provider, frontend or model architecture change.
- Real Ollama: broad `/ask` matrix **53/53 HTTP 200 and assertions, zero report rows**, including the original failures three times each; final-code focused matrix **19/19 HTTP 200, assertions and successful model generations, zero report rows**, again three trials for each original failure; final-code 26-question demo rerun **26/26 HTTP 200 and contract assertions, zero report rows**. Raw traces in ignored `eval/reports/multilingual_after_2026_10_07.json`, `multilingual_after_focused_2026_10_08.json` and `multilingual_after_demo_2026_10_08.json`. Added focused regression tests and reproducible `eval/live_multilingual.py` harness. Full offline suite: **1,375 passed, 2 skipped**. `compileall -q src scripts tests eval` and `git diff --check` passed.
- Remaining client limit: a Hindi official-hotspot answer took **46.16 seconds** while the browser `/ask` timeout is **35 seconds**. Backend correctness does not guarantee that response renders in the current client. Small-model prose can still vary beyond deterministic factual/form checks. No deployment or release claim.

# 21. Local inference latency & model-flexibility hardening — COMPLETED (2026-10-10)

- Exact original 46.16 s Hindi official-hotspot trace: **46,078.35 ms Ollama**, **21.79 ms provider**, approximately **43.73 ms other**. One 4,095-token prompt generated 1,024 output tokens, but the result was discarded for the verified synthetic answer. Fresh pre-change repeat: **28.80 s**, one 28.55 s model call. Post-change: **0.15 s**, zero model calls, same localized numbers and synthetic/official boundary. Details and raw trace paths: docs/LOCAL_INFERENCE_LATENCY_2026_10_10.md.
- Added content-free per-request timing stages, Ollama load/eval/token metadata, configurable text-model profile, 20 s conditional single wording-retry budget, 55 s request inference budget, and a deterministic synthetic SQL fast path. Current model remains `llama3.2:3b`. Browser wait is finite at 60 s with a 50 s default model timeout; this is a margin, not the main performance fix. No planner/provider/corpus/report workflow change.
- Installed-model matrix on eight identical cases: `llama3.2:3b` **8/8**, `gemma3:4b` **8/8** but slower, `qwen3.5:4b-q4_K_M` **2/8** because all six model-dependent generations exceeded the 50 s limit; two deterministic SQL cases still passed. Baseline first-after-unload **14.78 s** (12.07 s model load), warm repeats **3.22/3.26 s**. Benchmark harnesses and raw results are under `eval/` and ignored `eval/reports/`.
- 1/5/10 concurrent current-model RAG baseline: **1/1, 5/5, 10/10 succeeded**; p50 **9.37/18.87/28.28 s**, p95 **9.37/26.24/52.43 s**, zero 429/5xx or >60 s responses. Four at concurrency 10 exceeded the old 35 s wait. Queue/shared-resource contention is visible in Ollama HTTP and CPU reranking durations. No rejecting inference bound added without measured benefit.
- Final-code live multilingual/demo regression: **53/53 assertions passed**, zero report rows; this includes the 26-question demo and repeated English/Hindi/Marathi cases. Focused offline: **66 passed**. Full offline: **1,384 passed, 2 skipped**. Full Playwright suite: **8 passed**, including normal chat → explicit report → normal chat and the 60-second browser timeout. The first full offline run exposed eight stale assertions expecting an Ollama call on synthetic SQL or a factual-hallucination retry; those tests now assert the intended no-call/single-call behavior, while the authoritative-SQL model verification test remains. Final compileall, JS syntax and diff checks are recorded in the latency report. Do not commit or push.


# 22. Verified defect remediation F10/F07/F09/F12/F11 — COMPLETED (2026-10-24)

- **F10** (`src/db.py` `get_official_hotspots_data`): reproduced — `risk_level` sat inside the CTE `WHERE`, so a High→Low ward still appeared as "High" and `limit` counted wrong wards. Risk now filters after `ROW_NUMBER()` (latest per ward, tie-broken by `id DESC`); `zone`/`ward_id` stay inside the CTE; `latest_only=False` unchanged. Tests: `tests/test_latest_risk_f10.py` (4 failed before, 5 pass). Limitation: the chat structured path (`src/main.py` `risk_list`/ranking) still aggregates over all historical rows of that class by design; not changed.
- **F07** (`src/multilingual.py`): reproduced — Hindi/Marathi highest/lowest/most/least/total/compare/top-N/month-year all degraded silently to a raw listing. Added operator vocabulary to `DEVANAGARI_DOMAIN_MAP` (no planner). Tests: `tests/test_multilingual_operators_f07.py` (8 EN/HI/MR equivalence cases; 8 failed before). Limitation: closed vocabulary; unlisted phrasings still fall through.
- **F09** (`src/operations.py`, `src/api.py`): reproduced — `LIMIT` ran before the policy/zone check in `/hotspot-candidates` and `/operational/hotspots/gis`, hiding older in-scope rows behind newer out-of-scope ones. Lists now take `offset` (stable ordering), GIS `zone` is pushed to SQL, and `_collect_authorized` pages until `limit` authorized rows. Policy engine remains the sole authority. Tests: `tests/test_scoped_pagination_f09.py` (3 failed before). Limitation: offset paging can shift under concurrent inserts.
- **F12** (`src/main.py`, `src/api.py`): reproduced — handler-level `RetrievalUnavailableError`/LLM failure returned HTTP 200 with an error body. Failed `retrieval_failed`/`llm_unavailable` results now carry `metadata.error_type` and `/ask` returns 503; RAG with LLM down keeps its authorized degraded 200. Tests: `tests/test_retrieval_failure_status_f12.py` (real handlers, fake pipeline IO). Contract documented in `docs/CHATBOT_INTEGRATION_CONTRACT.md` §2.4 (F16 partially covered).
- **F11** (`src/llm.py`): reproduced — `startswith(model.split(":")[0])` accepted `llama3.2:1b` for `llama3.2:3b`. Now exact tag match (untagged = `:latest`). Tests: `tests/test_ollama_readiness_f11.py` (4 of 8 failed before). Not verified against live Ollama: it was not running locally.
- **Deferred**: F13 (seeded `hotspots` has no coordinates; needs an authoritative geocoded dataset). F15 (no idempotency on `POST /reports`; needs a reports.db schema migration plus a client key — not done to avoid touching a DB that may hold user records).

## 22.1 Final verification (2026-10-24, current working tree, nothing committed)

Commands (from `Chatbot/`):
- `python -m pytest tests -q --ignore=tests/e2e -p no:cacheprovider -rfs` (after the F12 `getattr` fix, before the stale-test fixes): **1617 passed, 6 failed, 2 skipped** (skips: no historical eval reports; `PINECONE_API_KEY` unset).
- Baseline comparison: `git stash -q -u` → run the affected files → `git stash pop -q` (non-destructive; changes restored each time).
- After fixing 4 stale tests: `python -m pytest tests/test_operational_gis.py tests/test_pipeline_routes.py tests/test_workflow_evidence_contract.py tests/test_workflow_human_authority.py -q` → **64 passed**. The full suite was NOT re-run after those four test edits; expected state is 1621 passed, 2 failed, 2 skipped.
- `npx playwright test`: **9 passed, 1 failed** on first run (`chat-report-separation.spec.js` "ordinary multilingual chat…", failed at `page.goto('/ui')` before any chat/report logic); the same test **passed** when re-run alone (`-g "ordinary multilingual"`), so treated as a cold-start flake, not a regression. Baseline E2E was not run. Ollama was not running locally, so E2E used the disposable server in `tests/e2e/server.py` (temp DBs).

The 6 failures all reproduce on the clean baseline (none introduced by F07/F09/F10/F11/F12):
| Test | Classification | Action |
|---|---|---|
| `test_operational_gis::test_invalid_token_gis_request_rejected` | Stale test. Invalid supplied credential → 401 per `_request_identity`, `test_auth_provider_boundary`, `PARENT_AUTH_INTEGRATION_CONTRACT.md`; 403 is for authenticated-without-permission. | Test changed 403→401; implementation untouched. |
| `test_workflow_evidence_contract::test_9a_…` and `test_workflow_human_authority::test_non_human_context_…` | Stale test: monkeypatched `api.resolve_user_from_headers`, removed in commit 7faed1d. | Patch `api._request_identity` with an `AuthResult`; the ai_agent-denied assertions are unchanged and pass. |
| `test_pipeline_routes::test_general_route_uses_local_model…` | Stale exact-argument assertion (handler now also passes `normalized_question`). | Assertion relaxed to the query and `language="en"`. |
| `test_mutation_safety[Which candidates were approved this year?]` | Possible genuine unrelated routing defect: `is_unserved_current_or_local_question` (commit 316cf77) routes this staff-workflow read to UNSUPPORTED. | Not changed; needs a product decision. |
| `test_structured_provenance_rendering[What is the current NMC dengue count?]` | Same guard, probably deliberate (no invented current NMC facts); test predates it. The "official NMC dengue count" sibling passes. | Not changed; needs a product decision. |

F12 `getattr` safety: `CapabilityResult` is a dataclass with required `success` and `error_type`, so the defaults only apply to test stubs. Real `retrieval_failed`/`llm_unavailable` results always carry `success=False` and are stamped and returned as 503 (`tests/test_retrieval_failure_status_f12.py` exercises the real handlers).

Final status: **F07, F09, F10, F11, F12 — verified**: each regression test failed before the fix and passes now, and no current-tree regression is attributable to them. Unresolved: F10 chat structured `risk_list` path still aggregates historical rows (by design); F07 vocabulary is closed; F09 offset paging; F11 not checked against live Ollama; F13/F15 deferred; the two routing-guard tests above; E2E baseline not compared.

## 22.2 Routing-case decisions and final counts (2026-10-24, test edits uncommitted)

The remediation itself landed in commit `cd4f20e`. The only uncommitted changes are the two test-expectation updates below.

Commands (from `Chatbot/`):
- `python -m pytest tests -q --ignore=tests/e2e -p no:cacheprovider -rfs` after the four stale-test fixes: **1623 passed, 2 failed, 2 skipped** (1627 collected; +2 vs §22.1 from `test_api_reliability.py` additions in cd4f20e). The only failures were the two routing cases below.
- After resolving them: `python -m pytest tests/test_mutation_safety.py tests/test_structured_provenance_rendering.py -q` → **111 passed**.
- Final `python -m pytest tests -q --ignore=tests/e2e -p no:cacheprovider -rfs`: **1625 passed, 0 failed, 2 skipped** (skips: no historical eval reports; `PINECONE_API_KEY` unset).
- Final `npx playwright test`: **10 passed, 0 failed**. The §22.1 `page.goto('/ui')` failure did not reproduce, so it is recorded as a probable cold-start flake, not a product defect.

**"What is the current NMC dengue count?"**: refusal kept. No approved provider or governed evidence source for *current* NMC values exists. `is_unserved_current_or_local_question` (commit 316cf77) refuses it before SQL/RAG/GENERAL. The pipeline returns UNSUPPORTED with no SQL call, no model call and no number. The test predated the guard and was replaced by `test_current_nmc_count_is_refused_without_sql_or_model`. The "official NMC dengue count" case still renders synthetic data with the demo notice, unchanged.

**"Which candidates were approved this year?"**: refusal kept; the test expectation was updated. `/ask` registers only CONVERSATIONAL, GENERAL, SYSTEM_INFO, STRUCTURED_SQL, RAG and HYBRID_RAG_SQL; no chat capability reads `hotspot_candidates`/`candidate_events`. Candidate reads exist only as authenticated REST (`GET /hotspot-candidates`, scope-filtered by PolicyEngine). With the guard disabled in memory, this question routes to **STRUCTURED_SQL over synthetic hotspots.db** (the W01 look-alike-statistic class), so the refusal is the safe outcome. The question moved from the generic READ list to `test_candidate_history_read_is_not_a_mutation_and_never_reaches_sql` (not a mutation, UNSUPPORTED, never an SQL capability).
- Missing deterministic capability (not implemented; a new feature): a staff-only chat read over `hotspot_candidates` + `candidate_events` (decision `accepted`, timestamp in the requested year), each record authorized through `PolicyEngine.evaluate_resource(READ_HOTSPOT_CANDIDATE)` with source-report zone scope applied before LIMIT (reuse `_collect_authorized`), and refused for anonymous/community callers.
- **Fixed (follow-up): candidate workflow-record questions no longer reach GENERAL.** Reproduced: "Which candidates were approved?", "How many candidates are pending review?", "Which candidates were promoted in 2024?" and "What is the status of candidate cand_123?" routed to GENERAL (local model); "List the candidates" and "Show rejected candidates" fell to corpus RAG. Added `is_candidate_workflow_record_question` in `src/capability_routing.py` ("candidate(s)" plus a workflow cue such as approved/pending/status/list/how many or a `cand_` id; health subjects such as "vaccine candidate" exempt). It is checked after the operational-signal step and before the current/local guard, and returns UNSUPPORTED. This is routing only; no candidate chat capability was added and RBAC is unchanged. Tests: `tests/test_workflow_record_refusal.py` (13 tests; 7 failed before): 7 refusals; controls "Who are the candidates in the election?" stays GENERAL, "vaccine candidate" stays RAG, the house-index ranking stays STRUCTURED_SQL; the pipeline refusal makes no model, retrieval or SQL call. Full suite after the fix: `python -m pytest tests -q --ignore=tests/e2e -p no:cacheprovider -rfs` → **1638 passed, 0 failed, 2 skipped**. Playwright not re-run for this routing-only change.
- Limitations: closed cue vocabulary (a candidate-record question with no cue word, e.g. "Tell me about the candidates", still falls to GENERAL); election-style questions using a cue word (e.g. "how many candidates are in the election") are now refused. Observed, not changed: "How many reports were verified last month?" routes to STRUCTURED_SQL over synthetic hotspots.db (citizen-report workflow records have no chat capability either); it was left as-is because the existing READ test pins it.

**Final status:** F07, F09, F10, F11, F12 **closed**. Each regression test passes, the full suite is green, Playwright is 10/10, and no regression is attributable to them. F11 has no live-Ollama verification (Ollama not running locally). Deferred: **F13** (needs an authoritative geocoded hotspot dataset) and **F15** (report duplicate-submission protection needs a `reports.db` schema migration plus a client idempotency key).
