# Mosquito Risk Intelligence System

Intelligent Vector-Borne Disease Monitoring for Nashik, Maharashtra. The project combines aerial environmental evidence, trap observations and human field verification. It includes a Google Maps surveillance frontend, a private FastAPI/PostgreSQL/PostGIS storage and LunchBox pilot, an aerial annotation workspace, and the ARSHA Chatbot/RAG module with citizen reporting and staff review. The frontend hosts the Assistant UI and links to staff review; the two backends retain separate authentication, storage and workflows.

Start with [project context](PROJECT_CONTEXT.md), [working instructions](AGENTS.md) and the [documentation index](Documentation/README.md).

## Repository layout

| Folder | Purpose |
| --- | --- |
| `frontend/` | React/TypeScript application, public ward/imagery assets and browser tests |
| `backend/` | Private FastAPI service, SQL schema and additive database updates |
| `deploy/ubuntu/` | Storage pilot deployment, registration, smoke checks and recovery tools |
| `deploy/docker-compose.yml` | Incoming Chatbot/Ollama/Caddy stack; does not connect the storage pilot |
| `tools/` | Offline imagery preparation and LunchBox reference utilities |
| `Aerial_Intelligence/Drone_First_Flight/` | Original survey data, annotation releases, frozen rules and review evidence |
| `Chatbot/` | Independent chatbot/RAG application and its canonical documentation |
| `Ground_Intelligence/` | Ground workstream placeholder |
| `geojson/`, `kml/` | Historical Ward 7 inputs and compatibility evidence |
| `Documentation/` | Project guides, roadmap and implementation checkpoints |

## Run the frontend

From the repository root:

```sh
cd frontend
npm ci
npm run dev
```

Vite defaults to port 15173 on Windows and 5173 elsewhere. Use `npm run dev -- --port 15174` to override it.

If local map configuration is absent, create `.env.local` from `.env.example` inside `frontend/` and configure the browser key privately. A missing key produces an explicit configuration state. See [Google Maps setup](Documentation/GOOGLE_MAPS_SETUP.md).

| Route | Behavior |
| --- | --- |
| `/` | System introduction, workspace entry points and intended surveillance-to-response workflow |
| `/sites` | Sites & Map defaults to real aerial findings; `?records=demo` selects six labelled demo sites |
| `/lunchbox` | Private KBTCOE inventory and LunchBox observations |
| `/assistant` | Native React chat page using Chatbot's `/ask`, with tab-scoped history, sources and retry controls |
| `/staff-review` | In-app staff review page, embedding Chatbot's `/dashboard` when available |

The map uses the owner-approved 31-ward collection and four real first-flight orthophoto layers. Aerial classifications do not establish mosquito breeding or field verification. Demo site statuses and statistics remain illustrative. Unknown React routes redirect to `/`; top navigation lists implemented destinations.

The LunchBox page requires the private pilot API and an operator token held only in page memory. See [LunchBox integration](Documentation/LUNCHBOX_INTEGRATION.md) and [storage operations](Documentation/UBUNTU_STORAGE_PILOT.md). The Vite development proxy is not a production reverse proxy.

## Connect both backends locally

Run the frontend alongside the main backend and optional Chatbot service:

**Current local setup (27 October 2026):** keep Ubuntu storage behind the SSH tunnel and set `CHATBOT_LOCAL_TARGET=http://127.0.0.1:8000` alongside `STORAGE_API_TARGET=http://127.0.0.1:8091` in `frontend/.env.local`. Run Chatbot locally and Vite from `frontend/`. Chatbot UI/API and `/health/live` go directly to Windows; `/api/*` continues to Ubuntu. See [local setup and deferred work flags](Documentation/CHATBOT_SERVICE.md#local-dashboard-with-ubuntu-storage--27-october-2026). No Ubuntu deployment or local database is required. Leave the local override empty to use the backend-adapter setup below.

1. Main backend: for the complete local Chatbot flow, run the updated backend locally using [the service setup](Documentation/CHATBOT_SERVICE.md). The existing private Ubuntu tunnel, `ssh -N -L 8091:127.0.0.1:8091 kbt-server`, still supports the recorded storage/LunchBox pilot, but that older deployment has not received the Chatbot adapter. Aerial case actions also require migration 003 and private package/import validation. No server update is performed here.
2. Chatbot: follow [its setup and bootstrap instructions](Chatbot/README.md), then from `Chatbot/` run `python -m uvicorn src.api:app --host 127.0.0.1 --port 8000`. Its SQLite databases, retrieval index and optional Ollama models are separate from PostGIS. Staff review uses Chatbot staff credentials, separate from storage operator/aerial staff credentials.
3. Set the frontend target below in `frontend/.env.local` and restart Vite. Set the Chatbot origin in the main backend's process environment. Preserve existing private map/storage configuration.

```dotenv
STORAGE_API_TARGET=http://127.0.0.1:8091
```

The backend uses `CHATBOT_BASE_URL=http://127.0.0.1:8000` by default. The old frontend `CHATBOT_API_TARGET` setting is ignored. Vite dev and preview both use `STORAGE_API_TARGET`; for another local backend/tunnel port change that setting. Targets contain service origins without paths or credentials. See [service integration and failure containment](Documentation/CHATBOT_SERVICE.md) for local commands and container networking limits.

| Frontend request | Upstream | Path handling |
| --- | --- | --- |
| `/api/*` (including `/api/lunchbox/*`, `/api/aerial/*`, `/api/health`) | Storage, default `8091` | Strip `/api` |
| `/ui`, `/dashboard`, `/static/*`, `/ask`, `/auth/*`, `/reports`, `/reports/*`, `/hotspot-candidates`, `/hotspot-candidates/*`, `/operational/*`, `/public/*`, `/hotspots`, `/health`, `/health/*` | Main backend `/chatbot/*`, then internal Chatbot (default `8000`) | Vite adds `/chatbot`; backend removes it |
| React routes and bundled assets | Vite frontend | Serve locally |

A native Assistant and a shared origin do not provide shared identity, database synchronization or a unified case lifecycle. Chatbot is optional: both pages show unavailable/retry states while keeping navigation accessible. The native chat preserves its transcript during service loss; citizen report submission, voice and staff sign-in remain in the standalone module. See the [native Assistant contract](Documentation/CHATBOT_SERVICE.md#native-assistant-page--29-october-2026). The backend adapter bounds concurrency and timeouts, has no startup dependency on Chatbot and temporarily stops forwarding after repeated failures.

## Deployment scope

The existing [Ubuntu pilot](Documentation/UBUNTU_STORAGE_PILOT.md) runs storage FastAPI, PostgreSQL/PostGIS and private evidence on loopback `8091`, separately from WebODM. The incoming [ARSHA stack](deploy/DEPLOYMENT.md) runs Chatbot, Ollama and Caddy serving the React build; only Caddy publishes ports. Its current `/api/*` handler strips the prefix and forwards to **Chatbot**, so LunchBox/aerial requests are not connected there. Vite target overrides do not configure Caddy or a static build.

A combined production setup still needs reviewed private routing to the main backend adapter, separate authentication and aerial migration/package validation. No deployment, migration, import or public exposure is performed here.

## Other workstreams

- [Drone workspace](Aerial_Intelligence/Drone_First_Flight/README.md): source imagery, annotation releases and review restrictions. No model training is authorized or performed in the current candidate.
- [Chatbot](Chatbot/README.md): ARSHA setup, bootstrap and module tests; [task ledger](Chatbot/TASKS.md). Its UI is accessible from React, while its authentication, storage and operational API remain separate from the storage pilot.
- [System roadmap](Documentation/SYSTEM_ROADMAP_AND_STATUS.md): implemented scope and the remaining manual verification/intervention/follow-up workflow.

## Validation

GitHub Actions runs frontend checks, isolated backend adapter tests and a deterministic Chatbot unit subset on pushes to `main` and PRs targeting `main`, with manual runs also supported. Actions are pinned to verified commit SHAs. See [continuous integration](Documentation/CONTINUOUS_INTEGRATION.md) for coverage, reports and the GitHub-plan blocker to merge enforcement. No service credentials are required.

Run from `frontend/`:

```sh
npm run typecheck
npm run lint
npm run build
npm test
npm run test:routing
```

Normal browser tests use ports 5187/5188 (15187/15188 on Windows, override the first port with `PW_TEST_PORT`), blank/invalid map keys and mocked services. The two servers have separate dependency caches. `test:routing` requires built `dist/` and forwards real HTTP through Vite dev/preview to an isolated main-backend stub, checking routing, methods, bodies and authorization headers. Backend adapter checks are documented in [service integration](Documentation/CHATBOT_SERVICE.md). Live Google checks remain separate: `npm test -- --config playwright.live.config.ts`.

On 26 October 2026, after adding failure containment: typecheck, lint and build passed; all **38** normal Playwright regressions passed; routing checks passed for **dev and preview**; **6** isolated Python adapter tests passed, including real HTTP to a stub upstream and main-app routes with a stub database. Desktop/mobile unavailable screens were visually inspected. No live Chatbot/model/Google, database persistence, migration or deployment validation was run for this change.

These local checks do not establish backend persistence, physical-device readiness, model performance or end-to-end operational acceptance. See [checkpoints](Documentation/IMPLEMENTATION_CHECKPOINTS.md) for dated validation limits. Keep credentials, generated output and original scientific data out of browser-served `frontend/public/`.


## Historical first homepage revision — 1 November 2026 (superseded below)

Overview now summarizes the validated aerial findings catalog, links mapped/location-pending counts to URL-preserved map filters, and lists findings awaiting location review. Capture dates and evidence restrictions remain explicit. The shared shell uses top navigation with an accessible mobile menu; placeholder identity and planned navigation entries have been removed. LunchBox and Assistant entry cards describe their separate purposes/access. Demo records remain available in Sites & Map. This frontend change adds no deployment or operational verification workflow.


## System homepage — 1 November 2026

The homepage now introduces the whole mosquito surveillance system: aerial evidence, ground observations, community reports, knowledge support and human review. It provides four working entry points (Sites & Map, LunchBox, ARSHA Assistant and staff review), describes the intended observe/verify/respond/follow-up cycle, and explicitly marks field verification and response as in development. It makes no service-health or operational-total claims and does not fetch the survey catalog. The completed A–D survey remains evidence within Sites & Map; it no longer defines the homepage. Shared top navigation and readable responsive typography are retained. No backend workflow or deployment changed.
