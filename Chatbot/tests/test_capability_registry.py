import pytest
from src.capability_registry import Capability, Intent, RoutingDecision, CAPABILITY_REGISTRY

def test_capability_enum():
    assert "RAG" in [c.value for c in Capability]
    assert "OPERATIONAL_GIS" in [c.value for c in Capability]

def test_registry_contains_all_capabilities():
    for cap in Capability:
        assert cap in CAPABILITY_REGISTRY
        assert CAPABILITY_REGISTRY[cap].name == cap

def test_registry_properties():
    rag = CAPABILITY_REGISTRY[Capability.RAG]
    assert rag.is_public is True
    assert rag.requires_staff_auth is False
    assert rag.execution_boundary == "citizen_ask"

    vision = CAPABILITY_REGISTRY[Capability.VISION_ASSESSMENT]
    assert vision.is_public is False
    assert vision.requires_staff_auth is True
    assert vision.execution_boundary == "report_review_workflow"
