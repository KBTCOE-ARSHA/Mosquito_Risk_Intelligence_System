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

## 6. Phase 3.1 Hardening & Final Audit Report

Following the initial implementation, a rigorous security audit was conducted. The following hardening measures and verifications were applied:

### A. Legacy Document Handling
**Finding**: Legacy documents were implicitly trusted as `PUBLIC`.
**Hardening**: Enforced the `UNKNOWN ≠ PUBLIC` rule. `GovernedDocument.from_legacy_metadata()` was updated to default to `DataClassification.UNKNOWN` and an empty `allowed_roles` list. Unclassified documents now fail closed (DENY).

### B. Retrieval Filter Placement
**Audit Result**: The authorization filter is applied post-RRF. Pre-RRF filtering was evaluated but deemed too disruptive due to the difficulty of marrying BM25 internal indices with Pinecone metadata prior to fusion.
**Proof of Safety**: Post-RRF is completely airtight. It acts as a hard gate immediately before the reranker. Furthermore, an additional re-filter was implemented in `src/main.py` immediately after `ParentChildRetriever` to guarantee that expanded adjacent sibling chunks cannot bypass authorization.

### C. Authentication Edge Cases
**Audit Result**: Explicitly invalid/expired tokens fail closed with a `401 Unauthorized` response rather than silently falling back to `ANONYMOUS_USER`. Valid tokens successfully resolve to their authorized scope.

### D. LLM Context Leak Test
**Proof**: A dedicated test (`test_llm_context_leak_prevention`) was added to `tests/test_00_authorized_retrieval.py`. It injects a `SECRET_RESTRICTED_MARKER_123` into a sensitive document. The test intercepts the actual prompt passed to the LLM's `generate()` method and asserts that the marker is entirely absent when an anonymous user issues a query.

### E. Cache Leak Audit
**Audit Result**: No query, document, or retrieval caching exists in the `src/` directory. Caching leaks across users are currently structurally impossible.

### F. Logging and Observability
**Audit Result**: Denied documents log their rejection at the `DEBUG` level. The log entries only contain `document_id` and the `user_id`/`role`. Document titles and snippets are never logged during access denial, preventing PII/secret leakage into SIEMs.

### G. Error-Based Information Leakage
**Audit Result**: When retrieval yields zero documents due to authorization denial, the system gracefully falls back to a standard LLM response or deterministic structured answer. It does not return "Access Denied to X" to the user, preventing existence-discovery attacks.

### H. Direct Function Bypass
**Finding**: The `ParentChildRetriever.expand_context()` method was pulling adjacent document chunks without re-validating them.
**Hardening**: The pipeline in `src/main.py` was updated to explicitly run `filter_authorized_documents` on the `expanded_docs` list *after* context expansion, closing the bypass vulnerability.

### I. Structured Data Compatibility
**Audit Result**: The SQLite structured data routes continue to rely on the same `UserContext` and API token logic. The RAG pipeline changes did not break or interfere with SQL query routing.

## 7. Task 10A — Fail-Closed Authorization Context

**Finding (E2):** `HybridRetriever.search()` applied the access policy only
`if user_context is not None`, so a missing context meant unfiltered retrieval.
No request path passed `None` (the orchestrator denies it first), but any future
caller that reached the retriever directly would have bypassed classification.

**Invariant:** `None` is not the anonymous user, and `None` never means "allow all".

| Caller passes | Behaviour |
|---|---|
| `ANONYMOUS_USER` | Unchanged: PUBLIC / community documents only |
| Staff `UserContext` | Unchanged: existing classification and role rules |
| `None` or omitted | `RetrievalAuthorizationContextError` before any retrieval work runs; fixed message, no query or document data |
| `UNFILTERED_OFFLINE_EVALUATION` | Unfiltered. The only unfiltered path, explicit and greppable, for offline evaluation/audit scripts and retrieval-mechanics tests that run outside any request |

Defense in depth at the policy layer: `access_policy.evaluate_access(None, ...)`
returns `DENY` with `DenyReason.MISSING_USER_CONTEXT` (previously it raised
`AttributeError`), so `filter_authorized_documents(None, docs)` returns `[]`.

Request paths must never pass `UNFILTERED_OFFLINE_EVALUATION`. Current users are
`src/audit_full_system.py`, `src/evaluate_faithfulness.py`,
`src/system_validation.py`, `src/verify_pinecone_production.py`,
`tests/test_retrieval_diagnostics.py` and `tests/test_retrieval_reliability.py`.

Known limitation: retrieval diagnostics (`diagnostics["rrf"]`) are recorded
before the authorization filter. They are consumed only by the offline
`eval/run_eval.py` path and never enter a response.
