# Capability Execution Contracts & Orchestration Boundary

## 1. Why the Orchestration Layer Exists

As the **Mosquito Risk Intelligence System (Mosquito RAG — Nashik)** expands to encompass diverse capabilities—grounded knowledge retrieval, structured surveillance database analytics, hybrid querying, system responses, citizen reporting, computer vision image analysis, hotspot candidate management, and operational GIS mapping—embedding execution logic directly within the HTTP API layer (`src/api.py`) or the legacy monolithic pipeline (`src/main.py`) causes tight coupling, routing bypass risks, and architectural fragility.

The **Capability Orchestration Boundary** establishes a deterministic, typed, and fail-closed dispatch architecture. It separates:
1. **Routing** (*"What capability is this request seeking?"*)
2. **Authorization** (*"Is this caller permitted to execute this capability?"*)
3. **Orchestration** (*"Dispatch the authorized capability to its registered handler"*), and
4. **Execution** (*"Run the domain-specific business logic and return a normalized result"*).

---

## 2. End-to-End Architecture Diagram

```text
Request
  ↓
Authentication (Server-Side: Headers/Tokens)
  ↓
UserContext (Role, Permissions, Scope Zones)
  ↓
CapabilityRouter (Regex / Pattern Signal Analysis)
  ↓
Capability Authorization (CAPABILITY_REGISTRY boundary check)
  ↓
CapabilityOrchestrator (Deterministic Dispatcher)
  ↓
Capability Handler (Statically Registered: RAG / SQL / Hybrid / System)
  ↓
Existing Domain Pipeline (Vectorstore / SQLite / Ollama / PromptBuilder)
  ↓
CapabilityResult (Normalized Typed Contract)
  ↓
UnifiedResponse (Standard {answer, sources, metadata} JSON)
```

---

## 3. Capability Routing vs. Capability Orchestration

| Concern | Capability Routing (`src/capability_routing.py`) | Capability Orchestration (`src/capability_orchestrator.py`) |
| :--- | :--- | :--- |
| **Responsibility** | Classification and boundary filtering | Deterministic dispatch and execution enforcement |
| **Inputs** | Raw / normalized user query string | Typed `CapabilityRequest` containing `UserContext` |
| **Authority** | Identifies candidate `Capability` and `Intent` | Verifies handler registration, rejects workflow leaks |
| **Failure Mode** | Returns `Capability.UNSUPPORTED` / `Intent.UNKNOWN` | Fails closed with safe error payload; zero execution |
| **LLM Dependency** | Zero (deterministic regex / keywords) | Zero (static dictionary lookup) |

---

## 4. Capability Authorization vs. Document Authorization

The architecture strictly maintains **two distinct levels of authorization**:

1. **Capability Authorization (Orchestration Boundary)**:
   - **Evaluates:** Does the caller's `UserContext` possess the organizational role or permissions required to execute this entire capability?
   - **Example:** An unauthenticated community user attempting to trigger `OPERATIONAL_GIS` or `HOTSPOT_CANDIDATE` is intercepted at the orchestrator boundary.
   - **Enforcement:** `CapabilityOrchestrator.execute()` verifies `cap_def.requires_staff_auth` against `request.user_context.authenticated`. If unauthorized, it returns `unauthorized_capability` immediately with **zero downstream execution** (0 handler calls, 0 DB queries, 0 vector searches, 0 LLM calls).

2. **Document Authorization (Retriever / Data Boundary — Task 3.1)**:
   - **Evaluates:** Given an authorized retrieval capability (`RAG` or `HYBRID_RAG_SQL`), which specific chunks/documents is the user permitted to view?
   - **Example:** Community users are restricted to `PUBLIC` documents. Sensitive outbreak logs or internal SOPs marked `SENSITIVE` or `OPERATIONAL` are filtered out during hybrid retrieval and re-filtered post context expansion.
   - **Invariant:** Unauthorized documents **MUST NOT** reach the prompt context or the LLM.

---

## 5. Typed Execution Contracts

Defined in [`src/capability_contracts.py`](file:///d:/CLAUDE-WORKSPACE/Mosquito_Risk_Intelligence_System/Chatbot/src/capability_contracts.py):

### `CapabilityRequest`
```python
@dataclass(frozen=True)
class CapabilityRequest:
    capability: Capability
    intent: Intent
    user_context: UserContext
    raw_query: str
    search_query: Optional[str] = None
    language: str = "auto"
    request_id: Optional[str] = None
    normalized_query: Optional[Any] = None
    diagnostics: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
```

### `CapabilityResult`
```python
@dataclass(frozen=True)
class CapabilityResult:
    success: bool
    capability: Capability
    response_payload: Dict[str, Any]
    error_type: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
```

### `CapabilityHandler` Interface
```python
@runtime_checkable
class CapabilityHandler(Protocol):
    def execute(self, request: CapabilityRequest) -> CapabilityResult: ...
```

---

## 6. Handler Registry & Registered Handlers

The `CapabilityOrchestrator` maintains an internal, statically typed registry `Dict[Capability, CapabilityHandler]`:

| Capability | Registered Handler Class | Domain Component Wrapped |
| :--- | :--- | :--- |
| `Capability.SYSTEM_INFO` | `SystemInfoHandler` | `SystemResponseGenerator` (zero-LLM fast path) |
| `Capability.STRUCTURED_SQL`| `StructuredSQLHandler` | `StructuredDataEngine` (SQLite parameterization & fact protection) |
| `Capability.RAG` | `RAGHandler` | `HybridRetriever` + `CrossEncoderReranker` + `ParentChildRetriever` |
| `Capability.HYBRID_RAG_SQL`| `HybridHandler` | Compound RAG + SQL (independent dual authorization) |

---

## 7. Workflow-Only Capabilities

The following capabilities are classified as **workflow-only** and are explicitly **NOT** registered as generic chatbot `/ask` handlers:
- `Capability.CITIZEN_REPORT` (Public citizen reporting workflow via `/reports`)
- `Capability.VISION_ASSESSMENT` (Staff AI image analysis workflow via `/api/vision/assess`)
- `Capability.HOTSPOT_CANDIDATE` (Staff candidate review workflow via `/api/candidates`)
- `Capability.OPERATIONAL_GIS` (Staff GIS dispatch workflow via `/api/gis`)

If a request attempting to invoke any of these capabilities reaches `CapabilityOrchestrator.execute()`, it is deterministically rejected with `workflow_capability_not_executable`. They cannot be triggered through plain chat questions.

---

## 8. Failure Behavior & Fail-Closed Lookup

1. **Missing Handler**:
   If a capability has no registered handler, the orchestrator **fails closed**:
   - Returns `missing_handler` error payload.
   - **NEVER** falls back to RAG.
   - **NEVER** invokes an LLM to guess what to do.
   - Zero downstream calls.
2. **Unsupported Capability**:
   `Capability.UNSUPPORTED` returns `unsupported_capability` immediately.
3. **Unauthorized Capability**:
   Returns `unauthorized_capability` immediately with zero downstream execution.

---

## 9. LLM Role & Security Invariants

- **LLM is strictly downstream**: The LLM is used solely for natural-language answer synthesis from verified DB facts and authorized context chunks.
- **No Agentic Autonomy**: The LLM never selects capabilities, executes tools, alters user context, or accesses arbitrary Python functions.
- **No Dynamic Reflection**: No `getattr(...)`, `eval(...)`, `exec(...)`, or dynamic user-input-driven imports are permitted.
- **Mandatory Zero-Execution Proof**: Any blocked request guarantees:
  $$\text{Handler Calls} = 0, \quad \text{Database Calls} = 0, \quad \text{Vector Searches} = 0, \quad \text{LLM Calls} = 0$$

---

## 10. Extension Procedure for Future Capabilities

To introduce a new capability (e.g. `Capability.VECTOR_WEATHER`):
1. Add enum member to `Capability` in `src/capability_registry.py`.
2. Add capability definition to `CAPABILITY_REGISTRY` with its `execution_boundary` and `requires_staff_auth`.
3. Add routing rules in `CapabilityRouter` in `src/capability_routing.py`.
4. Implement a concrete handler implementing `CapabilityHandler` in `src/capability_handlers.py`.
5. Statically register the handler in `RAGPipeline._init_orchestrator()` via `self.orchestrator.register_handler(Capability.VECTOR_WEATHER, handler)`.
6. Add unit tests in `tests/test_capability_orchestrator.py` verifying registration, dispatch, and authorization.

---

## 11. Known Limitations

- **Local in-memory dispatch**: The orchestrator is designed for single-process synchronous/threadpool execution within FastAPI. It intentionally avoids distributed brokers (Kafka/RabbitMQ/Celery) per project constraints.
- **Stateless execution**: Each `CapabilityRequest` is independent; multi-turn conversation state is maintained at the UI session level, not inside the handler registry.
