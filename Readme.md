# Mosquito Risk Intelligence System

Intelligent Vector-Borne Disease Monitoring for Nashik, Maharashtra. The project combines aerial environmental evidence, trap observations and human field verification. It currently includes a Google Maps surveillance frontend, a private FastAPI/PostgreSQL/PostGIS storage and LunchBox pilot, an aerial annotation workspace, and a separate Chatbot/RAG module.

Start with [project context](PROJECT_CONTEXT.md), [working instructions](AGENTS.md) and the [documentation index](Documentation/README.md).

## Repository layout

| Folder | Purpose |
| --- | --- |
| `frontend/` | React/TypeScript application, public ward/imagery assets and browser tests |
| `backend/` | Private FastAPI service, SQL schema and additive database updates |
| `deploy/ubuntu/` | Storage pilot deployment, registration, smoke checks and recovery tools |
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

If local map configuration is absent, create `.env.local` from `.env.example` inside `frontend/` and configure the browser key privately. A missing key produces an explicit configuration state. See [Google Maps setup](Documentation/GOOGLE_MAPS_SETUP.md).

Routes: Overview `/`, Sites & Map `/sites`, and KBTCOE · LunchBox `/lunchbox`. The map uses the owner-approved 31-ward collection and four real first-flight orthophoto layers. Overview and Sites & Map retain six labelled demo surveillance records; their statuses and statistics are illustrative.

The LunchBox page requires the private pilot API and an operator token held only in page memory. See [LunchBox integration](Documentation/LUNCHBOX_INTEGRATION.md) and [storage operations](Documentation/UBUNTU_STORAGE_PILOT.md). The Vite development proxy is not a production reverse proxy.

## Other workstreams

- [Drone workspace](Aerial_Intelligence/Drone_First_Flight/README.md): source imagery, annotation releases and review restrictions. No model training is authorized or performed in the current candidate.
- [Chatbot](Chatbot/README.md): separate module; its authentication, storage and API are not integrated with the React surveillance workflow.
- [System roadmap](Documentation/SYSTEM_ROADMAP_AND_STATUS.md): implemented scope and the remaining manual verification/intervention/follow-up workflow.

## Validation

Run from `frontend/`:

```sh
npm run typecheck
npm run lint
npm run build
npm test
```

Fresh checks on 23 October 2026 passed typecheck, lint, build and all 28 normal regression tests. Tests use ports 5187/5188, blank/invalid map keys and mocked LunchBox responses. The two servers have separate dependency caches. Live Google checks are separate: `npm test -- --config playwright.live.config.ts`.

These local checks do not establish backend persistence, physical-device readiness, model performance or end-to-end operational acceptance. See [checkpoints](Documentation/IMPLEMENTATION_CHECKPOINTS.md) for dated validation limits. Keep credentials, generated output and original scientific data out of browser-served `frontend/public/`.
# Mosquito Risk Intelligence System — ARSHA prototype

The working prototype lives in [`Chatbot/`](Chatbot/README.md): the ARSHA citizen assistant,
citizen reporting, the staff verification dashboard, and the human-governed hotspot workflow
(FastAPI + SQLite + local Ollama).

Start with [`Chatbot/README.md`](Chatbot/README.md) for setup, bootstrap and tests.
`Chatbot/TASKS.md` is the task ledger. The other top-level folders are empty placeholders.
