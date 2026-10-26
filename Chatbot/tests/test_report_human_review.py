"""Admin human review of citizen reports: verified / rejected / needs_inspection / duplicate.

Every test drives the real HTTP API with an isolated reports.db and
operations.db, so authorization is proven server-side and never relies on the
dashboard hiding a button.
"""

from __future__ import annotations

import io
import json
import re
import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import api, auth, db as structured_db, operations, reports, vision
from src.provenance import VerificationStatus
from src.vision import VisionAssessmentResult

DECISIONS = ["verified", "rejected", "needs_inspection", "duplicate"]
ADMIN = {"Authorization": "Bearer admin-token"}
FIELD_WORKER = {"Authorization": "Bearer fw-token"}


def _jpeg() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), color="green").save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def isolated_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(operations, "OPERATIONS_DB_PATH", tmp_path / "operations.db")

    # The AI is deliberately emphatic: High risk, high confidence. It must still
    # never move the report out of pending_verification on its own.
    monkeypatch.setattr(
        vision.VisionAssessmentClient,
        "assess_image",
        lambda self, image_bytes, user_notes=None: VisionAssessmentResult(
            assessment="possible_breeding_evidence",
            risk="High",
            evidence=["open container with standing water"],
            confidence="high",
            limitations=[],
            narrative_summary="AI: possible breeding evidence.",
            success=True,
        ),
    )
    reports.init_reports_db()
    auth.create_staff_user(staff_id="staff_demo_admin", name="Admin", role=auth.Role.ADMIN,
                           token="admin-token", scope_zones=None)
    auth.create_staff_user(staff_id="staff_fw", name="Field Worker", role=auth.Role.FIELD_WORKER,
                           token="fw-token", scope_zones=None)


@pytest.fixture
def client():
    with TestClient(api.app) as test_client:
        yield test_client


def submit(client) -> str:
    response = client.post(
        "/reports",
        data={"user_query": "Water collected behind my house",
              "latitude": "19.9975", "longitude": "73.7898", "location_accuracy": "12.5"},
        files={"photo": ("photo.jpg", _jpeg(), "image/jpeg")},
    )
    assert response.status_code == 200
    return response.json()["report_id"]


def decide(client, report_id, status, headers=ADMIN, **extra):
    return client.patch(f"/reports/{report_id}", headers=headers, json={"status": status, **extra})


def row(report_id) -> dict:
    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        found = conn.execute("SELECT * FROM citizen_reports WHERE report_id = ?", (report_id,)).fetchone()
    return dict(found) if found else {}


# ── Each decision works and persists ────────────────────────────────────────

@pytest.mark.parametrize("decision", DECISIONS)
def test_admin_can_record_each_decision(client, decision):
    report_id = submit(client)
    response = decide(client, report_id, decision, admin_notes="Inspected on site")
    assert response.status_code == 200
    assert response.json()["status"] == decision


@pytest.mark.parametrize("decision", DECISIONS)
def test_decision_persists_in_reports_db_with_reviewer_and_timestamp(client, decision):
    report_id = submit(client)
    decide(client, report_id, decision, admin_notes="Inspected on site")

    stored = row(report_id)
    assert stored["status"] == decision
    assert stored["reviewed_by"] == "staff_demo_admin"
    assert stored["reviewed_at"]
    assert stored["admin_notes"] == "Inspected on site"
    # verified_by keeps its original meaning: set only for a verification.
    assert (stored["verified_by"] == "staff_demo_admin") == (decision == "verified")


@pytest.mark.parametrize("decision", DECISIONS)
def test_decision_is_audited_with_actor_and_transition(client, decision):
    report_id = submit(client)
    decide(client, report_id, decision, admin_notes="note")
    events = reports.list_report_events(report_id)
    assert [e["event_type"] for e in events] == ["submitted", decision]
    last = events[-1]
    assert last["previous_status"] == "pending_verification"
    assert last["new_status"] == decision
    assert last["actor_id"] == "staff_demo_admin"
    assert last["actor_type"] == "staff"
    assert last["reason"] == "note"
    assert last["timestamp"]


@pytest.mark.parametrize("decision", DECISIONS)
def test_decision_preserves_submission_evidence(client, decision):
    report_id = submit(client)
    before = row(report_id)
    decide(client, report_id, decision)
    after = row(report_id)
    for field in ("user_query", "image_filename", "latitude", "longitude", "location_accuracy",
                  "ai_visual_assessment", "ai_risk_score", "ai_assessment_snapshot", "created_at"):
        assert after[field] == before[field], f"{field} changed by a {decision} decision"
    assert reports.get_report_image_path(report_id) is not None


def test_dashboard_listing_reflects_decision_immediately(client):
    report_id = submit(client)
    decide(client, report_id, "needs_inspection")
    item = [r for r in client.get("/reports", headers=ADMIN).json()["reports"] if r["report_id"] == report_id][0]
    assert item["status"] == "needs_inspection"
    assert item["reviewed_by"] == "staff_demo_admin"

    for status in DECISIONS:
        filtered = client.get(f"/reports?status={status}", headers=ADMIN)
        assert filtered.status_code == 200
    ids = [r["report_id"] for r in client.get("/reports?status=needs_inspection", headers=ADMIN).json()["reports"]]
    assert ids == [report_id]


def test_verification_mapping_keeps_non_verified_decisions_unverified():
    mapping = reports.REPORT_STATUS_TO_VERIFICATION
    assert mapping["verified"] is VerificationStatus.HUMAN_VERIFIED
    assert mapping["rejected"] is VerificationStatus.UNVERIFIED
    assert mapping["duplicate"] is VerificationStatus.UNVERIFIED
    assert mapping["needs_inspection"] is VerificationStatus.PENDING_VERIFICATION


# ── Authorization, proven by direct API calls ───────────────────────────────

@pytest.mark.parametrize("decision", DECISIONS)
def test_anonymous_cannot_decide(client, decision):
    report_id = submit(client)
    assert decide(client, report_id, decision, headers={}).status_code in (401, 403)
    assert row(report_id)["status"] == "pending_verification"


@pytest.mark.parametrize("decision", DECISIONS)
def test_submitting_citizen_cannot_decide_their_own_report(client, decision):
    """Citizens have no staff credential (the staff table only admits field_worker
    and admin). Holding the receipt's report_id grants nothing."""
    report_id = submit(client)
    citizen_attempts = [{}, {"Authorization": f"Bearer {report_id}"},
                        {api.REPORTS_ADMIN_HEADER: report_id}]
    for headers in citizen_attempts:
        assert decide(client, report_id, decision, headers=headers).status_code in (401, 403)
    assert row(report_id)["status"] == "pending_verification"
    assert reports.list_report_events(report_id)[-1]["event_type"] == "submitted"


@pytest.mark.parametrize("decision", DECISIONS)
def test_invalid_token_cannot_decide(client, decision):
    report_id = submit(client)
    bad = {"Authorization": "Bearer forged"}
    assert decide(client, report_id, decision, headers=bad).status_code in (401, 403)
    assert row(report_id)["status"] == "pending_verification"


def test_spoofed_role_headers_do_not_grant_review(client):
    report_id = submit(client)
    spoofed = {"X-User-Role": "admin", "X-Staff-Role": "admin", "X-User-Id": "staff_demo_admin"}
    assert decide(client, report_id, "verified", headers=spoofed).status_code in (401, 403)
    assert row(report_id)["status"] == "pending_verification"


def test_existing_staff_rbac_is_preserved_for_field_workers(client):
    """Field workers already held VERIFY_REPORTS; this task does not change RBAC."""
    report_id = submit(client)
    assert decide(client, report_id, "needs_inspection", headers=FIELD_WORKER).status_code == 200
    assert row(report_id)["reviewed_by"] == "staff_fw"


def test_ai_actor_cannot_record_a_decision_in_process():
    """Human authority is enforced below the API too."""
    report_id = reports.save_report(user_query="water", image_bytes=None)["report_id"]
    for actor in ("ai_agent", "system", "", None):
        with pytest.raises(reports.ReportAuthorityError):
            reports.update_report_status(report_id, "verified", verified_by="vision-model", actor_type=actor)
    assert reports.get_report_scope_data(report_id)["status"] == "pending_verification"


# ── Validation, transitions and stale decisions ─────────────────────────────

@pytest.mark.parametrize("bad", ["approved", "VERIFIED", "authoritative", "human_verified", "", "hotspot"])
def test_invalid_decision_is_rejected(client, bad):
    report_id = submit(client)
    assert decide(client, report_id, bad).status_code == 422
    assert row(report_id)["status"] == "pending_verification"


def test_missing_status_is_rejected(client):
    report_id = submit(client)
    assert client.patch(f"/reports/{report_id}", headers=ADMIN, json={}).status_code == 422


def test_nonexistent_report_returns_404(client):
    assert decide(client, "rpt_000000000000", "verified").status_code == 404


def test_repeated_decision_is_rejected(client):
    report_id = submit(client)
    assert decide(client, report_id, "rejected").status_code == 200
    assert decide(client, report_id, "rejected").status_code == 422
    assert len(reports.list_report_events(report_id)) == 2


@pytest.mark.parametrize("terminal,attempt", [
    ("rejected", "verified"), ("rejected", "duplicate"), ("rejected", "needs_inspection"),
    ("duplicate", "verified"), ("duplicate", "rejected"),
    ("verified", "needs_inspection"), ("verified", "duplicate"),
])
def test_invalid_transitions_are_refused(client, terminal, attempt):
    report_id = submit(client)
    assert decide(client, report_id, terminal).status_code == 200
    assert decide(client, report_id, attempt).status_code == 422
    assert row(report_id)["status"] == terminal


@pytest.mark.parametrize("decision", ["verified", "rejected", "duplicate"])
def test_needs_inspection_can_be_resolved_by_a_final_decision(client, decision):
    report_id = submit(client)
    assert decide(client, report_id, "needs_inspection").status_code == 200
    assert decide(client, report_id, decision).status_code == 200
    assert row(report_id)["status"] == decision


@pytest.mark.parametrize("decision", ["rejected", "duplicate"])
def test_terminal_decisions_reopen_only_through_pending(client, decision):
    report_id = submit(client)
    decide(client, report_id, decision)
    assert decide(client, report_id, "pending_verification").status_code == 200
    assert reports.list_report_events(report_id)[-1]["event_type"] == "reopened"


def test_stale_decision_is_refused_with_409(client):
    """Two reviewers open the same pending report; the second decision is stale."""
    report_id = submit(client)
    first = decide(client, report_id, "verified", expected_status="pending_verification")
    assert first.status_code == 200

    stale = decide(client, report_id, "rejected", expected_status="pending_verification")
    assert stale.status_code == 409
    assert row(report_id)["status"] == "verified"
    assert row(report_id)["reviewed_by"] == "staff_demo_admin"
    assert len(reports.list_report_events(report_id)) == 2


def test_current_expected_status_is_accepted(client):
    report_id = submit(client)
    decide(client, report_id, "needs_inspection", expected_status="pending_verification")
    response = decide(client, report_id, "verified", expected_status="needs_inspection")
    assert response.status_code == 200


def test_legacy_dismissed_status_still_works(client):
    report_id = submit(client)
    assert decide(client, report_id, "dismissed").status_code == 200
    assert row(report_id)["status"] == "dismissed"


# ── AI stays advisory ────────────────────────────────────────────────────────

def test_high_risk_ai_assessment_alone_never_changes_status(client):
    report_id = submit(client)
    stored = row(report_id)
    assert json.loads(stored["ai_assessment_snapshot"])["risk"] == "High"
    assert stored["status"] == "pending_verification"
    assert stored["reviewed_by"] is None and stored["reviewed_at"] is None
    assert [e["event_type"] for e in reports.list_report_events(report_id)] == ["submitted"]


def test_human_decision_never_rewrites_the_ai_snapshot(client):
    report_id = submit(client)
    snapshot = row(report_id)["ai_assessment_snapshot"]
    decide(client, report_id, "rejected")
    assert row(report_id)["ai_assessment_snapshot"] == snapshot


# ── Nothing operational or official is created ──────────────────────────────

@pytest.mark.parametrize("decision", DECISIONS)
def test_no_hotspot_candidate_is_created(client, decision):
    report_id = submit(client)
    decide(client, report_id, decision)
    operations.init_operations_db() if hasattr(operations, "init_operations_db") else None
    if Path(operations.OPERATIONS_DB_PATH).exists():
        with sqlite3.connect(operations.OPERATIONS_DB_PATH) as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "hotspot_candidates" in tables:
                assert conn.execute("SELECT COUNT(*) FROM hotspot_candidates").fetchone()[0] == 0


def test_hotspots_db_is_never_modified(client):
    hotspots_db = Path(structured_db.SQLITE_DB_PATH)
    assert hotspots_db.is_file()
    before = (hotspots_db.read_bytes(), hotspots_db.stat().st_mtime_ns)
    for decision in DECISIONS:
        decide(client, submit(client), decision)
    assert (hotspots_db.read_bytes(), hotspots_db.stat().st_mtime_ns) == before


# ── Migration of an existing store ──────────────────────────────────────────

def test_legacy_store_is_migrated_without_losing_rows(tmp_path, monkeypatch):
    legacy = tmp_path / "legacy_reports.db"
    with sqlite3.connect(legacy) as conn:
        conn.execute("""
            CREATE TABLE citizen_reports (
                report_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT,
                user_query TEXT, image_filename TEXT, latitude REAL, longitude REAL,
                location_accuracy REAL, detected_zone TEXT, ai_visual_assessment TEXT,
                ai_risk_score TEXT CHECK(ai_risk_score IN ('High', 'Medium', 'Low', 'Indeterminate')),
                ai_assessment_snapshot TEXT,
                status TEXT NOT NULL DEFAULT 'pending_verification'
                    CHECK(status IN ('pending_verification', 'verified', 'dismissed')),
                language TEXT NOT NULL DEFAULT 'en', admin_notes TEXT, verified_at TEXT, verified_by TEXT)
        """)
        conn.executemany(
            "INSERT INTO citizen_reports (report_id, created_at, user_query, latitude, status, verified_by) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [("rpt_aaaaaaaaaaaa", "2026-01-01T00:00:00+00:00", "old one", 19.9, "verified", "staff_x"),
             ("rpt_bbbbbbbbbbbb", "2026-01-02T00:00:00+00:00", "old two", None, "dismissed", None)],
        )

    monkeypatch.setattr(reports, "REPORTS_DB_PATH", legacy)
    reports.init_reports_db()
    reports.init_reports_db()  # idempotent

    with sqlite3.connect(legacy) as conn:
        conn.row_factory = sqlite3.Row
        rows = {r["report_id"]: dict(r) for r in conn.execute("SELECT * FROM citizen_reports")}
        schema = conn.execute("SELECT sql FROM sqlite_master WHERE name='citizen_reports'").fetchone()[0]
    assert set(rows) == {"rpt_aaaaaaaaaaaa", "rpt_bbbbbbbbbbbb"}
    assert rows["rpt_aaaaaaaaaaaa"]["verified_by"] == "staff_x"
    assert rows["rpt_aaaaaaaaaaaa"]["latitude"] == 19.9
    assert rows["rpt_bbbbbbbbbbbb"]["status"] == "dismissed"
    assert "needs_inspection" in schema

    updated = reports.update_report_status("rpt_bbbbbbbbbbbb", "pending_verification",
                                           verified_by="staff_x", actor_type="human")
    assert updated["status"] == "pending_verification"
    updated = reports.update_report_status("rpt_bbbbbbbbbbbb", "duplicate",
                                           verified_by="staff_x", actor_type="human")
    assert updated["status"] == "duplicate"


# ── Dashboard wiring ────────────────────────────────────────────────────────

def test_dashboard_offers_the_four_decisions_and_sends_expected_status():
    html = (PROJECT_ROOT / "static" / "dashboard.html").read_text(encoding="utf-8")
    for status in DECISIONS:
        assert f'"{status}"' in html, f"dashboard has no {status} action"
    for label in ("Verify", "Reject", "Needs Inspection", "Duplicate"):
        assert label in html
    assert "expected_status" in html
    assert "resp.status === 409" in html
    # Every status the server accepts has a dashboard label.
    for status in reports.ALLOWED_REPORT_STATUSES:
        assert re.search(rf"\b{status}: \"", html), f"no label for {status}"
