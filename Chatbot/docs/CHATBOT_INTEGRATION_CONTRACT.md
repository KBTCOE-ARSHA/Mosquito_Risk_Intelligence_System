# Chatbot Feature Integration Contract

This document defines the integration boundary for the Mosquito RAG Nashik Chatbot feature.

## 1. Feature Boundary

The Mosquito RAG system is a self-contained feature module designed to be integrated into a larger parent college application.

**Internal Components (Managed by Chatbot Module):**
- **Presentation:** Standalone UI (`/ui`, `/dashboard`) acting as a development harness.
- **Orchestration:** `src/main.py` handles the RAG pipeline orchestration.
- **Capabilities:**
  - Hybrid RAG (Dense + Sparse BM25 + Reranking)
  - Structured DB Querying
  - Cross-Encoder Reranking
  - Vision (Citizen photo parsing)
  - Hotspot Candidate Operations
- **Models:** Replaceable backend models (currently Llama 3.2 3B, Qwen2.5-VL).
- **Storage:** Separated SQLite databases (`hotspots.db`, `reports.db`, `operations.db`) and vector indexes.

**Integration Strategy:**
- *TBD / DEPENDENT ON PARENT APP*: The parent application can embed the frontend or communicate directly with the chatbot backend APIs (e.g., via mounted routes or API Gateway).

## 2. External API Contract

The primary entry point for chat is the `/ask` endpoint.

### 2.1 Chat Entry Point: `POST /ask`
**STABLE INTEGRATION CONTRACT (Task 8 Verified)**

**Request Schema:**
```json
{
  "question": "str (required, non-empty)",
  "language": "str (optional, 'auto', 'en', 'mr', 'hi', default: 'auto')",
  "request_id": "str (optional, client-supplied UUID for end-to-end tracing)"
}
```

**Response Schema:**
```json
{
  "answer": "str (sanitized user-facing text answer)",
  "sources": [
    {
      "document": "str",
      "chunk_id": "int (optional)",
      "page": "str (optional)"
    }
  ],
  "metadata": {
    "request_id": "str",
    "route": "str ('rag', 'structured', 'hybrid', 'system')",
    "total_ms": "float",
    "language": "str",
    "cost_usd": "float (optional)",
    "data_provenance": "str (top-level provenance label)"
  },
  "capability": "str (canonical capability: 'RAG', 'STRUCTURED_SQL', 'HYBRID_RAG_SQL', 'SYSTEM_INFO')",
  "evidence": [
    {
      "evidence_type": "str ('document_chunk', 'structured_query_result', 'system_metadata', 'ai_assessment', etc.)",
      "source_id": "str (unique source identifier: document ID, 'hotspots.db', etc.)",
      "source_kind": "str ('reference_document', 'synthetic_demo', 'system_metadata', 'derived_ai_assessment', 'citizen_report')",
      "verification_status": "str ('authoritative', 'synthetic', 'unverified', 'pending_verification', 'human_verified')",
      "classification": "str ('public', 'operational', 'sensitive', 'authoritative')",
      "is_model_generated": "bool (true for LLM synthesis, false for authoritative evidence)",
      "confidence": "str (optional)",
      "summary": "str (optional, human-readable summary)",
      "metadata": "object (optional capability-specific details)"
    }
  ]
}
```

### 2.2 Provenance Semantics & Distinctions
The evidence contract preserves strict semantic boundaries:
- **SYNTHETIC ≠ OFFICIAL**: Structured surveillance figures from `hotspots.db` are synthetic demo data, not NMC municipal surveillance.
- **REFERENCE_DOCUMENT ≠ SYNTHETIC_DEMO**: Guideline literature (WHO, NVBDCP) is distinguished from numerical surveillance tables.
- **AI_GENERATED ≠ HUMAN_VERIFIED**: Model-generated synthesis is always tagged `is_model_generated=True` and `DERIVED_AI_ASSESSMENT`. It cannot masquerade as authoritative evidence.
- **CITIZEN_REPORT ≠ OFFICIAL_SURVEILLANCE**: Citizen field submissions are unverified inputs and strictly segregated from authoritative records.

### 2.3 Evidence Security & Authorization-Aware Filtering
Evidence is filtered on the server side **before** crossing the HTTP boundary:
- **Community caller (unauthenticated / anonymous)**: Receives only `PUBLIC` evidence items. All `OPERATIONAL`, `SENSITIVE`, and `AUTHORITATIVE` items are stripped.
- **Staff caller (authenticated)**: Receives evidence up to their verified role classification (`OPERATIONAL` for field workers, `AUTHORITATIVE` for administrators).
- **UNKNOWN classification**: Always fails closed and is never emitted to any caller.

### 2.4 Error Handling Contract
- `400 Bad Request`: Empty or whitespace-only question.
- `401 Unauthorized`: Explicitly provided invalid authorization token (fails closed; never falls back silently).
- `404 Not Found`: Resource out-of-scope or non-existent (non-enumerating).
- `422 Unprocessable Entity`: Input validation failure.
- `503 Service Unavailable`: Upstream retrieval index unreachable (fail-closed, credential-safe error payload).

### 2.5 Implementation Opacity Invariant
External consumers and parent applications **MUST NOT** bind to or rely on internal implementation technologies:
- Vector store engine (`Pinecone`, `Chroma`)
- Sparse retrieval algorithms (`BM25Okapi`, `RRF`)
- Cross-encoder rerankers (`ms-marco-MiniLM-L-6-v2`)
- Local inference servers (`Ollama`)
- Local database file paths and schema structures (`hotspots.db`, `reports.db`, `operations.db`)
- Internal model names or checkpoint tags

### 2.6 Capabilities Registry
- **RAG [CONVERSATIONAL, VERIFIED]**: Guideline QA. Emits `document_chunk` evidence with `reference_document` source kind.
- **Structured Data [CONVERSATIONAL, VERIFIED]**: Surveillance DB queries. Emits `structured_query_result` with `synthetic_demo` source kind.
- **Hybrid RAG + SQL [CONVERSATIONAL, VERIFIED]**: Multi-source synthesis. Emits both RAG document chunks and structured query evidence distinctly.
- **System Info [CONVERSATIONAL, VERIFIED]**: Capability identity metadata. Deterministic, `is_model_generated=False`.
- **Citizen Reports [WORKFLOW ONLY]**: Field report submission via `POST /reports`.
- **Vision Assessment [WORKFLOW ONLY]**: Visual screening via `POST /reports` (`pending_verification`).
- **Human Verification [WORKFLOW ONLY]**: Staff verification via `PATCH /reports/{id}`.
- **Hotspot Candidates [WORKFLOW ONLY]**: Operational candidate proposal via `POST /hotspot-candidates`.
- **Operational GIS [WORKFLOW ONLY]**: Staff spatial mapping via `GET /operational/hotspot-candidates/gis`.

## 3. Authorization Boundary

Authentication is enforced on the server-side (`src/auth.py`). The frontend does NOT act as a security boundary.

**Citizen Interactions:**
- Accessible without authentication.
- Endpoints: `POST /ask`, `POST /reports`, `GET /health/ready`

**Staff Operations:**
- Requires authentication via `Authorization: Bearer <token>` or legacy `X-Reports-Admin-Token` header.
- Scoped strictly via `UserContext` inside `auth.py`.

## 4. Routing Decision

Routing is currently deterministic and rule-based (NO LLM execution for routing):
1. **Request -> `src/query_router.py`**
2. **Signal Classification:** Uses `STRUCTURED_SIGNALS`, `KNOWLEDGE_SIGNALS`, `GEO_SCOPING`.
3. **Route Chosen:** `structured`, `rag`, or `hybrid`.
4. **Execution:** Passed to `RAGPipeline` in `main.py` which triggers the necessary retriever/engine.

## 5. Replaceable Models

The parent application MUST NOT bind itself to any specific model. Models are encapsulated internally by the chatbot API.
Current default capabilities:
- LLM: `Llama 3.2 3B`
- Embeddings: `all-MiniLM-L6-v2`
- Reranker: `ms-marco-MiniLM-L-6-v2`
- Vision: `Qwen2.5-VL 3B`

## 6. Governed Corpus & Databases

Database logic is strictly partitioned:
- `hotspots.db`: Synthetic/demo data. NOT authoritative.
- `reports.db`: Citizen reports and staff identities.
- `operations.db`: Hotspot candidates.
*PLANNED*: Authorization-aware retrieval where documents exist but access is restricted by policy.

## 7. Workflow Evidence Surface (Task 9B)

Workflow endpoints now return an `evidence` array using the same schema as the
`/ask` evidence items (see `docs/CAPABILITY_EVIDENCE_PROVENANCE.md`).

**Breaking change to the public citizen receipt:** `POST /reports` previously
returned exactly six keys. It now returns a seventh, `evidence`. Consumers that
assert an exact key set must be updated. No other key changed, and the receipt
still exposes no coordinates, no file paths, no internal ids, and no AI snapshot.

Evidence returned to an anonymous citizen is restricted to `PUBLIC`
classification. In practice that is a single model-generated marker when a photo
was analysed, and an empty array otherwise. The citizen-report evidence item is
`OPERATIONAL` and is filtered out before serialization.

Staff surfaces (`PATCH /reports/{id}`, the candidate endpoints, operational GIS)
return `OPERATIONAL` evidence only to callers already authorized by
`PolicyEngine` for that resource. Denied requests return the existing
non-enumerating `404` with **no** `evidence` key.

Evidence never grants access. A caller cannot obtain data through an evidence
object that they could not obtain directly.
