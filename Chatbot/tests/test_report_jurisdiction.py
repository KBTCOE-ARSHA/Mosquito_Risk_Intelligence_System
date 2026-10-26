"""Citizen-report jurisdiction assignment and scoped-visibility regressions."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from src import api, auth, operations, reports
from src.auth import Role


ADMIN = {"Authorization": "Bearer jurisdiction-admin"}
SCOPED_ADMIN = {"Authorization": "Bearer jurisdiction-scoped-admin"}
WEST = {"Authorization": "Bearer jurisdiction-west"}
EAST = {"Authorization": "Bearer jurisdiction-east"}


@pytest.fixture(autouse=True)
def isolated_jurisdiction_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(operations, "OPERATIONS_DB_PATH", tmp_path / "operations.db")
    reports.init_reports_db()
    operations.init_operations_db()
    auth.create_staff_user(
        "staff_dispatcher", "Jurisdiction Dispatcher", Role.ADMIN,
        "jurisdiction-admin",
    )
    auth.create_staff_user(
        "staff_scoped_dispatcher", "Scoped Jurisdiction Dispatcher", Role.ADMIN,
        "jurisdiction-scoped-admin", scope_zones={"Central"},
    )
    auth.create_staff_user(
        "staff_west", "West Field Worker", Role.FIELD_WORKER,
        "jurisdiction-west", scope_zones={"West"},
    )
    auth.create_staff_user(
        "staff_east", "East Field Worker", Role.FIELD_WORKER,
        "jurisdiction-east", scope_zones={"East"},
    )


@pytest.fixture
def client():
    with TestClient(api.app) as test_client:
        yield test_client


def _submit_public_report(client: TestClient) -> str:
    response = client.post(
        "/reports",
        data={
            "user_query": "Standing water beside a residential building",
            "latitude": "19.9975",
            "longitude": "73.7898",
            "location_accuracy": "9.5",
        },
    )
    assert response.status_code == 200
    return response.json()["report_id"]


def _report_ids(client: TestClient, headers: dict[str, str]) -> set[str]:
    response = client.get("/reports", headers=headers)
    assert response.status_code == 200
    return {report["report_id"] for report in response.json()["reports"]}


def test_public_report_starts_unassigned_then_human_assignment_enables_only_correct_scope(client):
    report_id = _submit_public_report(client)

    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        stored = dict(conn.execute(
            "SELECT detected_zone, zone_source, assigned_at, assigned_by "
            "FROM citizen_reports WHERE report_id = ?", (report_id,),
        ).fetchone())
    assert stored == {
        "detected_zone": None,
        "zone_source": None,
        "assigned_at": None,
        "assigned_by": None,
    }

    assert report_id in _report_ids(client, ADMIN)
    assert report_id in _report_ids(client, SCOPED_ADMIN)
    assert report_id not in _report_ids(client, WEST)
    assert report_id not in _report_ids(client, EAST)
    admin_listing = client.get("/reports", headers=ADMIN).json()
    assert admin_listing["assignable_jurisdictions"] == ["Central", "East", "West"]

    assigned = client.patch(
        f"/reports/{report_id}/jurisdiction",
        headers=ADMIN,
        json={"zone": "West", "expected_zone": None},
    )
    assert assigned.status_code == 200
    payload = assigned.json()
    assert payload["detected_zone"] == "West"
    assert payload["zone_source"] == "human_assigned"
    assert payload["assigned_by"] == "staff_dispatcher"
    assert payload["assigned_at"]

    assert report_id in _report_ids(client, WEST)
    assert report_id not in _report_ids(client, EAST)

    events = client.get(f"/reports/{report_id}/events", headers=WEST)
    assert events.status_code == 200
    assignment_event = events.json()["events"][-1]
    assert assignment_event["event_type"] == "jurisdiction_assigned"
    assert assignment_event["actor_type"] == "staff"
    assert assignment_event["actor_id"] == "staff_dispatcher"
    assert assignment_event["reason"] == "Jurisdiction assigned to West"


@pytest.mark.parametrize("headers, expected_status", [({}, 401), (WEST, 403)])
def test_unauthorized_or_non_manager_cannot_assign_jurisdiction(client, headers, expected_status):
    report_id = _submit_public_report(client)
    response = client.patch(
        f"/reports/{report_id}/jurisdiction",
        headers=headers,
        json={"zone": "West", "expected_zone": None},
    )
    assert response.status_code == expected_status
    assert reports.get_report_scope_data(report_id)["detected_zone"] is None


def test_invalid_and_stale_jurisdiction_assignments_fail_without_overwrite(client):
    report_id = _submit_public_report(client)

    invalid = client.patch(
        f"/reports/{report_id}/jurisdiction",
        headers=ADMIN,
        json={"zone": "Imaginary Zone", "expected_zone": None},
    )
    assert invalid.status_code == 422
    assert reports.get_report_scope_data(report_id)["detected_zone"] is None

    first = client.patch(
        f"/reports/{report_id}/jurisdiction",
        headers=ADMIN,
        json={"zone": "West", "expected_zone": None},
    )
    assert first.status_code == 200
    stale = client.patch(
        f"/reports/{report_id}/jurisdiction",
        headers=ADMIN,
        json={"zone": "East", "expected_zone": None},
    )
    assert stale.status_code == 409
    assert "reload" in stale.json()["detail"].lower()
    assert reports.get_report_scope_data(report_id)["detected_zone"] == "West"


def test_existing_report_review_flow_remains_available_after_assignment(client):
    report_id = _submit_public_report(client)
    assert client.patch(
        f"/reports/{report_id}/jurisdiction",
        headers=ADMIN,
        json={"zone": "West", "expected_zone": None},
    ).status_code == 200

    reviewed = client.patch(
        f"/reports/{report_id}",
        headers=WEST,
        json={
            "status": "verified",
            "admin_notes": "West officer inspected the assigned report.",
            "expected_status": "pending_verification",
        },
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "verified"
    assert reviewed.json()["reviewed_by"] == "staff_west"
