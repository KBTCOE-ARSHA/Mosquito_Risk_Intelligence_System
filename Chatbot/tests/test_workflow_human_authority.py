"""Task 9A: human authority and review-target scoping on workflow mutations.

These tests assert observable outcomes, not call counts:
  - a non-human actor calling a mutation helper directly changes nothing on disk
  - a missing actor identity refuses the write instead of fabricating attribution
  - an out-of-scope decision is indistinguishable from a nonexistent candidate
  - a human officer in scope can still complete the workflow
"""

from __future__ import annotations

import io
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import api, auth, operations, reports, vision
from src.auth import Role, UserContext
from src.operations import CandidateAuthorityError
from src.policy_engine import PolicyAction, get_policy_engine
from src.reports import ReportAuthorityError
from src.vision import VisionAssessmentResult


def _image_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), color="blue").save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def isolated_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(operations, "OPERATIONS_DB_PATH", tmp_path / "operations.db")

    def _mock_assess(self, image_bytes=None, user_notes=None):
        return VisionAssessmentResult(
            assessment="possible_breeding_evidence",
            risk="Medium",
            evidence=["standing water"],
            confidence="high",
            limitations=["advisory only"],
            narrative_summary="AI assessment: potential breeding evidence.",
            success=True,
        )

    monkeypatch.setattr(vision.VisionAssessmentClient, "assess_image", _mock_assess)
    reports.init_reports_db()
    auth.create_staff_user(
        staff_id="staff_admin_001", name="Admin Test User", role=Role.ADMIN,
        token="test-admin-secret", scope_zones=None,
    )
    auth.create_staff_user(
        staff_id="staff_fw_001", name="Field Worker Test User", role=Role.FIELD_WORKER,
        token="test-field-worker-secret", scope_zones=None,
    )
    auth.create_staff_user(
        staff_id="staff_admin_oos", name="Out Of Scope Admin", role=Role.ADMIN,
        token="test-oos-admin-secret", scope_zones=["zone_that_does_not_exist"],
    )


@pytest.fixture
def client():
    with TestClient(api.app) as test_client:
        yield test_client


@pytest.fixture
def field_headers():
    return {"Authorization": "Bearer test-field-worker-secret"}


@pytest.fixture
def admin_headers():
    return {"Authorization": "Bearer test-admin-secret"}


@pytest.fixture
def out_of_scope_admin_headers():
    return {"Authorization": "Bearer test-oos-admin-secret"}


# -- helpers ------------------------------------------------------------------

def _submit_and_verify_report(client: TestClient, field_headers: dict) -> str:
    response = client.post(
        "/reports",
        data={
            "user_query": "Standing water beside a drain",
            "latitude": "19.9975",
            "longitude": "73.7898",
        },
        files={"photo": ("drain.jpg", _image_bytes(), "image/jpeg")},
    )
    assert response.status_code == 200
    report_id = response.json()["report_id"]
    verified = client.patch(
        f"/reports/{report_id}", headers=field_headers,
        json={"status": "verified", "admin_notes": "Field inspection completed."},
    )
    assert verified.status_code == 200
    return report_id


def _create_candidate(client: TestClient, field_headers: dict) -> dict:
    report_id = _submit_and_verify_report(client, field_headers)
    response = client.post(
        "/hotspot-candidates", headers=field_headers,
        json={
            "source_report_id": report_id,
            "creation_reason": "Field worker requests operational review.",
        },
    )
    assert response.status_code == 201
    return response.json()


def _candidate_state(candidate_id: str) -> tuple:
    """Return the stored candidate status and its audit event count."""
    with sqlite3.connect(operations.OPERATIONS_DB_PATH) as conn:
        row = conn.execute(
            "SELECT status FROM hotspot_candidates WHERE candidate_id = ?", (candidate_id,)
        ).fetchone()
        events = conn.execute(
            "SELECT COUNT(*) FROM candidate_events WHERE candidate_id = ?", (candidate_id,)
        ).fetchone()[0]
    return (row[0] if row else None), events


def _report_state(report_id: str) -> tuple:
    """Return the stored report status and its audit event count."""
    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        row = conn.execute(
            "SELECT status FROM citizen_reports WHERE report_id = ?", (report_id,)
        ).fetchone()
        events = conn.execute(
            "SELECT COUNT(*) FROM report_events WHERE report_id = ?", (report_id,)
        ).fetchone()[0]
    return (row[0] if row else None), events


# -- decide_candidate() direct calls ------------------------------------------

def test_decide_candidate_with_non_human_actor_raises_and_writes_nothing(client, field_headers):
    candidate = _create_candidate(client, field_headers)
    before = _candidate_state(candidate["candidate_id"])

    with pytest.raises(CandidateAuthorityError):
        operations.decide_candidate(
            candidate["candidate_id"], "accepted", "Automated approval",
            reviewed_by="ai_agent_007", actor_type="ai_agent",
            expected_status="pending_operational_review",
        )

    assert before[0] == "pending_operational_review"
    assert _candidate_state(candidate["candidate_id"]) == before


def test_decide_candidate_without_actor_type_raises_and_writes_nothing(client, field_headers):
    candidate = _create_candidate(client, field_headers)
    before = _candidate_state(candidate["candidate_id"])

    # actor_type is keyword-only and required: omitting it cannot silently default.
    with pytest.raises(TypeError):
        operations.decide_candidate(
            candidate["candidate_id"], "accepted", "No actor context supplied",
            reviewed_by="staff_admin_001",
        )

    assert _candidate_state(candidate["candidate_id"]) == before


def test_decide_candidate_without_actor_identity_refuses(client, field_headers):
    candidate = _create_candidate(client, field_headers)
    before = _candidate_state(candidate["candidate_id"])

    with pytest.raises(CandidateAuthorityError):
        operations.decide_candidate(
            candidate["candidate_id"], "accepted", "Anonymous approval",
            reviewed_by="   ", actor_type="human",
            expected_status="pending_operational_review",
        )

    assert _candidate_state(candidate["candidate_id"]) == before


# -- update_report_status() direct calls --------------------------------------

def test_update_report_status_with_non_human_actor_raises_and_writes_nothing(client, field_headers):
    report_id = _submit_and_verify_report(client, field_headers)
    before = _report_state(report_id)

    with pytest.raises(ReportAuthorityError):
        reports.update_report_status(
            report_id, "dismissed", admin_notes="Model decided this is a false alarm",
            verified_by="vision_model", actor_type="ai_agent",
        )

    assert before[0] == "verified"
    assert _report_state(report_id) == before


def test_update_report_status_without_actor_identity_refuses_instead_of_writing_unknown(
    client, field_headers
):
    report_id = _submit_and_verify_report(client, field_headers)
    before = _report_state(report_id)

    with pytest.raises(ReportAuthorityError):
        reports.update_report_status(
            report_id, "dismissed", admin_notes="No attributable actor",
            verified_by=None, actor_type="human",
        )

    assert _report_state(report_id) == before

    # The refused write must not have fabricated an "unknown" actor in the audit trail.
    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        actors = [
            r[0] for r in conn.execute(
                "SELECT actor_id FROM report_events WHERE report_id = ?", (report_id,)
            ).fetchall()
        ]
    assert "unknown" not in actors


# -- non-human context at the decision ENDPOINT -------------------------------

def test_non_human_context_is_denied_at_candidate_decision_endpoint(
    client, field_headers, monkeypatch
):
    candidate = _create_candidate(client, field_headers)
    before = _candidate_state(candidate["candidate_id"])

    ai_admin = UserContext(
        role=Role.ADMIN,
        user_id="staff_admin_001",
        permissions=frozenset(auth.ROLE_PERMISSIONS[Role.ADMIN]),
        authenticated=True,
        display_name="Automated Reviewer",
        scope_zones=None,
        actor_type="ai_agent",
    )
    monkeypatch.setattr(
        api, "_request_identity",
        lambda *a, **kw: auth.AuthResult(user=ai_admin, state=auth.AuthState.AUTHENTICATED, credential_supplied=True),
    )

    response = client.post(
        f"/hotspot-candidates/{candidate['candidate_id']}/decision",
        headers={"Authorization": "Bearer test-admin-secret"},
        json={"status": "accepted", "review_reason": "Automated acceptance attempt.",
              "expected_status": "pending_operational_review"},
    )

    assert response.status_code == 403
    assert _candidate_state(candidate["candidate_id"]) == before


# -- non-enumeration survives the review-target change ------------------------

def test_out_of_scope_decision_is_indistinguishable_from_nonexistent_candidate(
    client, field_headers, out_of_scope_admin_headers
):
    candidate = _create_candidate(client, field_headers)
    before = _candidate_state(candidate["candidate_id"])
    body = {"status": "accepted", "review_reason": "Out of jurisdiction attempt.",
            "expected_status": "pending_operational_review"}

    real = client.post(
        f"/hotspot-candidates/{candidate['candidate_id']}/decision",
        headers=out_of_scope_admin_headers, json=body,
    )
    fake = client.post(
        "/hotspot-candidates/cand_deadbeefdeadbeef/decision",
        headers=out_of_scope_admin_headers, json=body,
    )

    assert real.status_code == fake.status_code == 404
    assert real.json() == fake.json()
    assert real.json()["detail"] == "Hotspot candidate not found."
    assert _candidate_state(candidate["candidate_id"]) == before


# -- happy path still works ---------------------------------------------------

def test_in_scope_human_admin_can_still_decide_a_candidate(client, field_headers, admin_headers):
    candidate = _create_candidate(client, field_headers)

    response = client.post(
        f"/hotspot-candidates/{candidate['candidate_id']}/decision",
        headers=admin_headers,
        json={"status": "accepted", "review_reason": "Inspected and confirmed on site.",
              "expected_status": "pending_operational_review"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    assert response.json()["reviewed_by"] == "staff_admin_001"

    status, events = _candidate_state(candidate["candidate_id"])
    assert status == "accepted"
    assert events == 2  # creation + decision, both audited


# -- missing actor_type fails closed (Change 3) -------------------------------

def test_context_missing_actor_type_is_denied_for_human_authority_action():
    """A context that cannot state its actor type must not inherit human authority."""
    contextless = SimpleNamespace(
        role=Role.ADMIN,
        user_id="staff_admin_001",
        authenticated=True,
        scope_zones=None,
        has_permission=lambda perm: True,
        can_access_classification=lambda classification: True,
        is_in_scope=lambda zone: True,
    )
    assert not hasattr(contextless, "actor_type")

    decision = get_policy_engine().evaluate_resource(
        contextless, PolicyAction.REVIEW_HOTSPOT_CANDIDATE
    )
    assert not decision.is_allowed

    # A null or non-string actor_type fails closed the same way.
    for bad in (None, "", 42):
        contextless.actor_type = bad
        assert not get_policy_engine().evaluate_resource(
            contextless, PolicyAction.REVIEW_HOTSPOT_CANDIDATE
        ).is_allowed
