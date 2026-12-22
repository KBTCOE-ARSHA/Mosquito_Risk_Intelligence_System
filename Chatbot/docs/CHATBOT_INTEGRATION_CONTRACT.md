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
- As of 29 October 2026, the parent React application uses a native text-chat page at `/assistant`, calling `/ask` and `/health/live`; `/staff-review` continues to embed `/dashboard`. Standalone `/ui` remains available for citizen reporting/voice and its existing history. Native chat stores public conversations and context IDs in tab session storage, separately from standalone local history; it sends no staff or storage credentials. Vite forwards legacy Chatbot UI/API routes to the main backend's `/chatbot/*` adapter (`STORAGE_API_TARGET`, default `8091`), or directly to the explicit `CHATBOT_LOCAL_TARGET` in local mode. The adapter calls `CHATBOT_BASE_URL` (default `http://127.0.0.1:8000`) with the original path. See [native page and failure containment](../../Documentation/CHATBOT_SERVICE.md). Parent `/api/*` requests go to the separate storage API with `/api` stripped. See the [route table and local setup](../../Readme.md#connect-both-backends-locally).
- This is UI/proxy integration only: Chatbot authentication, SQLite/vector storage, citizen reports and candidate workflows remain separate from pilot/aerial identity and cases. The incoming Caddy stack does not connect the storage API; see [deployment scope](../../deploy/DEPLOYMENT.md).

## 2. External API Contract

The primary entry point for chat is the `/ask` endpoint.

### 2.1 Chat Entry Point: `POST /ask`
**STABLE INTEGRATION CONTRACT (Task 8 Verified)**

**Request Schema:**
```json
{
  "question": "str (required, non-empty)",
  "language": "str (optional, 'auto', 'en', 'mr', 'hi', default: 'auto')",
  "request_id": "str (optional, client-supplied UUID for end-to-end tracing)",
  "conversation_id": "str (optional, opaque ID returned by an earlier /ask response)"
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

**Conversation continuity (27 October 2026):** `/ask` can also return `conversation_id`,
`conversation_reset` and `context_used`. These describe bounded server hints, not stored
answer history or permission to access records. The process-local store expires after
15 minutes of inactivity and reauthorizes each request. The citizen UI persists its public
context ID alongside sanitized local history and keeps the selected local chat ID in tab
session storage. Staff history/context stays in memory. Refresh does not resend a pending
question or report; it marks a missing reply/receipt as interrupted. Old history with no
context ID and server context resets are disclosed instead of claiming full continuity.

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
- `503 Service Unavailable`: Retrieval index unreachable, or the local LLM unavailable on a route with no authorized fallback (fail-closed, credential-safe payload). The body is the normal `AskResponse` shape with the localized error `answer`, empty `sources`, and machine-readable `metadata.error_type` of `retrieval_failed` or `llm_unavailable`.
- `200 OK` with no `metadata.error_type`: normal RAG, evidence-based refusals, structured deterministic answers, and authorized degraded answers (e.g. RAG extractive fallback while the LLM is down).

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
still exposes no coordinates, no file paths, no staff-only fields, and no AI
snapshot. `report_id` is the citizen's own receipt identifier, as before.

#### Public receipt `evidence` field

The `evidence` array on `POST /reports` is:

- **Privacy-safe** — it contains no coordinates, file paths, zone, citizen text,
  AI snapshot detail, staff identity, or staff notes.
- **Surface-filtered** — it is built from internal evidence and then restricted to
  `PUBLIC` classification for an anonymous caller. The `OPERATIONAL` citizen-report
  item is dropped before serialization.
- **Not a disclosure of internal report data** — it does not repeat the
  `report_id` or any stored report field.
- **Not proof of official surveillance or verification** — its only possible item
  is a model-generated marker (`source_kind=derived_ai_assessment`,
  `is_model_generated=true`, `verification_status=unverified`) stating that the
  visual assessment in the receipt came from AI. It is present only when a photo was
  analysed; otherwise the array is empty.

#### Provenance a consumer must not collapse

- `AI_GENERATED != HUMAN_VERIFIED`
- `CITIZEN_REPORT != OFFICIAL_SURVEILLANCE`
- `HUMAN_REVIEWED_CANDIDATE != OFFICIAL_SURVEILLANCE` — on candidate evidence,
  `verification_status` describes the source citizen report only. The human review
  outcome is `metadata.candidate_status`. `human_verified` means a staff officer
  marked the source report verified; it is not proof of mosquito presence.
- `SYNTHETIC != OFFICIAL`
- `UNKNOWN != OFFICIAL`

Staff surfaces (`PATCH /reports/{id}`, the candidate endpoints, operational GIS)
return `OPERATIONAL` evidence only to callers already authorized by
`PolicyEngine` for that resource. Denied requests return the existing
non-enumerating `404` with **no** `evidence` key.

Evidence never grants access. A caller cannot obtain data through an evidence
object that they could not obtain directly.
