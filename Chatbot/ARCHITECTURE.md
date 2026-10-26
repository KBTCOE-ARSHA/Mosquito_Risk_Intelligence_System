# System Architecture

```text
User Query (CLI or FastAPI `src/api.py`)
    │
    ▼
src/query_router.py ──(Structured)──► src/db.py (SQLite hotspots)
    │
 (Unstructured)
    ▼
src/hybrid_retriever.py (Chroma or Pinecone + BM25)
    │
    ▼
src/reranker.py (Cross-Encoder)
    │
    ▼
src/parent_child_retriever.py (Context Expansion)
    │
    ▼
src/prompt_builder.py (Grounding Guardrails)
    │
    ▼
src/llm.py (Ollama llama3.2:3b)
    │
    ▼
src/response_schema.py (Unified Response Schema)
    │
    ▼
src/response_formatter.py (Presentation Layer)
```

- `src/query_router.py`: Classifies intent as Structured (SQL) vs Unstructured (Vector RAG).
- `src/db.py`: Executes SQL queries on `data/structured/hotspots.db` for ward metrics.
  That database is **synthetic/demo data** seeded by `src/seed_db.py`, not authoritative
  NMC surveillance data (see `DATASET.md`). Citizen reports stay separate in
  `data/structured/reports.db`.
- `src/api.py`: FastAPI app serving the ARSHA UI (`/ui`), staff dashboard (`/dashboard`), `/ask`, citizen reports, hotspot candidates, operational GIS and health probes. The pipeline is lazy-loaded; `/health/ready` requires a non-empty retrieval index (local Chroma by default, Pinecone when `PINECONE_API_KEY` is set) and a reachable Ollama model.
- `src/hybrid_retriever.py`: Combines dense vector search (`all-MiniLM-L6-v2`; local Chroma by default, optional Pinecone) and sparse BM25. Retrieved evidence is filtered by the caller's role before any prompt is built (`docs/AUTHORIZATION_AWARE_RETRIEVAL.md`).
- `src/reranker.py`: Rescores top candidates using Cross-Encoder model.
- `src/parent_child_retriever.py`: Swaps 500-char child chunks with 1500-char parent context.
- `src/prompt_builder.py`: Constructs grounded prompt with strict refusal guardrails.
- `src/llm.py`: Interfaces with Ollama via `OLLAMA_BASE_URL` / `OLLAMA_MODEL` (local default `http://localhost:11434`; set a remote URL in production).
- `src/response_schema.py`: Canonical `UnifiedResponse` dataclass shared by all pipeline routes.
  `__post_init__` stamps `metadata.data_provenance` from the response type, so every route
  declares its own source: `synthetic_demo_surveillance_database` for structured/hybrid
  (matching the `/hotspots` literal), `reference_guideline_corpus` for RAG,
  `system_capabilities_metadata` for system; errors and refusals stay unlabelled. Clients
  read this field rather than inferring provenance from the route.
- `src/response_formatter.py`: Sole presentation layer — sanitizes, formats, and renders responses.
- `src/answer_formatter.py`: Legacy RAG source extraction; delegates display to `response_formatter.py`.
- `src/auth.py`: Staff identity, RBAC authorization, token verification, and jurisdiction scope enforcement (`UserContext`).
- `src/reports.py`: Citizen reports intake, multimodal vision screening snapshots, verification state machine, and audit log in `data/structured/reports.db`.
- `src/operations.py`: Hotspot candidates, human-only decisions and explicit promotion to operational hotspots (with a promotion-time jurisdiction snapshot), audit events, and staff GIS coordinates resolved from verified report GPS in `data/structured/operations.db`. Public operational GIS is fail-closed.
- `src/policy_engine.py` / `src/access_policy.py`: Centralized server-side authorization decisions (role, permission, zone scope, classification).
- `scripts/bootstrap.py`: Idempotent local setup and `--check` preflight; `scripts/seed_demo.py`: synthetic demo staff/reports/candidates.
