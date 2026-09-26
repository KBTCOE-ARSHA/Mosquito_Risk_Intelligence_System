"""Authoritative operational-hotspot GIS boundary regressions."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from src import api, auth, operations, reports
from src.auth import Role


ADMIN = {"Authorization": "Bearer admin-gis-token"}
FIELD = {"Authorization": "Bearer field-gis-token"}


@pytest.fixture(autouse=True)
def isolated_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(operations, "OPERATIONS_DB_PATH", tmp_path / "operations.db")
    reports.init_reports_db()
    operations.init_operations_db()
    auth.create_staff_user(
        staff_id="gis_admin",
        name="GIS Admin",
        role=Role.ADMIN,
        token="admin-gis-token",
        scope_zones=None,
    )
    auth.create_staff_user(
        staff_id="gis_field_west",
        name="West Field Worker",
        role=Role.FIELD_WORKER,
        token="field-gis-token",
        scope_zones={"West"},
    )


@pytest.fixture
def client():
    with TestClient(api.app) as test_client:
        yield test_client


def _candidate(
    *,
    zone: str = "West",
    latitude: float | None = 19.9975,
    longitude: float | None = 73.7898,
    status: str = "pending_operational_review",
) -> tuple[str, str]:
    report = reports.save_report(
        user_query="Protected report narrative must never reach public GIS",
        latitude=latitude,
        longitude=longitude,
        location_accuracy=12.5 if latitude is not None and longitude is not None else None,
        detected_zone=zone,
    )
    report_id = report["report_id"]
    reports.update_report_status(
        report_id,
        "verified",
        admin_notes="Protected field verification notes",
        verified_by="gis_field_west",
        actor_type="human",
    )
    candidate = operations.create_candidate(
        report_id,
        "Protected candidate creation reason",
        created_by="gis_field_west",
    )
    candidate_id = candidate["candidate_id"]
    if status != operations.PENDING_OPERATIONAL_REVIEW:
        operations.decide_candidate(
            candidate_id,
            status,
            "Accepted only after human operational review"
            if status == operations.ACCEPTED
            else "Rejected by human reviewer",
            reviewed_by="gis_admin",
            actor_type="human",
            expected_status=operations.PENDING_OPERATIONAL_REVIEW,
        )
    return report_id, candidate_id


def _promote(candidate_id: str) -> dict:
    return operations.promote_candidate(
        candidate_id,
        "Explicit human promotion reason",
        promoted_by="gis_admin",
        actor_type="human",
    )


def test_only_promoted_operational_hotspot_appears_in_staff_gis(client):
    report_id, promoted_candidate = _candidate(status=operations.ACCEPTED)
    promoted = _promote(promoted_candidate)
    _report2, accepted_only = _candidate(status=operations.ACCEPTED)
    _report3, pending = _candidate(status=operations.PENDING_OPERATIONAL_REVIEW)
    _report4, rejected = _candidate(status=operations.REJECTED)
    pending_report = reports.save_report(user_query="Pending report only")
    rejected_report = reports.save_report(user_query="Rejected report only")
    reports.update_report_status(
        rejected_report["report_id"],
        "rejected",
        admin_notes="Rejected without promotion",
        verified_by="gis_admin",
        actor_type="human",
    )

    response = client.get("/operational/hotspots/gis", headers=ADMIN)

    assert response.status_code == 200
    payload = response.json()
    assert payload["source"] == "operational_hotspots"
    ids = {item["candidate_id"] for item in payload["hotspots"]}
    assert ids == {promoted_candidate}
    assert accepted_only not in ids and pending not in ids and rejected not in ids
    assert payload["hotspots"][0]["operational_hotspot_id"] == promoted["hotspot_id"]
    assert payload["hotspots"][0]["source_report_id"] == report_id
    assert pending_report["report_id"] not in response.text
    assert rejected_report["report_id"] not in response.text


def test_staff_gis_preserves_promotion_provenance(client):
    report_id, candidate_id = _candidate(status=operations.ACCEPTED)
    promoted = _promote(candidate_id)

    item = client.get("/operational/hotspots/gis", headers=ADMIN).json()["hotspots"][0]

    assert item["operational_hotspot_id"] == promoted["hotspot_id"]
    assert item["candidate_id"] == candidate_id
    assert item["source_report_id"] == report_id
    assert item["status"] == "promoted"
    assert item["promotion_reason"] == "Explicit human promotion reason"
    assert item["candidate_decision_reason"] == "Accepted only after human operational review"
    assert item["promoted_by"] == "gis_admin"
    assert item["promoted_at"]
    assert item["source"] == "operational_hotspots"
    assert item["source_type"] == "authoritative_nmc"
    assert item["verification_status"] == "authoritative"
    assert item["data_classification"] == "authoritative"


def test_valid_wgs84_is_plottable_and_missing_or_invalid_pairs_are_not(client):
    _report1, valid_candidate = _candidate(
        latitude=20.0051, longitude=73.7812, status=operations.ACCEPTED
    )
    valid = _promote(valid_candidate)
    _report2, missing_candidate = _candidate(
        latitude=None, longitude=None, status=operations.ACCEPTED
    )
    missing = _promote(missing_candidate)
    _report3, invalid_candidate = _candidate(
        latitude=20.01, longitude=73.79, status=operations.ACCEPTED
    )
    invalid = _promote(invalid_candidate)
    _report4, nonfinite_candidate = _candidate(
        latitude=20.02, longitude=73.80, status=operations.ACCEPTED
    )
    nonfinite = _promote(nonfinite_candidate)
    with sqlite3.connect(operations.OPERATIONS_DB_PATH) as conn:
        conn.execute(
            "UPDATE operational_hotspots SET latitude = ?, longitude = ? WHERE hotspot_id = ?",
            (95.0, 73.79, invalid["hotspot_id"]),
        )
        conn.execute(
            "UPDATE operational_hotspots SET longitude = ? WHERE hotspot_id = ?",
            (float("inf"), nonfinite["hotspot_id"]),
        )

    payload = client.get("/operational/hotspots/gis", headers=ADMIN).json()
    by_id = {item["operational_hotspot_id"]: item for item in payload["hotspots"]}

    assert by_id[valid["hotspot_id"]]["latitude"] == pytest.approx(20.0051)
    assert by_id[valid["hotspot_id"]]["longitude"] == pytest.approx(73.7812)
    assert by_id[valid["hotspot_id"]]["has_coordinates"] is True
    for hotspot_id in (
        missing["hotspot_id"],
        invalid["hotspot_id"],
        nonfinite["hotspot_id"],
    ):
        assert by_id[hotspot_id]["has_coordinates"] is False
        assert by_id[hotspot_id]["latitude"] is None
        assert by_id[hotspot_id]["longitude"] is None
    assert payload["mapped_count"] == 1
    assert payload["unmapped_count"] == 3


def test_promotion_does_not_automatically_publish_hotspot_or_coordinates(client):
    report_id, candidate_id = _candidate(status=operations.ACCEPTED)
    promoted = _promote(candidate_id)

    staff = client.get("/operational/hotspots/gis", headers=ADMIN)
    assert staff.status_code == 200
    assert staff.json()["hotspots"][0]["operational_hotspot_id"] == promoted["hotspot_id"]

    response = client.get("/public/operational-hotspots/gis")

    assert response.status_code == 200
    payload = response.json()
    assert payload["hotspots"] == []
    assert payload["count"] == payload["mapped_count"] == payload["unmapped_count"] == 0
    assert payload["publication_status"] == "not_configured"
    assert "separate explicit publication decision" in payload["detail"]
    body = response.text
    for protected in (
        promoted["hotspot_id"],
        report_id,
        candidate_id,
        "19.9975",
        "73.7898",
        "gis_admin",
        "Explicit human promotion reason",
        "Protected report narrative",
        "Protected field verification notes",
        "Protected candidate creation reason",
    ):
        assert protected not in body


@pytest.mark.parametrize(
    "headers, expected",
    [
        ({}, 401),
        ({"X-User-Role": "admin", "X-User-Id": "spoofed"}, 401),
        ({"Authorization": "Bearer invalid"}, 403),
    ],
)
def test_anonymous_community_and_spoofed_callers_cannot_access_staff_gis(
    client, headers, expected
):
    assert client.get("/operational/hotspots/gis", headers=headers).status_code == expected


def test_staff_gis_is_fresh_and_has_no_duplicate_map_records(client):
    _report_id, candidate_id = _candidate(status=operations.ACCEPTED)
    before = client.get("/operational/hotspots/gis", headers=ADMIN).json()
    assert before["hotspots"] == []

    promoted = _promote(candidate_id)
    after = client.get("/operational/hotspots/gis", headers=ADMIN).json()

    ids = [item["operational_hotspot_id"] for item in after["hotspots"]]
    assert ids == [promoted["hotspot_id"]]
    assert len(ids) == len(set(ids))


def test_scoped_staff_sees_only_authorized_operational_hotspots(client):
    _report1, west_candidate = _candidate(zone="West", status=operations.ACCEPTED)
    west = _promote(west_candidate)
    _report2, east_candidate = _candidate(zone="East", status=operations.ACCEPTED)
    _promote(east_candidate)

    response = client.get("/operational/hotspots/gis", headers=FIELD)

    assert response.status_code == 200
    assert [item["operational_hotspot_id"] for item in response.json()["hotspots"]] == [
        west["hotspot_id"]
    ]
