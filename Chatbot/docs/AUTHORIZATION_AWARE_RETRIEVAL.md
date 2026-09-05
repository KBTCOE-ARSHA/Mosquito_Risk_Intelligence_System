# Authorization-Aware Retrieval (Phase 8B)

This document describes the design and implementation of the Authorization-Aware Retrieval layer added to the Mosquito RAG Nashik pipeline.

## 1. Core Principle

**The model generates answers; the platform decides what information the model is allowed to see.**

Authorization is explicitly **not** handled by LLM instructions. Prompt injection cannot bypass access control because restricted documents never enter the context window in the first place.

## 2. Architecture & Enforcement Point

The system enforces access control at the retrieval layer, precisely **after** search candidates are fetched and scored, but **before** they are passed to the Cross-Encoder reranker or LLM.

```text
User Request
     ↓
Authentication (Bearer Token / Legacy Token)
     ↓
resolve_user_from_headers() → UserContext
     ↓
Query Routing
     ↓
Hybrid Retrieval (Dense + BM25)
     ↓
RRF (Reciprocal Rank Fusion)
     ↓
[ SECURITY ENFORCEMENT POINT ] → CorpusAccessPolicy (access_policy.py)
     ↓
AUTHORIZED DOCUMENTS ONLY
     ↓
Cross-Encoder Reranker
     ↓
Context Expansion (Parent/Child)
     ↓
LLM Context Window
```

### Why post-RRF filtering?
Legacy vectors in the current ChromaDB index lack governance metadata fields (`classification`, `allowed_roles`). A rigid metadata pre-filter (e.g., `{"classification": "public"}`) passed to Pinecone/Chroma would yield 0 results for all existing legacy documents. By fetching candidates first and filtering them in-memory, we can apply robust legacy fallback logic (`GovernedDocument.from_legacy_metadata()`) ensuring backward compatibility while enforcing strict rules for newly ingested, properly-classified documents.

## 3. The Access Policy Evaluator (`access_policy.py`)

Access decisions are made by a deterministic, server-side policy evaluator (`evaluate_access(user: UserContext, doc_metadata: dict)`).

### Rules:
1. **Lifecycle**: Documents must be `ACTIVE`. `DEPRECATED` documents are stripped from all retrievals.
2. **Classification**: The `UserContext` must have a clearance level (`ROLE_MAX_CLASSIFICATION`) equal to or higher than the document's classification.
3. **Role Enforcement**: The user's role must be present in the document's `allowed_roles` list. Role hierarchy is respected (e.g., `ADMIN` inherently possesses `FIELD_WORKER` access).
4. **Missing Policy**: If a newly ingested document lacks classification or allowed roles, access is **DENIED** (Fail-closed).

### Legacy Document Handling
Legacy documents (existing vectors missing governance fields) are caught by the fallback mechanism and processed via `GovernedDocument.from_legacy_metadata()`. Because the current Phase 1 repository exclusively contains public WHO and NCVBDC guidelines, this fallback explicitly marks legacy chunks as:
- `Classification`: `PUBLIC`
- `Allowed Roles`: `[community]`

This ensures the public continues to have access to the public guidelines without accidentally elevating unclassified sensitive data.

## 4. API Integration

The `/ask` endpoint optionally accepts an `Authorization` header.
- **Anonymous Callers**: If no token is provided, the API defaults to `ANONYMOUS_USER` (Community role). The endpoint remains accessible to the public, retrieving only public documents.
- **Invalid Tokens**: If an invalid token is provided, the API **fails closed** (401 Unauthorized) rather than silently falling back to anonymous, preventing accidental information hiding for staff members with expired tokens.
- **Staff Callers**: Valid tokens resolve to a `UserContext` with the appropriate role (e.g., `FIELD_WORKER`, `ADMIN`), granting access to `OPERATIONAL` or `SENSITIVE` documents.

## 5. Security Invariants
- **No Client Trust**: The API completely ignores any role or classification fields provided by the client in the request body. Identity is strictly derived server-side from the bearer token.
- **No Information Leakage**: The API returns a generic RAG response when authorized documents are missing. The `DenyReason` is logged server-side but never exposed to the client, preventing discovery of restricted document titles or existence.
- **Independence from Operational Scope**: The `scope_zones` property of `UserContext` (used for citizen reports and GIS data) is **not** applied to the knowledge corpus. Knowledge is universally accessible based on role/classification, regardless of geographic jurisdiction.
