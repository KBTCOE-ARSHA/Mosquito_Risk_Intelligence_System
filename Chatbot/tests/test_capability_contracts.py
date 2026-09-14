"""
Unit tests for Capability Execution Contracts (Task 5).
"""

import pytest
from dataclasses import FrozenInstanceError

from src.auth import ANONYMOUS_USER, Role, UserContext
from src.capability_contracts import CapabilityHandler, CapabilityRequest, CapabilityResult
from src.capability_registry import Capability, Intent


def test_capability_request_fields_and_immutability():
    """Prove CapabilityRequest holds all required contract fields and is frozen."""
    req = CapabilityRequest(
        capability=Capability.RAG,
        intent=Intent.KNOWLEDGE_QUESTION,
        user_context=ANONYMOUS_USER,
        raw_query="What is dengue?",
        search_query="What is dengue?",
        language="en",
        request_id="req-123",
        normalized_query=None,
        diagnostics={"test": True},
        metadata={"source": "api"},
    )

    assert req.capability == Capability.RAG
    assert req.intent == Intent.KNOWLEDGE_QUESTION
    assert req.user_context == ANONYMOUS_USER
    assert req.raw_query == "What is dengue?"
    assert req.search_query == "What is dengue?"
    assert req.language == "en"
    assert req.request_id == "req-123"
    assert req.diagnostics == {"test": True}
    assert req.metadata == {"source": "api"}

    # Must be frozen/immutable
    with pytest.raises(FrozenInstanceError):
        req.raw_query = "modified"


def test_capability_request_defaults():
    """Verify minimal request construction with default parameters."""
    req = CapabilityRequest(
        capability=Capability.SYSTEM_INFO,
        intent=Intent.SYSTEM_GREETING,
        user_context=ANONYMOUS_USER,
        raw_query="hello",
    )
    assert req.language == "auto"
    assert req.request_id is None
    assert req.search_query is None
    assert req.normalized_query is None
    assert req.diagnostics is None
    assert req.metadata == {}


def test_capability_result_fields_and_immutability():
    """Prove CapabilityResult encapsulates payload, success status, and error type."""
    payload = {
        "answer": "Test answer",
        "sources": [],
        "metadata": {"route": "rag"},
    }
    res = CapabilityResult(
        success=True,
        capability=Capability.RAG,
        response_payload=payload,
        error_type=None,
        metadata={"cached": False},
    )

    assert res.success is True
    assert res.capability == Capability.RAG
    assert res.response_payload == payload
    assert res.error_type is None
    assert res.metadata == {"cached": False}

    with pytest.raises(FrozenInstanceError):
        res.success = False


def test_capability_result_error_representation():
    """Verify CapabilityResult accurately represents failed execution."""
    error_payload = {
        "answer": "An error occurred",
        "sources": [],
        "metadata": {"route": "unsupported"},
    }
    res = CapabilityResult(
        success=False,
        capability=Capability.UNSUPPORTED,
        response_payload=error_payload,
        error_type="unsupported_capability",
        metadata={"reason": "Blocked probe"},
    )
    assert res.success is False
    assert res.error_type == "unsupported_capability"
    assert res.capability == Capability.UNSUPPORTED


def test_capability_handler_protocol_conformance():
    """Verify custom classes implementing execute() satisfy CapabilityHandler."""
    class DummyHandler:
        def execute(self, request: CapabilityRequest) -> CapabilityResult:
            return CapabilityResult(
                success=True,
                capability=request.capability,
                response_payload={"answer": "dummy"},
            )

    handler = DummyHandler()
    assert isinstance(handler, CapabilityHandler)

    req = CapabilityRequest(
        capability=Capability.SYSTEM_INFO,
        intent=Intent.SYSTEM_GREETING,
        user_context=ANONYMOUS_USER,
        raw_query="hi",
    )
    result = handler.execute(req)
    assert result.success is True
    assert result.response_payload["answer"] == "dummy"
