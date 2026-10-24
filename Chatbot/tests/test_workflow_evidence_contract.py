"""Task 9B: workflow evidence & provenance contract.

Behavioural tests — each asserts what a citizen, a staff officer, or an
out-of-scope attacker can actually observe in an HTTP response, not that a
particular helper was invoked.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import api, auth, operations, reports, vision
from src.auth import Role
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
        staff_id="staff_fw_east", name="East Field Worker", role=Role.FIELD_WORKER,
        token="test-east-secret", scope_zones=["East"],
    )
    # Candidate REVIEW is ADMIN-only, so scope testing of a decision needs an
    # out-of-scope ADMIN — a field worker would be refused on permission first.
    auth.create_staff_user(
        staff_id="staff_admin_east", name="East Admin", role=Role.ADMIN,
        token="test-east-admin-secret", scope_zones=["East"],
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
def east_headers():
    return {"Authorization": "Bearer test-east-secret"}


@pytest.fixture
def east_admin_headers():
    return {"Authorization": "Bearer test-east-admin-secret"}


# -- helpers ------------------------------------------------------------------

def _submit(client: TestClient, *, photo: bool = True):
    kwargs = {
        "data": {
            "user_query": "Standing water beside a drain",
            "latitude": "19.9975",
            "longitude": "73.7898",
        },
    }
    if photo:
        kwargs["files"] = {"photo": ("drain.jpg", _image_bytes(), "image/jpeg")}
    response = client.post("/reports", **kwargs)
    assert response.status_code == 200
    return response


def _verify(client: TestClient, report_id: str, headers: dict):
    response = client.patch(
        f"/reports/{report_id}", headers=headers,
        json={"status": "verified", "admin_notes": "Field inspection completed."},
    )
    assert response.status_code == 200
    return response


def _zoned_operational_hotspot(zone: str = "West") -> dict:
    """Seed and explicitly promote one verified, zone-tagged candidate."""
    report = reports.save_report(
        user_query="Zoned report for GIS scope testing",
        latitude=19.9975, longitude=73.7898, detected_zone=zone,
    )
    reports.update_report_status(
        report["report_id"], "verified",
        admin_notes="Verified for test", verified_by="staff_admin_001", actor_type="human",
    )
    candidate = operations.create_candidate(
        report["report_id"], "Proposed for operational review.", created_by="staff_fw_001"
    )
    operations.decide_candidate(
        candidate["candidate_id"],
        operations.ACCEPTED,
        "Accepted after human review.",
        reviewed_by="staff_admin_001",
        actor_type="human",
        expected_status=operations.PENDING_OPERATIONAL_REVIEW,
    )
    return operations.promote_candidate(
        candidate["candidate_id"],
        "Promoted explicitly for operational GIS.",
        promoted_by="staff_admin_001",
        actor_type="human",
    )


def _types(evidence: list) -> set:
    return {item["evidence_type"] for item in evidence}


# -- public citizen receipt ---------------------------------------------------

def test_public_receipt_leaks_no_coordinates_paths_or_snapshot(client):
    payload = _submit(client).json()
    body = str(payload)

    assert "latitude" not in payload and "longitude" not in payload
    assert "19.9975" not in body and "73.7898" not in body
    assert "image_filename" not in payload
    assert "ai_assessment_snapshot" not in payload
    assert "uploads" not in body and ".jpg" not in body
    # The structured AI snapshot detail must not reach the citizen.
    assert "standing water" not in body and "advisory only" not in body


def test_public_evidence_is_limited_to_public_classification(client):
    evidence = _submit(client).json()["evidence"]

    assert evidence, "citizen should receive the model-generated marker"
    for item in evidence:
        assert item["classification"] == "public"
    # The citizen-report item is OPERATIONAL and must have been filtered out.
    assert "citizen_report" not in _types(evidence)
    assert _types(evidence) == {"ai_assessment"}


def test_public_evidence_marks_ai_output_as_model_generated(client):
    evidence = _submit(client).json()["evidence"]
    ai_items = [e for e in evidence if e["evidence_type"] == "ai_assessment"]

    assert ai_items
    for item in ai_items:
        assert item["is_model_generated"] is True
        assert item["verification_status"] != "human_verified"


def test_public_report_without_photo_emits_no_ai_marker(client):
    evidence = _submit(client, photo=False).json()["evidence"]
    assert evidence == []


# -- staff report verification ------------------------------------------------

def test_authorized_staff_receives_operational_evidence(client, field_headers):
    report_id = _submit(client).json()["report_id"]
    evidence = _verify(client, report_id, field_headers).json()["evidence"]

    assert _types(evidence) == {"citizen_report", "ai_assessment"}
    citizen = next(e for e in evidence if e["evidence_type"] == "citizen_report")
    assert citizen["source_id"] == report_id
    assert citizen["source_kind"] == "citizen_report"


def test_out_of_scope_staff_verification_stays_non_enumerating(client, east_headers):
    report_id = _submit(client).json()["report_id"]

    real = client.patch(
        f"/reports/{report_id}", headers=east_headers, json={"status": "verified"}
    )
    fake = client.patch(
        "/reports/rpt_deadbeefdead", headers=east_headers, json={"status": "verified"}
    )

    assert real.status_code == fake.status_code == 404
    assert real.json() == fake.json()
    # No evidence may leak through a denied response.
    assert "evidence" not in real.json()


# -- vision assessment --------------------------------------------------------

def test_vision_evidence_uses_established_ai_vocabulary(client, field_headers):
    report_id = _submit(client).json()["report_id"]
    evidence = _verify(client, report_id, field_headers).json()["evidence"]

    ai = next(e for e in evidence if e["evidence_type"] == "ai_assessment")
    assert ai["source_kind"] == "derived_ai_assessment"
    assert ai["is_model_generated"] is True
    assert ai["source_id"] == f"vision:{report_id}"


def test_human_verification_never_marks_the_ai_assessment_human_verified(client, field_headers):
    report_id = _submit(client).json()["report_id"]
    body = _verify(client, report_id, field_headers).json()

    # The report itself is now human-verified...
    assert body["status"] == "verified"
    citizen = next(e for e in body["evidence"] if e["evidence_type"] == "citizen_report")
    assert citizen["verification_status"] == "human_verified"

    # ...but the AI assessment must NOT inherit that verification.
    ai = next(e for e in body["evidence"] if e["evidence_type"] == "ai_assessment")
    assert ai["verification_status"] == "unverified"
    assert ai["is_model_generated"] is True


# -- hotspot candidates -------------------------------------------------------

def test_candidate_evidence_preserves_source_report_provenance(client, field_headers):
    report_id = _submit(client).json()["report_id"]
    _verify(client, report_id, field_headers)
    created = client.post(
        "/hotspot-candidates", headers=field_headers,
        json={"source_report_id": report_id, "creation_reason": "Needs operational review."},
    )
    assert created.status_code == 201
    evidence = created.json()["evidence"]

    candidate_item = next(e for e in evidence if e["evidence_type"] == "hotspot_candidate")
    assert candidate_item["metadata"]["source_report_id"] == report_id
    assert "citizen_report" in _types(evidence)


def test_candidate_is_never_represented_as_official_surveillance(client, field_headers):
    report_id = _submit(client).json()["report_id"]
    _verify(client, report_id, field_headers)
    created = client.post(
        "/hotspot-candidates", headers=field_headers,
        json={"source_report_id": report_id, "creation_reason": "Needs operational review."},
    )
    evidence = created.json()["evidence"]

    for item in evidence:
        assert item["source_kind"] != "authoritative_nmc"
        assert item["source_kind"] != "synthetic_demo"
        assert item["verification_status"] != "authoritative"
        assert item["classification"] != "authoritative"


def test_candidate_decision_records_human_provenance_without_claiming_official_status(
    client, field_headers, admin_headers
):
    report_id = _submit(client).json()["report_id"]
    _verify(client, report_id, field_headers)
    candidate_id = client.post(
        "/hotspot-candidates", headers=field_headers,
        json={"source_report_id": report_id, "creation_reason": "Needs operational review."},
    ).json()["candidate_id"]

    decided = client.post(
        f"/hotspot-candidates/{candidate_id}/decision", headers=admin_headers,
        json={"status": "accepted", "review_reason": "Confirmed on site.",
              "expected_status": "pending_operational_review"},
    )
    assert decided.status_code == 200
    evidence = decided.json()["evidence"]

    candidate_item = next(e for e in evidence if e["evidence_type"] == "hotspot_candidate")
    # The human decision is recorded as candidate_status, NOT as verification (Task 9C)...
    assert candidate_item["metadata"]["candidate_status"] == "accepted"
    # ...verification_status describes only the source citizen report...
    source_item = next(e for e in evidence if e["evidence_type"] == "citizen_report")
    assert candidate_item["verification_status"] == source_item["verification_status"]
    # ...and it remains a citizen-derived operational record, never official surveillance.
    assert candidate_item["source_kind"] == "citizen_report"
    assert candidate_item["classification"] == "operational"


def test_out_of_scope_staff_gets_no_candidate_evidence(client, field_headers, east_headers):
    report_id = _submit(client).json()["report_id"]
    _verify(client, report_id, field_headers)
    candidate_id = client.post(
        "/hotspot-candidates", headers=field_headers,
        json={"source_report_id": report_id, "creation_reason": "Needs operational review."},
    ).json()["candidate_id"]

    real = client.get(f"/hotspot-candidates/{candidate_id}", headers=east_headers)
    fake = client.get("/hotspot-candidates/cand_deadbeefdead", headers=east_headers)

    assert real.status_code == fake.status_code == 404
    assert real.json() == fake.json()
    assert "evidence" not in real.json()


# -- operational GIS ----------------------------------------------------------

def test_authorized_staff_receives_zone_evidence_without_coordinates(client, admin_headers):
    _zoned_operational_hotspot("West")

    response = client.get("/operational/hotspot-candidates/gis", headers=admin_headers)
    assert response.status_code == 200
    evidence = response.json()["evidence"]

    assert _types(evidence) == {"gis_data"}
    assert evidence[0]["metadata"]["scope_zone"] == "West"
    assert evidence[0]["source_kind"] == "authoritative_nmc"
    assert evidence[0]["verification_status"] == "authoritative"
    # Coordinates must never travel inside an evidence object.
    body = str(evidence)
    assert "19.9975" not in body and "73.7898" not in body
    assert "latitude" not in body and "longitude" not in body


def test_out_of_scope_staff_receives_no_gis_evidence_for_other_zones(client, east_headers):
    _zoned_operational_hotspot("West")

    response = client.get("/operational/hotspot-candidates/gis", headers=east_headers)
    assert response.status_code == 200
    payload = response.json()

    assert payload["hotspots"] == []
    assert payload["evidence"] == []
    assert "West" not in str(payload["evidence"])


# -- Task 9A regression under the new evidence surface ------------------------

def test_9a_review_target_and_human_authority_survive_evidence_changes(
    client, field_headers, east_admin_headers, monkeypatch
):
    """SEC-WF-01 + SEC-WF-03 must still hold now that evidence is attached."""
    report_id = _submit(client).json()["report_id"]
    _verify(client, report_id, field_headers)
    candidate_id = client.post(
        "/hotspot-candidates", headers=field_headers,
        json={"source_report_id": report_id, "creation_reason": "Needs operational review."},
    ).json()["candidate_id"]
    body = {"status": "accepted", "review_reason": "Attempt.",
            "expected_status": "pending_operational_review"}

    # SEC-WF-01: out-of-scope decision is still a non-enumerating 404 with no evidence.
    oos = client.post(
        f"/hotspot-candidates/{candidate_id}/decision", headers=east_admin_headers, json=body
    )
    missing = client.post(
        "/hotspot-candidates/cand_deadbeefdead/decision", headers=east_admin_headers, json=body
    )
    assert oos.status_code == missing.status_code == 404
    assert oos.json() == missing.json()

    # SEC-WF-03: a non-human actor is still refused, and leaks no evidence.
    ai_admin = auth.UserContext(
        role=Role.ADMIN,
        user_id="staff_admin_001",
        permissions=frozenset(auth.ROLE_PERMISSIONS[Role.ADMIN]),
        authenticated=True,
        scope_zones=None,
        actor_type="ai_agent",
    )
    monkeypatch.setattr(
        api, "_request_identity",
        lambda *a, **kw: auth.AuthResult(user=ai_admin, state=auth.AuthState.AUTHENTICATED, credential_supplied=True),
    )
    denied = client.post(
        f"/hotspot-candidates/{candidate_id}/decision",
        headers={"Authorization": "Bearer test-admin-secret"}, json=body,
    )
    assert denied.status_code == 403
    assert "evidence" not in denied.json()


def test_evidence_never_grants_access_above_caller_classification(client, field_headers):
    """Evidence is data, not authorization: a community caller cannot obtain
    OPERATIONAL evidence even though the same report carries it for staff."""
    submitted = _submit(client).json()
    report_id = submitted["report_id"]
    public_evidence = submitted["evidence"]

    staff_evidence = _verify(client, report_id, field_headers).json()["evidence"]

    public_classes = {e["classification"] for e in public_evidence}
    staff_classes = {e["classification"] for e in staff_evidence}

    assert public_classes == {"public"}
    assert "operational" in staff_classes
    assert "operational" not in public_classes
