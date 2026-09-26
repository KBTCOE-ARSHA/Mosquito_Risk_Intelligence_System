"""Explicit accepted-candidate -> authoritative operational-hotspot promotion."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import api, auth, operations, reports
from src.auth import Role

ADMIN = {"Authorization": "Bearer admin-token"}
FIELD = {"Authorization": "Bearer field-token"}


@pytest.fixture(autouse=True)
def isolated_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(operations, "OPERATIONS_DB_PATH", tmp_path / "operations.db")
    reports.init_reports_db()
    auth.create_staff_user(
        staff_id="staff_admin", name="Admin", role=Role.ADMIN,
        token="admin-token", scope_zones=None,
    )
    auth.create_staff_user(
        staff_id="staff_field", name="Field", role=Role.FIELD_WORKER,
        token="field-token", scope_zones=None,
    )


@pytest.fixture
def client():
    with TestClient(api.app) as test_client:
        yield test_client


def _candidate(client: TestClient, *, latitude="19.9975", longitude="73.7898") -> tuple[str, str]:
    data = {"user_query": "Standing water confirmed by field inspection"}
    if latitude is not None:
        data.update({"latitude": latitude, "longitude": longitude, "location_accuracy": "12.5"})
    report = client.post("/reports", data=data)
    assert report.status_code == 200
    report_id = report.json()["report_id"]
    verified = client.patch(
        f"/reports/{report_id}", headers=FIELD,
        json={"status": "verified", "admin_notes": "Inspected in person."},
    )
    assert verified.status_code == 200
    candidate = client.post(
        "/hotspot-candidates", headers=FIELD,
        json={"source_report_id": report_id, "creation_reason": "Verified breeding location."},
    )
    assert candidate.status_code == 201
    return report_id, candidate.json()["candidate_id"]


def _accept(client: TestClient, candidate_id: str) -> None:
    response = client.post(
        f"/hotspot-candidates/{candidate_id}/decision", headers=ADMIN,
        json={"status": "accepted", "review_reason": "Accepted after operational review.",
              "expected_status": "pending_operational_review"},
    )
    assert response.status_code == 200


def _promote(client: TestClient, candidate_id: str, headers=ADMIN, **body):
    payload = {"promotion_reason": "Officer explicitly establishes an operational hotspot."}
    payload.update(body)
    return client.post(f"/hotspot-candidates/{candidate_id}/promote", headers=headers, json=payload)


def _hotspot_count() -> int:
    operations.init_operations_db()
    with sqlite3.connect(operations.OPERATIONS_DB_PATH) as conn:
        return conn.execute("SELECT COUNT(*) FROM operational_hotspots").fetchone()[0]


def test_authorized_admin_explicitly_promotes_accepted_candidate(client):
    report_id, candidate_id = _candidate(client)
    _accept(client, candidate_id)

    response = _promote(client, candidate_id)

    assert response.status_code == 201
    hotspot = response.json()
    assert hotspot["hotspot_id"].startswith("ophs_")
    assert hotspot["candidate_id"] == candidate_id
    assert hotspot["source_report_id"] == report_id
    assert hotspot["decision"] == "promoted"
    assert hotspot["data_classification"] == "authoritative"
    assert _hotspot_count() == 1
    # Promotion creates a separate record; it does not rewrite the accepted candidate.
    assert operations.get_candidate(candidate_id)["status"] == operations.ACCEPTED


@pytest.mark.parametrize("headers, expected", [({}, 401), (FIELD, 403)])
def test_anonymous_and_unauthorized_staff_cannot_promote(client, headers, expected):
    _report_id, candidate_id = _candidate(client)
    _accept(client, candidate_id)

    assert _promote(client, candidate_id, headers=headers).status_code == expected
    assert _hotspot_count() == 0


@pytest.mark.parametrize("candidate_state", ["pending_operational_review", "rejected", "closed"])
def test_ineligible_candidate_states_cannot_create_hotspot(client, candidate_state):
    _report_id, candidate_id = _candidate(client)
    if candidate_state == "rejected":
        response = client.post(
            f"/hotspot-candidates/{candidate_id}/decision", headers=ADMIN,
            json={"status": "rejected", "review_reason": "Insufficient evidence.",
                  "expected_status": "pending_operational_review"},
        )
        assert response.status_code == 200
    elif candidate_state == "closed":
        _accept(client, candidate_id)
        response = client.post(
            f"/hotspot-candidates/{candidate_id}/decision", headers=ADMIN,
            json={"status": "closed", "review_reason": "Operational review closed.",
                  "expected_status": "accepted"},
        )
        assert response.status_code == 200

    assert _promote(client, candidate_id).status_code == 409
    assert _hotspot_count() == 0


def test_stale_expected_candidate_status_is_rejected(client):
    _report_id, candidate_id = _candidate(client)
    _accept(client, candidate_id)

    response = _promote(client, candidate_id, expected_status="pending_operational_review")

    assert response.status_code == 409
    assert "reload" in response.json()["detail"].lower()
    assert _hotspot_count() == 0


def test_duplicate_promotion_is_prevented(client):
    _report_id, candidate_id = _candidate(client)
    _accept(client, candidate_id)
    assert _promote(client, candidate_id).status_code == 201

    duplicate = _promote(client, candidate_id)

    assert duplicate.status_code == 409
    assert _hotspot_count() == 1


def test_promotion_persists_provenance_coordinates_and_audit_event(client):
    report_id, candidate_id = _candidate(client)
    _accept(client, candidate_id)

    response = _promote(client, candidate_id)
    assert response.status_code == 201
    promoted = response.json()

    stored = operations.get_operational_hotspot_for_candidate(candidate_id)
    assert stored is not None
    assert stored["candidate_id"] == candidate_id
    assert stored["source_report_id"] == report_id
    assert stored["promoted_by"] == "staff_admin"
    assert stored["promoted_at"]
    assert stored["promotion_reason"] == promoted["promotion_reason"]
    assert stored["candidate_decision_reason"] == "Accepted after operational review."
    assert stored["latitude"] == pytest.approx(19.9975)
    assert stored["longitude"] == pytest.approx(73.7898)

    events = operations.list_candidate_events(candidate_id)
    assert events[-1]["event_type"] == "candidate_promoted"
    assert events[-1]["actor_type"] == "staff"
    assert events[-1]["actor_id"] == "staff_admin"
    assert events[-1]["reason"] == promoted["promotion_reason"]
    assert events[-1]["previous_status"] == events[-1]["new_status"] == "accepted"


def test_candidate_acceptance_never_automatically_promotes(client):
    _report_id, candidate_id = _candidate(client)
    _accept(client, candidate_id)

    assert operations.get_candidate(candidate_id)["status"] == "accepted"
    assert operations.get_operational_hotspot_for_candidate(candidate_id) is None
    assert _hotspot_count() == 0


def test_source_report_is_revalidated_at_promotion_time(client):
    report_id, candidate_id = _candidate(client)
    _accept(client, candidate_id)
    changed = client.patch(
        f"/reports/{report_id}", headers=ADMIN,
        json={"status": "dismissed", "admin_notes": "Source invalidated after acceptance."},
    )
    assert changed.status_code == 200

    assert _promote(client, candidate_id).status_code == 409
    assert _hotspot_count() == 0


def test_unmapped_source_does_not_gain_invented_coordinates(client):
    _report_id, candidate_id = _candidate(client, latitude=None, longitude=None)
    _accept(client, candidate_id)

    response = _promote(client, candidate_id)

    assert response.status_code == 201
    assert response.json()["latitude"] is None
    assert response.json()["longitude"] is None
    assert response.json()["location_accuracy"] is None


def test_ai_or_system_actor_cannot_promote_in_process(client):
    _report_id, candidate_id = _candidate(client)
    _accept(client, candidate_id)

    with pytest.raises(operations.CandidateAuthorityError):
        operations.promote_candidate(
            candidate_id,
            "Automated promotion attempt.",
            promoted_by="ai_agent",
            actor_type="ai_agent",
        )
    assert _hotspot_count() == 0


def test_promoted_operational_hotspot_is_not_connected_to_public_hotspots(client):
    public_before = client.get("/hotspots").json()
    _report_id, candidate_id = _candidate(client)
    _accept(client, candidate_id)
    promoted = _promote(client, candidate_id)
    assert promoted.status_code == 201

    public_after = client.get("/hotspots").json()
    assert public_after == public_before
    assert promoted.json()["hotspot_id"] not in str(public_after)

    operational_public = client.get("/public/operational-hotspots/gis")
    assert operational_public.status_code == 200
    assert operational_public.json()["hotspots"] == []
    assert operational_public.json()["publication_status"] == "not_configured"
    assert promoted.json()["hotspot_id"] not in operational_public.text

