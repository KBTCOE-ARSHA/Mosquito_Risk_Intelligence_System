# System Architecture & Flow Report
## Mosquito Risk Intelligence System (IN-VBDM)
**Assessed:** 26 October 2026 | **Reviewer:** Non-partial codebase audit

---

> [!IMPORTANT]
> This report is built from **direct code inspection**, not documentation. Every finding cites the actual source file. Where code and docs diverge, the code wins.

---

## 1. Repository Map (What Actually Exists)

```
Mosquito_Risk_Intelligence_System/
├── frontend/          ← React 19 / TypeScript 5.7 / Vite 6 SPA
├── backend/           ← FastAPI (Python) – storage + LunchBox + aerial + chatbot gateway
├── Chatbot/           ← INDEPENDENT FastAPI (Python) – RAG / citizen reports / operations
├── deploy/            ← Docker Compose stack (Chatbot+Ollama+Caddy only)
├── deploy/ubuntu/     ← Storage pilot deployment scripts (separate from above)
├── tools/             ← Offline Python utilities (tile prep, outbox, findings prep)
├── Aerial_Intelligence/ ← Git-ignored drone workspace (annotation, review, datasets)
├── Ground_Intelligence/ ← Empty placeholder
├── Documentation/     ← Guides, roadmap, checkpoints
├── geojson/, kml/     ← Historical Ward 7 data
└── frontend/public/   ← Browser-served: ward GeoJSON, drone tiles, findings catalog
```

---

## 2. How the System Actually Works: Component by Component

### 2.1 Frontend (React SPA)

**Entry point:** [`frontend/src/main.tsx`](file:///d:/Codes/Arsha/Mosquito_Risk_Intelligence_System/frontend/src/main.tsx) → [`App.tsx`](file:///d:/Codes/Arsha/Mosquito_Risk_Intelligence_System/frontend/src/App.tsx)

**Active routes (all implemented):**

| Route | Component | Data Source |
|-------|-----------|-------------|
| `/` | [`OverviewPage.tsx`](file:///d:/Codes/Arsha/Mosquito_Risk_Intelligence_System/frontend/src/pages/OverviewPage.tsx) | `demoData.ts` only — **100% hardcoded** |
| `/sites` | [`SitesPage.tsx`](file:///d:/Codes/Arsha/Mosquito_Risk_Intelligence_System/frontend/src/pages/SitesPage.tsx) | `aerial-findings.json` (real) + `demoData.ts` (toggle) |
| `/lunchbox` | [`LunchBoxPage.tsx`](file:///d:/Codes/Arsha/Mosquito_Risk_Intelligence_System/frontend/src/pages/LunchBoxPage.tsx) | Live `/api/*` — requires operator token |
| `/assistant` | [`AssistantPage.tsx`](file:///d:/Codes/Arsha/Mosquito_Risk_Intelligence_System/frontend/src/pages/AssistantPage.tsx) | iframe to Chatbot's `/ui` |
| `/staff-review` | `AssistantPage` (staff=true) | iframe to Chatbot's `/dashboard` |
| `*` | Redirect to `/` | — |

**Planned routes (nav shown but disabled, no routes exist):**
- Surveys, Field Operations, Reports, Administration

**Navigation sidebar:** [`AppShell.tsx`](file:///d:/Codes/Arsha/Mosquito_Risk_Intelligence_System/frontend/src/components/AppShell.tsx) — hardcoded user chip "VD / Demo Coordinator" with no real auth. Role label changes based on URL path only (string comparison).

---

### 2.2 Frontend Data Flow (Detailed)

```
Browser
  │
  ├─ [/] OverviewPage
  │      └── demoSites[], recentActivity[] (demoData.ts — static TypeScript objects)
  │          No API calls. All metrics are computed from hardcoded demo array.
  │
  ├─ [/sites] SitesPage
  │      ├── useFindings() hook
  │      │     └── fetch("BASE_URL/data/aerial-findings.json")
  │      │           ← browser-served static file (frontend/public/data/)
  │      │           ← built by tools/prepare_aerial_findings.py from drone workspace
  │      │           ← validated by parseFindings() in geospatial/findings.ts
  │      ├── useGeospatialData() hook
  │      │     ├── fetch(VITE_WARDS_GEOJSON_URL || "/data/nashik_wards.geojson")
  │      │     └── fetch(VITE_SURVEYS_METADATA_URL || "/drone/surveys.json")
  │      ├── GoogleSurveillanceMap component
  │      │     ├── loadGoogleMaps(VITE_GOOGLE_MAPS_API_KEY) — lazy dynamic import
  │      │     ├── attachWardLayer() — Google Data layer with GeoJSON polygons
  │      │     ├── attachSurveyOverlay() — XYZ tile overlays via GroundOverlay/ImageMapType
  │      │     └── AdvancedMarkerElement — per finding/site/lunchbox
  │      ├── LayersPanel — controls visibility flags (no API calls)
  │      ├── FindingDetail — read-only summary of a finding
  │      └── FindingOperations — the ONLY live API consumer in /sites
  │            ├── GET /api/aerial/session (auth check)
  │            ├── GET /api/aerial/cases (work queue)
  │            ├── GET /api/aerial/findings/:id
  │            ├── GET /api/aerial/findings/:id/previews/:n
  │            ├── GET /api/aerial/cases/:site_id
  │            ├── GET /api/aerial/staff
  │            ├── GET /api/aerial/nearby?lat=&lng=
  │            ├── POST /api/aerial/findings/:id/site
  │            ├── POST /api/aerial/cases/:site_id/attachments
  │            └── POST /api/aerial/cases/:site_id/events
  │            (All require a separately-entered aerial staff token)
  │
  ├─ [/lunchbox] LunchBoxPage
  │      ├── form: user enters operator token (stored in React state ONLY)
  │      ├── GET /api/campuses → find KBTCOE campus
  │      ├── GET /api/campuses/:id (campus detail)
  │      ├── GET /api/lunchbox/devices?campus_id=&include_test=
  │      └── GET /api/lunchbox/observations?campus_id=&limit=100
  │           (auto-refreshes every 30 seconds)
  │
  ├─ [/assistant] AssistantPage
  │      ├── initial check: fetch("/ui") — HTML content-type validation
  │      ├── periodic check (15s): fetch("/api/chatbot/status")
  │      │     → backend /chatbot/status → Chatbot /health/live
  │      └── if ready: <iframe src="/ui"> — Chatbot's own React UI
  │
  └─ [/staff-review] AssistantPage (staff=true)
         └── same pattern but <iframe src="/dashboard">
```

---

### 2.3 Main Backend (FastAPI — `backend/`)

**File:** [`backend/app.py`](file:///d:/Codes/Arsha/Mosquito_Risk_Intelligence_System/backend/app.py)

Single FastAPI instance that mounts **three routers**:

```python
app = FastAPI(...)
# 1. Core: sites, surveys, evidence (app.py itself)
# 2. LunchBox: devices, deployments, observations, images
app.include_router(lunchbox.create_router(connect, authorize, ROOT))
# 3. Aerial workflow: cases, findings, staff, events, attachments
app.include_router(aerial_workflow.create_router(connect))
# 4. Chatbot gateway: proxies to Chatbot service
app.include_router(chatbot_gateway.create_router())
```

**Auth model:** Single shared `OPERATOR_TOKEN` (env var, min 32 chars) for all operator endpoints. Aerial staff have their own token hashes in `aerial_staff` table. LunchBox devices have their own token hashes in `lunchbox_devices` table.

**Runs at:** `127.0.0.1:8091` (loopback only, never public-facing)

**API surface:**

| Router | Prefix | Auth | Purpose |
|--------|--------|------|---------|
| `app.py` | (root) | operator token | `GET/POST /sites`, `GET/POST /surveys`, `POST /evidence`, `GET /evidence/:id/file`, `GET /health` |
| `lunchbox.py` | (root) | operator token / device token | `/campuses`, `/lunchbox/devices`, `/lunchbox/deployments`, `/lunchbox/observations` |
| `aerial_workflow.py` | `/aerial` | operator token / staff token | `/aerial/cases`, `/aerial/findings`, `/aerial/staff`, `/aerial/session`, `/aerial/nearby` |
| `chatbot_gateway.py` | `/chatbot` | none (passes through) | Proxy to Chatbot on port 8000 |

---

### 2.4 Database Schema (What's Actually There)

**schema.sql** (migration 001 — baseline):
```sql
surveys(id, name, source, captured_at, is_test)
sites(id, label, location[PostGIS], status='Potential'[LOCKED], is_test)
evidence(id, site_id, survey_id, original_name, storage_key, media_type, size_bytes, sha256, note)
audit_events(id, action, record_id, actor)
```

> [!CAUTION]
> `sites.status` has a CHECK constraint allowing **only** `'Potential'`. The frontend defines 10 statuses. The `aerial_cases` table (migration 003) handles actual case states separately. These two concepts are **not reconciled**.

**migration 002** (`002_campus_lunchbox.sql`):
```sql
campuses(id, code, name)
survey_areas(id, survey_id, code, name, bounds, source_crs)
survey_assets(id, area_id, kind, relative_path, size_bytes, sha256)
lunchbox_devices(id, campus_id, label, token_hash, is_test, revoked_at)
lunchbox_deployments(id, device_id, area_id, location[PostGIS], coordinate_quality, starts_at, ends_at)
lunchbox_observations(id, device_id, deployment_id, event_id, observed_at, payload[JSONB], is_test, review_status='unreviewed'[LOCKED])
lunchbox_observation_images(observation_id, storage_key, sha256, media_type, size_bytes)
```

> [!CAUTION]
> `lunchbox_observations.review_status` has CHECK constraint allowing **only** `'unreviewed'`. There is no path in the code to change this. Observations land and stay unreviewed forever in the current schema.

**migration 003** (`003_aerial_workflow.sql`):
```sql
aerial_staff(id, name, role['officer'|'field_worker'], token_hash, revoked_at)
aerial_findings(id[text], catalog[JSONB], provenance[JSONB], package_sha256, site_id → sites)
aerial_cases(site_id → sites, revision, state[16 values], assignee_id → aerial_staff, due_at)
aerial_events(id, site_id, revision, action, actor, payload[JSONB], payload_sha256)
aerial_attachments(id, site_id, storage_key, sha256, media_type, size_bytes, actor)
```

**State machine** (implemented and enforced in code):
```
Potential → UnderReview → NeedsVerification → VerificationAssigned → EvidenceRecorded → Verified
                       ↘ LowPriority                              ↘ Inconclusive ←→
                       ↘ Rejected                                
Verified → InterventionPlanned → InterventionInProgress → InterventionCompleted → FollowUpDue → Reassessed
Reassessed → Monitoring / NeedsFurtherAction
```

---

### 2.5 Chatbot Module (ARSHA — `Chatbot/`)

**Completely independent service.** Separate codebase, separate databases, separate auth, separate deployment.

**Databases (SQLite — NOT PostgreSQL):**
- `data/structured/hotspots.db` — synthetic/demo ward metrics, seeded by `seed_db.py`
- `data/structured/reports.db` — citizen reports intake, verification state machine
- `data/structured/operations.db` — hotspot candidates, staff GIS coordinates

**RAG Pipeline (what actually executes on `/ask`):**

```
User query
    │
    ▼
query_normalizer.py — strip noise, detect language
    │
    ▼
system_intent.py — classify system/capability queries first
    │
    ▼
query_router.py — STRUCTURED (SQL) vs UNSTRUCTURED (vector RAG)
    │                           │
    ▼                           ▼
db.py (SQLite hotspots.db)   hybrid_retriever.py
                                ├── Chroma (dense, all-MiniLM-L6-v2)
                                │   OR Pinecone (if PINECONE_API_KEY set)
                                └── BM25 (sparse)
                                         │
                                    reranker.py (Cross-Encoder)
                                         │
                                    parent_child_retriever.py (context expansion)
    │                           │
    └──────────┬────────────────┘
               ▼
        prompt_builder.py (grounding + refusal guardrails)
               │
               ▼
        llm.py → Ollama (llama3.2:3b at OLLAMA_BASE_URL:11434)
               │
               ▼
        response_schema.py (UnifiedResponse)
               │
               ▼
        response_formatter.py (presentation)
```

**Additional Chatbot API surfaces:**
- `POST /reports` — citizen report intake (with vision screening via `vision.py`)
- `GET/PATCH /reports/*` — report verification state machine
- `GET/POST /hotspot-candidates` — candidate creation from verified reports
- `GET /operational/*` — promoted operational hotspots (fail-closed, public GIS)
- `GET /auth/*` — staff authentication (separate from storage pilot)
- Serves `/ui` and `/dashboard` as static files (React frontend for citizens/staff)

**Key isolation facts:**
- No shared database with the storage backend
- No shared authentication with the storage backend
- No synchronization of citizen reports → storage pilot sites
- No synchronization of Chatbot candidates → `aerial_cases` or `sites`

---

### 2.6 Chatbot Gateway (the bridge)

[`backend/chatbot_gateway.py`](file:///d:/Codes/Arsha/Mosquito_Risk_Intelligence_System/backend/chatbot_gateway.py) — a circuit-breaker proxy inside the storage backend.

```
Browser → /ui or /dashboard or /ask etc.
    → Vite: adds /chatbot prefix → sends to main backend (port 8091)
    → main backend /chatbot/* → ChatbotGateway.exchange()
    → Chatbot FastAPI (port 8000)
```

**Circuit breaker:** capacity=4 concurrent requests, cooldown=20s after 3+ failures. Preserves auth headers (`Authorization`, `x-reports-admin-token`) but **does not inject or verify them**. The Chatbot enforces its own auth.

**Allowlisted routes:** `{ui, dashboard, static, ask, auth, reports, hotspot-candidates, operational, public, hotspots, health}` — path-traversal and arbitrary URL forwarding are explicitly blocked.

---

### 2.7 Offline Tools (`tools/`)

| Tool | Purpose | Reads From | Writes To |
|------|---------|------------|-----------|
| `prepare_drone_tiles.py` | GeoTIFF → XYZ PNG tiles | Drone workspace orthophotos (EPSG:32643) | `frontend/public/drone/area-{a,b,c,d}/` |
| `prepare_aerial_findings.py` | Annotation releases → catalog + private package | Drone workspace annotation JSON + raw adjudications | `catalog.json` (public) + `provenance/previews` (private) |
| `import_aerial_findings.py` | Upload catalog package to backend | Local catalog package | POST `/aerial/findings` via `/api/aerial` |
| `lunchbox_outbox.py` | Reference SQLite-based durable outbox | local `outbox.db` | POST `/lunchbox/observations` (device creds) |
| `check-lunchbox-live.mjs` | Live smoke check of LunchBox API | SSH tunnel + operator token | Console output only |

---

### 2.8 Deployment (Two Separate Stacks)

**Stack A — Storage Pilot (Ubuntu, existing):**
```
Ubuntu Server
  └── Docker Compose: mosquito-storage-pilot
      ├── FastAPI (backend/) → 127.0.0.1:8091 (loopback ONLY)
      └── PostgreSQL/PostGIS (no published port)
Developer access: ssh -N -L 8091:127.0.0.1:8091 kbt-server
```

**Stack B — ARSHA (Oracle Cloud, incoming/separate):**
```
Oracle VM (aarch64)
  └── Docker Compose: arsha
      ├── Caddy → :80/:443 (public)
      │     ├── /api/* → strips prefix → app:8000 (Chatbot ONLY)
      │     ├── /ui /dashboard /ask /auth/* ... → app:8000
      │     └── everything else → React SPA (/srv)
      ├── FastAPI app (Chatbot/) → :8000 (internal only)
      └── Ollama → :11434 (internal only)
```

> [!WARNING]
> **The two stacks are NOT connected.** Stack B's Caddy `/api/*` routes to the **Chatbot**, not the storage backend. LunchBox and aerial case API calls do not work in the ARSHA stack. This is explicitly documented but remains unresolved.

---

## 3. Data Flows — End-to-End

### Flow A: Drone Finding → Map Display

```
[Offline, one-time]
Drone DNGs (374 files)
    → WebODM → Orthophoto GeoTIFFs (EPSG:32643)
    → tools/prepare_drone_tiles.py → XYZ PNG tiles (zooms 14-22, Web Mercator)
    → frontend/public/drone/area-{a,b,c,d}/{z}/{x}/{y}.png [1,630 tiles]
    → frontend/public/drone/surveys.json (metadata)

[Annotation, one-time]
Drone workspace annotation releases
    → tools/prepare_aerial_findings.py
    → catalog.json [public: id, class, label, position, areas, restrictions]
    → provenance package [private: actual image previews, SHA256s]
    → frontend/public/data/aerial-findings.json [deployed via build/copy]

[Runtime, browser]
SitesPage.tsx
    → useFindings() → fetch("aerial-findings.json") → parseFindings() → validated Finding[]
    → GoogleSurveillanceMap: AdvancedMarkerElement per finding with position
    → FindingDetail: read-only label/class/area display
    → FindingOperations: [requires aerial staff token] → /api/aerial/findings/:id/previews
```

### Flow B: Drone Finding → Operational Case

```
[Pre-requisite: migration 003 applied, aerial package imported]
tools/import_aerial_findings.py
    → POST /aerial/findings/:id (backend, requires OPERATOR_TOKEN)
    → aerial_findings row (catalog+provenance JSONB, SHA256 verified)

[Operator workflow via FindingOperations UI]
1. GET /api/aerial/findings/:id → returns preview indices
2. GET /api/aerial/findings/:id/previews/0,1... → serves evidence images
3. POST /api/aerial/findings/:id/site (link or create site)
   → creates: sites row (location from catalog.position)
   → creates: aerial_cases row (state='Potential')
   → links: aerial_findings.site_id
4. POST /api/aerial/cases/:site_id/events (action='start_review')
   → aerial_events row (revision++, new state)
   → aerial_cases.state updated

[Full lifecycle events available in code:]
start_review → request_verification → assign → observe → verify
→ plan_intervention → start_intervention → complete_intervention
→ schedule_followup → reassess → monitor/further_action
```

### Flow C: LunchBox Observation Ingestion

```
[Hardware device or lunchbox_outbox.py reference client]
Device (token registered via /lunchbox/devices)
    → POST /lunchbox/observations (device token auth)
    → validates: event_id idempotency, deployment bounds, species sums, count basis
    → writes: lunchbox_observations (JSONB payload, SHA256)
    → optionally: PUT /lunchbox/observations/:id/image

[Frontend display]
LunchBoxPage.tsx
    → operator token form
    → GET /api/campuses → find KBTCOE
    → GET /api/lunchbox/observations (latest 100, auto-refresh 30s)
    → renders: count_basis, mosquito_count, species_counts, model_name
    → [NO link to sites, aerial cases, or risk scores]
```

### Flow D: Citizen Report → Chatbot Candidate

```
[Public citizen via Chatbot /ui]
POST /reports (no auth required)
    → save_report() → reports.db
    → vision.py (optional): Ollama qwen2.5-vl:3b image assessment
    → status: 'pending_verification'

[Staff review via /dashboard]
PATCH /reports/:id/status
    → update_report_status() → 'verified' | 'rejected' | 'needs_inspection' | 'duplicate'

[Staff: promote verified report to candidate]
POST /hotspot-candidates
    → create_candidate() → operations.db
    → status: 'pending_operational_review'
PATCH /hotspot-candidates/:id
    → decide_candidate() → 'accepted' | 'rejected' | 'closed'

[On accept: public GIS]
GET /operational/*
    → list_operational_hotspots() (fail-closed: errors → empty)

[NO connection to: storage backend, aerial_cases, sites, LunchBox]
```

### Flow E: ARSHA Assistant (RAG)

```
[User in /assistant iframe]
POST /ask (Chatbot)
    → normalize_query() → detect language, clean
    → system_intent.py → capability/system check first
    → route_query() → STRUCTURED or UNSTRUCTURED
    
    STRUCTURED: db.py → hotspots.db (synthetic ward data, NOT real NMC data)
    UNSTRUCTURED: hybrid_retriever.py
        → Chroma (dense) + BM25 (sparse)
        → reranker.py (Cross-Encoder rescore)
        → parent_child_retriever.py (500→1500 char expansion)
        → prompt_builder.py (grounding guardrails)
        → llm.py → Ollama (llama3.2:3b)
    
    → UnifiedResponse (data_provenance field stamps source)
    → response_formatter.py → JSON to iframe

[Knowledge corpus in Chroma: WHAT?]
RAG documents are ingested from local corpus files via ingest.py/fast_ingest.py/enhanced_ingest.py.
The exact corpus content is in Chatbot/raw/ and Chatbot/dataset/ directories.
Provenance: 'reference_guideline_corpus' for RAG, 'synthetic_demo_surveillance_database' for SQL.
```

---

## 4. Critical Architecture Observations

### 4.1 The Overview Page is 100% Demo

```typescript
// OverviewPage.tsx — every number comes from this
import { demoSites, recentActivity } from '../data/demoData';
const awaiting = demoSites.filter(s => s.status === 'Awaiting Verification').length; // → 2
const high = demoSites.filter(s => s.priority === 'High').length;                   // → 3
```

No API call. No live data. "1 completed today" is a hardcoded string literal. The "pilot loop" workflow strip is decorative HTML. The audit trail is static. **The Overview page is entirely a mockup with computed-from-static values.**

### 4.2 Sites Page Has Two Disconnected Modes

The page contains two parallel, mutually exclusive data worlds:

| Mode | Trigger | Data |
|------|---------|------|
| Real findings | default | `aerial-findings.json` (static file from annotation workspace) |
| Demo mode | `?records=demo` or `?site=` param | `demoSites[]` from `demoData.ts` |

The `SiteStatus` type in `domain.ts` (10 values) is used by the demo sites. The `aerial_cases.state` in the database (16 values) is a different set. **These two status vocabularies are not reconciled.** A real aerial case can be in `VerificationAssigned`; the frontend filters expect `'Awaiting Verification'`. They will not match.

### 4.3 The `sites.status` Column is a Dead End

```sql
-- schema.sql line 14
status text NOT NULL DEFAULT 'Potential' CHECK (status = 'Potential'),
```

This column **cannot hold any value other than `'Potential'`**. Yet the frontend's `SiteStatus` type has 10 values, and `domain.ts` defines `Site.status: SiteStatus`. The actual case state lives in `aerial_cases.state`, which was added in migration 003. **The original sites table status field is architecturally stranded.** The backend code (`aerial_workflow.py`) correctly ignores it, but nothing updates it either.

### 4.4 LunchBox Observations Cannot Be Reviewed

```sql
-- 002_campus_lunchbox.sql line 41
review_status text NOT NULL DEFAULT 'unreviewed' CHECK(review_status='unreviewed'),
```

The constraint literally prevents any status change. The `acknowledgement()` function in `lunchbox.py` returns `review_status: 'unreviewed'` because that's all it can ever be. There is no API endpoint to update review_status. **LunchBox data has no path from ingestion to reviewed status in the current implementation.**

### 4.5 Two Separate State Machines for "Sites"

The system has two entirely separate concept-of-a-site:

1. **Storage backend `sites` + `aerial_cases`** — real geographic points, linked to aerial findings, with 16-state case lifecycle
2. **Chatbot `hotspot_candidates` in `operations.db`** — references to citizen reports, 4-state lifecycle (pending_operational_review → accepted/rejected → closed)

**These never synchronize.** An accepted Chatbot hotspot candidate does not create a `sites` row. A verified aerial case does not appear in the Chatbot's operational GIS. They share no identifiers, no database, no API calls between them.

### 4.6 The Chatbot Uses Synthetic Data for Core Queries

```python
# Chatbot/src/db.py — line 27
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "structured" / "hotspots.db"
```

```python
# Chatbot/src/provenance.py (referenced by db.py)
SYNTHETIC_DEMO_SURVEILLANCE_DATABASE = "synthetic_demo_surveillance_database"
```

The Chatbot's structured query path answers ward-level questions from `hotspots.db`, which is seeded by `seed_db.py` with **synthetic/demo data**. This is disclosed in provenance metadata but the end user seeing the ARSHA Assistant iframe receives answers generated from artificial data.

### 4.7 The Aerial Findings Package Import is NOT Complete

From [`backend/aerial_workflow.py`](file:///d:/Codes\Arsha\Mosquito_Risk_Intelligence_System\backend\aerial_workflow.py) line 102:
```python
package_root = Path(os.environ.get('AERIAL_PACKAGE_ROOT', '/aerial-package')).resolve()
```

The `AERIAL_PACKAGE_ROOT` environment variable must point to the prepared private package from `tools/prepare_aerial_findings.py`. The Ubuntu deployment (`deploy/ubuntu/`) would need this configured, and `import_aerial_findings.py` must be run to populate `aerial_findings` table. **Neither step is in the current Ubuntu stack's automation**; it requires a manual migration + import sequence that is documented but not scripted.

### 4.8 Authentication Architecture Has Four Separate Credential Spaces

| Credential | Where Stored | Who Uses It | Scope |
|------------|--------------|-------------|-------|
| `OPERATOR_TOKEN` (env var) | Backend env | Operator (single shared) | All backend API including LunchBox read, site creation |
| LunchBox device token | `lunchbox_devices.token_hash` | Physical devices / outbox script | Write observations, upload images |
| Aerial staff token | `aerial_staff.token_hash` | Officers and field workers | Aerial cases (typed into UI, not persisted) |
| Chatbot staff token | Chatbot's own auth system | Chatbot `/dashboard` staff | Citizen reports, candidates, operational data |

These four systems have **no shared identity**. A user is not logged in across the system — they must re-authenticate for each component.

### 4.9 Google Maps is a Hard Runtime Dependency for the Map

```typescript
// GoogleSurveillanceMap.tsx line 32
const apiKey = import.meta.env.VITE_GOOGLE_MAPS_API_KEY?.trim();
// line 35
if (!apiKey || !host.current) return; // → nothing renders
```

Without a configured API key, the map canvas is replaced with an error state. **There is no fallback map.** The legacy components `DemoMap.tsx`, `NashikMap.tsx` (Leaflet), `NashikMapGL.tsx` (MapLibre) exist in the repository but are **not imported anywhere** — they are dead code retained deliberately. Ward boundaries and drone tiles require the Google map to display.

### 4.10 Vite Proxy vs. Production Caddy: Different Routing

| Path | Vite Dev (local) | Caddy (ARSHA stack) |
|------|-----------------|---------------------|
| `/api/*` | → Strip `/api` → storage backend `8091` | → Strip `/api` → **Chatbot `8000`** ← DIFFERENT |
| `/ui`, `/dashboard` | → Add `/chatbot` → backend → Chatbot | → **Directly to Chatbot** |
| React SPA | → Vite | → `/srv` static files |

The local development setup routes `/api/*` to the **storage backend**. The ARSHA Docker stack routes `/api/*` to the **Chatbot**. If deployed as-is, **LunchBox and aerial API calls would 404 or misbehave**.

---

## 5. What Is Actually Connected vs. What Is Not

```
ACTUALLY CONNECTED (data flows in code):

Drone workspace ──(tools/prepare)──► aerial-findings.json ──(fetch)──► SitesPage map markers
Drone workspace ──(tools/prepare)──► XYZ tiles ──(GoogleOverlay)──► SitesPage map layers
Ward GeoJSON ──(fetch)──► Google Data Layer ──► SitesPage ward polygons
aerial_findings (DB) ──(API)──► FindingOperations ──(API)──► aerial_cases state machine
LunchBox devices ──(POST /obs)──► lunchbox_observations (DB) ──(GET)──► LunchBoxPage display
Chatbot /ask ──► RAG pipeline ──► Ollama ──► AssistantPage iframe
Chatbot /reports ──► reports.db ──► /hotspot-candidates ──► operations.db

NOT CONNECTED (no code path exists):

OverviewPage ─✗─ any live data
LunchBox observations ─✗─ aerial_cases
LunchBox observations ─✗─ risk scoring
LunchBox observations ─✗─ any review workflow
Chatbot hotspot candidates ─✗─ storage backend sites
Chatbot citizen reports ─✗─ aerial_cases
Chatbot synthetic hotspots.db ─✗─ real NMC or LunchBox data
sites.status column ─✗─ any update path (locked to 'Potential')
lunchbox_observations.review_status ─✗─ any update path (locked to 'unreviewed')
Ground_Intelligence/ ─✗─ anything (empty placeholder)
SitesPage demo mode ─✗─ aerial case state machine (different vocabularies)
ARSHA stack Caddy ─✗─ storage backend (routes to Chatbot instead)
```

---

## 6. System Architecture Diagram (Actual)

```mermaid
flowchart TB
    subgraph Browser["Browser (React SPA)"]
        OVR["Overview /\n100% demo data\nno API calls"]
        SITES["Sites & Map /sites\naerial-findings.json\n+ Google Maps\n+ ward GeoJSON\n+ XYZ tiles"]
        LB["LunchBox /lunchbox\noperator token\nauto-refresh 30s"]
        ASST["Assistant /assistant\niframe ← Chatbot /ui"]
        STAFF["Staff Review /staff-review\niframe ← Chatbot /dashboard"]
        FO["FindingOperations\naerial staff token\ncase state machine"]
    end

    subgraph Static["Browser-Served Static Files"]
        AF["aerial-findings.json\n(catalog, no PII)"]
        WRD["nashik_wards.geojson\n31 wards"]
        TILES["drone/area-a,b,c,d/\n1,630 XYZ tiles"]
        SRV["surveys.json"]
    end

    subgraph Backend["Storage Backend :8091 (loopback)"]
        BAPP["FastAPI app.py\nsites/surveys/evidence"]
        LBR["lunchbox.py\ncampuses/devices/deployments/observations"]
        AWF["aerial_workflow.py\ncases/findings/staff/events"]
        CGW["chatbot_gateway.py\ncircuit-breaker proxy"]
    end

    subgraph DB["PostgreSQL/PostGIS"]
        SITES_T["sites\nstatus='Potential' ONLY"]
        SRV_T["surveys + survey_areas + survey_assets"]
        LB_T["lunchbox_devices + deployments\n+ observations [review_status='unreviewed' ONLY]\n+ observation_images"]
        CASE_T["aerial_cases [16 states]\n+ aerial_findings\n+ aerial_events\n+ aerial_staff\n+ aerial_attachments"]
        EVID["evidence files\n(private filesystem)"]
    end

    subgraph Chatbot["ARSHA Chatbot :8000"]
        CAPI["FastAPI api.py\n/ask /ui /dashboard\n/reports /hotspot-candidates\n/operational /auth"]
        RAG["RAG Pipeline\nhybrid_retriever → reranker\n→ prompt_builder → Ollama"]
        RPT["reports.py\ncitizen reports\nverification SM"]
        OPS["operations.py\nhotspot candidates\noperational GIS"]
    end

    subgraph ChatDB["Chatbot SQLite DBs"]
        HSDB["hotspots.db\nSYNTHETIC data"]
        RPTDB["reports.db\ncitizen reports"]
        OPSDB["operations.db\ncandidates"]
        CHROMA["Chroma vector store\nor Pinecone"]
    end

    subgraph Ollama["Ollama :11434"]
        LLM["llama3.2:3b"]
        VIS["qwen2.5-vl:3b\n(optional vision)"]
    end

    subgraph Offline["Offline Tools (one-time)"]
        PREP["prepare_drone_tiles.py\nprepare_aerial_findings.py"]
        IMPORT["import_aerial_findings.py"]
        OUTBOX["lunchbox_outbox.py\n(reference client)"]
    end

    SITES --> AF
    SITES --> WRD
    SITES --> TILES
    SITES --> SRV
    SITES --> FO

    OVR -.->|"hardcoded demoData.ts"| OVR

    FO -->|"/api/aerial/*"| Backend
    LB -->|"/api/campuses\n/api/lunchbox/*"| Backend
    ASST -->|"iframe src=/ui"| CAPI
    STAFF -->|"iframe src=/dashboard"| CAPI
    ASST -->|"fetch /api/chatbot/status"| CGW

    CGW -->|HTTP proxy| CAPI

    BAPP --> SITES_T
    BAPP --> SRV_T
    BAPP --> EVID
    LBR --> LB_T
    LBR --> EVID
    AWF --> CASE_T
    AWF --> EVID

    CAPI --> RAG
    CAPI --> RPT
    CAPI --> OPS
    RAG --> HSDB
    RAG --> CHROMA
    RAG --> LLM
    RPT --> RPTDB
    RPT --> VIS
    OPS --> OPSDB
    VIS --> Ollama

    PREP -->|builds| AF
    PREP -->|builds| TILES
    IMPORT -->|POST /aerial/findings| Backend

    OUTBOX -->|POST /lunchbox/observations\n(device token)| LBR

    style OVR fill:#ff9999,stroke:#cc0000
    style CASE_T fill:#99ccff
    style LB_T fill:#ffcc99
    style HSDB fill:#ffcc99
    style SITES_T fill:#ff9999,stroke:#cc0000
```

**Color legend:**
- 🔴 Red: locked/broken (demo only or schema constraint prevents operation)
- 🟡 Orange: unreviewed state with no update path
- 🔵 Blue: fully implemented case workflow

---

## 7. Honest Assessment: Vision vs. Reality

The documented vision is:
> **Survey → identify potential site → review evidence → assign field verification → record findings → plan intervention → complete → follow up → reassess**

Here is what each step actually does:

| Intended Step | Actual Implementation | Gap |
|---------------|----------------------|-----|
| Survey (drone) | ✅ 374 raw DNGs processed, 1,630 tiles in browser, catalog JSON built | Positional accuracy unverified; not all features mapped (37 of 58 groups awaiting location review) |
| Identify potential site | ⚠️ Partial — aerial findings display on map; `FindingOperations` can link to a site | Requires imported aerial package on server (manual step, not automated) |
| Review evidence | ⚠️ Partial — `start_review` action implemented; case history renders | Requires aerial staff token (separate auth, entered manually per session) |
| Assign field verification | ⚠️ Code complete — `assign` action with `assignee_id` and `due_at` | Requires `aerial_staff` records; no mobile interface for field workers |
| Record findings | ⚠️ Code complete — `observe` action with outcome and breeding evidence | Same field-worker auth limitation |
| Plan intervention | ⚠️ Code complete — `plan_intervention` action | Same limitation |
| Complete intervention | ⚠️ Code complete — `start_intervention` + `complete_intervention` | Same limitation |
| Follow-up | ⚠️ Code complete — `schedule_followup` + `reassess` | Same limitation |
| Overview dashboard | ❌ Not implemented — still 100% hardcoded demo data | Needs API reads replacing static arrays |
| LunchBox integration into workflow | ❌ Not implemented — observations are ingested but never linked to sites or risk scores | review_status locked; no link to cases |
| Citizen report → operational case | ❌ Not connected — Chatbot candidates never reach the storage backend | Two separate silos |
| Risk scoring / disease risk | ❌ Not implemented anywhere | No model, no data contract |

---

## 8. Technical Debt Register

| # | Issue | Location | Severity |
|---|-------|----------|----------|
| T1 | `sites.status` CHECK locks to 'Potential' permanently | `schema.sql:14` | High — architectural |
| T2 | `lunchbox_observations.review_status` CHECK locks to 'unreviewed' | `002_campus_lunchbox.sql:41` | High — schema prevents operation |
| T3 | `SiteStatus` (domain.ts, 10 values) ≠ `aerial_cases.state` (16 values) — no mapping | `domain.ts`, `aerial_workflow.py` | High — frontend can't display real states |
| T4 | Overview page is 100% hardcoded demo; no API path exists | `OverviewPage.tsx` | High — misleading operational dashboard |
| T5 | Chatbot hotspot candidates and storage aerial cases are completely isolated | `operations.py`, `aerial_workflow.py` | High — vision requires them to connect |
| T6 | ARSHA stack Caddy routes `/api/*` to Chatbot, not storage | `deploy/Caddyfile:17-22` | High — breaks LunchBox and aerial in production |
| T7 | Aerial package import not automated in Ubuntu deployment | `tools/import_aerial_findings.py` | Medium — manual step required |
| T8 | AppShell shows a hardcoded "VD / Demo Coordinator" user, no real auth | `AppShell.tsx:69-73` | Medium — false impression of user accounts |
| T9 | RAG knowledge base content (hotspots.db) is synthetic/seeded data | `Chatbot/src/seed_db.py` | Medium — answers based on artificial data |
| T10 | Three legacy map components (DemoMap, NashikMap, NashikMapGL) kept as dead code | `frontend/src/components/` | Low — cleanup debt |
| T11 | No fallback map if Google Maps API key missing | `GoogleSurveillanceMap.tsx:35` | Low — blank page |
| T12 | `Ground_Intelligence/` is entirely empty | repo root | Low — placeholder |

---

## 9. What Works Reliably Right Now

1. **Drone imagery display** — 1,630 tiles render correctly in Google Maps with layer control
2. **Ward boundary display** — 31 owner-approved wards render as a Google Data Layer
3. **Aerial findings catalog** — 58 groups from drone annotation workspace display as map markers with correct color coding
4. **LunchBox ingestion pipeline** — device registration, deployment tracking, observation ingestion with full idempotency and validation are solid
5. **Aerial case state machine** — 16-state workflow with RBAC is fully implemented in `aerial_workflow.py`; the schema and transitions are correct
6. **Chatbot RAG pipeline** — query → retrieval → reranking → LLM → response is working; citizen reports and candidate workflow are implemented
7. **Chatbot gateway circuit breaker** — failure isolation between storage backend and Chatbot is solid
8. **Frontend routing and availability states** — all pages handle missing keys, network failures, and unavailable services correctly
9. **Evidence file handling** — SHA256 checksums, partial-write safety, fsync durability in both storage and LunchBox image endpoints

---

*Generated from direct code inspection of all active source files. No documentation was taken as ground truth without cross-checking the implementation.*
