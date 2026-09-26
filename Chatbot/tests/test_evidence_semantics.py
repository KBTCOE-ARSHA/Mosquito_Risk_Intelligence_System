"""Task 9C: evidence semantics hardening.

Proves, through HTTP responses, that a consumer reading workflow evidence cannot
confuse:
  - human review of a candidate  with  verification of anything
  - a candidate or citizen report  with  official NMC surveillance
  - an AI assessment  with  human verification
and that the public receipt's evidence discloses nothing internal.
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

FIELD = {"Authorization": "Bearer test-field-worker-secret"}
ADMIN = {"Authorization": "Bearer test-admin-secret"}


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


@pytest.fixture
def client():
    with TestClient(api.app) as test_client:
        yield test_client


def _submit(client: TestClient) -> dict:
    response = client.post(
        "/reports",
        data={"user_query": "Water tank near school", "latitude": "19.9975", "longitude": "73.7898"},
        files={"photo": ("tank.jpg", _image_bytes(), "image/jpeg")},
    )
    assert response.status_code == 200
    return response.json()


def _set_report_status(client: TestClient, report_id: str, status: str) -> dict:
    response = client.patch(
        f"/reports/{report_id}", headers=FIELD,
        json={"status": status, "admin_notes": "Staff-only note XYZZY"},
    )
    assert response.status_code == 200
    return response.json()


def _candidate(client: TestClient) -> dict:
    report_id = _submit(client)["report_id"]
    _set_report_status(client, report_id, "verified")
    response = client.post(
        "/hotspot-candidates", headers=FIELD,
        json={"source_report_id": report_id, "creation_reason": "Needs operational review."},
    )
    assert response.status_code == 201
    return response.json()


def _decide(client: TestClient, candidate_id: str, status: str) -> dict:
    response = client.post(
        f"/hotspot-candidates/{candidate_id}/decision", headers=ADMIN,
        json={"status": status, "review_reason": "Reviewed by officer.",
              "expected_status": "pending_operational_review"},
    )
    assert response.status_code == 200
    return response.json()


def _item(evidence: list, evidence_type: str) -> dict:
    return next(e for e in evidence if e["evidence_type"] == evidence_type)


# -- candidate provenance -----------------------------------------------------

def test_accepted_candidate_remains_citizen_report_sourced_and_never_authoritative(client):
    candidate = _candidate(client)
    evidence = _decide(client, candidate["candidate_id"], "accepted")["evidence"]

    for item in evidence:
        assert item["source_kind"] == "citizen_report"
        assert item["source_kind"] != "authoritative_nmc"
        assert item["verification_status"] != "authoritative"
        assert item["classification"] == "operational"


# -- candidate human review ---------------------------------------------------

def test_review_decision_never_changes_verification_status(client):
    pending = _candidate(client)
    accepted = _decide(client, _candidate(client)["candidate_id"], "accepted")
    rejected = _decide(client, _candidate(client)["candidate_id"], "rejected")

    items = [_item(c["evidence"], "hotspot_candidate") for c in (pending, accepted, rejected)]

    # The decision is visible only as candidate_status...
    assert [i["metadata"]["candidate_status"] for i in items] == [
        "pending_operational_review", "accepted", "rejected",
    ]
    # ...and verification is identical across all three, because every source report
    # is equally human-verified. A rejected candidate must not claim "unverified".
    assert {i["verification_status"] for i in items} == {"human_verified"}


def test_candidate_verification_tracks_the_source_report_not_the_decision(client):
    candidate = _candidate(client)
    _decide(client, candidate["candidate_id"], "accepted")

    # Staff later dismiss the source report; the accepted decision is unchanged.
    _set_report_status(client, candidate["source_report_id"], "dismissed")
    response = client.get(f"/hotspot-candidates/{candidate['candidate_id']}", headers=ADMIN)
    assert response.status_code == 200
    item = _item(response.json()["evidence"], "hotspot_candidate")

    assert item["metadata"]["candidate_status"] == "accepted"
    # An accepted candidate whose source is dismissed is NOT human-verified.
    assert item["verification_status"] == "unverified"


# -- AI assessment ------------------------------------------------------------

@pytest.mark.parametrize("human_decision", ["verified", "dismissed"])
def test_ai_assessment_stays_model_generated_after_human_report_decision(client, human_decision):
    report_id = _submit(client)["report_id"]
    body = _set_report_status(client, report_id, human_decision)

    ai = _item(body["evidence"], "ai_assessment")
    assert ai["source_id"] == f"vision:{report_id}"
    assert ai["source_kind"] == "derived_ai_assessment"
    assert ai["is_model_generated"] is True
    assert ai["verification_status"] == "unverified"


# -- public receipt -----------------------------------------------------------

def test_public_receipt_evidence_discloses_no_internal_or_staff_data(client):
    receipt = _submit(client)
    evidence = receipt["evidence"]
    body = str(receipt)
    evidence_text = str(evidence)

    assert evidence, "public receipt must carry the evidence field"
    # No raw coordinates, filesystem paths, or private AI snapshot.
    for leaked in ("19.9975", "73.7898", "latitude", "longitude", "uploads", ".jpg",
                   "ai_assessment_snapshot", "standing water", "advisory only",
                   "possible_breeding_evidence"):
        assert leaked not in body
    # No staff-only data.
    for staff_only in ("admin_notes", "verified_by", "verified_at", "detected_zone",
                       "reviewed_by", "image_url", "staff_", "Water tank near school"):
        assert staff_only not in body
    # Evidence is not a disclosure of the internal report record...
    assert receipt["report_id"] not in evidence_text
    # ...and is never a claim of verification or official surveillance.
    for item in evidence:
        assert item["classification"] == "public"
        assert item["is_model_generated"] is True
        assert item["source_kind"] not in ("citizen_report", "authoritative_nmc", "synthetic_demo")
        assert item["verification_status"] not in ("human_verified", "authoritative")
