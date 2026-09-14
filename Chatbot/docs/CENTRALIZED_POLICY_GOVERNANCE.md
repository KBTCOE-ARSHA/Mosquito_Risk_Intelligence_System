# Centralized Policy & Governance Enforcement Boundary

## 1. Why the Centralized Policy Boundary Exists

In prior milestones of the **Mosquito Risk Intelligence System (Mosquito RAG — Nashik)**, authorization logic evolved progressively across several layers:
- **Corpus Retrieval**: Evaluated in `src/access_policy.py` for knowledge document chunks.
- **Capability Execution**: Evaluated in `src/capability_orchestrator.py` via inline boolean checks.
- **Operational Endpoints**: Handled in `src/api.py` via multiple dependency helpers (`_require_staff_permission`, `_require_candidate_permission`, `require_operational_gis`) and inline `user.is_in_scope(...)` checks.

While each phase met its immediate acceptance criteria, authorization decisions were scattered across the codebase. If an operational capability or query was invoked from a CLI tool, parent application backend, batch worker, or direct Python call, policy enforcement could be bypassed or become inconsistent.

The **Centralized Policy & Governance Enforcement Boundary** (`src/policy_engine.py`) introduces a formal **Policy Decision Point (PDP)** and **Policy Enforcement Point (PEP)** architecture (aligning with NIST RBAC/ABAC standards) that serves as the single source of truth for all security decisions across the application.

---

## 2. End-to-End Architecture Diagram

```text
Caller (API Request / CLI / Worker / Orchestrator)
                      │
                      ▼
            [ UserContext Resolution ]
    (role, user_id, permissions, scope_zones)
                      │
                      ▼
┌───────────────────────────────────────────────────────────┐
│     Centralized Policy Engine (src/policy_engine.py)      │
│                                                           │
│  [ Policy Decision Point — PDP ]                          │
│    • evaluate_capability(user, capability, boundary)      │
│    • evaluate_resource(user, action, target)              │
│    • evaluate_document(user, doc_metadata)               │
│                                                           │
│  [ Governance Invariant Verifier ]                        │
│    • Human Authority: human staff required for mutations  │
│    • Classification Gate: PUBLIC, OPERATIONAL, SENSITIVE  │
│    • Scope Isolation: target.zone in user.scope_zones     │
│    • Audit Compliance: actor_id & reason checks           │
│                                                           │
│  [ Policy Enforcement Point — PEP ]                       │
│    • enforce_capability(...) -> halts or raises           │
│    • enforce_resource(...)   -> halts or raises           │
│    • mask_denial_to_http     -> non-enumerating 404 / 403 │
└───────────────────────────────────────────────────────────┘
                      │
            ┌─────────┴─────────┐
            ▼                   ▼
        [ ALLOW ]       [ DENY / NOT_FOUND ]
            │                   │
            ▼                   ▼
    Execute Domain Logic   Immediate Halt
    (DB / Retriever / LLM) (Zero Downstream Calls:
                           0 DB queries, 0 LLM calls)
```

---

## 3. Core Policy Dimensions

The policy engine unifies four orthogonal security dimensions:

| Dimension | Domain Module | Responsibilities |
| :--- | :--- | :--- |
| **Identity & Roles** | `src/auth.py` | `Role` (`COMMUNITY`, `FIELD_WORKER`, `ADMIN`), `UserContext`, hashed staff identity. |
| **Permissions** | `src/auth.py` | 12 granular capabilities (`ASK_PUBLIC`, `VIEW_REPORTS`, `VERIFY_REPORTS`, `VIEW_OPERATIONAL_GIS`, etc.). |
| **Data Classification** | `src/auth.py` | Sensitivity level: `PUBLIC`, `OPERATIONAL`, `SENSITIVE`, `AUTHORITATIVE`, `UNKNOWN`. |
| **Jurisdiction Scope** | `src/auth.py` | Assigned municipal zones (`scope_zones`: e.g. `{"West", "Central"}`) vs unrestricted (`None`). |

---

## 4. Policy Decision Point (PDP) Evaluator

The PDP exposes three deterministic evaluation methods:

### 4.1 Capability Evaluation
Evaluates whether a caller can invoke a top-level capability:
```python
decision = policy_engine.evaluate_capability(user, capability, boundary="citizen_ask")
```
- **Rules:**
  1. Capability must be registered in `CAPABILITY_REGISTRY`.
  2. Rejects `Capability.UNSUPPORTED`.
  3. Rejects `WORKFLOW_ONLY_CAPABILITIES` (e.g. `CITIZEN_REPORT`, `VISION_ASSESSMENT`, `HOTSPOT_CANDIDATE`, `OPERATIONAL_GIS`) when called from conversational `/ask` boundaries.
  4. Enforces staff authentication when `requires_staff_auth` is True.

### 4.2 Resource & Object Evaluation
Evaluates whether a caller can perform an action on a specific resource instance:
```python
target = ResourceTarget(
    resource_type=ResourceType.CITIZEN_REPORT,
    resource_id="rpt_123",
    zone="West",
    classification=DataClassification.OPERATIONAL,
)
decision = policy_engine.evaluate_resource(user, PolicyAction.VERIFY_REPORT, target)
```
- **Rules:**
  1. Caller must hold all required permissions for the action (`ACTION_PERMISSION_REQUIREMENTS`).
  2. Caller clearance must satisfy the required data classification (`ROLE_MAX_CLASSIFICATION`).
  3. Action must pass the **Human Authority** check.
  4. Target zone must be within `user.scope_zones`.
  5. Target source status must satisfy action prerequisites (e.g. candidate creation requires verified source report).

### 4.3 Governed Document Evaluation
Integrates with `src/access_policy.py` to evaluate whether a knowledge document or vector chunk can be retrieved for prompt context injection:
```python
decision = policy_engine.evaluate_document(user, doc_metadata)
```

---

## 5. Governance Invariants

The governance boundary guarantees the following system-wide invariants:

### 5.1 Human Authority Invariant
> **Invariant:** AI is strictly advisory. AI and automated callers cannot verify citizen reports, approve/reject hotspot candidates, or close operational workflows.

- Enforced by `GovernanceBoundary.validate_human_authority(user, action)`.
- If `user_id` matches `"model"`, `"ai_agent"`, `"anonymous"`, or is unauthenticated for operational mutations (`VERIFY_REPORT`, `CREATE_HOTSPOT_CANDIDATE`, `REVIEW_HOTSPOT_CANDIDATE`), the policy engine returns `PolicyDenyReason.HUMAN_AUTHORITY_VIOLATION`.

### 5.2 Safe Non-Enumeration
> **Invariant:** Out-of-scope operational resources must never reveal their existence to unauthorized callers.

- When a field worker queries a report or candidate in a zone outside their assignment, the decision returned is `DecisionType.NOT_FOUND` with reason `PolicyDenyReason.OUT_OF_SCOPE`.
- `GovernanceBoundary.mask_denial_to_http(decision)` maps this to **HTTP 404 (Resource not found)** rather than 403.
- Attackers cannot iterate over opaque IDs to map surveillance data across wards.

### 5.3 Mandatory Audit Logging
> **Invariant:** Any operational mutation must have verified caller attribution and an accountable reason.

- Enforced by `GovernanceBoundary.validate_audit_attribution(user, reason)`.
- Rejects empty strings, whitespace-only reasons, or anonymous actor IDs on state transitions.

### 5.4 Mandatory Zero-Downstream Execution
> **Invariant:** A blocked request must execute zero downstream operations.

$$\text{Handler Calls} = 0, \quad \text{Database Calls} = 0, \quad \text{Vector Searches} = 0, \quad \text{LLM Calls} = 0$$

- Enforced at both orchestrator and API levels before calling database query routines or vector retrievers.

---

## 6. Safe Error Masking (HTTP Mapping)

The policy engine decouples internal security diagnostic reasons from externally exposed error responses:

| Internal Deny Reason | HTTP Status Code | Exposed Detail Message |
| :--- | :--- | :--- |
| `OUT_OF_SCOPE` | `404 Not Found` | `Resource not found.` |
| `RESOURCE_NOT_FOUND` | `404 Not Found` | `Resource not found.` |
| `UNAUTHENTICATED` | `401 Unauthorized` | `Staff authorization is required.` |
| `INVALID_AUTHENTICATION` | `401 Unauthorized` | `Invalid authorization token.` |
| `SERVICE_UNCONFIGURED` | `503 Service Unavailable` | `Service is not configured.` |
| `HUMAN_AUTHORITY_VIOLATION` | `403 Forbidden` | `Insufficient permissions.` |
| `INSUFFICIENT_ROLE` | `403 Forbidden` | `Insufficient permissions.` |
| `MISSING_PERMISSION` | `403 Forbidden` | `Insufficient permissions.` |
| `INSUFFICIENT_CLASSIFICATION` | `403 Forbidden` | `Insufficient permissions.` |
| `INVALID_SOURCE_STATE` | `422 Unprocessable Entity` | Specific validation message |
| `WORKFLOW_ONLY_CAPABILITY` | `400 Bad Request` | Capability belongs to dedicated workflow |

---

## 7. Integration Points

### 7.1 Capability Orchestrator (`src/capability_orchestrator.py`)
`CapabilityOrchestrator.execute()` invokes `PolicyEngine.evaluate_capability(request.user_context, cap, boundary="citizen_ask")`. If not allowed, it returns the standard `CapabilityResult` error payload with zero execution.

### 7.2 FastAPI Endpoints (`src/api.py`)
All operational routes (`/reports`, `/reports/{id}/image`, `/reports/{id}`, `/reports/{id}/events`, `/hotspot-candidates`, `/operational/hotspot-candidates/gis`) invoke `PolicyEngine.evaluate_resource(...)` and mask refusals using `GovernanceBoundary.mask_denial_to_http(...)`.

---

## 8. Summary of Files Changed & Added

- **[NEW]** [`src/policy_engine.py`](file:///d:/CLAUDE-WORKSPACE/Mosquito_Risk_Intelligence_System/Chatbot/src/policy_engine.py): Centralized PDP and PEP boundary.
- **[NEW]** [`docs/CENTRALIZED_POLICY_GOVERNANCE.md`](file:///d:/CLAUDE-WORKSPACE/Mosquito_Risk_Intelligence_System/Chatbot/docs/CENTRALIZED_POLICY_GOVERNANCE.md): Architecture documentation.
- **[NEW]** [`tests/test_policy_engine.py`](file:///d:/CLAUDE-WORKSPACE/Mosquito_Risk_Intelligence_System/Chatbot/tests/test_policy_engine.py): Comprehensive unit and integration test suite.
- **[MODIFY]** [`src/capability_orchestrator.py`](file:///d:/CLAUDE-WORKSPACE/Mosquito_Risk_Intelligence_System/Chatbot/src/capability_orchestrator.py): Delegated capability authorization to `PolicyEngine`.
- **[MODIFY]** [`src/api.py`](file:///d:/CLAUDE-WORKSPACE/Mosquito_Risk_Intelligence_System/Chatbot/src/api.py): Delegated operational and GIS resource checks to `PolicyEngine`.
