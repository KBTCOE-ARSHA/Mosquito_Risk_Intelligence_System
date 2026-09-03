# Phase 7 — NMC Integration Readiness Analysis

> **Status:** Read-only architecture & data audit + proposed future contracts. No code,
> schema, database, or ADR changes were made during this audit.
>
> **Authoritative NMC data status: NOT ACQUIRED.** Nothing in this document claims NMC
> integration has happened. It designs the shape the system should take so that, when NMC
> data arrives (per `dataset/knowledge/Government/README.md` §6 acceptance criteria), it can
> be ingested cleanly without a frontend/backend redesign.

---

## 1. Current architecture

Single Python/FastAPI service (`src/api.py`) fronting a deterministic, rule-based pipeline.
No LLM is used for routing or intent; only final answer generation calls Ollama.

```
src/api.py  (FastAPI + static UI at /ui)
   ├─ /ask  ──► src/main.py  RAGPipeline
   │              ├─ query_normalizer / multilingual / system_intent
   │              ├─ query_router  (rag | structured | hybrid)
   │              ├─ structured ──► src/db.py ──► data/structured/hotspots.db (SYNTHETIC)
   │              └─ rag/hybrid ──► hybrid_retriever (dense Pinecone + BM25)
   │                                  ─► reranker ─► parent_child ─► prompt_builder ─► llm
   │              └─ src/response_schema.py (UnifiedResponse; stamps data_provenance)
   ├─ /reports ──► src/reports.py ──► data/structured/reports.db + data/uploads/
   │                                    ─► src/vision.py (local Ollama vision AI)
   └─ /hotspots ─► src/db.py get_official_hotspots_data()
   static/demo_wards.geojson  ← scripts/gen_demo_wards.py (schematic, synthetic)
   static/map.html            ← consumes the geojson + /hotspots (inline SVG, no framework)
```

Two document-ingestion entry points exist (`src/ingest.py` → Pinecone/Chroma; `src/fast_ingest.py`
and `src/enhanced_ingest.py` are alternates), plus a one-shot `src/migrate_to_pinecone.py`.

## 2. Current data flow

Four **deliberately separate** data domains. The provenance boundary
(authoritative ≠ synthetic demo ≠ citizen reports) is the load-bearing invariant.

```
A) REFERENCE CORPUS            B) SYNTHETIC DEMO SURVEILLANCE      C) CITIZEN REPORTS
   raw/docs/*.txt (4 files)       src/seed_db.py (random.seed 42)     POST /reports
        │                              │                                 │
   src/ingest.py                  data/structured/hotspots.db       src/reports.py
   chunk 500/50                        (3 tables)                        ├─ data/uploads/ (images)
        │                              │                                 └─ data/structured/reports.db
   embed all-MiniLM-L6-v2        src/db.py  (SQL, read-only)              └─ src/vision.py (AI assess)
        │                              │                                 │
   Pinecone / Chroma fallback    /hotspots + structured /ask        /reports (admin-gated)
        │                              │                                 │
   RAG / hybrid retrieval        structured/hybrid answers         human verification (PATCH)

D) DEMO GIS
   scripts/gen_demo_wards.py  ──►  static/demo_wards.geojson (31 schematic tiles)
   static/map.html  ──fetch──►  /static/demo_wards.geojson  +  /hotspots
```

There is **no** ingestion, validation, schema-mapping, or provenance-capture pipeline for
structured data today: `db.import_hotspot_csv()` is a raw `pandas.DataFrame.to_sql()` with no
validation. `seed_db.py` drops and recreates all three `hotspots.db` tables unconditionally.

## 3. Current database schemas (verified on disk)

### `data/structured/hotspots.db` — SYNTHETIC/DEMO (992 `hotspots` rows, 31 wards, 2024-01 → 2026-08)

```
hotspots(id, ward_id, ward_name, zone, locality, risk_level,
         house_index, breteau_index, container_index, pupal_index,
         primary_species, dengue_cases, malaria_cases, chikungunya_cases,
         survey_date, month, year)
disease_cases(case_id, ward_name, zone, disease, case_count, month, year, report_date)
surveillance_surveys(survey_id, ward_name, zone, houses_inspected, houses_positive,
                     containers_inspected, containers_positive, species_found,
                     survey_date, month, year)
```

Notable structural facts:
- **No provenance / source / data-version / updated_at column** on any table.
- **No `latitude`/`longitude` columns** — `db.py` defensively reads them and returns `None`;
  the synthetic DB has no coordinates by design (the demo GIS uses abstract layout units).
- **`survey_date` doubles as the observation date** — there is no separate reporting date,
  data-version timestamp, or observation-vs-publication distinction.
- Three signals are already collapsed into `hotspots`: entomological indices (HI/BI/CI/PI),
  disease case counts, and a derived `risk_level`. This is acceptable for the demo but is the
  exact mixing point §14 warns about.

### `data/structured/reports.db` — CITIZEN REPORTS (16 rows)

```
citizen_reports(report_id, created_at, updated_at, user_query, image_filename,
                latitude, longitude, location_accuracy, detected_zone,
                ai_visual_assessment, ai_risk_score, status, language,
                admin_notes, verified_at, verified_by)
```

- `status ∈ {pending_verification, verified, dismissed}` (CHECK-constrained).
- `detected_zone` exists in the schema but is **never written or read** (dead column).
- `verified_by` records the role string `"reports_admin_token"` — a role, not an identity.
- **No audit-log table.** Verification is a 3-column state change (`status`, `verified_at`,
  `verified_by` + `admin_notes`) with no history of who changed what when, and no way to reverse
  a decision while retaining the prior one.
- AI assessment is stored only as a narrative string (`ai_visual_assessment`) + enum
  (`ai_risk_score`). The structured fields the vision model returns (`assessment`, `evidence`,
  `confidence`, `limitations`) are **discarded at save time** (`reports.assess_visual_evidence`
  flattens to narrative + risk).

## 4. Current API contracts (verified route table)

| Method | Path | Auth | Reads/writes | Notes |
|---|---|---|---|---|
| GET | `/`, `/ui`, `/health/live`, `/health/ready`, `/health` | public | — | metadata / UI / liveness / readiness |
| POST | `/ask` | public | pipeline | `AskRequest{question, language, request_id}` → `{answer, sources, metadata}` |
| POST | `/reports` | public | `reports.db` + `uploads/` | multipart; returns privacy-preserving receipt only |
| GET | `/reports` | `X-Reports-Admin-Token` | `reports.db` | list, optional `status`, `limit` 1–100 |
| GET | `/reports/{id}/image` | staff token | `uploads/` | gated image; `nosniff`, `no-store` |
| PATCH | `/reports/{id}` | staff token | `reports.db` | `status ∈ {verified, dismissed, pending_verification}`, `admin_notes` |
| GET | `/hotspots` and `/api/hotspots` | public | `hotspots.db` | `zone`, `risk_level`, `ward_id`, `latest_only`, `limit` |

There is **no** `GET /wards`, and **no** `GET /reports/{id}` returning a single report's metadata
(the only single-report route is the image). The `/hotspots` response hardcodes
`source: "synthetic_demo_surveillance_database"` via a `Literal` type in `api.py`.

## 5. Current provenance handling (scattered, not first-class)

Provenance today is a set of **string literals**, duplicated across three files, not a model:

- `src/response_schema.py`: `PROVENANCE_BY_RESPONSE_TYPE` → `synthetic_demo_surveillance_database`,
  `reference_guideline_corpus`, `system_capabilities_metadata`. Stamped into
  `ResponseMetadata.data_provenance` in `UnifiedResponse.__post_init__`.
- `src/db.py`: returns `"source": "synthetic_demo_surveillance_database"` in `/hotspots`.
- `src/api.py`: `OfficialHotspotsResponse.source: Literal["synthetic_demo_surveillance_database"]`.
- `scripts/gen_demo_wards.py` / `static/demo_wards.geojson`: per-feature `source`,
  `not_official: true`, `nmc_derived: false`, `coordinate_space`.
- `src/reports.py`: **no source-type concept** — `status` doubles as the verification state, and
  provenance is implied by which DB a row lives in.

There is no shared `SOURCE_TYPE` or `VERIFICATION_STATUS` vocabulary, so adding a fifth source
("authoritative NMC") would mean touching every one of these call sites and keeping them in
sync by hand.

## 6. Citizen-report lifecycle (current)

```
POST /reports (public)                      [report_id, created_at, ai_* , status=pending_verification]
      │
      └── always status = "pending_verification"   (AI assessment NEVER promotes a report)
                  │
                  ▼
PATCH /reports/{id} (staff token)          [status, admin_notes]
      ├── "verified"      → sets verified_at, verified_by = "reports_admin_token"
      ├── "dismissed"     → sets admin_notes, clears verified_at/verified_by
      └── "pending_verification" (re-open)
```

Gaps vs. the §11 lifecycle: there is **no** `rejected` vs `needs_more_information` distinction
(`dismissed` is the only rejection path), **no** reversible decision history, **no** recorded
verifier identity (a shared role token), and **no** explicit "eligible for authoritative
workflow" flag separate from `verified`. Crucially, `verified` correctly does **not** feed
`hotspots.db` — but nothing in the schema encodes *why* a verified report is not surveillance,
which currently rests entirely on code discipline and tests.

## 7. GIS architecture (current)

- `static/demo_wards.geojson`: 31 schematic polygon tiles, abstract 0–100 coordinate space,
  `not_official`, `nmc_derived: false`, generated deterministically (seed 42).
- `static/map.html`: dependency-free inline SVG. It **hardcodes** two fetches —
  `/static/demo_wards.geojson` and `/hotspots?latest_only=true&limit=100` — and joins on
  `ward_id`. There is no provider abstraction; the data source is baked into the HTML.
- No GIS library (Leaflet/MapLibre), no GIS tooling, no CRS handling anywhere.

## 8. RAG knowledge lifecycle (current)

`raw/docs/` (4 files) → `src/ingest.py` → chunk (500/50) → embed → Pinecone/Chroma.

Gap analysis vs. §17:
- **Source metadata:** loader-provided only (`source`, `page`); no consistent schema.
- **Versioning / supersession:** none. No document version, publication date, effective date,
  or "superseded by" link.
- **Duplicate detection:** none — ADR 005 already documents the `NCVBDC_Surveillance_and_Outbreak_SOP.txt`
  being indexed **twice** (14 entries / 7 chunks).
- **Staleness / effective-period awareness:** none; retrieval has no notion of an out-of-date
  or superseded document.

## 9. Gaps for authoritative NMC integration

1. **Provenance is not first-class** (§5) — string literals scattered across 4+ files; no
   source-type or verification-status vocabulary.
2. **No observation-date vs reporting-date separation** (§15) — `survey_date` conflates them;
   no data-version or updated-at timestamp on `hotspots`.
3. **Metric/indicator/unit not modeled** (§14) — HI/BI/CI/PI/case-counts are hardcoded columns,
   and `risk_level` is a derived class, so NMC data with different indicators can't map in.
4. **No `latitude`/`longitude` on surveillance records** — spatial joining to real geometry
   isn't currently representable (demo GIS is schematic by design).
5. **No structured-data ingestion pipeline** (§16) — `import_hotspot_csv` is raw `to_sql`; no
   validation, schema mapping, provenance capture, or quality checks.
6. **Citizen reports lack an audit trail and verifier identity** (§12) — role-token `verified_by`,
   no decision history, no `needs_more_information`, AI structured fields discarded.
7. **No GIS provider boundary** (§13) — frontend hardcodes the demo geojson path.
8. **RAG corpus has no metadata/versioning lifecycle** (§17) — no version, dates, dedup, or
   supersession.

## 10. Proposed future data contracts

> **PROPOSED — not NMC-derived.** These are integration schemas, not a claim about NMC fields.
> Whether NMC actually holds any of these is precisely what the §4.3 request draft must establish.

### Ward (proposed)
```
ward_key          (PK surrogate)
ward_identifier   (external id as NMC uses it — prabhag no. / health-ward no. / electoral no.)
ward_name         (Marathi + English + transliteration)
zone              (official ward-committee mapping)
delimitation_year (which structure: 2022 = 44, 2025-26 = 31)
geometry          (reference to geometry store, not inline)
source_type       → authoritative_nmc | synthetic_demo
effective_from, effective_to, updated_at
```

### Surveillance observation (proposed — the key decoupling)
```
observation_id    (PK)
ward_identifier   (external join key)
observation_date  (when the measurement was taken)
reporting_date    (when the record was published/supplied — distinct from observation_date)
indicator         (e.g. "house_index", "breteau_index", "container_index", "pupal_index",
                   "dengue_cases", ... — NOT hardcoded columns)
value             (numeric, nullable when missing)
unit              (percentage / index / count / per-1000 — explicit)
geographic_scope  (ward | sub-locality | point)
source_type       → authoritative_nmc
provenance        (issuing dept, RTI ref, retrieval date, sha256)
data_version, updated_at
```

This *replaces* the hardcoded `hotspots` wide-column layout with a normalized long layout, but
is **not** a migration of the synthetic DB — it's the target shape for an NMC store.

### Vector-control activity (proposed)
```
activity_id, ward_identifier, activity_type (fogging/larvicide/source-reduction/survey),
activity_date, status, source_type, provenance
```

### Authoritative document (proposed — RAG corpus)
```
document_id, title, source_organization, version, publication_date,
effective_date, retrieval_date, provenance, supersedes_document_id
```

## 11. Proposed provenance model

Introduce a single shared vocabulary module (`src/provenance.py`), minimal and additive.

```
SOURCE_TYPE:
    reference_document
    synthetic_demo
    citizen_report
    authoritative_nmc
    derived_ai_assessment

VERIFICATION_STATUS:
    synthetic            (demo-only; never represents reality)
    unverified           (citizen report, no AI/human signal)
    pending_verification (awaiting staff review)
    human_verified       (staff confirmed; NOT yet authoritative)
    authoritative        (accepted into official NMC workflow)
```

**Impact:** pure additive module; existing emitted strings are re-derived from it so the API
output is unchanged. A citizen `verified` maps to `human_verified`, never `authoritative` —
which is exactly the §11 boundary ("verified" ≠ "official NMC surveillance"). `derived_ai_assessment`
stays a *source type* (evidence), never a verification status, preserving the public-health
invariant.

## 12. Proposed human-verification workflow

| Question | Proposal |
|---|---|
| Who can verify? | An authenticated municipal role (today: the single staff token → future: a real identity). |
| What does a verifier see? | The report + original photo + the preserved structured AI assessment (assessment/evidence/confidence/limitations) + any prior decisions. |
| Which fields change? | `status`, `admin_notes` only. Citizen's original fields are immutable. |
| Can a report be rejected? | Yes — add `rejected` (distinct from `dismissed`/spam) and `needs_more_information`. |
| Can verification be reversed? | Yes, via an append-only decision history (never overwrite). |
| How is the verifier recorded? | An identity, not a shared role token. |
| How is it timestamped? | `verified_at` (UTC ISO-8601) + a decision-log row. |
| What evidence is retained? | Original report, photo, structured AI output, and every decision row. |
| How is AI output preserved? | Store `assessment`, `evidence`, `confidence`, `limitations` structurally, not just the narrative. |
| How to distinguish citizen vs verifier data? | Separate immutable columns + a `report_events` audit table. |

**Minimum schema change (deferred until approved):** add `report_events` audit table and persist
the structured AI assessment; extend `status` with `rejected` and `needs_more_information`.
A full admin/IAM system is **not** justified yet.

## 13. Proposed GIS provider boundary

Stable frontend contract (same shape the demo already returns), with a provider behind it:

```
GET /wards   →  { wards: [ { ward_id, ward_name, zone, geometry, source_type, ... } ] }

DemoGeoProvider      → static/demo_wards.geojson (synthetic, abstract coords)
NMCGeoProvider       → authoritative geometry (future, only after §6 acceptance)
```

Frontend consumes `/wards` (or a `source_type`-annotated geojson) instead of hardcoding
`/static/demo_wards.geojson`. The provider returns the **same** `{ward_id, ward_name, zone,
geometry, source_type}` contract; only the source behind it changes. No Leaflet/MapLibre, no
external data, no CRS work now.

## 14. Surveillance data design — do not collapse signals

Keep these as **distinct indicators**, not one "hotspot score":

- entomological indices (HI / BI / CI / PI) — each its own `indicator`
- disease case counts (dengue / malaria / chikungunya) — each its own `indicator`
- larval density — maps to `breteau_index` today, but in NMC data may be a distinct field
- citizen reports — separate store, never an indicator
- AI observations — separate source type, never an indicator

`risk_level` should become a **derived** classification, not a stored fact, once real data exists
(the demo currently stores it; NMC data should not).

## 15. Temporal data — smallest change

Do **not** build a time-series system. The minimal change is schema-level: split `survey_date`
into `observation_date` + `reporting_date` and add `data_version`/`updated_at`. The existing
`hotspots` wide table already carries `survey_date`/`month`/`year` and is month-partitionable,
so historical retrieval is *representable* today; what's missing is the **reporting/version
timestamps** and a stable join key across delimitation changes (the 44→31 concordance in
§2C of the Government README).

## 16. NMC ingestion strategy — smallest useful target

Architecture (not implementation):
```
NMC file/API  →  validate (structural)  →  schema-map  →  provenance-capture  →  quality-checks  →  storage  →  API
```

Formats to support **eventually**: CSV/Excel (likely), GeoJSON, API/JSON. Do **not** build
shapefile/PDF extraction now. **Smallest useful first target = CSV ingestion of a surveillance
observation table**, reusing the structural validation (§18) and landing in a **new** store
(`data/structured/nmc.db`), never overwriting `hotspots.db`.

## 17. Required ADRs (proposed, not yet written)

Existing convention check: files are `ADR-001-embeddings.md`, `003-evaluation-and-observability.md`,
`004-router-metric-plural-symmetry.md`, `005-additive-hybrid-retrieval.md` (+ `ADR-TEMPLATE.md`).
Numbering is inconsistent (`ADR-001` vs bare `003`–`005`) and `002` is absent. Any new ADR should
use `006-…` and follow the richer `003/004/005` structure (Status/Context/Decision/Consequences).

Proposed, pending approval:
1. **ADR 006 — Authoritative data contract separation** (§10)
2. **ADR 007 — Provenance & verification status model** (§11)
3. **ADR 008 — Citizen-report verification state machine** (§12)
4. **ADR 009 — GIS provider boundary** (§13)
5. **ADR 010 — NMC ingestion architecture** (§16)

## 18. Recommended implementation order

1. **7C provenance model** (`src/provenance.py`) — smallest, additive, unblocks all others.
2. **7B authoritative-data contracts** — documented schemas (no schema applied yet).
3. **7D verification state machine** — audit table + structured AI persistence.
4. **7E GIS provider boundary** — `/wards` + provider, frontend contract swap.
5. **7F NMC ingestion adapter** — CSV target, new `nmc.db`, structural validation.

Each is independently testable and none touches retrieval, the golden dataset, the evaluator,
or the synthetic DBs.

## 19. Privacy considerations (current-state review)

- **Stored personal data:** none by design — reports store `user_query`, optional one-time
  `latitude`/`longitude` (rounded to 4dp / 1dp), and an optional photo. No name, phone, device,
  or persistent identifier.
- **GPS retention:** retained if submitted; accuracy capped and validated; already rounded.
- **Original images:** retained on disk (`data/uploads/`), gated behind the staff token.
- **Who can access reports:** public submission is receipt-only; listing/image/update are
  staff-token-gated. Reports are **not** publicly exposed.
- **Anonymization:** not currently applied beyond the absence of identifiers; whether further
  anonymization or a retention/deletion policy is legally required is **unknown** and must not
  be asserted. Do **not** collect additional personal data speculatively.

## 20. Security considerations (future municipal workflow)

Current state is already fail-closed: staff token gate, MIME/bytes/filename validation on uploads,
`nosniff`/`no-store` on images, CORS allow-list, no internal error leakage. Recommended (not built
now): real **verifier identities** (not a shared token), **role-based authorization** (viewer vs
verifier), an **append-only audit log** for verification decisions, and per-object access control
on report images. A full municipal IAM system is **not** justified at this stage.

---

## What NOT to build yet

- A full IAM / municipal identity system.
- Kafka, Redis, Kubernetes, a cloud data warehouse, microservices, or event sourcing.
- Shapefile/PDF extraction tooling.
- Any NMC API or "official" claim.
- A time-series / historical analytics platform.
- A complete admin panel (a minimal verifier view is the ceiling).

## P0 / P1 / P2 priorities

| Tier | Item | Why |
|---|---|---|
| **P0** | 7C provenance model (`src/provenance.py`) | Single source of truth for the boundary invariant; unblocks everything else; zero behavioral change. |
| **P1** | 7B contracts (documented) + 7D verification state machine + 7E GIS provider boundary | Shapes the future integration surface; preserves AI-vs-human-vs-official separation; makes the frontend data-source-agnostic. |
| **P2** | 7F NMC ingestion adapter | Only meaningful once NMC data exists; smallest CSV target is a thin slice. |

---

## Recommended first implementation slice

**Phase 7C — provenance model.** Introduce `src/provenance.py` with `SOURCE_TYPE` and
`VERIFICATION_STATUS` enums plus a canonical label map, re-derive the existing
`synthetic_demo_surveillance_database` / `reference_guideline_corpus` /
`system_capabilities_metadata` literals from it, and add regression tests asserting the emitted
API strings are byte-identical. Additive, pure-Python, fully unit-testable, and it changes no
retrieval, schema, database, evaluator, or golden dataset.

> **Awaiting explicit approval before implementing 7C or writing any ADR.**
