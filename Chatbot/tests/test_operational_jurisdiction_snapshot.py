"""Promotion-time jurisdiction, legacy migration, and independent hotspot scope."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from src import api, auth, operations, reports
from src.auth import Role


def headers(identity):
    return {"Authorization": f"Bearer snapshot-{identity}"}


@pytest.fixture(autouse=True)
def isolated_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(operations, "OPERATIONS_DB_PATH", tmp_path / "operations.db")
    reports.init_reports_db()
    for identity, role, zones in (
        ("admin", Role.ADMIN, None),
        ("west", Role.FIELD_WORKER, {"West"}),
        ("east", Role.FIELD_WORKER, {"East"}),
        ("west-admin", Role.ADMIN, {"West"}),
        ("east-admin", Role.ADMIN, {"East"}),
    ):
        auth.create_staff_user(identity, identity, role, f"snapshot-{identity}", scope_zones=zones)


@pytest.fixture
def client():
    with TestClient(api.app) as client:
        yield client


def assign(report_id, zone, expected_zone=None):
    return reports.assign_report_jurisdiction(
        report_id, zone, assigned_by="admin", actor_type="human", expected_zone=expected_zone,
    )


def accepted_candidate(zone="West"):
    report = reports.save_report(latitude=19.9975, longitude=73.7898, location_accuracy=9)
    if zone is not None:
        report = assign(report["report_id"], zone)
    reports.update_report_status(
        report["report_id"], "verified", verified_by="admin", actor_type="human",
    )
    candidate = operations.create_candidate(
        report["report_id"], "Inspected site", created_by="west",
    )
    candidate = operations.decide_candidate(
        candidate["candidate_id"], operations.ACCEPTED, "Human acceptance",
        reviewed_by="admin", actor_type="human",
        expected_status=operations.PENDING_OPERATIONAL_REVIEW,
    )
    return report, candidate


def promote(client, candidate):
    response = client.post(
        f"/hotspot-candidates/{candidate['candidate_id']}/promote", headers=headers("admin"),
        json={"promotion_reason": "Explicit promotion", "expected_status": "accepted"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_promotion_snapshots_current_assignment_and_preserves_provenance(client):
    report, candidate = accepted_candidate("East")
    # Assignment after candidate acceptance is the authoritative promotion state.
    assigned = assign(report["report_id"], "West", "East")
    hotspot = promote(client, candidate)
    stored = operations.get_operational_hotspot_for_candidate(candidate["candidate_id"])
    assert stored == hotspot
    for field in ("detected_zone", "zone_source", "assigned_by", "assigned_at"):
        assert stored[field] == assigned[field]
    assert stored["detected_zone"] == "West"
    assert stored["zone_source"] == "human_assigned"
    assert stored["boundary_version"] is None
    assert stored["source_report_id"] == report["report_id"]
    assert stored["candidate_id"] == candidate["candidate_id"]
    assert stored["promoted_by"] == "admin"
    assert stored["promotion_reason"] == "Explicit promotion"
    assert stored["candidate_decision_reason"] == "Human acceptance"
    assert stored["latitude"] == 19.9975
    assert stored["longitude"] == 73.7898
    assert stored["data_classification"] == "authoritative"
    events = operations.list_candidate_events(candidate["candidate_id"])
    assert events[-1]["timestamp"] == stored["promoted_at"]
    assert events[-1]["actor_id"] == stored["promoted_by"]
    assert events[-1]["reason"] == stored["promotion_reason"]
    assert operations.get_candidate(candidate["candidate_id"])["status"] == "accepted"


@pytest.mark.parametrize("endpoint", ["/operational/hotspots/gis", "/operational/hotspot-candidates/gis"])
def test_reassignment_never_moves_hotspot_scope_or_zone_filter(client, endpoint):
    report, candidate = accepted_candidate()
    hotspot = promote(client, candidate)
    assign(report["report_id"], "East", "West")
    for identity in ("admin", "west", "west-admin"):
        response = client.get(endpoint, headers=headers(identity))
        assert response.status_code == 200
        item, = response.json()["hotspots"]
        assert item["operational_hotspot_id"] == hotspot["hotspot_id"]
        for field in ("detected_zone", "zone_source", "assigned_by", "assigned_at", "boundary_version"):
            assert item[field] == hotspot[field]
        assert item["has_coordinates"] is True
        assert client.get(endpoint + "?zone=East", headers=headers(identity)).json()["hotspots"] == []
        assert client.get(endpoint + "?zone=West", headers=headers(identity)).json()["count"] == 1
    for identity in ("east", "east-admin"):
        response = client.get(endpoint, headers=headers(identity))
        assert response.status_code == 200
        assert response.json()["hotspots"] == []
        assert hotspot["hotspot_id"] not in response.text
    assert operations.get_operational_hotspot_for_candidate(candidate["candidate_id"]) == hotspot
    assert client.get("/public/operational-hotspots/gis").json()["hotspots"] == []


def test_source_reassignment_cannot_expose_joined_hotspot_details(client):
    report, candidate = accepted_candidate()
    hotspot = promote(client, candidate)
    assign(report["report_id"], "East", "West")
    for identity in ("east", "east-admin"):
        for endpoint in ("/reports", "/hotspot-candidates", f"/hotspot-candidates/{candidate['candidate_id']}"):
            response = client.get(endpoint, headers=headers(identity))
            assert response.status_code == 200
            assert candidate["candidate_id"] in response.text
            assert hotspot["hotspot_id"] not in response.text
            assert hotspot["promotion_reason"] not in response.text
            assert "operational_hotspot_zone" not in response.text
        events = client.get(
            f"/hotspot-candidates/{candidate['candidate_id']}/events", headers=headers(identity),
        )
        assert events.status_code == 200
        assert "candidate_promoted" not in events.text
        assert hotspot["promotion_reason"] not in events.text
    # Full-scope staff still receive the complete protected workflow link.
    response = client.get("/reports", headers=headers("admin"))
    assert response.json()["reports"][0]["hotspot_candidate"]["operational_hotspot_id"] == hotspot["hotspot_id"]
    events = client.get(
        f"/hotspot-candidates/{candidate['candidate_id']}/events", headers=headers("admin"),
    )
    assert "candidate_promoted" in events.text


def test_gis_survives_missing_source_without_reading_report_state(client, monkeypatch):
    report, candidate = accepted_candidate()
    hotspot = promote(client, candidate)
    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        conn.execute("DELETE FROM citizen_reports WHERE report_id = ?", (report["report_id"],))

    def forbidden(*args, **kwargs):
        pytest.fail("GIS must not resolve report jurisdiction")

    monkeypatch.setattr(operations, "source_report_zone", forbidden)
    monkeypatch.setattr(operations, "get_source_report_gis_data", forbidden)
    response = client.get("/operational/hotspots/gis", headers=headers("west"))
    assert response.status_code == 200
    assert response.json()["hotspots"][0]["operational_hotspot_id"] == hotspot["hotspot_id"]


def test_unassigned_snapshot_stays_unknown_after_later_report_assignment(client):
    report, candidate = accepted_candidate(None)
    hotspot = promote(client, candidate)
    assign(report["report_id"], "West")
    for field in ("detected_zone", "zone_source", "assigned_at", "assigned_by", "boundary_version"):
        assert hotspot[field] is None
    for identity in ("west", "east", "west-admin", "east-admin"):
        assert client.get("/operational/hotspots/gis", headers=headers(identity)).json()["hotspots"] == []
    # Unrestricted staff can inspect unknowns; no jurisdiction is fabricated from GPS.
    item, = client.get("/operational/hotspots/gis", headers=headers("admin")).json()["hotspots"]
    assert item["detected_zone"] is None
    assert item["has_coordinates"] is True
    assert client.get("/public/operational-hotspots/gis").json()["hotspots"] == []


@pytest.mark.parametrize("partial_snapshot", [False, True])
def test_additive_migration_preserves_legacy_rows_constraints_and_existing_snapshot(
    client, tmp_path, monkeypatch, partial_snapshot,
):
    report, candidate = accepted_candidate()
    promoted = promote(client, candidate)
    # Restore the exact pre-snapshot hotspot schema in a separate legacy store.
    legacy = tmp_path / "legacy-operations.db"
    with sqlite3.connect(operations.OPERATIONS_DB_PATH) as original, sqlite3.connect(legacy) as conn:
        original.backup(conn)
        for field in ("detected_zone", "zone_source", "assigned_at", "assigned_by", "boundary_version"):
            if partial_snapshot and field in {"detected_zone", "zone_source"}:
                continue
            conn.execute(f"ALTER TABLE operational_hotspots DROP COLUMN {field}")
        conn.row_factory = sqlite3.Row
        before = dict(conn.execute("SELECT * FROM operational_hotspots").fetchone())
        candidates_before = conn.execute("SELECT * FROM hotspot_candidates").fetchall()
        events_before = conn.execute("SELECT * FROM candidate_events").fetchall()
    monkeypatch.setattr(operations, "OPERATIONS_DB_PATH", legacy)
    assign(report["report_id"], "East", "West")
    for _ in range(3):
        operations.init_operations_db()
    with sqlite3.connect(legacy) as conn:
        conn.row_factory = sqlite3.Row
        after = dict(conn.execute("SELECT * FROM operational_hotspots").fetchone())
        assert {key: after[key] for key in before} == before
        assert conn.execute("SELECT * FROM hotspot_candidates").fetchall() == candidates_before
        assert conn.execute("SELECT * FROM candidate_events").fetchall() == events_before
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert after["detected_zone"] == ("West" if partial_snapshot else None)
    assert after["zone_source"] == ("human_assigned" if partial_snapshot else None)
    assert after["boundary_version"] is None
    assert after["assigned_at"] is after["assigned_by"] is None
    assert len(operations.list_operational_hotspots()) == 1
    assert client.get("/operational/hotspots/gis", headers=headers("east")).json()["hotspots"] == []
    west_items = client.get("/operational/hotspots/gis", headers=headers("west")).json()["hotspots"]
    assert len(west_items) == int(partial_snapshot)
    duplicate = client.post(
        f"/hotspot-candidates/{candidate['candidate_id']}/promote", headers=headers("admin"),
        json={"promotion_reason": "Retry"},
    )
    assert duplicate.status_code == 409
    assert operations.get_operational_hotspot_for_candidate(candidate["candidate_id"])["hotspot_id"] == promoted["hotspot_id"]
    assert client.get("/public/operational-hotspots/gis").json()["hotspots"] == []
