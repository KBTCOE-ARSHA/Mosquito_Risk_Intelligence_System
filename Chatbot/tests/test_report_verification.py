"""
Phase 7D — citizen report verification workflow & audit trail tests.

Covers the state model, AI-assessment persistence, audit trail, actor identity,
transition rules, the authoritative boundary, and API compatibility.

Each test uses an isolated reports.db in a pytest tmp_path, so the real
``data/structured/reports.db`` is never touched.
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

from src import api, auth, reports, vision
from src.provenance import SourceType, VerificationStatus
from src.vision import VisionAssessmentResult


def image_bytes(fmt: str = "JPEG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), color="blue").save(buf, format=fmt)
    return buf.getvalue()


@pytest.fixture(autouse=True)
def isolated_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")

    def _mock_assess(self, image_bytes=None, user_notes=None):
        if not image_bytes:
            return VisionAssessmentResult(
                assessment="indeterminate",
                risk="Indeterminate",
                evidence=[],
                confidence="low",
                limitations=["No photo attached"],
                narrative_summary="No photo attached.",
                success=True,
            )
        return VisionAssessmentResult(
            assessment="possible_breeding_evidence",
            risk="High",
            evidence=["open container with standing water", "discarded tire"],
            confidence="high",
            limitations=["larvae not directly visible"],
            narrative_summary=(
                "AI Visual Evidence: Possible mosquito breeding evidence identified. "
                "Visible Features: open container with standing water, discarded tire. "
                "Assessed Visual Risk: High (Confidence: high). "
                "Note: Unverified observational AI screening; requires field verification."
            ),
            success=True,
        )

    monkeypatch.setattr(vision.VisionAssessmentClient, "assess_image", _mock_assess)
    reports.init_reports_db()
    auth.create_staff_user(
        staff_id="staff_test_admin",
        name="Test Officer",
        role=auth.Role.ADMIN,
        token="test-staff-token",
        scope_zones=None,
    )


@pytest.fixture
def client():
    with TestClient(api.app) as c:
        yield c


@pytest.fixture
def staff_headers():
    return {api.REPORTS_ADMIN_HEADER: "test-staff-token"}


def _submit(client, **kw):
    data = {"user_query": "Stagnant water near ward 5", **kw}
    return client.post("/reports", data=data)


def _submit_with_photo(client):
    return client.post(
        "/reports",
        data={"user_query": "Stagnant water near ward 5"},
        files={"photo": ("hotspot.jpg", image_bytes("JPEG"), "image/jpeg")},
    )


# ── A/B/C/D/E. State + AI assessment persistence ──

def test_new_report_starts_pending_verification(client):
    r = _submit(client)
    assert r.status_code == 200
    assert r.json()["status"] == "pending_verification"


def test_ai_assessment_snapshot_persisted(client):
    r = _submit_with_photo(client)
    report_id = r.json()["report_id"]

    with sqlite3.connect(reports.REPORTS_DB_PATH) as con:
        con.row_factory = sqlite3.Row
        row = con.execute(
            "SELECT ai_assessment_snapshot FROM citizen_reports WHERE report_id = ?",
            (report_id,),
        ).fetchone()

    snapshot = json.loads(row["ai_assessment_snapshot"])
    assert snapshot["assessment"] == "possible_breeding_evidence"
    assert snapshot["risk"] == "High"
    assert snapshot["ai_ran"] is True


def test_evidence_preserved(client):
    r = _submit_with_photo(client)
    report_id = r.json()["report_id"]
    with sqlite3.connect(reports.REPORTS_DB_PATH) as con:
        con.row_factory = sqlite3.Row
        row = con.execute(
            "SELECT ai_assessment_snapshot FROM citizen_reports WHERE report_id = ?",
            (report_id,),
        ).fetchone()
    snapshot = json.loads(row["ai_assessment_snapshot"])
    assert snapshot["evidence"] == ["open container with standing water", "discarded tire"]


def test_confidence_preserved(client):
    r = _submit_with_photo(client)
    report_id = r.json()["report_id"]
    with sqlite3.connect(reports.REPORTS_DB_PATH) as con:
        con.row_factory = sqlite3.Row
        row = con.execute(
            "SELECT ai_assessment_snapshot FROM citizen_reports WHERE report_id = ?",
            (report_id,),
        ).fetchone()
    snapshot = json.loads(row["ai_assessment_snapshot"])
    assert snapshot["confidence"] == "high"


def test_limitations_preserved(client):
    r = _submit_with_photo(client)
    report_id = r.json()["report_id"]
    with sqlite3.connect(reports.REPORTS_DB_PATH) as con:
        con.row_factory = sqlite3.Row
        row = con.execute(
            "SELECT ai_assessment_snapshot FROM citizen_reports WHERE report_id = ?",
            (report_id,),
        ).fetchone()
    snapshot = json.loads(row["ai_assessment_snapshot"])
    assert snapshot["limitations"] == ["larvae not directly visible"]


def test_authorized_staff_can_see_complete_new_report_ai_snapshot_and_provenance(client, staff_headers):
    report_id = _submit_with_photo(client).json()["report_id"]

    listed = client.get("/reports", headers=staff_headers)
    assert listed.status_code == 200
    report = next(item for item in listed.json()["reports"] if item["report_id"] == report_id)
    snapshot = json.loads(report["ai_assessment_snapshot"])

    assert snapshot["evidence"] == ["open container with standing water", "discarded tire"]
    assert snapshot["confidence"] == "high"
    assert snapshot["limitations"] == ["larvae not directly visible"]
    assert report["source_type"] == SourceType.CITIZEN_REPORT.value
    assert report["verification_status"] == VerificationStatus.PENDING_VERIFICATION.value
    assert report["data_classification"] is None


def test_legacy_report_without_snapshot_stays_unavailable(client, staff_headers):
    report_id = "rpt_111111111111"
    with sqlite3.connect(reports.REPORTS_DB_PATH) as con:
        con.execute(
            """INSERT INTO citizen_reports
               (report_id, created_at, updated_at, user_query, status, language, ai_assessment_snapshot)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (report_id, "2026-08-20T00:00:00+00:00", "2026-08-20T00:00:00+00:00",
             "Legacy report", "pending_verification", "en", None),
        )

    listed = client.get("/reports", headers=staff_headers)
    legacy = next(item for item in listed.json()["reports"] if item["report_id"] == report_id)
    assert legacy["ai_assessment_snapshot"] is None
    assert legacy["source_type"] == SourceType.CITIZEN_REPORT.value
    assert legacy["verification_status"] == VerificationStatus.PENDING_VERIFICATION.value


# ── F. Original AI assessment cannot be silently overwritten ──

def test_verification_does_not_overwrite_ai_snapshot(client, staff_headers):
    r = _submit_with_photo(client)
    report_id = r.json()["report_id"]

    before = None
    with sqlite3.connect(reports.REPORTS_DB_PATH) as con:
        con.row_factory = sqlite3.Row
        before = con.execute(
            "SELECT ai_assessment_snapshot FROM citizen_reports WHERE report_id = ?",
            (report_id,),
        ).fetchone()["ai_assessment_snapshot"]

    client.patch(f"/reports/{report_id}", headers=staff_headers, json={"status": "verified"})

    with sqlite3.connect(reports.REPORTS_DB_PATH) as con:
        con.row_factory = sqlite3.Row
        after = con.execute(
            "SELECT ai_assessment_snapshot FROM citizen_reports WHERE report_id = ?",
            (report_id,),
        ).fetchone()["ai_assessment_snapshot"]

    assert after == before


# ── G/H/I/J/K/L. Transitions + audit trail ──

def test_pending_to_verified_works(client, staff_headers):
    r = _submit(client)
    report_id = r.json()["report_id"]
    upd = client.patch(f"/reports/{report_id}", headers=staff_headers, json={"status": "verified"})
    assert upd.status_code == 200
    assert upd.json()["status"] == "verified"


def test_pending_to_dismissed_works(client, staff_headers):
    r = _submit(client)
    report_id = r.json()["report_id"]
    upd = client.patch(f"/reports/{report_id}", headers=staff_headers, json={"status": "dismissed"})
    assert upd.status_code == 200
    assert upd.json()["status"] == "dismissed"


def test_every_transition_creates_an_audit_event(client, staff_headers):
    r = _submit(client)
    report_id = r.json()["report_id"]
    client.patch(f"/reports/{report_id}", headers=staff_headers, json={"status": "verified"})
    client.patch(f"/reports/{report_id}", headers=staff_headers, json={"status": "dismissed"})

    events = reports.list_report_events(report_id)
    # submitted + verified + dismissed
    assert [e["event_type"] for e in events] == ["submitted", "verified", "dismissed"]


def test_audit_event_contains_actor_identity(client, staff_headers):
    r = _submit(client)
    report_id = r.json()["report_id"]
    client.patch(f"/reports/{report_id}", headers=staff_headers, json={"status": "verified"})

    verified_event = [e for e in reports.list_report_events(report_id) if e["event_type"] == "verified"][0]
    assert verified_event["actor_type"] == "staff"
    assert verified_event["actor_id"] == "staff_test_admin"


def test_audit_event_contains_timestamp(client, staff_headers):
    r = _submit(client)
    report_id = r.json()["report_id"]
    client.patch(f"/reports/{report_id}", headers=staff_headers, json={"status": "verified"})

    verified_event = [e for e in reports.list_report_events(report_id) if e["event_type"] == "verified"][0]
    assert verified_event["timestamp"]


def test_audit_event_records_old_and_new_state(client, staff_headers):
    r = _submit(client)
    report_id = r.json()["report_id"]
    client.patch(f"/reports/{report_id}", headers=staff_headers, json={"status": "verified"})

    verified_event = [e for e in reports.list_report_events(report_id) if e["event_type"] == "verified"][0]
    assert verified_event["previous_status"] == "pending_verification"
    assert verified_event["new_status"] == "verified"


# ── M. Invalid transitions rejected ──

def test_same_state_transition_rejected(client, staff_headers):
    r = _submit(client)
    report_id = r.json()["report_id"]
    upd = client.patch(
        f"/reports/{report_id}", headers=staff_headers, json={"status": "pending_verification"}
    )
    assert upd.status_code == 422


def test_dismissed_to_verified_rejected(client, staff_headers):
    r = _submit(client)
    report_id = r.json()["report_id"]
    client.patch(f"/reports/{report_id}", headers=staff_headers, json={"status": "dismissed"})
    upd = client.patch(f"/reports/{report_id}", headers=staff_headers, json={"status": "verified"})
    assert upd.status_code == 422


def test_reopen_via_pending_verification_is_audited(client, staff_headers):
    r = _submit(client)
    report_id = r.json()["report_id"]
    client.patch(f"/reports/{report_id}", headers=staff_headers, json={"status": "verified"})
    upd = client.patch(
        f"/reports/{report_id}", headers=staff_headers, json={"status": "pending_verification"}
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "pending_verification"
    assert [e["event_type"] for e in reports.list_report_events(report_id)] == [
        "submitted", "verified", "reopened"
    ]


# ── N. Citizen report never becomes authoritative NMC automatically ──

def test_citizen_report_never_authoritative(client, staff_headers):
    r = _submit(client)
    report_id = r.json()["report_id"]
    client.patch(f"/reports/{report_id}", headers=staff_headers, json={"status": "verified"})

    listed = client.get("/reports", headers=staff_headers).json()["reports"]
    verified = [x for x in listed if x["report_id"] == report_id][0]

    # Source type stays citizen_report; verification maps to human_verified.
    assert reports.REPORT_STATUS_TO_VERIFICATION[verified["status"]] is VerificationStatus.HUMAN_VERIFIED
    assert VerificationStatus.HUMAN_VERIFIED is not VerificationStatus.AUTHORITATIVE
    # Nothing ever emits authoritative_nmc for a citizen report.
    assert "authoritative_nmc" not in json.dumps(verified)
    assert "authoritative" not in str(verified.get("status", ""))


# ── O/P/Q/R. Compatibility + provenance + GIS + UI safety ──

def test_public_receipt_shape_unchanged(client):
    r = _submit(client)
    payload = r.json()
    # Task 9B added the "evidence" key to the public receipt. Every other key of the
    # citizen-facing contract is unchanged, and nothing sensitive was added.
    assert set(payload.keys()) == {
        "report_id", "created_at", "ai_visual_assessment", "ai_risk_score", "status",
        "language", "evidence",
    }
    assert "ai_assessment_snapshot" not in payload
    assert "latitude" not in payload
    assert "admin_notes" not in payload


def test_verified_by_individual_staff_id_recorded(client, staff_headers):
    r = _submit(client)
    report_id = r.json()["report_id"]
    upd = client.patch(f"/reports/{report_id}", headers=staff_headers, json={"status": "verified"})
    assert upd.json()["verified_by"] == "staff_test_admin"
    assert upd.json()["verified_at"] is not None


def test_provenance_values_unchanged():
    from src.provenance import (
        SYNTHETIC_DEMO_SURVEILLANCE_DATABASE,
        REFERENCE_GUIDELINE_CORPUS,
        SYSTEM_CAPABILITIES_METADATA,
    )
    assert SYNTHETIC_DEMO_SURVEILLANCE_DATABASE == "synthetic_demo_surveillance_database"
    assert REFERENCE_GUIDELINE_CORPUS == "reference_guideline_corpus"
    assert SYSTEM_CAPABILITIES_METADATA == "system_capabilities_metadata"


def test_hotspots_unaffected_by_report_verification(client, staff_headers):
    import hashlib

    hotspots_db = PROJECT_ROOT / "data" / "structured" / "hotspots.db"
    before = hashlib.sha256(hotspots_db.read_bytes()).hexdigest()

    r = _submit(client)
    report_id = r.json()["report_id"]
    client.patch(f"/reports/{report_id}", headers=staff_headers, json={"status": "verified"})

    after = hashlib.sha256(hotspots_db.read_bytes()).hexdigest()
    assert after == before


def test_audit_history_endpoint_is_staff_gated(client, staff_headers):
    r = _submit(client)
    report_id = r.json()["report_id"]

    assert client.get(f"/reports/{report_id}/events").status_code == 401
    authorized = client.get(f"/reports/{report_id}/events", headers=staff_headers)
    assert authorized.status_code == 200
    assert authorized.json()["count"] == 1
    assert authorized.json()["events"][0]["event_type"] == "submitted"


def test_audit_history_unknown_report_404(client, staff_headers):
    resp = client.get("/reports/rpt_000000000000/events", headers=staff_headers)
    assert resp.status_code == 404
