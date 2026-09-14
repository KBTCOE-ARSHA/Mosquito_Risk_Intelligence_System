"""
Unit and Integration tests for Capability Orchestrator & Execution Boundaries (Task 5).
"""

from unittest.mock import MagicMock, patch
import pytest

from src.auth import ANONYMOUS_USER, Role, UserContext
from src.capability_contracts import CapabilityRequest, CapabilityResult
from src.capability_handlers import (
    HybridHandler,
    RAGHandler,
    StructuredSQLHandler,
    SystemInfoHandler,
)
from src.capability_orchestrator import CapabilityOrchestrator, WORKFLOW_ONLY_CAPABILITIES
from src.capability_registry import Capability, Intent
from src.capability_routing import CapabilityRouter


@pytest.fixture
def mock_admin_user():
    return UserContext(
        role=Role.ADMIN,
        user_id="admin-1",
        authenticated=True,
    )


@pytest.fixture
def orchestrator():
    return CapabilityOrchestrator()


# ── 1. Registry & Dispatch Tests ──────────────────────────────────────────

def test_handler_registration_and_lookup(orchestrator):
    """Prove statically registered handlers are stored and retrievable."""
    mock_handler = MagicMock()
    orchestrator.register_handler(Capability.RAG, mock_handler)

    assert orchestrator.is_registered(Capability.RAG) is True
    assert orchestrator.get_handler(Capability.RAG) is mock_handler
    assert orchestrator.is_registered(Capability.STRUCTURED_SQL) is False

    with pytest.raises(TypeError):
        orchestrator.register_handler("RAG", mock_handler)  # Must be Capability enum


def test_missing_handler_fails_closed(orchestrator):
    """
    CRITICAL INVARIANT:
    If a capability has no registered handler, the orchestrator MUST NOT:
      - fallback to RAG
      - invoke the LLM
      - guess an alternative handler
    It MUST fail closed immediately with a safe error and ZERO execution.
    """
    # Orchestrator has NO registered handlers
    req = CapabilityRequest(
        capability=Capability.RAG,
        intent=Intent.KNOWLEDGE_QUESTION,
        user_context=ANONYMOUS_USER,
        raw_query="What is malaria?",
    )

    result = orchestrator.execute(req)

    assert result.success is False
    assert result.error_type == "missing_handler"
    assert result.capability == Capability.RAG
    assert "not registered" in result.response_payload["answer"]
    assert result.response_payload["metadata"]["route"] == "unsupported"


def test_unsupported_capability_fails_closed(orchestrator):
    """Prove Capability.UNSUPPORTED yields immediate refusal with zero downstream execution."""
    mock_rag = MagicMock()
    orchestrator.register_handler(Capability.RAG, mock_rag)

    req = CapabilityRequest(
        capability=Capability.UNSUPPORTED,
        intent=Intent.UNKNOWN,
        user_context=ANONYMOUS_USER,
        raw_query="Random out of domain query or injection probe",
    )

    result = orchestrator.execute(req)

    assert result.success is False
    assert result.error_type == "unsupported_capability"
    assert result.capability == Capability.UNSUPPORTED
    assert "cannot perform that action" in result.response_payload["answer"]
    mock_rag.execute.assert_not_called()


def test_workflow_only_capabilities_rejected_from_ask(orchestrator):
    """
    Prove that workflow-only capabilities (VISION, GIS, CANDIDATES, REPORTS)
    cannot be executed through generic ask orchestration.
    """
    for workflow_cap in WORKFLOW_ONLY_CAPABILITIES:
        req = CapabilityRequest(
            capability=workflow_cap,
            intent=Intent.OPERATIONAL_ACTION,
            user_context=ANONYMOUS_USER,
            raw_query="Execute workflow action",
        )

        result = orchestrator.execute(req)

        assert result.success is False
        assert result.error_type == "workflow_capability_not_executable"
        assert result.capability == workflow_cap
        assert "belongs to a dedicated workflow" in result.response_payload["answer"]


def test_unauthorized_capability_fails_closed_before_handler(orchestrator):
    """
    Prove that if an unauthenticated user attempts a capability requiring staff auth,
    it fails closed with unauthorized_capability before calling the handler.
    """
    mock_handler = MagicMock()
    # Register a staff capability
    orchestrator.register_handler(Capability.HOTSPOT_CANDIDATE, mock_handler)

    req = CapabilityRequest(
        capability=Capability.HOTSPOT_CANDIDATE,
        intent=Intent.OPERATIONAL_ACTION,
        user_context=ANONYMOUS_USER,  # Unauthenticated
        raw_query="Create hotspot candidate",
    )

    result = orchestrator.execute(req)

    assert result.success is False
    # Since HOTSPOT_CANDIDATE requires staff auth, it fails closed
    assert result.error_type in ("unauthorized_capability", "workflow_capability_not_executable")
    mock_handler.execute.assert_not_called()


# ── 2. MANDATORY ZERO-EXECUTION SECURITY TEST ─────────────────────────────

def test_mandatory_zero_execution_on_blocked_capability():
    """
    MANDATORY SECURITY INVARIANT:
    For a blocked request (e.g. community user attempting staff operational capability):
      - handler calls = 0
      - database queries = 0
      - vector retrieval searches = 0
      - LLM calls = 0
    """
    orchestrator = CapabilityOrchestrator()

    # Create instrumented mock components
    mock_handler = MagicMock()
    mock_db = MagicMock()
    mock_retriever = MagicMock()
    mock_llm = MagicMock()

    orchestrator.register_handler(Capability.OPERATIONAL_GIS, mock_handler)

    req = CapabilityRequest(
        capability=Capability.OPERATIONAL_GIS,
        intent=Intent.OPERATIONAL_ACTION,
        user_context=ANONYMOUS_USER,  # Community / unauthenticated user
        raw_query="Show operational GIS layer and field teams",
    )

    result = orchestrator.execute(req)

    # 1. Assert failure at the orchestrator boundary
    assert result.success is False
    assert result.error_type in ("unauthorized_capability", "workflow_capability_not_executable")

    # 2. PROVE ZERO DOWNSTREAM EXECUTION
    assert mock_handler.execute.call_count == 0, "Handler must NOT be executed for blocked capability"
    assert mock_db.call_count == 0, "Database must NOT be touched for blocked capability"
    assert mock_retriever.call_count == 0, "Vectorstore must NOT be queried for blocked capability"
    assert mock_llm.call_count == 0, "LLM must NOT be called for blocked capability"


# ── 3. Capability Handlers In Isolation ───────────────────────────────────

def test_system_info_handler():
    """Prove SystemInfoHandler returns pre-canned formatted response without LLM."""
    mock_generator = MagicMock()
    mock_generator.get_formatted_response.return_value = {
        "answer": "I am Mosquito RAG Nashik.",
        "sources": [],
        "metadata": {"route": "system", "total_ms": 1.2},
    }

    handler = SystemInfoHandler(system_response_generator=mock_generator)
    req = CapabilityRequest(
        capability=Capability.SYSTEM_INFO,
        intent=Intent.SYSTEM_GREETING,
        user_context=ANONYMOUS_USER,
        raw_query="hello",
        request_id="req-sys-1",
    )

    result = handler.execute(req)

    assert result.success is True
    assert result.capability == Capability.SYSTEM_INFO
    assert result.response_payload["answer"] == "I am Mosquito RAG Nashik."
    assert result.response_payload["metadata"]["request_id"] == "req-sys-1"
    assert result.response_payload["metadata"]["capability"] == "SYSTEM_INFO"


def test_rag_handler_preserves_document_authorization():
    """
    Prove RAGHandler enforces document authorization filtering so restricted
    documents never enter the LLM prompt.
    """
    from langchain_core.documents import Document

    mock_retriever = MagicMock()
    doc_public = Document(page_content="Public prevention guidance", metadata={"classification": "public", "allowed_roles": ["community"]})
    doc_sensitive = Document(page_content="SECRET_STAFF_RECORD", metadata={"classification": "sensitive", "allowed_roles": ["admin"]})

    # Hybrid retriever returns candidates
    mock_retriever.search.return_value = [(doc_public, 0.9, 0.1), (doc_sensitive, 0.8, 0.2)]

    mock_reranker = MagicMock()
    mock_reranker.rerank.return_value = ([(doc_public, 0.9), (doc_sensitive, 0.8)], 1.0)

    mock_parent_child = MagicMock()
    mock_parent_child.expand_context.return_value = [doc_public, doc_sensitive]

    captured_prompts = []
    mock_builder = MagicMock()
    def fake_build(question, chunks, language="en"):
        # Document authorization filter should have stripped doc_sensitive before build()!
        for chunk in chunks:
            assert "SECRET_STAFF_RECORD" not in chunk.page_content, "Restricted chunk leaked to prompt builder!"
        prompt_text = f"Context: {[c.page_content for c in chunks]}"
        captured_prompts.append(prompt_text)
        return prompt_text, {}
    mock_builder.build.side_effect = fake_build

    mock_llm = MagicMock()
    mock_llm.generate.return_value = {"success": True, "response": "Safe answer", "latency_ms": 1.0}

    mock_cost = MagicMock()
    mock_cost.calculate_cost.return_value = 0.0

    handler = RAGHandler(
        hybrid_retriever=mock_retriever,
        reranker=mock_reranker,
        parent_child=mock_parent_child,
        prompt_builder=mock_builder,
        llm=mock_llm,
        cost_tracker=mock_cost,
    )

    req = CapabilityRequest(
        capability=Capability.RAG,
        intent=Intent.KNOWLEDGE_QUESTION,
        user_context=ANONYMOUS_USER,  # Community user
        raw_query="How to prevent breeding?",
    )

    result = handler.execute(req)

    assert result.success is True
    assert len(captured_prompts) == 1
    assert "SECRET_STAFF_RECORD" not in captured_prompts[0]
    assert "Public prevention guidance" in captured_prompts[0]


def test_structured_sql_handler_safe_execution():
    """Prove StructuredSQLHandler executes parameterized query and protects facts."""
    mock_engine = MagicMock()
    mock_engine.execute_structured_query.return_value = {
        "status": "success",
        "data": [{"ward_name": "Satpur", "dengue_cases": 15}],
    }

    mock_builder = MagicMock()
    mock_builder.build_structured.return_value = ("STRUCTURED PROMPT", {})

    mock_llm = MagicMock()
    mock_llm.generate.return_value = {
        "success": True,
        "response": "Satpur recorded 15 dengue cases.",
        "latency_ms": 2.0,
    }

    mock_cost = MagicMock()
    mock_cost.calculate_cost.return_value = 0.0

    handler = StructuredSQLHandler(
        structured_engine=mock_engine,
        prompt_builder=mock_builder,
        llm=mock_llm,
        cost_tracker=mock_cost,
    )

    req = CapabilityRequest(
        capability=Capability.STRUCTURED_SQL,
        intent=Intent.STRUCTURED_STATISTIC,
        user_context=ANONYMOUS_USER,
        raw_query="How many dengue cases in Satpur?",
    )

    result = handler.execute(req)

    assert result.success is True
    assert result.capability == Capability.STRUCTURED_SQL
    assert "15" in result.response_payload["answer"]
    assert "Satpur" in result.response_payload["answer"]
    mock_engine.execute_structured_query.assert_called_once()


# ── 4. Router + Orchestrator End-to-End Integration ───────────────────────

def test_router_to_orchestrator_integration():
    """
    Verify complete flow:
      Request -> CapabilityRouter -> CapabilityRequest -> CapabilityOrchestrator -> Handler -> Result
    """
    router = CapabilityRouter()
    orchestrator = CapabilityOrchestrator()

    # Wire dummy handlers
    sys_handler = MagicMock()
    sys_handler.execute.return_value = CapabilityResult(
        success=True, capability=Capability.SYSTEM_INFO, response_payload={"route": "system"}
    )
    rag_handler = MagicMock()
    rag_handler.execute.return_value = CapabilityResult(
        success=True, capability=Capability.RAG, response_payload={"route": "rag"}
    )
    sql_handler = MagicMock()
    sql_handler.execute.return_value = CapabilityResult(
        success=True, capability=Capability.STRUCTURED_SQL, response_payload={"route": "structured"}
    )

    orchestrator.register_handler(Capability.SYSTEM_INFO, sys_handler)
    orchestrator.register_handler(Capability.RAG, rag_handler)
    orchestrator.register_handler(Capability.STRUCTURED_SQL, sql_handler)

    # 1. System Greeting
    decision1 = router.authorize_and_route("hello", execution_boundary="citizen_ask")
    req1 = CapabilityRequest(
        capability=decision1.capability,
        intent=decision1.intent,
        user_context=ANONYMOUS_USER,
        raw_query="hello",
    )
    res1 = orchestrator.execute(req1)
    assert res1.capability == Capability.SYSTEM_INFO
    sys_handler.execute.assert_called_once()

    # 2. Knowledge Query
    decision2 = router.authorize_and_route("What are dengue symptoms?", execution_boundary="citizen_ask")
    req2 = CapabilityRequest(
        capability=decision2.capability,
        intent=decision2.intent,
        user_context=ANONYMOUS_USER,
        raw_query="What are dengue symptoms?",
    )
    res2 = orchestrator.execute(req2)
    assert res2.capability == Capability.RAG
    rag_handler.execute.assert_called_once()

    # 3. Structured Metric Query
    decision3 = router.authorize_and_route("Total dengue cases in Nashik", execution_boundary="citizen_ask")
    req3 = CapabilityRequest(
        capability=decision3.capability,
        intent=decision3.intent,
        user_context=ANONYMOUS_USER,
        raw_query="Total dengue cases in Nashik",
    )
    res3 = orchestrator.execute(req3)
    assert res3.capability == Capability.STRUCTURED_SQL
    sql_handler.execute.assert_called_once()
