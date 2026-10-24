"""Operational GIS and spatial-boundary test suite.

Validates:
1. Server-side RBAC and authentication on the operational hotspot GIS.
2. Promotion-time coordinate snapshots from authoritative operational_hotspots.
3. Server-side jurisdiction scope enforcement (field worker zone scoping).
4. Unmapped hotspot handling (NULL coordinates preserved, not invented or dropped).
5. Independence from later source-report workflow state.
6. Public GIS field allowlisting and synthetic demo-map isolation.
7. Non-leakage of citizen PII, user queries, and credentials.
8. Candidate-store isolation.
"""

from __future__ import annotations

import hashlib
import io
import json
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
from src.auth import Role, create_staff_user
from src.vision import VisionAssessmentResult


def _image_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), color="blue").save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture(autouse=True)
def isolated_gis_runtime(tmp_path, monkeypatch):
    db_path = tmp_path / "reports.db"
    uploads_path = tmp_path / "uploads"
    ops_db_path = tmp_path / "operations.db"
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", db_path)
    monkeypatch.setattr(reports, "UPLOADS_DIR", uploads_path)
    monkeypatch.setattr(operations, "OPERATIONS_DB_PATH", ops_db_path)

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
    operations.init_operations_db()

    # Staff users with diverse scopes
    auth.create_staff_user(
        staff_id="staff_admin_001",
        name="Global Admin User",
        role=Role.ADMIN,
        token="token-admin-global",
        scope_zones=None,  # Unrestricted
    )
    auth.create_staff_user(
        staff_id="staff_fw_west",
        name="West Zone Field Worker",
        role=Role.FIELD_WORKER,
        token="token-fw-west",
        scope_zones={"West", "Central"},
    )
    auth.create_staff_user(
        staff_id="staff_fw_east",
        name="East Zone Field Worker",
        role=Role.FIELD_WORKER,
        token="token-fw-east",
        scope_zones={"East"},
    )


@pytest.fixture
def client():
    with TestClient(api.app) as test_client:
        yield test_client


def _submit_and_verify_report(
    client: TestClient,
    *,
    zone: str | None,
    lat: float | None = 19.9975,
    lon: float | None = 73.7898,
    accuracy: float | None = 15.0,
    notes: str = "Larvae in puddle",
) -> str:
    r = reports.save_report(
        user_query=notes,
        image_bytes=_image_bytes(),
        image_extension=".jpg",
        latitude=lat,
        longitude=lon,
        location_accuracy=accuracy,
        detected_zone=zone,
    )
    report_id = r["report_id"]
    reports.update_report_status(report_id, "verified", admin_notes="Verified in field.", verified_by="staff_admin_001", actor_type="human")
    return report_id


def _create_candidate(source_report_id: str, reason: str = "Operational follow-up", created_by: str = "staff_admin_001") -> dict:
    return operations.create_candidate(source_report_id, reason, created_by=created_by)


def _accept_and_promote(candidate_id: str) -> dict:
    operations.decide_candidate(
        candidate_id,
        operations.ACCEPTED,
        "Accepted after operational review.",
        reviewed_by="staff_admin_001",
        actor_type="human",
        expected_status=operations.PENDING_OPERATIONAL_REVIEW,
    )
    return operations.promote_candidate(
        candidate_id,
        "Explicitly promoted for operational GIS.",
        promoted_by="staff_admin_001",
        actor_type="human",
    )


# ── 1. Authentication & RBAC Authorization ────────────────────────────────────

def test_unauthenticated_gis_request_rejected(client):
    resp = client.get("/operational/hotspot-candidates/gis")
    assert resp.status_code == 401
    assert "Staff authorization is required" in resp.json()["detail"]


def test_invalid_token_gis_request_rejected(client):
    resp = client.get("/operational/hotspot-candidates/gis", headers={"Authorization": "Bearer invalid-token"})
    # Invalid supplied credentials are an authentication failure (401); 403 is
    # reserved for an authenticated caller lacking permission (see PARENT_AUTH_INTEGRATION_CONTRACT).
    assert resp.status_code == 401


def test_authorized_staff_can_access_gis_endpoint(client):
    headers = {"Authorization": "Bearer token-admin-global"}
    resp = client.get("/operational/hotspot-candidates/gis", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["source"] == "operational_hotspots"
    assert "hotspots" in data


# ── 2. Persisted Promotion Coordinate Snapshot ────────────────────────────────

def test_dynamic_coordinate_join_resolves_wgs84_and_accuracy(client):
    r_id = _submit_and_verify_report(client, zone="West", lat=20.0051, lon=73.7812, accuracy=12.5)
    cand = _create_candidate(r_id, reason="Proximity to storm drain")
    promoted = _accept_and_promote(cand["candidate_id"])

    headers = {"Authorization": "Bearer token-admin-global"}
    resp = client.get("/operational/hotspot-candidates/gis", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] >= 1

    hotspot_gis = next((h for h in data["hotspots"] if h["candidate_id"] == cand["candidate_id"]), None)
    assert hotspot_gis is not None
    assert hotspot_gis["operational_hotspot_id"] == promoted["hotspot_id"]
    assert hotspot_gis["source_report_id"] == r_id
    assert hotspot_gis["status"] == "promoted"
    assert hotspot_gis["detected_zone"] == "West"
    assert hotspot_gis["latitude"] == 20.0051
    assert hotspot_gis["longitude"] == 73.7812
    assert hotspot_gis["location_accuracy"] == 12.5
    assert hotspot_gis["has_coordinates"] is True


# ── 3. Unmapped Operational Hotspots ──────────────────────────────────────────

def test_unmapped_candidate_preserved_with_has_coordinates_false(client):
    r_unmapped = _submit_and_verify_report(client, zone="West", lat=None, lon=None, accuracy=None, notes="No GPS report")
    cand = _create_candidate(r_unmapped, reason="Unmapped candidate test")
    _accept_and_promote(cand["candidate_id"])

    headers = {"Authorization": "Bearer token-admin-global"}
    resp = client.get("/operational/hotspot-candidates/gis", headers=headers)
    assert resp.status_code == 200
    data = resp.json()

    hotspot_gis = next((h for h in data["hotspots"] if h["candidate_id"] == cand["candidate_id"]), None)
    assert hotspot_gis is not None
    assert hotspot_gis["has_coordinates"] is False
    assert hotspot_gis["latitude"] is None
    assert hotspot_gis["longitude"] is None
    assert hotspot_gis["location_accuracy"] is None
    assert data["unmapped_count"] >= 1


# ── 4. Server-Side Scope Authorization ────────────────────────────────────────

def test_scoped_field_worker_only_receives_in_scope_candidates(client):
    r_west = _submit_and_verify_report(client, zone="West", lat=20.01, lon=73.78, notes="West zone report")
    r_east = _submit_and_verify_report(client, zone="East", lat=20.02, lon=73.82, notes="East zone report")
    r_none = _submit_and_verify_report(client, zone=None, lat=20.00, lon=73.79, notes="Unassigned report")

    cand_west = _create_candidate(r_west, reason="West cand")
    cand_east = _create_candidate(r_east, reason="East cand")
    cand_none = _create_candidate(r_none, reason="Unassigned cand")
    _accept_and_promote(cand_west["candidate_id"])
    _accept_and_promote(cand_east["candidate_id"])
    _accept_and_promote(cand_none["candidate_id"])

    # West field worker (scoped to West, Central)
    west_headers = {"Authorization": "Bearer token-fw-west"}
    resp_west = client.get("/operational/hotspot-candidates/gis", headers=west_headers)
    assert resp_west.status_code == 200
    west_cand_ids = [c["candidate_id"] for c in resp_west.json()["hotspots"]]
    assert cand_west["candidate_id"] in west_cand_ids
    assert cand_none["candidate_id"] not in west_cand_ids
    assert cand_east["candidate_id"] not in west_cand_ids

    # East field worker (scoped to East)
    east_headers = {"Authorization": "Bearer token-fw-east"}
    resp_east = client.get("/operational/hotspot-candidates/gis", headers=east_headers)
    assert resp_east.status_code == 200
    east_cand_ids = [c["candidate_id"] for c in resp_east.json()["hotspots"]]
    assert cand_east["candidate_id"] in east_cand_ids
    assert cand_none["candidate_id"] not in east_cand_ids
    assert cand_west["candidate_id"] not in east_cand_ids


# ── 5. Authoritative Snapshot Independence ────────────────────────────────────

def test_promoted_hotspot_remains_authoritative_after_source_workflow_changes(client):
    r_id = _submit_and_verify_report(client, zone="West", lat=20.01, lon=73.78)
    cand = _create_candidate(r_id, reason="Cand before source dismissal")
    promoted = _accept_and_promote(cand["candidate_id"])

    # Dismiss the source report in reports.db
    reports.update_report_status(r_id, "dismissed", admin_notes="False alarm after re-inspection", verified_by="staff_admin_001", actor_type="human")

    headers = {"Authorization": "Bearer token-admin-global"}
    resp = client.get("/operational/hotspot-candidates/gis", headers=headers)
    assert resp.status_code == 200
    hotspot_gis = next(
        h for h in resp.json()["hotspots"]
        if h["operational_hotspot_id"] == promoted["hotspot_id"]
    )
    assert hotspot_gis["status"] == "promoted"
    assert "current_source_report_status" not in hotspot_gis


# ── 6. Public Boundary & PII Isolation ────────────────────────────────────────

def test_public_hotspots_api_and_map_isolated_from_candidate_gis(client):
    r_id = _submit_and_verify_report(client, zone="West", lat=20.01, lon=73.78, notes="Confidential citizen query text")
    cand = _create_candidate(r_id, reason="Operational reason")

    # Public hotspots endpoint
    pub_resp = client.get("/hotspots")
    assert pub_resp.status_code == 200
    assert pub_resp.json()["source"] == "synthetic_demo_surveillance_database"
    assert cand["candidate_id"] not in pub_resp.text
    assert r_id not in pub_resp.text

    # An unpromoted candidate is not an official operational hotspot.
    gis_resp = client.get("/operational/hotspot-candidates/gis", headers={"Authorization": "Bearer token-admin-global"})
    assert gis_resp.status_code == 200
    assert "Confidential citizen query text" not in gis_resp.text
    assert gis_resp.json()["hotspots"] == []

    _accept_and_promote(cand["candidate_id"])
    staff_item = client.get(
        "/operational/hotspots/gis",
        headers={"Authorization": "Bearer token-admin-global"},
    ).json()["hotspots"][0]
    assert "user_query" not in staff_item
    assert "image_url" not in staff_item
    assert "image_filename" not in staff_item

    public = client.get("/public/operational-hotspots/gis")
    assert public.status_code == 200
    assert public.json()["hotspots"] == []
    assert public.json()["publication_status"] == "not_configured"
    assert cand["candidate_id"] not in public.text
    assert r_id not in public.text


# ── 7. Candidate Table Does Not Duplicate Coordinates ─────────────────────────

def test_operations_db_schema_does_not_contain_coordinates(client):
    r_id = _submit_and_verify_report(client, zone="West", lat=20.01, lon=73.78)
    cand = _create_candidate(r_id, reason="Testing coordinates isolation")

    # Verify columns of operations.db
    with sqlite3.connect(operations.OPERATIONS_DB_PATH) as conn:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(hotspot_candidates)")}
        assert "latitude" not in cols
        assert "longitude" not in cols
        assert "location_accuracy" not in cols

        # Check raw stored row
        row = conn.execute("SELECT * FROM hotspot_candidates WHERE candidate_id = ?", (cand["candidate_id"],)).fetchone()
        assert row is not None

    # Call GIS endpoint
    headers = {"Authorization": "Bearer token-admin-global"}
    client.get("/operational/hotspot-candidates/gis", headers=headers)

    # Re-verify operations.db schema remains unchanged
    with sqlite3.connect(operations.OPERATIONS_DB_PATH) as conn:
        cols_after = {row[1] for row in conn.execute("PRAGMA table_info(hotspot_candidates)")}
        assert cols_after == cols
