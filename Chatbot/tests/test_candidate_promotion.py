"""Human-verified citizen report -> hotspot candidate promotion.

Stages kept separate and each asserted here:

    citizen submission -> pending_verification -> human report decision
    -> verified -> explicit candidate promotion -> candidate review
    -> explicit human operational decision (accepted)

`accepted` is an operational human decision about a candidate. It is NOT
publication: nothing in this workflow writes hotspots.db.

Every test uses isolated reports.db / operations.db and drives the real HTTP
API, so authorization is proven server-side.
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

from src import api, auth, db as structured_db, operations, reports, vision
from src.vision import VisionAssessmentResult

ADMIN = {"Authorization": "Bearer admin-token"}
FIELD = {"Authorization": "Bearer fw-token"}
NON_VERIFIED = ["pending_verification", "needs_inspection", "rejected", "duplicate", "dismissed"]
REPORT_EVIDENCE_FIELDS = (
    "user_query", "image_filename", "latitude", "longitude", "location_accuracy",
    "ai_visual_assessment", "ai_risk_score", "ai_assessment_snapshot", "created_at",
    "status", "verified_by", "verified_at", "reviewed_by", "reviewed_at", "admin_notes",
)


def _jpeg() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), color="green").save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def isolated_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(operations, "OPERATIONS_DB_PATH", tmp_path / "operations.db")
    # Maximally persuasive AI: it must still never promote anything by itself.
    monkeypatch.setattr(
        vision.VisionAssessmentClient,
        "assess_image",
        lambda self, image_bytes, user_notes=None: VisionAssessmentResult(
            assessment="possible_breeding_evidence", risk="High",
            evidence=["larvae visible in container"], confidence="high",
            limitations=[], narrative_summary="AI: confirmed breeding site.", success=True,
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


# ── helpers ──────────────────────────────────────────────────────────────────

def submit(client) -> str:
    response = client.post(
        "/reports",
        data={"user_query": "Water collected behind my house",
              "latitude": "19.9975", "longitude": "73.7898", "location_accuracy": "12.5"},
        files={"photo": ("photo.jpg", _jpeg(), "image/jpeg")},
    )
    assert response.status_code == 200
    return response.json()["report_id"]


def set_report(client, report_id, status):
    response = client.patch(f"/reports/{report_id}", headers=ADMIN, json={"status": status, "admin_notes": status})
    assert response.status_code == 200, response.text
    return response.json()


def report_with_status(client, status) -> str:
    report_id = submit(client)
    if status != "pending_verification":
        set_report(client, report_id, status)
    return report_id


def promote(client, report_id, headers=ADMIN):
    return client.post("/hotspot-candidates", headers=headers,
                       json={"source_report_id": report_id, "creation_reason": "Field-verified breeding site."})


def decide_candidate(client, candidate_id, status, headers=ADMIN):
    expected_status = {
        "accepted": "pending_operational_review",
        "rejected": "pending_operational_review",
        "closed": "accepted",
        "pending_operational_review": "closed",
    }[status]
    return client.post(f"/hotspot-candidates/{candidate_id}/decision", headers=headers,
                       json={"status": status, "review_reason": f"Human decision: {status}",
                             "expected_status": expected_status})


def establish_operational_hotspot(client, candidate_id):
    accepted = decide_candidate(client, candidate_id, "accepted")
    assert accepted.status_code == 200, accepted.text
    promoted = client.post(
        f"/hotspot-candidates/{candidate_id}/promote",
        headers=ADMIN,
        json={"promotion_reason": "Explicit human promotion for GIS."},
    )
    assert promoted.status_code == 201, promoted.text
    return promoted.json()


def report_row(report_id) -> dict:
    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        return dict(conn.execute("SELECT * FROM citizen_reports WHERE report_id = ?", (report_id,)).fetchone())


def candidate_count() -> int:
    operations.init_operations_db()
    with sqlite3.connect(operations.OPERATIONS_DB_PATH) as conn:
        return conn.execute("SELECT COUNT(*) FROM hotspot_candidates").fetchone()[0]


def verified_candidate(client) -> tuple[str, str]:
    report_id = report_with_status(client, "verified")
    response = promote(client, report_id)
    assert response.status_code == 201, response.text
    return report_id, response.json()["candidate_id"]


# ── 1. Eligibility: only `verified` may be promoted ─────────────────────────

@pytest.mark.parametrize("status", NON_VERIFIED)
def test_non_verified_report_cannot_create_candidate(client, status):
    report_id = report_with_status(client, status)
    assert report_row(report_id)["status"] == status
    response = promote(client, report_id)
    assert response.status_code == 422
    assert candidate_count() == 0


@pytest.mark.parametrize("status", NON_VERIFIED)
def test_non_verified_report_cannot_be_promoted_in_process_either(client, status):
    """The domain helper enforces eligibility itself, not only the endpoint."""
    report_id = report_with_status(client, status)
    with pytest.raises(operations.CandidateSourceIneligibleError):
        operations.create_candidate(report_id, "direct call", created_by="staff_demo_admin")
    assert candidate_count() == 0


@pytest.mark.parametrize("headers", [ADMIN, FIELD], ids=["admin", "field_worker"])
def test_verified_report_can_be_promoted_by_authorized_human(client, headers):
    report_id = report_with_status(client, "verified")
    response = promote(client, report_id, headers=headers)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == operations.PENDING_OPERATIONAL_REVIEW
    assert body["source_report_id"] == report_id
    assert candidate_count() == 1


def test_high_risk_ai_assessment_alone_cannot_create_candidate(client):
    report_id = submit(client)
    snapshot = json.loads(report_row(report_id)["ai_assessment_snapshot"])
    assert snapshot["risk"] == "High" and snapshot["confidence"] == "high"
    # Submission created nothing operational...
    assert candidate_count() == 0
    # ...and an explicit promotion attempt still fails while no human verified it.
    assert promote(client, report_id).status_code == 422
    assert candidate_count() == 0


def test_verifying_a_report_does_not_auto_create_a_candidate(client):
    report_id = report_with_status(client, "verified")
    assert candidate_count() == 0
    listing = client.get("/reports", headers=ADMIN).json()["reports"]
    assert [r for r in listing if r["report_id"] == report_id][0]["hotspot_candidate"] is None


# ── 2. Authorization ────────────────────────────────────────────────────────

@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer forged"},
                                     {"X-User-Role": "admin", "X-User-Id": "staff_demo_admin"}],
                         ids=["anonymous", "forged_token", "spoofed_headers"])
def test_unauthenticated_promotion_is_denied(client, headers):
    report_id = report_with_status(client, "verified")
    assert promote(client, report_id, headers=headers).status_code in (401, 403)
    assert candidate_count() == 0


def test_submitting_citizen_holding_report_id_cannot_promote(client):
    report_id = report_with_status(client, "verified")
    for headers in ({"Authorization": f"Bearer {report_id}"}, {api.REPORTS_ADMIN_HEADER: report_id}):
        assert promote(client, report_id, headers=headers).status_code in (401, 403)
    assert candidate_count() == 0


def test_anonymous_cannot_read_or_decide_candidates(client):
    _, candidate_id = verified_candidate(client)
    for path in ("/hotspot-candidates", f"/hotspot-candidates/{candidate_id}",
                 f"/hotspot-candidates/{candidate_id}/events", "/operational/hotspot-candidates/gis"):
        assert client.get(path).status_code in (401, 403), path
    assert decide_candidate(client, candidate_id, "accepted", headers={}).status_code in (401, 403)


def test_anonymous_report_listing_never_leaks_candidate_links(client):
    verified_candidate(client)
    assert client.get("/reports").status_code in (401, 403)


def test_operational_acceptance_stays_admin_only(client):
    """Proposal and operational decision are separate permissions."""
    _, candidate_id = verified_candidate(client)
    assert decide_candidate(client, candidate_id, "accepted", headers=FIELD).status_code == 403
    assert decide_candidate(client, candidate_id, "accepted", headers=ADMIN).status_code == 200


# ── 3. Provenance ───────────────────────────────────────────────────────────

def test_candidate_links_to_source_report_and_records_provenance(client):
    report_id = report_with_status(client, "verified")
    created = promote(client, report_id, headers=FIELD).json()

    assert created["source_report_id"] == report_id
    assert created["source_type"] == "citizen_report"
    assert created["created_by"] == "staff_fw"
    assert created["creation_reason"] == "Field-verified breeding site."
    assert created["data_classification"] == "operational"
    assert created["source_verification_status"] == "human_verified"
    assert created["source_verification_status_at_creation"] == "human_verified"
    assert created["current_source_report_status"] == "verified"
    assert created["operational_progression_blocked"] is False

    events = client.get(f"/hotspot-candidates/{created['candidate_id']}/events", headers=ADMIN).json()["events"]
    assert [e["event_type"] for e in events] == ["candidate_created"]
    assert events[0]["actor_id"] == "staff_fw" and events[0]["timestamp"]


def test_source_evidence_stays_reachable_through_the_source_report(client):
    """Candidates reference evidence; they do not copy it. The report keeps the
    image, coordinates, description, AI advisory snapshot and human reviewer."""
    report_id = report_with_status(client, "verified")
    candidate_id = promote(client, report_id).json()["candidate_id"]

    candidate = client.get(f"/hotspot-candidates/{candidate_id}", headers=ADMIN).json()
    source = [r for r in client.get("/reports", headers=ADMIN).json()["reports"]
              if r["report_id"] == candidate["source_report_id"]][0]

    assert source["image_url"] == f"/reports/{report_id}/image"
    assert client.get(source["image_url"], headers=ADMIN).status_code == 200
    assert source["latitude"] == pytest.approx(19.9975)
    assert source["user_query"] == "Water collected behind my house"
    assert json.loads(source["ai_assessment_snapshot"])["risk"] == "High"
    assert source["verified_by"] == "staff_demo_admin" and source["verified_at"]
    assert source["hotspot_candidate"]["candidate_id"] == candidate_id

    # Only a separate explicit promotion makes the stored coordinate snapshot a
    # GIS hotspot; the accepted candidate itself is not plotted.
    establish_operational_hotspot(client, candidate_id)
    gis = client.get("/operational/hotspots/gis", headers=ADMIN).json()
    gis_items = gis.get("hotspots") or []
    assert any(item["candidate_id"] == candidate_id and item["latitude"] == pytest.approx(19.9975)
               for item in gis_items)


def test_promotion_and_candidate_decisions_leave_source_evidence_unchanged(client):
    report_id = report_with_status(client, "verified")
    before = {k: report_row(report_id)[k] for k in REPORT_EVIDENCE_FIELDS}
    candidate_id = promote(client, report_id).json()["candidate_id"]
    decide_candidate(client, candidate_id, "accepted")
    decide_candidate(client, candidate_id, "closed")
    after = {k: report_row(report_id)[k] for k in REPORT_EVIDENCE_FIELDS}
    assert after == before
    assert reports.get_report_image_path(report_id) is not None


# ── 4. Duplicates ───────────────────────────────────────────────────────────

def test_same_report_cannot_create_duplicate_candidates(client):
    report_id, candidate_id = verified_candidate(client)
    for headers in (ADMIN, FIELD):
        duplicate = promote(client, report_id, headers=headers)
        assert duplicate.status_code == 409
    assert candidate_count() == 1
    events = client.get(f"/hotspot-candidates/{candidate_id}/events", headers=ADMIN).json()["events"]
    assert len(events) == 1


def test_rejected_candidate_still_blocks_a_second_candidate_for_the_same_report(client):
    """One candidate per report for life: re-review reopens it, it is never replaced."""
    report_id, candidate_id = verified_candidate(client)
    assert decide_candidate(client, candidate_id, "rejected").status_code == 200
    assert promote(client, report_id).status_code == 409
    assert candidate_count() == 1


# ── 5. Source leaves `verified` ──────────────────────────────────────────────

@pytest.mark.parametrize("new_source_status", ["rejected", "dismissed", "pending_verification"])
def test_source_losing_verification_blocks_operational_progression(client, new_source_status):
    report_id, candidate_id = verified_candidate(client)
    set_report(client, report_id, new_source_status)

    candidate = client.get(f"/hotspot-candidates/{candidate_id}", headers=ADMIN).json()
    assert candidate["current_source_report_status"] == new_source_status
    assert candidate["source_verification_status"] != "human_verified"
    assert candidate["source_verification_status_at_creation"] == "human_verified"
    assert candidate["operational_progression_blocked"] is True
    assert all(e.get("verification_status") != "human_verified" for e in candidate["evidence"])

    listed = client.get("/hotspot-candidates", headers=ADMIN).json()["candidates"][0]
    assert listed["source_verification_status"] != "human_verified"

    # Progression is refused...
    assert decide_candidate(client, candidate_id, "accepted").status_code == 409
    # ...but the human can still close it out, and history is preserved.
    assert decide_candidate(client, candidate_id, "rejected").status_code == 200
    events = client.get(f"/hotspot-candidates/{candidate_id}/events", headers=ADMIN).json()["events"]
    assert [e["event_type"] for e in events] == ["candidate_created", "candidate_rejected"]
    assert candidate_count() == 1


def test_source_marked_duplicate_blocks_progression(client):
    report_id, candidate_id = verified_candidate(client)
    set_report(client, report_id, "pending_verification")
    set_report(client, report_id, "duplicate")
    assert decide_candidate(client, candidate_id, "accepted").status_code == 409
    assert client.get(f"/hotspot-candidates/{candidate_id}", headers=ADMIN).json()["source_verification_status"] == "unverified"


def test_accepted_candidate_can_be_closed_but_not_reopened_after_source_rejected(client):
    report_id, candidate_id = verified_candidate(client)
    assert decide_candidate(client, candidate_id, "accepted").status_code == 200
    set_report(client, report_id, "rejected")

    assert decide_candidate(client, candidate_id, "closed").status_code == 200
    assert decide_candidate(client, candidate_id, "pending_operational_review").status_code == 409


def test_reverified_source_allows_progression_again(client):
    report_id, candidate_id = verified_candidate(client)
    set_report(client, report_id, "pending_verification")
    assert decide_candidate(client, candidate_id, "accepted").status_code == 409
    set_report(client, report_id, "verified")
    assert decide_candidate(client, candidate_id, "accepted").status_code == 200


def test_report_decision_does_not_silently_change_the_candidate(client):
    """The report review and the candidate review are separate stages."""
    report_id, candidate_id = verified_candidate(client)
    set_report(client, report_id, "rejected")
    candidate = client.get(f"/hotspot-candidates/{candidate_id}", headers=ADMIN).json()
    assert candidate["status"] == operations.PENDING_OPERATIONAL_REVIEW
    events = client.get(f"/hotspot-candidates/{candidate_id}/events", headers=ADMIN).json()["events"]
    assert [e["event_type"] for e in events] == ["candidate_created"]


def test_ai_actor_cannot_decide_a_candidate_in_process(client):
    _, candidate_id = verified_candidate(client)
    for actor in ("ai_agent", "system", "", None):
        with pytest.raises(operations.CandidateAuthorityError):
            operations.decide_candidate(candidate_id, "accepted", "model says so",
                                        reviewed_by="vision-model", actor_type=actor,
                                        expected_status="pending_operational_review")


# ── 6. No publication ───────────────────────────────────────────────────────

def test_full_lifecycle_never_modifies_hotspots_db(client):
    hotspots_db = Path(structured_db.SQLITE_DB_PATH)
    assert hotspots_db.is_file()
    before = (hotspots_db.read_bytes(), hotspots_db.stat().st_mtime_ns)
    public_before = client.get("/hotspots").json()

    report_id, candidate_id = verified_candidate(client)
    assert decide_candidate(client, candidate_id, "accepted").status_code == 200
    set_report(client, report_id, "rejected")
    decide_candidate(client, candidate_id, "closed")

    assert (hotspots_db.read_bytes(), hotspots_db.stat().st_mtime_ns) == before
    assert client.get("/hotspots").json() == public_before


def test_accepted_candidate_is_not_exposed_as_a_public_hotspot(client):
    _, candidate_id = verified_candidate(client)
    decide_candidate(client, candidate_id, "accepted")
    public = json.dumps(client.get("/hotspots").json())
    assert candidate_id not in public


# ── 7. Dashboard ────────────────────────────────────────────────────────────

def test_report_listing_links_existing_candidate_for_the_dashboard(client):
    verified_id, candidate_id = verified_candidate(client)
    pending_id = submit(client)
    listing = {r["report_id"]: r for r in client.get("/reports", headers=ADMIN).json()["reports"]}
    assert listing[verified_id]["hotspot_candidate"]["candidate_id"] == candidate_id
    assert listing[verified_id]["hotspot_candidate"]["status"] == operations.PENDING_OPERATIONAL_REVIEW
    assert listing[pending_id]["hotspot_candidate"] is None


def test_dashboard_gates_promotion_and_progression_actions():
    html = (PROJECT_ROOT / "static" / "dashboard.html").read_text(encoding="utf-8")
    # Promotion form only for verified reports without an existing candidate.
    assert "const proposalHtml = (isVerified && !linkedCandidate)" in html
    assert "Hotspot Candidate Exists" in html
    # Accept and re-open are hidden while the source is not verified.
    assert '${isSourceVerified ? `<button class="admin-btn-verify" data-action="decide-candidate"' in html
    assert "(isRejected || isClosed) && isSourceVerified" in html
    # Duplicate conflicts reload instead of silently failing.
    assert "a candidate already exists for this report" in html
    # Provenance shows current vs creation-time verification.
    assert "source_verification_status_at_creation" in html
    # Accepted candidates expose a human-only promotion form to the
    # server-verified admin role, using the existing stale-state contract.
    assert 'isAdmin && isAccepted && !c.operational_hotspot_id' in html
    assert 'data-action="promote-candidate"' in html
    assert 'expected_status: expectedStatus || "accepted"' in html
    assert '/promote`' in html
