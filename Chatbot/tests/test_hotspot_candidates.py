"""Phase 7F.1 operational candidate boundary and authorization regressions."""

from __future__ import annotations

import hashlib
import io
import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import api, auth, operations, reports, vision
from src.auth import Permission, Role
from src.vision import VisionAssessmentResult


def _image_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), color="blue").save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def isolated_candidate_runtime(tmp_path, monkeypatch):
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
        staff_id="staff_admin_001",
        name="Admin Test User",
        role=Role.ADMIN,
        token="test-admin-secret",
        scope_zones=None,
    )
    auth.create_staff_user(
        staff_id="staff_fw_001",
        name="Field Worker Test User",
        role=Role.FIELD_WORKER,
        token="test-field-worker-secret",
        scope_zones=None,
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


def _submit_report(client: TestClient, *, photo: bool = False) -> str:
    kwargs = {
        "data": {"user_query": "Standing water beside a drain", "latitude": "19.9975", "longitude": "73.7898"},
    }
    if photo:
        kwargs["files"] = {"photo": ("drain.jpg", _image_bytes(), "image/jpeg")}
    response = client.post("/reports", **kwargs)
    assert response.status_code == 200
    return response.json()["report_id"]


def _verify_report(client: TestClient, report_id: str, headers: dict[str, str]) -> None:
    response = client.patch(
        f"/reports/{report_id}", headers=headers,
        json={"status": "verified", "admin_notes": "Field inspection completed."},
    )
    assert response.status_code == 200


def _create_verified_candidate(client: TestClient, field_headers: dict[str, str]) -> dict:
    report_id = _submit_report(client, photo=True)
    _verify_report(client, report_id, field_headers)
    response = client.post(
        "/hotspot-candidates", headers=field_headers,
        json={"source_report_id": report_id, "creation_reason": "Field worker requests operational review."},
    )
    assert response.status_code == 201
    return response.json()


def test_community_cannot_create_list_or_read_candidates(client, field_headers):
    candidate = _create_verified_candidate(client, field_headers)
    body = {"source_report_id": candidate["source_report_id"], "creation_reason": "Attempt"}

    assert client.post("/hotspot-candidates", json=body).status_code == 401
    assert client.get("/hotspot-candidates").status_code == 401
    assert client.get(f"/hotspot-candidates/{candidate['candidate_id']}").status_code == 401
    assert client.get("/hotspot-candidates", headers={"Authorization": "Bearer invalid"}).status_code == 403


def test_field_worker_can_create_only_from_a_human_verified_source(client, field_headers):
    pending_id = _submit_report(client, photo=True)
    pending = client.post(
        "/hotspot-candidates", headers=field_headers,
        json={"source_report_id": pending_id, "creation_reason": "No human verification yet."},
    )
    assert pending.status_code == 422

    _verify_report(client, pending_id, field_headers)
    created = client.post(
        "/hotspot-candidates", headers=field_headers,
        json={"source_report_id": pending_id, "creation_reason": "Verified source requires review."},
    )
    assert created.status_code == 201
    payload = created.json()
    assert payload["source_report_id"] == pending_id
    assert payload["status"] == operations.PENDING_OPERATIONAL_REVIEW
    assert payload["source_type"] == "citizen_report"
    assert payload["source_verification_status"] == "human_verified"
    assert payload["data_classification"] == "operational"
    assert payload["current_source_report_status"] == "verified"
    assert "latitude" not in payload
    assert "image_url" not in payload
    assert "ai_assessment_snapshot" not in payload


def test_dismissed_and_ai_only_reports_cannot_create_candidates(client, field_headers):
    report_id = _submit_report(client, photo=True)
    # A persisted AI assessment is not an eligible source until an authorized human verifies it.
    assert client.post(
        "/hotspot-candidates", headers=field_headers,
        json={"source_report_id": report_id, "creation_reason": "AI confidence is high."},
    ).status_code == 422

    dismissed = client.patch(
        f"/reports/{report_id}", headers=field_headers,
        json={"status": "dismissed", "admin_notes": "Not confirmed."},
    )
    assert dismissed.status_code == 200
    assert client.post(
        "/hotspot-candidates", headers=field_headers,
        json={"source_report_id": report_id, "creation_reason": "Dismissed reports are ineligible."},
    ).status_code == 422


def test_explicit_permissions_separate_proposal_from_operational_decision(client, field_headers, admin_headers):
    candidate = _create_verified_candidate(client, field_headers)
    decision_url = f"/hotspot-candidates/{candidate['candidate_id']}/decision"

    assert client.post(
        decision_url, headers=field_headers,
        json={"status": "accepted", "review_reason": "Field worker cannot accept.",
              "expected_status": "pending_operational_review"},
    ).status_code == 403

    accepted = client.post(
        decision_url, headers=admin_headers,
        json={"status": "accepted", "review_reason": "Admin authorizes operational follow-up.",
              "expected_status": "pending_operational_review"},
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"
    assert accepted.json()["reviewed_by"] == "staff_admin_001"


def test_candidate_transitions_are_constrained_audited_and_reopenable(client, field_headers, admin_headers):
    candidate = _create_verified_candidate(client, field_headers)
    candidate_id = candidate["candidate_id"]
    decision_url = f"/hotspot-candidates/{candidate_id}/decision"

    assert client.post(
        decision_url, headers=admin_headers,
        json={"status": "closed", "review_reason": "Cannot close pending review.",
              "expected_status": "pending_operational_review"},
    ).status_code == 422

    rejected = client.post(
        decision_url, headers=admin_headers,
        json={"status": "rejected", "review_reason": "Operational evidence insufficient.",
              "expected_status": "pending_operational_review"},
    )
    assert rejected.status_code == 200
    reopened = client.post(
        decision_url, headers=admin_headers,
        json={"status": "pending_operational_review", "review_reason": "New staff review requested.",
              "expected_status": "rejected"},
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == operations.PENDING_OPERATIONAL_REVIEW

    events = client.get(f"/hotspot-candidates/{candidate_id}/events", headers=admin_headers)
    assert events.status_code == 200
    assert [event["event_type"] for event in events.json()["events"]] == [
        "candidate_created", "candidate_rejected", "candidate_reopened"
    ]
    assert events.json()["events"][-1]["reason"] == "New staff review requested."


def test_stale_candidate_decision_is_rejected_without_mutation(client, field_headers, admin_headers):
    candidate = _create_verified_candidate(client, field_headers)
    decision_url = f"/hotspot-candidates/{candidate['candidate_id']}/decision"

    rejected = client.post(
        decision_url,
        headers=admin_headers,
        json={"status": "rejected", "review_reason": "Initial review rejected it.",
              "expected_status": "pending_operational_review"},
    )
    assert rejected.status_code == 200
    reopened = client.post(
        decision_url,
        headers=admin_headers,
        json={"status": "pending_operational_review", "review_reason": "Fresh evidence arrived.",
              "expected_status": "rejected"},
    )
    assert reopened.status_code == 200

    stale = client.post(
        decision_url,
        headers=admin_headers,
        json={"status": "accepted", "review_reason": "Decision from stale rejected view.",
              "expected_status": "rejected"},
    )

    assert stale.status_code == 409
    assert "reload" in stale.json()["detail"].lower()
    stored = client.get(
        f"/hotspot-candidates/{candidate['candidate_id']}", headers=admin_headers
    ).json()
    assert stored["status"] == "pending_operational_review"
    events = client.get(
        f"/hotspot-candidates/{candidate['candidate_id']}/events", headers=admin_headers
    ).json()["events"]
    assert [event["event_type"] for event in events] == [
        "candidate_created", "candidate_rejected", "candidate_reopened"
    ]


def test_source_report_rechecked_before_candidate_decision(client, field_headers, admin_headers):
    candidate = _create_verified_candidate(client, field_headers)
    report_id = candidate["source_report_id"]
    candidate_id = candidate["candidate_id"]
    assert client.patch(
        f"/reports/{report_id}", headers=field_headers,
        json={"status": "dismissed", "admin_notes": "Later inspection dismissed source."},
    ).status_code == 200

    blocked = client.post(
        f"/hotspot-candidates/{candidate_id}/decision", headers=admin_headers,
        json={"status": "accepted", "review_reason": "Must recheck source.",
              "expected_status": "pending_operational_review"},
    )
    assert blocked.status_code == 409

    detail = client.get(f"/hotspot-candidates/{candidate_id}", headers=admin_headers)
    assert detail.status_code == 200
    assert detail.json()["current_source_report_status"] == "dismissed"


def test_candidate_source_access_is_rechecked_for_every_candidate_request(client, field_headers, monkeypatch):
    candidate = _create_verified_candidate(client, field_headers)
    reduced_permissions = set(auth.ROLE_PERMISSIONS[Role.FIELD_WORKER])
    reduced_permissions.remove(Permission.VIEW_REPORTS)
    monkeypatch.setitem(auth.ROLE_PERMISSIONS, Role.FIELD_WORKER, reduced_permissions)

    response = client.get(f"/hotspot-candidates/{candidate['candidate_id']}", headers=field_headers)
    assert response.status_code == 403
    assert "Source report access" in response.json()["detail"]


def test_candidate_id_guessing_does_not_bypass_authorization(client, field_headers):
    _create_verified_candidate(client, field_headers)
    guessed_id = "cand_00000000000000000000000000000000"
    assert client.get(f"/hotspot-candidates/{guessed_id}").status_code == 401
    assert client.post(
        f"/hotspot-candidates/{guessed_id}/decision",
        json={"status": "accepted", "review_reason": "guess",
              "expected_status": "pending_operational_review"},
    ).status_code == 401


def test_operations_database_is_separate_and_candidate_survives_reinitialization(client, field_headers):
    candidate = _create_verified_candidate(client, field_headers)
    assert operations.OPERATIONS_DB_PATH.exists()
    with sqlite3.connect(operations.OPERATIONS_DB_PATH) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        persisted_source = conn.execute(
            "SELECT source_report_id FROM hotspot_candidates WHERE candidate_id = ?", (candidate["candidate_id"],)
        ).fetchone()[0]
    assert {"hotspot_candidates", "candidate_events"}.issubset(tables)
    assert persisted_source == candidate["source_report_id"]
    operations.init_operations_db()
    assert operations.get_candidate(candidate["candidate_id"])["source_report_id"] == candidate["source_report_id"]


def test_candidate_operations_do_not_modify_reports_or_synthetic_hotspots(client, field_headers):
    report_id = _submit_report(client, photo=True)
    _verify_report(client, report_id, field_headers)
    reports_before = hashlib.sha256(reports.REPORTS_DB_PATH.read_bytes()).hexdigest()
    hotspots_db = PROJECT_ROOT / "data" / "structured" / "hotspots.db"
    hotspots_before = hashlib.sha256(hotspots_db.read_bytes()).hexdigest()

    created = client.post(
        "/hotspot-candidates", headers=field_headers,
        json={"source_report_id": report_id, "creation_reason": "Separate operational record."},
    )
    assert created.status_code == 201
    assert hashlib.sha256(reports.REPORTS_DB_PATH.read_bytes()).hexdigest() == reports_before
    assert hashlib.sha256(hotspots_db.read_bytes()).hexdigest() == hotspots_before


def test_public_hotspot_api_and_public_gis_do_not_expose_candidates(client, field_headers):
    candidate = _create_verified_candidate(client, field_headers)
    hotspots = client.get("/hotspots")
    assert hotspots.status_code == 200
    assert hotspots.json()["source"] == "synthetic_demo_surveillance_database"
    assert candidate["candidate_id"] not in hotspots.text
    assert "hotspot-candidates" not in (PROJECT_ROOT / "static" / "map.html").read_text(encoding="utf-8")


def test_duplicate_candidate_for_same_report_is_rejected_without_cross_report_deduplication(client, field_headers):
    candidate = _create_verified_candidate(client, field_headers)
    duplicate = client.post(
        "/hotspot-candidates", headers=field_headers,
        json={"source_report_id": candidate["source_report_id"], "creation_reason": "Duplicate request."},
    )
    assert duplicate.status_code == 409
