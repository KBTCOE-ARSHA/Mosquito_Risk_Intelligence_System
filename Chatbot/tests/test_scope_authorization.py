"""
Phase 7G — Server-side scope authorization tests.

Validates that field workers are restricted to their assigned municipal zones,
unzoned reports are fail-closed for restricted staff, out-of-scope objects return 404,
and candidates inherit scope from their source reports.
"""

from __future__ import annotations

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
def isolated_scope_runtime(tmp_path, monkeypatch):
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
            limitations=["unverified"],
            narrative_summary="AI assessment: potential breeding evidence.",
            success=True,
        )

    monkeypatch.setattr(vision.VisionAssessmentClient, "assess_image", _mock_assess)
    reports.init_reports_db()
    operations.init_operations_db()

    # Provision staff with different scopes
    auth.create_staff_user(
        staff_id="staff_admin_all",
        name="Global Admin",
        role=Role.ADMIN,
        token="token-admin-all",
        scope_zones=None,  # Unrestricted
    )
    auth.create_staff_user(
        staff_id="staff_fw_west",
        name="West Zone Officer",
        role=Role.FIELD_WORKER,
        token="token-fw-west",
        scope_zones={"West", "Central"},
    )
    auth.create_staff_user(
        staff_id="staff_fw_east",
        name="East Zone Officer",
        role=Role.FIELD_WORKER,
        token="token-fw-east",
        scope_zones={"East"},
    )
    auth.create_staff_user(
        staff_id="staff_fw_empty",
        name="Unassigned Officer",
        role=Role.FIELD_WORKER,
        token="token-fw-empty",
        scope_zones=set(),
    )


@pytest.fixture
def client():
    with TestClient(api.app) as test_client:
        yield test_client


def _submit_zoned_report(client: TestClient, zone: str | None, query: str = "Test Report") -> str:
    r = reports.save_report(
        user_query=query,
        image_bytes=_image_bytes(),
        image_extension=".jpg",
        detected_zone=zone,
    )
    return r["report_id"]


def test_admin_has_unrestricted_scope(client):
    r_west = _submit_zoned_report(client, "West", "West report")
    r_east = _submit_zoned_report(client, "East", "East report")
    r_none = _submit_zoned_report(client, None, "Unassigned report")

    headers = {"Authorization": "Bearer token-admin-all"}
    resp = client.get("/reports", headers=headers)
    assert resp.status_code == 200
    report_ids = [r["report_id"] for r in resp.json()["reports"]]
    assert r_west in report_ids
    assert r_east in report_ids
    assert r_none in report_ids


def test_scoped_field_worker_can_only_list_in_scope_reports(client):
    r_west = _submit_zoned_report(client, "West", "West report")
    r_east = _submit_zoned_report(client, "East", "East report")
    r_none = _submit_zoned_report(client, None, "Unassigned report")

    # West field worker sees West, but not unzoned or East reports.
    west_headers = {"Authorization": "Bearer token-fw-west"}
    resp_west = client.get("/reports", headers=west_headers)
    assert resp_west.status_code == 200
    west_ids = [r["report_id"] for r in resp_west.json()["reports"]]
    assert r_west in west_ids
    assert r_none not in west_ids
    assert r_east not in west_ids

    # East field worker sees East, but not unzoned or West reports.
    east_headers = {"Authorization": "Bearer token-fw-east"}
    resp_east = client.get("/reports", headers=east_headers)
    assert resp_east.status_code == 200
    east_ids = [r["report_id"] for r in resp_east.json()["reports"]]
    assert r_east in east_ids
    assert r_none not in east_ids
    assert r_west not in east_ids


def test_out_of_scope_report_verification_returns_404(client):
    r_east = _submit_zoned_report(client, "East", "East report")

    # West field worker tries to verify East report -> 404 (not 403, preventing info leakage)
    west_headers = {"Authorization": "Bearer token-fw-west"}
    patch_resp = client.patch(
        f"/reports/{r_east}",
        headers=west_headers,
        json={"status": "verified", "admin_notes": "Attempt out of zone"},
    )
    assert patch_resp.status_code == 404
    assert "Report ID not found" in patch_resp.json()["detail"]


def test_out_of_scope_report_image_and_events_returns_404(client):
    r_east = _submit_zoned_report(client, "East", "East report")
    west_headers = {"Authorization": "Bearer token-fw-west"}

    # Image
    img_resp = client.get(f"/reports/{r_east}/image", headers=west_headers)
    assert img_resp.status_code == 404

    # Events
    events_resp = client.get(f"/reports/{r_east}/events", headers=west_headers)
    assert events_resp.status_code == 404


def test_unzoned_report_is_denied_to_scoped_field_worker_but_admin_can_operate(client):
    r_none = _submit_zoned_report(client, None, "Unassigned report")
    west_headers = {"Authorization": "Bearer token-fw-west"}
    admin_headers = {"Authorization": "Bearer token-admin-all"}

    # Restricted staff cannot enumerate, read, verify, or propose from an unzoned report.
    listed = client.get("/reports", headers=west_headers)
    assert r_none not in [report["report_id"] for report in listed.json()["reports"]]
    assert client.get(f"/reports/{r_none}/events", headers=west_headers).status_code == 404
    patch_resp = client.patch(
        f"/reports/{r_none}",
        headers=west_headers,
        json={"status": "verified", "admin_notes": "Scoped worker must not verify unzoned report"},
    )
    assert patch_resp.status_code == 404

    # Unrestricted admin behavior is unchanged: admin may verify and propose.
    admin_patch = client.patch(
        f"/reports/{r_none}",
        headers=admin_headers,
        json={"status": "verified", "admin_notes": "Admin handles unzoned report"},
    )
    assert admin_patch.status_code == 200
    assert admin_patch.json()["verified_by"] == "staff_admin_all"

    assert client.post(
        "/hotspot-candidates",
        headers=west_headers,
        json={"source_report_id": r_none, "creation_reason": "Scoped worker must not propose unzoned report"},
    ).status_code == 404
    assert client.post(
        "/hotspot-candidates",
        headers=admin_headers,
        json={"source_report_id": r_none, "creation_reason": "Admin handles unzoned operational review"},
    ).status_code == 201


def test_hotspot_candidate_inherits_scope_from_source_report(client):
    # Create and verify a West report
    r_west = _submit_zoned_report(client, "West", "West report")
    west_headers = {"Authorization": "Bearer token-fw-west"}
    east_headers = {"Authorization": "Bearer token-fw-east"}
    admin_headers = {"Authorization": "Bearer token-admin-all"}

    verified = client.patch(
        f"/reports/{r_west}",
        headers=west_headers,
        json={"status": "verified", "admin_notes": "Verified by West worker"},
    )
    assert verified.status_code == 200
    assert verified.json()["verified_by"] == "staff_fw_west"
    assert client.get(f"/reports/{r_west}/events", headers=west_headers).status_code == 200

    # West worker creates candidate for West report -> 201
    cand_resp = client.post(
        "/hotspot-candidates",
        headers=west_headers,
        json={"source_report_id": r_west, "creation_reason": "West candidate review"},
    )
    assert cand_resp.status_code == 201
    cand_id = cand_resp.json()["candidate_id"]

    # West worker can view candidate detail
    west_detail = client.get(f"/hotspot-candidates/{cand_id}", headers=west_headers)
    assert west_detail.status_code == 200
    assert west_detail.json()["candidate_id"] == cand_id

    # East worker trying to view West candidate -> 404
    east_detail = client.get(f"/hotspot-candidates/{cand_id}", headers=east_headers)
    assert east_detail.status_code == 404

    # East worker listing candidates does NOT see West candidate
    east_list = client.get("/hotspot-candidates", headers=east_headers)
    assert east_list.status_code == 200
    assert not any(c["candidate_id"] == cand_id for c in east_list.json()["candidates"])

    # East worker cannot propose candidate for West report -> 404
    east_create = client.post(
        "/hotspot-candidates",
        headers=east_headers,
        json={"source_report_id": r_west, "creation_reason": "East proposing West report"},
    )
    assert east_create.status_code == 404


def test_empty_scope_field_worker_sees_no_reports(client):
    r_west = _submit_zoned_report(client, "West", "West report")
    r_none = _submit_zoned_report(client, None, "Unassigned report")

    empty_headers = {"Authorization": "Bearer token-fw-empty"}
    resp = client.get("/reports", headers=empty_headers)
    assert resp.status_code == 200
    ids = [r["report_id"] for r in resp.json()["reports"]]
    assert r_none not in ids
    assert r_west not in ids
