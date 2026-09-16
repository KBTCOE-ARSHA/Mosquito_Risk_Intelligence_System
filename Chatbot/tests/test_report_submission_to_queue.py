"""Citizen report submission -> admin review queue, end to end.

Root cause this file guards: `isReportIntent()` in static/app.js only treated
attachments as a report signal when the citizen typed NOTHING. With a
description present, routing fell through to a keyword allowlist, so an
ordinary description like "Water has collected behind my house" plus a photo
and a GPS pin was sent to POST /ask — which serialises `{question, language}`
as JSON and therefore discards the photo and the coordinates. No row ever
reached reports.db and the report never appeared in the review queue.

The tests below cover the persisted result of a valid submission, the
vision-failure path, the staff/anonymous boundary, and a frontend/backend
contract check so the multipart field names cannot silently diverge again.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import api, auth, reports, vision
from src.vision import VisionAssessmentResult

APP_JS = PROJECT_ROOT / "static" / "app.js"

# The exact description a citizen would type: no "stagnant water" / "breeding
# site" keyword, which is what the old allowlist required.
PLAIN_DESCRIPTION = "Water has collected behind my house since last week"


def _jpeg() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), color="green").save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def isolated_runtime(tmp_path, monkeypatch):
    """Isolate reports.db and uploads; never touch the project's databases."""
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")

    def _mock_assess(self, image_bytes, user_notes=None):
        return VisionAssessmentResult(
            assessment="possible_breeding_evidence",
            risk="Medium",
            evidence=["open container with standing water"],
            confidence="high",
            limitations=["larvae not directly visible"],
            narrative_summary="AI Visual Evidence: possible breeding evidence.",
            success=True,
        )

    monkeypatch.setattr(vision.VisionAssessmentClient, "assess_image", _mock_assess)
    reports.init_reports_db()
    auth.create_staff_user(
        staff_id="staff_demo_admin",
        name="Demo Admin",
        role=auth.Role.ADMIN,
        token="admin-bearer-token",
        scope_zones=None,
    )


@pytest.fixture
def client():
    with TestClient(api.app) as test_client:
        yield test_client


@pytest.fixture
def admin_headers():
    return {"Authorization": "Bearer admin-bearer-token"}


def submit(client: TestClient, *, description=PLAIN_DESCRIPTION, with_photo=True, with_gps=True):
    """Post exactly the multipart body static/app.js builds."""
    data = {}
    if description:
        data["user_query"] = description
    if with_gps:
        data["latitude"] = "19.9975"
        data["longitude"] = "73.7898"
        data["location_accuracy"] = "12.5"
    files = {"photo": ("photo.jpg", _jpeg(), "image/jpeg")} if with_photo else None
    return client.post("/reports", data=data, files=files)


def _db_row(report_id: str) -> dict:
    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM citizen_reports WHERE report_id = ?", (report_id,)
        ).fetchone()
    return dict(row) if row else {}


# ── The submission persists completely ───────────────────────────────────────

def test_valid_submission_succeeds_and_returns_pending_verification(client):
    response = submit(client)
    assert response.status_code == 200
    assert response.json()["status"] == "pending_verification"


def test_submission_persists_every_required_field(client):
    report_id = submit(client).json()["report_id"]
    row = _db_row(report_id)

    assert row, "report was not written to reports.db"
    assert row["status"] == "pending_verification"
    assert row["user_query"] == PLAIN_DESCRIPTION
    assert row["latitude"] == pytest.approx(19.9975)
    assert row["longitude"] == pytest.approx(73.7898)
    assert row["location_accuracy"] == pytest.approx(12.5)
    assert row["image_filename"] == f"{report_id}.jpg"
    assert row["ai_visual_assessment"]
    assert row["ai_risk_score"] == "Medium"

    snapshot = json.loads(row["ai_assessment_snapshot"])
    assert snapshot["assessment"] == "possible_breeding_evidence"
    assert snapshot["ai_ran"] is True


def test_uploaded_image_is_stored_under_a_server_generated_name(client):
    report_id = submit(client).json()["report_id"]
    stored = reports.get_report_image_path(report_id)
    assert stored is not None and stored.is_file()
    # Server-generated name only: the browser filename never reaches disk.
    assert stored.name == f"{report_id}.jpg"
    assert stored.read_bytes()[:2] == b"\xff\xd8"  # real JPEG


def test_submission_records_a_provenance_event(client):
    report_id = submit(client).json()["report_id"]
    events = reports.list_report_events(report_id)
    assert [e["event_type"] for e in events] == ["submitted"]
    assert events[0]["new_status"] == "pending_verification"
    assert events[0]["actor_type"] == "citizen"


# ── Vision failure must not lose or decide the report ────────────────────────

def test_vision_failure_still_persists_report_as_pending_verification(client, monkeypatch):
    def _boom(self, image_bytes, user_notes=None):
        raise RuntimeError("vision model offline")

    monkeypatch.setattr(vision.VisionAssessmentClient, "assess_image", _boom)

    response = submit(client)
    assert response.status_code == 200
    report_id = response.json()["report_id"]

    row = _db_row(report_id)
    assert row["status"] == "pending_verification", "vision failure must not decide the report"
    assert row["user_query"] == PLAIN_DESCRIPTION
    assert row["image_filename"] == f"{report_id}.jpg"
    assert row["latitude"] == pytest.approx(19.9975)

    snapshot = json.loads(row["ai_assessment_snapshot"])
    assert snapshot["assessment"] == "indeterminate"
    assert snapshot["success"] is False
    assert row["ai_risk_score"] == "Indeterminate"


def test_vision_failure_never_verifies_or_dismisses(client, monkeypatch):
    monkeypatch.setattr(
        vision.VisionAssessmentClient,
        "assess_image",
        lambda self, image_bytes, user_notes=None: (_ for _ in ()).throw(RuntimeError("offline")),
    )
    report_id = submit(client).json()["report_id"]
    assert _db_row(report_id)["status"] not in ("verified", "dismissed")


# ── Invalid submissions still fail safely ────────────────────────────────────

def test_invalid_image_is_rejected_and_nothing_is_stored(client):
    response = client.post(
        "/reports",
        data={"user_query": PLAIN_DESCRIPTION},
        files={"photo": ("evil.jpg", b"not a real image at all", "image/jpeg")},
    )
    assert response.status_code in (400, 422)
    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        assert conn.execute("SELECT COUNT(*) FROM citizen_reports").fetchone()[0] == 0


def test_invalid_gps_is_rejected_and_nothing_is_stored(client):
    response = client.post(
        "/reports",
        data={"user_query": PLAIN_DESCRIPTION, "latitude": "999", "longitude": "73.78"},
    )
    assert response.status_code in (400, 422)
    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        assert conn.execute("SELECT COUNT(*) FROM citizen_reports").fetchone()[0] == 0


def test_empty_submission_is_rejected(client):
    assert client.post("/reports", data={}).status_code in (400, 422)


# ── Citizen receipt stays privacy-safe ───────────────────────────────────────

def test_citizen_receipt_hides_protected_fields(client):
    receipt = submit(client).json()
    for leaked in ("latitude", "longitude", "location_accuracy",
                   "image_filename", "image_url", "detected_zone",
                   "user_query", "verified_by", "admin_notes"):
        assert leaked not in receipt, f"citizen receipt leaked {leaked}"
    assert set(receipt) >= {"report_id", "created_at", "status", "ai_visual_assessment"}


# ── The admin review queue ───────────────────────────────────────────────────

def test_admin_sees_the_new_report_with_full_review_evidence(client, admin_headers):
    report_id = submit(client).json()["report_id"]

    listing = client.get("/reports", headers=admin_headers)
    assert listing.status_code == 200
    match = [r for r in listing.json()["reports"] if r["report_id"] == report_id]
    assert match, "newly submitted report is missing from the admin review queue"
    item = match[0]

    assert item["status"] == "pending_verification"
    assert item["user_query"] == PLAIN_DESCRIPTION
    assert item["image_url"] == f"/reports/{report_id}/image"
    assert item["latitude"] == pytest.approx(19.9975)
    assert item["longitude"] == pytest.approx(73.7898)
    assert item["location_accuracy"] == pytest.approx(12.5)
    assert item["ai_visual_assessment"]
    assert item["ai_risk_score"] == "Medium"
    assert item["created_at"]
    assert json.loads(item["ai_assessment_snapshot"])["assessment"] == "possible_breeding_evidence"


def test_admin_queue_reflects_submission_without_restart_or_reseed(client, admin_headers):
    """Requirement 7: the queue is read live from reports.db, not from a seed."""
    before = client.get("/reports", headers=admin_headers).json()["count"]
    report_id = submit(client).json()["report_id"]
    after = client.get("/reports", headers=admin_headers).json()
    assert after["count"] == before + 1
    assert report_id in [r["report_id"] for r in after["reports"]]


def test_admin_pending_filter_includes_the_new_report(client, admin_headers):
    report_id = submit(client).json()["report_id"]
    listing = client.get("/reports?status=pending_verification", headers=admin_headers)
    assert report_id in [r["report_id"] for r in listing.json()["reports"]]


def test_admin_fetches_the_image_through_the_protected_endpoint(client, admin_headers):
    report_id = submit(client).json()["report_id"]
    response = client.get(f"/reports/{report_id}/image", headers=admin_headers)
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.content[:2] == b"\xff\xd8"


# ── RBAC boundary is unchanged ───────────────────────────────────────────────

def test_anonymous_cannot_list_reports(client):
    submit(client)
    assert client.get("/reports").status_code in (401, 403)


def test_anonymous_cannot_fetch_a_report_image(client):
    report_id = submit(client).json()["report_id"]
    assert client.get(f"/reports/{report_id}/image").status_code in (401, 403)


def test_invalid_token_cannot_list_reports_or_images(client):
    report_id = submit(client).json()["report_id"]
    bad = {"Authorization": "Bearer not-a-real-token"}
    assert client.get("/reports", headers=bad).status_code in (401, 403)
    assert client.get(f"/reports/{report_id}/image", headers=bad).status_code in (401, 403)


# ── Submission creates nothing operational ───────────────────────────────────

def test_submission_does_not_create_an_operational_candidate(client, admin_headers):
    submit(client)
    listing = client.get("/hotspot-candidates", headers=admin_headers)
    if listing.status_code == 200:
        assert listing.json().get("count", 0) == 0


def test_submission_does_not_modify_official_hotspots_db(client):
    """Requirement 12: the official surveillance database is never written."""
    from src import db as structured_db

    hotspots_db = Path(structured_db.SQLITE_DB_PATH)
    assert hotspots_db.is_file(), f"official hotspots.db missing at {hotspots_db}"
    before = (hotspots_db.read_bytes(), hotspots_db.stat().st_mtime_ns)
    submit(client)
    after = (hotspots_db.read_bytes(), hotspots_db.stat().st_mtime_ns)
    assert before == after, "citizen submission must never write to hotspots.db"


# ── Frontend / backend multipart contract ────────────────────────────────────

def _app_js_report_field_names() -> set[str]:
    """Field names static/app.js appends to the FormData it POSTs to /reports."""
    source = APP_JS.read_text(encoding="utf-8")
    start = source.index("const formData = new FormData()")
    end = source.index('fetch("/reports"', start)
    return set(re.findall(r'formData\.append\(\s*"([^"]+)"', source[start:end]))


def test_frontend_multipart_names_match_the_backend_signature():
    """Lightweight contract test: the browser's FormData keys must be exactly
    the parameter names POST /reports accepts, so the two cannot silently
    diverge and drop a field on the floor."""
    import inspect

    backend_params = set(inspect.signature(api.create_citizen_report).parameters)
    frontend_fields = _app_js_report_field_names()

    assert frontend_fields, "no FormData.append calls found in static/app.js"
    unknown = frontend_fields - backend_params
    assert not unknown, f"static/app.js sends fields POST /reports does not accept: {sorted(unknown)}"
    assert {"user_query", "photo", "latitude", "longitude", "location_accuracy"} <= frontend_fields


def test_frontend_sends_those_exact_names_and_the_backend_persists_them(client, admin_headers):
    """Post using the names read out of app.js itself, then assert each one landed."""
    fields = _app_js_report_field_names()
    data = {}
    if "user_query" in fields:
        data["user_query"] = PLAIN_DESCRIPTION
    if "latitude" in fields:
        data["latitude"] = "19.9975"
    if "longitude" in fields:
        data["longitude"] = "73.7898"
    if "location_accuracy" in fields:
        data["location_accuracy"] = "12.5"
    files = {"photo": ("photo.jpg", _jpeg(), "image/jpeg")} if "photo" in fields else None

    response = client.post("/reports", data=data, files=files)
    assert response.status_code == 200
    report_id = response.json()["report_id"]

    item = [r for r in client.get("/reports", headers=admin_headers).json()["reports"]
            if r["report_id"] == report_id][0]
    assert item["user_query"] == PLAIN_DESCRIPTION
    assert item["latitude"] == pytest.approx(19.9975)
    assert item["location_accuracy"] == pytest.approx(12.5)
    assert item["image_url"] == f"/reports/{report_id}/image"


# ── The routing decision in the browser (the actual root cause) ──────────────

NODE = shutil.which("node")


def _is_report_intent(query: str, has_photo: bool, has_gps: bool) -> bool:
    """Evaluate the real isReportIntent() from static/app.js under node."""
    script = f"""
      const fs = require("fs");
      const src = fs.readFileSync({json.dumps(str(APP_JS))}, "utf8");
      const s = src.indexOf("function isReportIntent");
      const e = src.indexOf("\\n  function startRequest");
      eval(src.slice(s, e));
      process.stdout.write(String(isReportIntent(
          {json.dumps(query)}, {str(has_photo).lower()}, {str(has_gps).lower()})));
    """
    out = subprocess.run([NODE, "-e", script], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip() == "true"


@pytest.mark.skipif(NODE is None, reason="node is not available")
@pytest.mark.parametrize("description", [
    PLAIN_DESCRIPTION,
    "Mosquito problem near my building, please check",
    "There is dirty water in the empty plot next door",
    "Please look into this",
    "डासांचा त्रास खूप वाढला आहे",
    "यहाँ बहुत मच्छर हैं",
    "",
])
def test_attached_evidence_always_routes_to_the_reports_endpoint(description):
    """A photo or a GPS pin is evidence being filed, whatever the wording.
    Before the fix, every non-empty description here fell through to /ask,
    which sends JSON only and discarded the photo and the coordinates."""
    assert _is_report_intent(description, True, True) is True
    assert _is_report_intent(description, True, False) is True
    assert _is_report_intent(description, False, True) is True


@pytest.mark.skipif(NODE is None, reason="node is not available")
def test_text_only_questions_still_go_to_ask():
    """The fix must not turn ordinary questions into reports."""
    for question in ("what are dengue symptoms", "how do mosquitoes breed",
                     "what is a mosquito hotspot"):
        assert _is_report_intent(question, False, False) is False


@pytest.mark.skipif(NODE is None, reason="node is not available")
def test_text_only_report_keywords_still_route_to_reports():
    for text in ("stagnant water near ward 5", "report: broken drain"):
        assert _is_report_intent(text, False, False) is True
