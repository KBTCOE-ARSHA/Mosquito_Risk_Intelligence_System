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
**CURRENT IMPLEMENTATION**

**Request Schema:**
```json
{
  "question": "str (required)",
  "language": "str (optional, defaults to 'auto')",
  "request_id": "str (optional, client-supplied UUID)"
}
```
*PLANNED:* `session_id`, `context` (for authentication binding from parent).

**Response Schema:**
```json
{
  "answer": "str",
  "sources": [
    {
      "source": "str",
      "content": "str",
      "score": "float"
    }
  ],
  "metadata": {
    "request_id": "str",
    "route": "str (e.g., 'rag', 'structured', 'hybrid')",
    "total_ms": "float",
    "language": "str",
    "cost_usd": "float"
  }
}
```
*PLANNED:* `capability`, `warnings`, `structured_data` flags.

### 2.2 Capabilities Registry
- **RAG [VERIFIED, CURRENT]**: General QA, entomological biology guidelines. Triggered automatically via `query_router.py`.
- **Structured Data [VERIFIED, CURRENT]**: DB queries on ward numbers, hotspot statistics. Triggered automatically via data markers.
- **Vision [VERIFIED, CURRENT]**: Analyzes citizen-uploaded photos at `POST /reports`.
- **Citizen Reports [VERIFIED, CURRENT]**: `POST /reports` for citizen submissions.
- **Human Verification [VERIFIED, CURRENT]**: `PATCH /reports/{report_id}` for authorized staff verification.
- **Hotspot Candidates [VERIFIED, CURRENT]**: Propose and review hotspot candidates.
- **Operational GIS [VERIFIED, CURRENT]**: Returns staff-only map candidates joined dynamically.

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
