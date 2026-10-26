"""Citizen vs admin RBAC, demo-ready and proven on the server.

The central test follows ONE report ID through both identities:

    citizen submit -> citizen protected read denied -> admin read succeeds
    -> admin review succeeds -> citizen still cannot touch the protected workflow

Every denial is asserted by a direct API call, so nothing depends on the UI
hiding a control. The demo admin credential is the Bearer token
NMC-DEMO-ADMIN-2026, provisioned into an isolated reports.db for the test.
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
from src.vision import VisionAssessmentResult

DEMO_ADMIN_TOKEN = "NMC-DEMO-ADMIN-2026"
ADMIN = {"Authorization": f"Bearer {DEMO_ADMIN_TOKEN}"}
CITIZEN = {}  # a citizen has no credential at all

# Everything a citizen might try without a token, including forged identity claims.
CITIZEN_ATTEMPTS = {
    "anonymous": {},
    "spoofed_role_headers": {
        "X-Role": "admin", "X-User-Role": "administrator",
        "X-User-Id": "staff_demo_admin", "X-Staff-Id": "staff_demo_admin",
        "X-Chatbot-User-Context": json.dumps({"role": "admin", "user_id": "staff_demo_admin"}),
    },
    "guessed_token": {"Authorization": "Bearer NMC-DEMO-ADMIN-2025"},
    "empty_bearer": {"Authorization": "Bearer "},
    "basic_scheme": {"Authorization": "Basic YWRtaW46YWRtaW4="},
    "sql_like_token": {"Authorization": "Bearer ' OR '1'='1"},
}


def _jpeg() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), color="green").save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def isolated_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(operations, "OPERATIONS_DB_PATH", tmp_path / "operations.db")
    monkeypatch.setattr(
        vision.VisionAssessmentClient,
        "assess_image",
        lambda self, image_bytes, user_notes=None: VisionAssessmentResult(
            assessment="possible_breeding_evidence", risk="High",
            evidence=["open container with standing water"], confidence="high",
            limitations=["larvae not directly visible"],
            narrative_summary="AI advisory: possible breeding evidence.", success=True,
        ),
    )
    reports.init_reports_db()
    auth.create_staff_user(staff_id="staff_demo_admin", name="Demo Admin", role=auth.Role.ADMIN,
                           token=DEMO_ADMIN_TOKEN, scope_zones=None)


@pytest.fixture
def client():
    with TestClient(api.app, raise_server_exceptions=False) as test_client:
        yield test_client


def _citizen_protected_calls(report_id: str, candidate_id: str | None):
    calls = [
        ("GET", "/reports", None),
        ("GET", f"/reports/{report_id}/image", None),
        ("GET", f"/reports/{report_id}/events", None),
        ("PATCH", f"/reports/{report_id}", {"status": "verified", "admin_notes": "self-approved"}),
        ("POST", "/hotspot-candidates", {"source_report_id": report_id, "creation_reason": "citizen escalation"}),
        ("GET", "/hotspot-candidates", None),
        ("GET", "/operational/hotspot-candidates/gis", None),
    ]
    if candidate_id:
        calls += [
            ("GET", f"/hotspot-candidates/{candidate_id}", None),
            ("GET", f"/hotspot-candidates/{candidate_id}/events", None),
            ("POST", f"/hotspot-candidates/{candidate_id}/decision",
             {"status": "accepted", "review_reason": "citizen escalation",
              "expected_status": "pending_operational_review"}),
        ]
    return calls


def _assert_citizen_denied_everywhere(client, report_id, candidate_id=None):
    for who, headers in CITIZEN_ATTEMPTS.items():
        for method, path, body in _citizen_protected_calls(report_id, candidate_id):
            response = client.request(method, path, headers=headers, json=body)
            assert response.status_code in (401, 403), (
                f"{who} {method} {path} -> {response.status_code}: {response.text[:200]}"
            )
            # Clean denial: a short detail, never report data, never a 500.
            payload = response.json()
            assert set(payload) == {"detail"}, f"{who} {method} {path} leaked {sorted(payload)}"
            assert isinstance(payload["detail"], str) and "Water collected" not in payload["detail"]


# ── The single-report end-to-end story ──────────────────────────────────────

def test_one_report_through_citizen_and_admin_access_modes(client):
    # 1. Citizen submits without any credential.
    submitted = client.post(
        "/reports",
        data={"user_query": "Water collected behind my house",
              "latitude": "19.9975", "longitude": "73.7898", "location_accuracy": "12.5"},
        files={"photo": ("photo.jpg", _jpeg(), "image/jpeg")},
    )
    assert submitted.status_code == 200
    receipt = submitted.json()
    report_id = receipt["report_id"]
    assert receipt["status"] == "pending_verification"
    for protected in ("latitude", "longitude", "image_url", "image_filename", "user_query"):
        assert protected not in receipt

    # 2. The same citizen cannot read, review or promote that report.
    _assert_citizen_denied_everywhere(client, report_id)
    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        assert conn.execute("SELECT status FROM citizen_reports WHERE report_id = ?",
                            (report_id,)).fetchone()[0] == "pending_verification"

    # 3. Admin reads the full review evidence for that exact report.
    listing = client.get("/reports", headers=ADMIN)
    assert listing.status_code == 200
    item = [r for r in listing.json()["reports"] if r["report_id"] == report_id][0]
    assert item["user_query"] == "Water collected behind my house"
    assert item["latitude"] == pytest.approx(19.9975)
    assert item["longitude"] == pytest.approx(73.7898)
    assert item["location_accuracy"] == pytest.approx(12.5)
    assert item["image_url"] == f"/reports/{report_id}/image"
    assert item["ai_risk_score"] == "High"
    assert json.loads(item["ai_assessment_snapshot"])["assessment"] == "possible_breeding_evidence"
    image = client.get(item["image_url"], headers=ADMIN)
    assert image.status_code == 200 and image.content[:2] == b"\xff\xd8"

    # 4. Admin reviews it (human decision) and promotes the verified report.
    reviewed = client.patch(f"/reports/{report_id}", headers=ADMIN,
                            json={"status": "verified", "admin_notes": "Confirmed on site",
                                  "expected_status": "pending_verification"})
    assert reviewed.status_code == 200
    assert reviewed.json()["reviewed_by"] == "staff_demo_admin"
    promoted = client.post("/hotspot-candidates", headers=ADMIN,
                           json={"source_report_id": report_id, "creation_reason": "Verified breeding site"})
    assert promoted.status_code == 201
    candidate_id = promoted.json()["candidate_id"]
    detail = client.get(f"/hotspot-candidates/{candidate_id}", headers=ADMIN)
    assert detail.status_code == 200 and detail.json()["source_report_id"] == report_id
    assert client.get("/operational/hotspot-candidates/gis", headers=ADMIN).status_code == 200

    # 5. The citizen still cannot reach any of it — now including the candidate.
    _assert_citizen_denied_everywhere(client, report_id, candidate_id)
    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        assert conn.execute("SELECT status FROM citizen_reports WHERE report_id = ?",
                            (report_id,)).fetchone()[0] == "verified"
    events = client.get(f"/reports/{report_id}/events", headers=ADMIN).json()["events"]
    assert [(e["event_type"], e["actor_id"]) for e in events] == [
        ("submitted", "anonymous"), ("verified", "staff_demo_admin"),
    ]


# ── Public capabilities remain available to the citizen ─────────────────────

def test_citizen_public_capabilities_work_without_a_token(client):
    assert client.get("/hotspots").status_code == 200
    assert client.post("/reports", data={"user_query": "Mosquito swarm near the park"}).status_code == 200


def test_anonymous_public_question_is_answered(client, monkeypatch):
    """Public /ask works anonymously and runs as the anonymous community user."""
    seen = {}

    class _Pipeline:
        def answer(self, question, language="auto", request_id=None, user_context=None):
            seen["user"] = user_context
            return {"answer": "Dengue spreads via Aedes mosquitoes.", "sources": [],
                    "metadata": {"route": "rag"}, "capability": "RAG", "evidence": []}

    monkeypatch.setattr(api, "_pipeline", _Pipeline())
    response = client.post("/ask", json={"question": "How does dengue spread?"})
    assert response.status_code == 200
    assert response.json()["answer"]
    assert seen["user"] is auth.ANONYMOUS_USER


def test_spoofed_identity_on_ask_stays_anonymous(client, monkeypatch):
    seen = {}

    class _Pipeline:
        def answer(self, question, language="auto", request_id=None, user_context=None):
            seen["user"] = user_context
            return {"answer": "ok", "sources": [], "metadata": {"route": "rag"}, "capability": "RAG", "evidence": []}

    monkeypatch.setattr(api, "_pipeline", _Pipeline())
    response = client.post("/ask", json={"question": "hi", "role": "admin", "authenticated": True},
                           headers=CITIZEN_ATTEMPTS["spoofed_role_headers"])
    assert response.status_code == 200
    assert seen["user"] is auth.ANONYMOUS_USER
    assert client.post("/ask", json={"question": "hi"},
                       headers=CITIZEN_ATTEMPTS["guessed_token"]).status_code == 401


# ── Server-verified access mode for the UI ──────────────────────────────────

def test_session_endpoint_reports_citizen_mode_without_token(client):
    for who in ("anonymous", "spoofed_role_headers"):
        response = client.get("/auth/session", headers=CITIZEN_ATTEMPTS[who])
        assert response.status_code == 200
        body = response.json()
        assert body["access_mode"] == "citizen"
        assert body["authenticated"] is False and body["user_id"] is None
        assert "verify_reports" not in body["permissions"]


def test_session_endpoint_reports_verified_admin_mode(client):
    body = client.get("/auth/session", headers=ADMIN).json()
    assert body["access_mode"] == "staff"
    assert body["role"] == "admin" and body["user_id"] == "staff_demo_admin"
    assert {"view_reports", "view_report_images", "verify_reports",
            "create_hotspot_candidate", "review_hotspot_candidate"} <= set(body["permissions"])
    assert DEMO_ADMIN_TOKEN not in json.dumps(body)


@pytest.mark.parametrize("who", ["guessed_token", "empty_bearer", "basic_scheme", "sql_like_token"])
def test_session_endpoint_rejects_invalid_tokens_cleanly(client, who):
    response = client.get("/auth/session", headers=CITIZEN_ATTEMPTS[who])
    # A supplied-but-wrong credential is never shown as any session.
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid authorization token."}


def test_session_endpoint_grants_nothing_by_itself(client):
    """Calling it does not change what any protected endpoint allows."""
    client.get("/auth/session", headers=ADMIN)
    assert client.get("/reports").status_code == 401


# ── Token hygiene in the browser ────────────────────────────────────────────

def test_admin_token_is_never_written_to_url_or_local_storage():
    app_js = (PROJECT_ROOT / "static" / "app.js").read_text(encoding="utf-8")
    dashboard = (PROJECT_ROOT / "static" / "dashboard.html").read_text(encoding="utf-8")
    for source in (app_js, dashboard):
        assert "localStorage.setItem(STAFF_TOKEN_KEY" not in source
        assert not re.search(r"localStorage\.setItem\([^)]*[Tt]oken", source)
        assert not re.search(r"[?&]token=\$\{", source), "token interpolated into a URL"
    # Stale tokens from an older build are actively purged.
    assert "localStorage.removeItem(STAFF_TOKEN_KEY)" in app_js
    # The dashboard keeps the token in memory only and strips ?token= from the address bar.
    assert "sessionStorage.setItem" not in dashboard and "localStorage.setItem" not in dashboard
    assert 'cleanUrl.searchParams.delete("token")' in dashboard


def test_ui_access_mode_comes_from_the_server_not_the_typed_token():
    app_js = (PROJECT_ROOT / "static" / "app.js").read_text(encoding="utf-8")
    dashboard = (PROJECT_ROOT / "static" / "dashboard.html").read_text(encoding="utf-8")
    assert 'fetch("/auth/session"' in app_js
    assert "fetch(`${API_BASE}/auth/session`" in dashboard
    assert "Access mode: STAFF" in dashboard and "Access mode: PUBLIC" in dashboard
    assert "Citizen (public access)" in app_js
    # A remembered staff role without a session token falls back to citizen.
    assert 'if (currentRole !== "citizen" && !sessionStorage.getItem(STAFF_TOKEN_KEY))' in app_js


def test_demo_does_not_touch_official_hotspots_db(client):
    hotspots_db = Path(structured_db.SQLITE_DB_PATH)
    before = (hotspots_db.read_bytes(), hotspots_db.stat().st_mtime_ns)
    test_one_report_through_citizen_and_admin_access_modes(client)
    assert (hotspots_db.read_bytes(), hotspots_db.stat().st_mtime_ns) == before
