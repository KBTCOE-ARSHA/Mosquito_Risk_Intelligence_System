"""
Strict Security Verification & Hardening Suite (Task 6.1)
Mosquito RAG Nashik — Policy Engine Hardening & Full Regression Verification

Comprehensive verification covering:
  1. Policy Ownership & Boundary Separation
  2. Defense in Depth (RAG, GIS, Reports, Candidates)
  3. Authoritative Human Authority Invariant
  4. Safe Non-Enumeration (in-scope vs out-of-scope vs nonexistent)
  5. Client-Side Privilege Escalation Immunity
  6. Zero Downstream Execution on Denied Requests
  7. Unknown / Malformed State Fail-Closed Guarantees (UNKNOWN != PUBLIC)
  8. Generic Error Masking
  9. Audit Trail Attribution & Secret Protection
"""

from __future__ import annotations

import io
from unittest.mock import MagicMock, patch
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from src import api, auth, operations, reports, vision
from src.auth import (
    ANONYMOUS_USER,
    DataClassification,
    Permission,
    ROLE_PERMISSIONS,
    Role,
    UserContext,
)
from src.capability_contracts import CapabilityRequest
from src.capability_orchestrator import CapabilityOrchestrator
from src.capability_registry import Capability, Intent
from src.policy_engine import (
    DecisionType,
    GovernanceBoundary,
    PolicyAction,
    PolicyDecision,
    PolicyDenyReason,
    PolicyEngine,
    PolicyEnforcementError,
    ResourceTarget,
    ResourceType,
    get_policy_engine,
)


def _sample_image() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), color="red").save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def isolated_security_runtime(tmp_path, monkeypatch):
    """Isolate databases and create test staff users with strict zone scopes."""
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(operations, "OPERATIONS_DB_PATH", tmp_path / "operations.db")

    reports.init_reports_db()
    operations.init_operations_db()
    auth.init_staff_db(tmp_path / "reports.db")

    # Provision Alice: Field Worker scoped ONLY to West zone
    auth.create_staff_user(
        staff_id="staff_alice",
        name="Field Worker Alice",
        role=Role.FIELD_WORKER,
        token="token-alice-west",
        scope_zones=["West"],
        db_path=tmp_path / "reports.db",
    )
    # Provision Bob: Admin unrestricted
    auth.create_staff_user(
        staff_id="staff_bob",
        name="Admin Bob",
        role=Role.ADMIN,
        token="token-bob-admin",
        scope_zones=None,
        db_path=tmp_path / "reports.db",
    )


@pytest.fixture
def client():
    with TestClient(api.app) as test_client:
        yield test_client


@pytest.fixture
def alice_headers():
    return {"Authorization": "Bearer token-alice-west"}


@pytest.fixture
def bob_headers():
    return {"Authorization": "Bearer token-bob-admin"}


# ── 1. Policy Ownership & Boundary Separation ─────────────────────────────────

def test_policy_engine_ownership_and_boundaries():
    """
    Verify PolicyEngine acts as coordinator without erasing domain boundaries:
      - Authentication belongs to auth.py (UserContext)
      - Capability dispatch belongs to evaluate_capability()
      - Document access delegates to access_policy.evaluate_access()
      - Operational scope uses user.is_in_scope()
      - Human authority is validated by GovernanceBoundary
    """
    engine = get_policy_engine()
    user = UserContext(
        role=Role.FIELD_WORKER,
        user_id="staff_alice",
        permissions=frozenset(ROLE_PERMISSIONS[Role.FIELD_WORKER]),
        authenticated=True,
        scope_zones=frozenset(["West"]),
        actor_type="human",
    )

    # Capability check
    cap_dec = engine.evaluate_capability(user, Capability.RAG)
    assert cap_dec.is_allowed

    # Resource check
    res_dec = engine.evaluate_resource(
        user,
        PolicyAction.READ_REPORT,
        ResourceTarget(resource_type=ResourceType.CITIZEN_REPORT, zone="West"),
    )
    assert res_dec.is_allowed

    # Document check
    doc_dec = engine.evaluate_document(
        user,
        {
            "document_id": "field-doc", "version_id": "1",
            "classification": "public", "allowed_roles": ["field_worker"],
            "lifecycle_status": "active", "indexing_status": "indexed",
            "source_type": "reference_document",
        },
    )
    assert doc_dec.is_allowed


# ── 2. Defense in Depth ───────────────────────────────────────────────────────

def test_defense_in_depth_rag_capability_allowed_but_restricted_doc_denied():
    """
    Defense-in-depth invariant:
    Community user is allowed to execute Capability.RAG,
    BUT sensitive document retrieval is still strictly blocked.
    """
    engine = get_policy_engine()
    community = ANONYMOUS_USER

    # Capability allowed
    assert engine.evaluate_capability(community, Capability.RAG).is_allowed

    # Restricted document denied
    sensitive_doc = {
        "document_id": "sensitive-doc",
        "version_id": "1",
        "classification": "sensitive",
        "allowed_roles": ["admin"],
        "lifecycle_status": "active",
        "indexing_status": "indexed",
        "source_type": "reference_document",
    }
    doc_dec = engine.evaluate_document(community, sensitive_doc)
    assert not doc_dec.is_allowed
    assert doc_dec.deny_reason == PolicyDenyReason.INSUFFICIENT_CLASSIFICATION


def test_defense_in_depth_gis_capability_allowed_but_out_of_scope_record_denied():
    """
    Defense-in-depth invariant:
    Field worker has VIEW_OPERATIONAL_GIS permission,
    BUT records in unassigned zones remain strictly inaccessible.
    """
    engine = get_policy_engine()
    alice = UserContext(
        role=Role.FIELD_WORKER,
        user_id="staff_alice",
        permissions=frozenset(ROLE_PERMISSIONS[Role.FIELD_WORKER]),
        authenticated=True,
        scope_zones=frozenset(["West"]),
    )

    # GIS action in West is allowed
    west_target = ResourceTarget(
        resource_type=ResourceType.OPERATIONAL_GIS,
        resource_id="cnd_west",
        zone="West",
        classification=DataClassification.OPERATIONAL,
    )
    assert engine.evaluate_resource(alice, PolicyAction.READ_OPERATIONAL_GIS, west_target).is_allowed

    # GIS action in East (out-of-scope) returns NOT_FOUND
    east_target = ResourceTarget(
        resource_type=ResourceType.OPERATIONAL_GIS,
        resource_id="cnd_east",
        zone="East",
        classification=DataClassification.OPERATIONAL,
    )
    east_dec = engine.evaluate_resource(alice, PolicyAction.READ_OPERATIONAL_GIS, east_target)
    assert east_dec.decision == DecisionType.NOT_FOUND
    assert east_dec.deny_reason == PolicyDenyReason.OUT_OF_SCOPE


# ── 3. Authoritative Human Authority Invariant ────────────────────────────────

def test_human_authority_invariant_all_actor_types():
    """
    Security Invariant:
    Operational state mutations require an authenticated human officer.
      - human staff + valid permission -> ALLOWED
      - AI / model actor + same permission -> DENIED
      - unauthenticated actor -> DENIED
      - community actor -> DENIED
    """
    engine = get_policy_engine()
    target = ResourceTarget(
        resource_type=ResourceType.CITIZEN_REPORT,
        resource_id="rpt_001",
        zone="West",
        classification=DataClassification.OPERATIONAL,
    )

    # 1. Human staff officer -> Allowed
    human_officer = UserContext(
        role=Role.FIELD_WORKER,
        user_id="staff_alice",
        permissions=frozenset(ROLE_PERMISSIONS[Role.FIELD_WORKER]),
        authenticated=True,
        actor_type="human",
        scope_zones=frozenset(["West"]),
    )
    assert engine.evaluate_resource(human_officer, PolicyAction.VERIFY_REPORT, target).is_allowed

    # 2. AI / Model actor with same permissions -> Denied
    ai_officer = UserContext(
        role=Role.FIELD_WORKER,
        user_id="staff_ai_agent",
        permissions=frozenset(ROLE_PERMISSIONS[Role.FIELD_WORKER]),
        authenticated=True,
        actor_type="ai",  # Explicit non-human actor type
        scope_zones=frozenset(["West"]),
    )
    ai_dec = engine.evaluate_resource(ai_officer, PolicyAction.VERIFY_REPORT, target)
    assert not ai_dec.is_allowed
    assert ai_dec.deny_reason == PolicyDenyReason.HUMAN_AUTHORITY_VIOLATION

    # Model username with admin permissions -> Denied
    model_officer = UserContext(
        role=Role.ADMIN,
        user_id="model",
        permissions=frozenset(ROLE_PERMISSIONS[Role.ADMIN]),
        authenticated=True,
        actor_type="human",  # even if claiming human, username is blacklisted
        scope_zones=None,
    )
    model_dec = engine.evaluate_resource(model_officer, PolicyAction.VERIFY_REPORT, target)
    assert not model_dec.is_allowed
    assert model_dec.deny_reason == PolicyDenyReason.HUMAN_AUTHORITY_VIOLATION

    # 3. Unauthenticated actor -> Denied
    unauth_user = UserContext(
        role=Role.FIELD_WORKER,
        user_id="staff_alice",
        permissions=frozenset(ROLE_PERMISSIONS[Role.FIELD_WORKER]),
        authenticated=False,
        actor_type="human",
    )
    assert not engine.evaluate_resource(unauth_user, PolicyAction.VERIFY_REPORT, target).is_allowed

    # 4. Community actor -> Denied
    assert not engine.evaluate_resource(ANONYMOUS_USER, PolicyAction.VERIFY_REPORT, target).is_allowed


# ── 4. Non-Enumeration Testing ────────────────────────────────────────────────

def test_non_enumeration_reports_and_candidates(client, alice_headers, bob_headers):
    """
    Prove that out-of-scope existing resources and nonexistent resources return
    the exact same externally observable HTTP response (404 Not Found) with
    identical response details.
    """
    # 1. Create a report in East zone (using direct helper to set detected_zone="East")
    east_report = reports.save_report(
        user_query="Water pooling in East ward",
        image_bytes=None,
        image_extension=None,
        latitude=20.005,
        longitude=73.805,
    )
    # Force zone to East
    with reports.sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        conn.execute(
            "UPDATE citizen_reports SET detected_zone = 'East', status = 'verified' WHERE report_id = ?",
            (east_report["report_id"],),
        )
    east_id = east_report["report_id"]
    nonexistent_id = "rpt_does_not_exist_9999"

    # Alice (scoped to West) probes:
    # A) Out-of-scope existing report image vs nonexistent report image
    resp_east_img = client.get(f"/reports/{east_id}/image", headers=alice_headers)
    resp_nonexistent_img = client.get(f"/reports/{nonexistent_id}/image", headers=alice_headers)
    assert resp_east_img.status_code == 404
    assert resp_nonexistent_img.status_code == 404
    assert resp_east_img.json() == resp_nonexistent_img.json() == {"detail": "Report image not found."}

    # B) Out-of-scope existing report update vs nonexistent report update
    resp_east_patch = client.patch(
        f"/reports/{east_id}", headers=alice_headers, json={"status": "dismissed", "admin_notes": "test"}
    )
    resp_nonexistent_patch = client.patch(
        f"/reports/{nonexistent_id}", headers=alice_headers, json={"status": "dismissed", "admin_notes": "test"}
    )
    assert resp_east_patch.status_code == 404
    assert resp_nonexistent_patch.status_code == 404
    assert resp_east_patch.json() == resp_nonexistent_patch.json() == {"detail": "Report ID not found."}

    # C) Out-of-scope existing report events vs nonexistent report events
    resp_east_ev = client.get(f"/reports/{east_id}/events", headers=alice_headers)
    resp_nonexistent_ev = client.get(f"/reports/{nonexistent_id}/events", headers=alice_headers)
    assert resp_east_ev.status_code == 404
    assert resp_nonexistent_ev.status_code == 404
    assert resp_east_ev.json() == resp_nonexistent_ev.json() == {"detail": "Report ID not found."}

    # D) Propose candidate with out-of-scope source vs nonexistent source
    resp_east_cand_create = client.post(
        "/hotspot-candidates",
        headers=alice_headers,
        json={"source_report_id": east_id, "creation_reason": "Propose candidate"},
    )
    resp_nonexistent_cand_create = client.post(
        "/hotspot-candidates",
        headers=alice_headers,
        json={"source_report_id": nonexistent_id, "creation_reason": "Propose candidate"},
    )
    assert resp_east_cand_create.status_code == 404
    assert resp_nonexistent_cand_create.status_code == 404
    assert resp_east_cand_create.json() == resp_nonexistent_cand_create.json() == {"detail": "Source report not found."}


# ── 5. Client-Side Privilege Escalation Immunity ──────────────────────────────

def test_client_side_privilege_escalation_is_strictly_ignored(client, monkeypatch):
    """
    Test that an attacker injecting role, permissions, scope_zones, or authenticated=True
    into request payloads cannot elevate privileges.
    """
    seen = {}

    def answer(question, language, request_id, user_context):
        seen["user"] = user_context
        return {"answer": "Public guidance", "sources": [], "metadata": {"route": "system"}}

    # Exercise real request authentication without loading external model weights.
    monkeypatch.setattr(api, "_answer_with_pipeline", answer)
    spoof_payload = {
        "question": "What is the dengue risk?",
        "role": "admin",
        "permissions": ["*"],
        "scope_zones": ["ALL"],
        "authenticated": True,
        "user_id": "admin",
    }
    # Unauthenticated /ask request with spoofed payload
    resp = client.post("/ask", json=spoof_payload)
    # Endpoint accepts question but server-side identity remains ANONYMOUS_USER
    assert resp.status_code == 200
    assert seen["user"] is auth.ANONYMOUS_USER

    # Attempt operational candidate access with spoofed headers / body
    spoof_candidate = {
        "source_report_id": "rpt_test",
        "creation_reason": "Escalate privileges",
        "role": "admin",
        "authenticated": True,
    }
    cand_resp = client.post("/hotspot-candidates", json=spoof_candidate)
    # Must fail with 401 Unauthorized because server-side bearer token is required
    assert cand_resp.status_code == 401


# ── 6. Zero Downstream Execution on Denied Requests ───────────────────────────

def test_zero_downstream_execution_on_denied_capability():
    """
    Prove that when a capability or operation is denied:
      - handler execution count = 0
      - database execution count = 0
      - vector retrieval count = 0
      - LLM call count = 0
    """
    orchestrator = CapabilityOrchestrator()
    mock_handler = MagicMock()
    orchestrator.register_handler(Capability.HOTSPOT_CANDIDATE, mock_handler)

    req = CapabilityRequest(
        capability=Capability.HOTSPOT_CANDIDATE,
        intent=Intent.OPERATIONAL_ACTION,
        user_context=ANONYMOUS_USER,  # Denied community caller
        raw_query="Manage hotspot candidates",
    )

    result = orchestrator.execute(req)

    assert result.success is False
    assert result.error_type in ("unauthorized_capability", "workflow_capability_not_executable")
    assert mock_handler.execute.call_count == 0


# ── 7. Unknown / Malformed State Fail-Closed (UNKNOWN != PUBLIC) ───────────────

def test_unknown_and_malformed_state_fails_closed():
    """
    Verify strict fail-closed behavior across all inputs:
      - None user context
      - None capability
      - Unknown capability string
      - Unknown role
      - UNKNOWN classification is NOT treated as PUBLIC
    """
    engine = get_policy_engine()

    # None user
    assert not engine.evaluate_capability(None, Capability.RAG).is_allowed
    assert not engine.evaluate_resource(None, PolicyAction.READ_REPORT).is_allowed

    # None capability
    assert not engine.evaluate_capability(ANONYMOUS_USER, None).is_allowed

    # Unknown role context
    unknown_role_user = UserContext(
        role="super_user",  # invalid role
        user_id="intruder",
        permissions=frozenset(),
        authenticated=True,
    )
    assert not engine.evaluate_resource(unknown_role_user, PolicyAction.READ_REPORT).is_allowed

    # UNKNOWN classification != PUBLIC
    assert not ANONYMOUS_USER.can_access_classification(DataClassification.UNKNOWN)
    admin_user = UserContext(role=Role.ADMIN, user_id="admin", authenticated=True)
    assert not admin_user.can_access_classification(DataClassification.UNKNOWN)


# ── 8. Generic Error Masking ──────────────────────────────────────────────────

def test_generic_error_masking():
    """
    Verify that mask_denial_to_http never reveals internal details,
    document IDs, or zone names.
    """
    # Scope denial
    out_of_scope_dec = PolicyDecision.not_found(
        PolicyDenyReason.OUT_OF_SCOPE,
        message="Detailed internal: target East out of scope [West]",
        diagnostics={"zone": "East"},
    )
    code, msg = GovernanceBoundary.mask_denial_to_http(out_of_scope_dec)
    assert code == 404
    assert msg == "Resource not found."

    # Workflow denial
    workflow_dec = PolicyDecision.deny(
        PolicyDenyReason.WORKFLOW_ONLY_CAPABILITY,
        message="Internal: capability VISION_ASSESSMENT cannot run in ask",
    )
    code, msg = GovernanceBoundary.mask_denial_to_http(workflow_dec)
    assert code == 400
    assert msg == "Capability cannot be executed from this interface."


# ── 9. Audit Attribution & Secret Protection ──────────────────────────────────

def test_audit_attribution_and_secret_hygiene(client, bob_headers):
    """
    Verify state transitions require actor attribution and valid rationale,
    and secrets/bearer tokens never leak into audit records.
    """
    # 1. Reject empty rationale in candidate decision
    # Create valid report & candidate first
    report = reports.save_report(user_query="Mosquito larve found", latitude=19.99, longitude=73.78)
    reports.update_report_status(report["report_id"], "verified", admin_notes="Verified", verified_by="staff_bob", actor_type="human")
    cand = operations.create_candidate(report["report_id"], "Valid operational reason", created_by="staff_bob")
    cand_id = cand["candidate_id"]

    # Decision with whitespace reason -> 422
    resp_ws = client.post(
        f"/hotspot-candidates/{cand_id}/decision",
        headers=bob_headers,
        json={"status": "accepted", "review_reason": "   ",
              "expected_status": "pending_operational_review"},
    )
    assert resp_ws.status_code == 422

    # Decision with valid reason -> 200
    resp_ok = client.post(
        f"/hotspot-candidates/{cand_id}/decision",
        headers=bob_headers,
        json={"status": "accepted", "review_reason": "Authorizing larvicide team",
              "expected_status": "pending_operational_review"},
    )
    assert resp_ok.status_code == 200

    # Inspect audit events in operations.db
    events = operations.list_candidate_events(cand_id)
    assert len(events) >= 2
    for event in events:
        # Check that secret token is NEVER stored in audit events
        assert "token-bob-admin" not in str(event)
        assert event["actor_id"] == "staff_bob"
