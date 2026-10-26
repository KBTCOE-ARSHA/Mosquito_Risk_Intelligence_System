"""Protected workflow-provenance contract for the staff dashboard APIs."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src import api, auth, operations, reports
from src.auth import Role


ADMIN = {"Authorization": "Bearer provenance-admin-token"}


@pytest.fixture(autouse=True)
def isolated_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(operations, "OPERATIONS_DB_PATH", tmp_path / "operations.db")
    reports.init_reports_db()
    operations.init_operations_db()
    auth.create_staff_user(
        staff_id="workflow_admin",
        name="Workflow Admin",
        role=Role.ADMIN,
        token="provenance-admin-token",
        scope_zones=None,
    )


@pytest.fixture
def client():
    with TestClient(api.app) as test_client:
        yield test_client


def _complete_workflow() -> tuple[dict, dict, dict]:
    report = reports.save_report(
        user_query="Standing water with larvae reported by a citizen",
        latitude=19.9975,
        longitude=73.7898,
        location_accuracy=12.5,
        detected_zone="West",
    )
    reviewed_report = reports.update_report_status(
        report["report_id"],
        "verified",
        admin_notes="Larvae confirmed during protected field review",
        verified_by="workflow_admin",
        actor_type="human",
    )
    candidate = operations.create_candidate(
        report["report_id"],
        "Field-verified breeding site needs operational review",
        created_by="workflow_admin",
    )
    candidate = operations.decide_candidate(
        candidate["candidate_id"],
        operations.ACCEPTED,
        "Accepted after human operational review",
        reviewed_by="workflow_admin",
        actor_type="human",
        expected_status=operations.PENDING_OPERATIONAL_REVIEW,
    )
    hotspot = operations.promote_candidate(
        candidate["candidate_id"],
        "Promoted after explicit human assessment",
        promoted_by="workflow_admin",
        actor_type="human",
    )
    return reviewed_report, candidate, hotspot


def test_staff_workflow_responses_trace_the_exact_persisted_provenance(client):
    report, candidate, hotspot = _complete_workflow()

    report_payload = client.get("/reports?limit=100", headers=ADMIN)
    candidate_payload = client.get("/hotspot-candidates?limit=100", headers=ADMIN)
    gis_payload = client.get("/operational/hotspots/gis", headers=ADMIN)

    assert report_payload.status_code == candidate_payload.status_code == gis_payload.status_code == 200
    listed_report = report_payload.json()["reports"][0]
    linked_candidate = listed_report["hotspot_candidate"]
    listed_candidate = candidate_payload.json()["candidates"][0]
    listed_hotspot = gis_payload.json()["hotspots"][0]

    assert listed_report["report_id"] == report["report_id"]
    assert listed_report["ai_visual_assessment"] == report["ai_visual_assessment"]
    assert listed_report["ai_assessment_snapshot"] == report["ai_assessment_snapshot"]
    assert listed_report["status"] == "verified"
    assert listed_report["reviewed_by"] == "workflow_admin"
    assert listed_report["reviewed_at"] == report["reviewed_at"]
    assert listed_report["admin_notes"] == "Larvae confirmed during protected field review"

    for view in (linked_candidate, listed_candidate):
        assert view["candidate_id"] == candidate["candidate_id"]
        assert view["source_report_id"] == report["report_id"]
        assert view["status"] == operations.ACCEPTED
        assert view["reviewed_by"] == "workflow_admin"
        assert view["reviewed_at"] == candidate["reviewed_at"]
        assert view["review_reason"] == "Accepted after human operational review"
        assert view["operational_hotspot_id"] == hotspot["hotspot_id"]
        assert view["promotion_status"] == "promoted"
        assert view["promoted_by"] == "workflow_admin"
        assert view["promoted_at"] == hotspot["promoted_at"]
        assert view["promotion_reason"] == "Promoted after explicit human assessment"

    assert listed_hotspot["operational_hotspot_id"] == hotspot["hotspot_id"]
    assert listed_hotspot["candidate_id"] == candidate["candidate_id"]
    assert listed_hotspot["source_report_id"] == report["report_id"]
    assert listed_hotspot["promoted_by"] == "workflow_admin"
    assert listed_hotspot["promoted_at"] == hotspot["promoted_at"]
    assert listed_hotspot["promotion_reason"] == "Promoted after explicit human assessment"


@pytest.mark.parametrize(
    "path",
    ["/reports", "/hotspot-candidates", "/operational/hotspots/gis"],
)
def test_anonymous_and_spoofed_community_callers_cannot_receive_protected_provenance(
    client, path
):
    _complete_workflow()

    assert client.get(path).status_code == 401
    assert client.get(
        path, headers={"X-User-Role": "admin", "X-User-Id": "spoofed"}
    ).status_code == 401


def test_public_surfaces_do_not_project_workflow_or_operational_provenance(client):
    report, candidate, hotspot = _complete_workflow()

    public_gis = client.get("/public/operational-hotspots/gis")
    public_ui = client.get("/ui")

    assert public_gis.status_code == public_ui.status_code == 200
    assert public_gis.json()["hotspots"] == []
    public_output = public_gis.text + public_ui.text
    for protected_value in (
        report["report_id"],
        candidate["candidate_id"],
        hotspot["hotspot_id"],
        "workflow_admin",
        "Larvae confirmed during protected field review",
        "Accepted after human operational review",
        "Promoted after explicit human assessment",
    ):
        assert protected_value not in public_output

