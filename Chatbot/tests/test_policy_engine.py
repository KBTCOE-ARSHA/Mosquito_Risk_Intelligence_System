"""
Tests for Centralized Policy & Governance Enforcement Boundary (Phase 8D / Task 6)
Mosquito RAG Nashik
"""

from __future__ import annotations

import pytest

from src.auth import (
    ANONYMOUS_USER,
    DataClassification,
    Permission,
    Role,
    UserContext,
)
from src.capability_registry import Capability
from src.policy_engine import (
    DecisionType,
    GovernanceBoundary,
    PolicyAction,
    PolicyDenyReason,
    PolicyDecision,
    PolicyEngine,
    PolicyEnforcementError,
    ResourceTarget,
    ResourceType,
    get_policy_engine,
)


@pytest.fixture
def policy_engine() -> PolicyEngine:
    return get_policy_engine()


@pytest.fixture
def community_user() -> UserContext:
    return ANONYMOUS_USER


@pytest.fixture
def field_worker_user() -> UserContext:
    from src.auth import ROLE_PERMISSIONS
    return UserContext(
        role=Role.FIELD_WORKER,
        user_id="staff_fw_001",
        permissions=frozenset(ROLE_PERMISSIONS[Role.FIELD_WORKER]),
        authenticated=True,
        display_name="Field Worker Alice",
        scope_zones=frozenset(["West", "Central"]),
    )


@pytest.fixture
def admin_user() -> UserContext:
    from src.auth import ROLE_PERMISSIONS
    return UserContext(
        role=Role.ADMIN,
        user_id="staff_admin_001",
        permissions=frozenset(ROLE_PERMISSIONS[Role.ADMIN]),
        authenticated=True,
        display_name="Administrator Bob",
        scope_zones=None,  # Unrestricted
    )


# ── 1. Capability Authorization Tests ─────────────────────────────────────────

def test_public_capabilities_allowed_for_all(policy_engine, community_user, field_worker_user):
    for cap in (
        Capability.CONVERSATIONAL,
        Capability.GENERAL,
        Capability.RAG,
        Capability.STRUCTURED_SQL,
        Capability.SYSTEM_INFO,
        Capability.HYBRID_RAG_SQL,
    ):
        decision_anon = policy_engine.evaluate_capability(community_user, cap, boundary="citizen_ask")
        assert decision_anon.is_allowed, f"Capability {cap.value} should be allowed for community"

        decision_staff = policy_engine.evaluate_capability(field_worker_user, cap, boundary="citizen_ask")
        assert decision_staff.is_allowed, f"Capability {cap.value} should be allowed for staff"


def test_workflow_only_capabilities_rejected_from_ask(policy_engine, community_user, admin_user):
    workflow_caps = (
        Capability.CITIZEN_REPORT,
        Capability.VISION_ASSESSMENT,
        Capability.HOTSPOT_CANDIDATE,
        Capability.OPERATIONAL_GIS,
    )
    for cap in workflow_caps:
        # Rejected regardless of caller role
        dec_anon = policy_engine.evaluate_capability(community_user, cap, boundary="citizen_ask")
        assert not dec_anon.is_allowed
        assert dec_anon.deny_reason == PolicyDenyReason.WORKFLOW_ONLY_CAPABILITY

        dec_admin = policy_engine.evaluate_capability(admin_user, cap, boundary="citizen_ask")
        assert not dec_admin.is_allowed
        assert dec_admin.deny_reason == PolicyDenyReason.WORKFLOW_ONLY_CAPABILITY


def test_unsupported_capability_rejected(policy_engine, community_user):
    dec = policy_engine.evaluate_capability(community_user, Capability.UNSUPPORTED, boundary="citizen_ask")
    assert not dec.is_allowed
    assert dec.deny_reason == PolicyDenyReason.UNSUPPORTED_CAPABILITY


def test_enforce_capability_raises_on_denial(policy_engine, community_user):
    with pytest.raises(PolicyEnforcementError) as exc_info:
        policy_engine.enforce_capability(community_user, Capability.UNSUPPORTED)
    assert exc_info.value.decision.deny_reason == PolicyDenyReason.UNSUPPORTED_CAPABILITY

    # Should not raise for allowed capability
    policy_engine.enforce_capability(community_user, Capability.SYSTEM_INFO)


# ── 2. Resource & Object-Level Evaluation Tests ───────────────────────────────

def test_community_denied_operational_resources(policy_engine, community_user):
    report_target = ResourceTarget(
        resource_type=ResourceType.CITIZEN_REPORT,
        resource_id="rpt_123",
        zone="West",
        classification=DataClassification.OPERATIONAL,
    )
    dec = policy_engine.evaluate_resource(community_user, PolicyAction.READ_REPORT, report_target)
    assert not dec.is_allowed
    assert dec.deny_reason in (PolicyDenyReason.MISSING_PERMISSION, PolicyDenyReason.INSUFFICIENT_CLASSIFICATION)


def test_field_worker_can_read_operational_resources_in_scope(policy_engine, field_worker_user):
    in_scope_target = ResourceTarget(
        resource_type=ResourceType.CITIZEN_REPORT,
        resource_id="rpt_west_01",
        zone="West",
        classification=DataClassification.OPERATIONAL,
    )
    dec = policy_engine.evaluate_resource(field_worker_user, PolicyAction.READ_REPORT, in_scope_target)
    assert dec.is_allowed


def test_field_worker_cannot_review_candidate(policy_engine, field_worker_user):
    candidate_target = ResourceTarget(
        resource_type=ResourceType.HOTSPOT_CANDIDATE,
        resource_id="cnd_west_01",
        zone="West",
        classification=DataClassification.OPERATIONAL,
    )
    dec = policy_engine.evaluate_resource(field_worker_user, PolicyAction.REVIEW_HOTSPOT_CANDIDATE, candidate_target)
    assert not dec.is_allowed
    assert dec.deny_reason == PolicyDenyReason.MISSING_PERMISSION


def test_admin_can_review_candidate(policy_engine, admin_user):
    candidate_target = ResourceTarget(
        resource_type=ResourceType.HOTSPOT_CANDIDATE,
        resource_id="cnd_west_01",
        zone="West",
        classification=DataClassification.OPERATIONAL,
    )
    dec = policy_engine.evaluate_resource(admin_user, PolicyAction.REVIEW_HOTSPOT_CANDIDATE, candidate_target)
    assert dec.is_allowed


# ── 3. Server-Side Scope Authorization & Non-Enumeration ──────────────────────

def test_out_of_scope_target_yields_not_found(policy_engine, field_worker_user):
    """Crucial security invariant: out-of-scope targets return NOT_FOUND, not DENY."""
    out_of_scope_target = ResourceTarget(
        resource_type=ResourceType.CITIZEN_REPORT,
        resource_id="rpt_east_99",
        zone="East",  # Field worker Alice only has West, Central
        classification=DataClassification.OPERATIONAL,
    )
    dec = policy_engine.evaluate_resource(field_worker_user, PolicyAction.READ_REPORT, out_of_scope_target)
    assert dec.decision == DecisionType.NOT_FOUND
    assert dec.deny_reason == PolicyDenyReason.OUT_OF_SCOPE

    # Non-enumerating HTTP code must be 404
    status_code, msg = GovernanceBoundary.mask_denial_to_http(dec)
    assert status_code == 404
    assert msg == "Resource not found."


def test_admin_unrestricted_scope(policy_engine, admin_user):
    east_target = ResourceTarget(
        resource_type=ResourceType.CITIZEN_REPORT,
        resource_id="rpt_east_99",
        zone="East",
        classification=DataClassification.OPERATIONAL,
    )
    dec = policy_engine.evaluate_resource(admin_user, PolicyAction.READ_REPORT, east_target)
    assert dec.is_allowed


# ── 4. Human Authority Governance Invariant Tests ─────────────────────────────

def test_automated_or_ai_actor_cannot_verify_reports(policy_engine):
    ai_user = UserContext(
        role=Role.ADMIN,
        user_id="model",
        permissions=frozenset([Permission.VERIFY_REPORTS, Permission.VIEW_REPORTS]),
        authenticated=True,
    )
    target = ResourceTarget(
        resource_type=ResourceType.CITIZEN_REPORT,
        resource_id="rpt_001",
        zone="West",
        classification=DataClassification.OPERATIONAL,
    )
    dec = policy_engine.evaluate_resource(ai_user, PolicyAction.VERIFY_REPORT, target)
    assert not dec.is_allowed
    assert dec.deny_reason == PolicyDenyReason.HUMAN_AUTHORITY_VIOLATION


def test_unauthenticated_cannot_verify_reports(policy_engine, community_user):
    target = ResourceTarget(
        resource_type=ResourceType.CITIZEN_REPORT,
        resource_id="rpt_001",
        zone="West",
        classification=DataClassification.OPERATIONAL,
    )
    dec = policy_engine.evaluate_resource(community_user, PolicyAction.VERIFY_REPORT, target)
    assert not dec.is_allowed


def test_human_officer_can_verify_reports(policy_engine, field_worker_user):
    target = ResourceTarget(
        resource_type=ResourceType.CITIZEN_REPORT,
        resource_id="rpt_001",
        zone="West",
        classification=DataClassification.OPERATIONAL,
    )
    dec = policy_engine.evaluate_resource(field_worker_user, PolicyAction.VERIFY_REPORT, target)
    assert dec.is_allowed
    assert dec.audit_required is True


# ── 5. Candidate Source State Prerequisite ────────────────────────────────────

def test_candidate_creation_requires_verified_source_status(policy_engine, field_worker_user):
    # Pending source report cannot create candidate
    unverified_target = ResourceTarget(
        resource_type=ResourceType.CITIZEN_REPORT,
        resource_id="rpt_west_01",
        zone="West",
        classification=DataClassification.OPERATIONAL,
        source_status="pending_verification",
    )
    dec = policy_engine.evaluate_resource(field_worker_user, PolicyAction.CREATE_HOTSPOT_CANDIDATE, unverified_target)
    assert not dec.is_allowed
    assert dec.deny_reason == PolicyDenyReason.INVALID_SOURCE_STATE

    # Verified source report can create candidate
    verified_target = ResourceTarget(
        resource_type=ResourceType.CITIZEN_REPORT,
        resource_id="rpt_west_01",
        zone="West",
        classification=DataClassification.OPERATIONAL,
        source_status="verified",
    )
    dec_ok = policy_engine.evaluate_resource(field_worker_user, PolicyAction.CREATE_HOTSPOT_CANDIDATE, verified_target)
    assert dec_ok.is_allowed


# ── 6. Mandatory Audit Validation ─────────────────────────────────────────────

def test_audit_attribution_validation(community_user, field_worker_user):
    # Anonymous user fails audit attribution
    assert not GovernanceBoundary.validate_audit_attribution(community_user, reason="Some reason")

    # Staff with empty reason fails
    assert not GovernanceBoundary.validate_audit_attribution(field_worker_user, reason="")
    assert not GovernanceBoundary.validate_audit_attribution(field_worker_user, reason="   ")

    # Staff with valid reason passes
    assert GovernanceBoundary.validate_audit_attribution(field_worker_user, reason="Confirmed mosquito breeding")


# ── 7. Document Retrieval Evaluation Integration ──────────────────────────────

def test_document_retrieval_policy_evaluation(policy_engine, community_user, admin_user):
    # Public document
    public_doc = {
        "document_id": "public",
        "version_id": "1",
        "classification": "public",
        "allowed_roles": ["community", "field_worker", "admin"],
        "lifecycle_status": "active",
        "indexing_status": "indexed",
        "source_type": "reference_document",
    }
    dec_pub = policy_engine.evaluate_document(community_user, public_doc)
    assert dec_pub.is_allowed

    # Sensitive internal SOP document
    sensitive_doc = {
        "document_id": "sensitive",
        "version_id": "1",
        "classification": "sensitive",
        "allowed_roles": ["admin"],
        "lifecycle_status": "active",
        "indexing_status": "indexed",
        "source_type": "reference_document",
    }
    dec_anon = policy_engine.evaluate_document(community_user, sensitive_doc)
    assert not dec_anon.is_allowed
    assert dec_anon.deny_reason == PolicyDenyReason.INSUFFICIENT_CLASSIFICATION

    dec_admin = policy_engine.evaluate_document(admin_user, sensitive_doc)
    assert dec_admin.is_allowed


# ── 8. HTTP Denial Masking Accuracy ───────────────────────────────────────────

def test_mask_denial_to_http():
    # 404 for NOT_FOUND / OUT_OF_SCOPE
    dec_not_found = PolicyDecision.not_found(PolicyDenyReason.OUT_OF_SCOPE)
    assert GovernanceBoundary.mask_denial_to_http(dec_not_found) == (404, "Resource not found.")

    # 401 for UNAUTHENTICATED
    dec_unauth = PolicyDecision.deny(PolicyDenyReason.UNAUTHENTICATED)
    assert GovernanceBoundary.mask_denial_to_http(dec_unauth)[0] == 401

    # 401 for INVALID_AUTHENTICATION
    dec_invalid = PolicyDecision.deny(PolicyDenyReason.INVALID_AUTHENTICATION)
    assert GovernanceBoundary.mask_denial_to_http(dec_invalid)[0] == 401

    # 403 for HUMAN_AUTHORITY_VIOLATION
    dec_human = PolicyDecision.deny(PolicyDenyReason.HUMAN_AUTHORITY_VIOLATION)
    assert GovernanceBoundary.mask_denial_to_http(dec_human)[0] == 403

    # 403 for MISSING_PERMISSION
    dec_perm = PolicyDecision.deny(PolicyDenyReason.MISSING_PERMISSION)
    assert GovernanceBoundary.mask_denial_to_http(dec_perm)[0] == 403

    # 422 for INVALID_SOURCE_STATE
    dec_source = PolicyDecision.deny(PolicyDenyReason.INVALID_SOURCE_STATE, message="Source report is not verified")
    code, msg = GovernanceBoundary.mask_denial_to_http(dec_source)
    assert code == 422
    assert msg == "Source report is not verified"

    # 503 for SERVICE_UNCONFIGURED
    dec_unconf = PolicyDecision.deny(PolicyDenyReason.SERVICE_UNCONFIGURED)
    assert GovernanceBoundary.mask_denial_to_http(dec_unconf)[0] == 503
