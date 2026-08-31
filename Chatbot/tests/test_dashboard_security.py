"""Security regressions for the staff verification dashboard rendering boundary."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_PATH = PROJECT_ROOT / "static" / "dashboard.html"


def _dashboard_script() -> str:
    html = DASHBOARD_PATH.read_text(encoding="utf-8")
    match = re.search(r"<script>\s*([\s\S]*?)\s*</script>", html)
    assert match, "dashboard script not found"
    # Do not execute the browser startup path; tests directly invoke the real helpers below.
    return match.group(1).replace("    updateAuthUI();", "")


def _run_dashboard_script(appended_js: str) -> str:
    script = _dashboard_script()
    driver = f"""
const elements = new Map();
function element() {{
  return {{style: {{}}, hidden: false, src: "", value: "", addEventListener() {{}},
    setAttribute() {{}}, getAttribute() {{ return ""; }},
    closest() {{ return null; }}, classList: {{ add() {{}}, remove() {{}} }}}};
}}
["staffTokenInput", "authBtn", "logoutBtn", "authStatusText", "tabReportsBtn", "tabCandidatesBtn", "tabGisBtn",
 "reportsSection", "candidatesSection", "gisSection", "reportsList", "reportsLoading", "refreshBtn",
 "candidatesList", "candidatesLoading", "refreshCandidatesBtn", "gisLoading", "refreshGisBtn",
 "operationalMapSvg", "gisMarkersLayer", "gisAccuracyLayer", "mapGrid", "gisInspectorContent",
 "unmappedList", "gisTotalCount", "gisMappedCount", "gisUnmappedCount", "unmappedCountBadge"]
  .forEach((id) => elements.set(id, element()));
global.window = {{ location: {{ origin: "https://dashboard.test" }} }};
global.document = {{
  getElementById(id) {{ return elements.get(id) || null; }},
  querySelectorAll() {{ return []; }},
  body: {{ contains() {{ return true; }} }},
}};
global.URL = {{ createObjectURL() {{ return "blob:protected-image"; }}, revokeObjectURL() {{}} }};
global.fetch = async () => {{ throw new Error("fetch was not configured"); }};
{script}
{appended_js}
"""
    return subprocess.run(
        ["node"], input=driver, capture_output=True, text=True, encoding="utf-8", check=True
    ).stdout


def test_report_card_escapes_every_untrusted_report_field_at_the_rendering_boundary():
    payload = {
        "report_id": "rpt_0123456789ab",
        "created_at": "2026-08-25T00:00:00+00:00",
        "status": "pending_verification",
        "user_query": "<script>alert(1)</script>",
        "ai_visual_assessment": "<img src=x onerror=alert(1)>",
        "ai_risk_score": "<svg onload=alert(1)>",
        "admin_notes": "</textarea><img src=x onerror=alert(1)>",
        "verified_by": "<script>steal()</script>",
        "verified_at": "2026-08-25T00:00:00+00:00",
        "latitude": 19.9,
        "longitude": 73.8,
        "location_accuracy": 12.5,
        "image_url": None,
        "ai_assessment_snapshot": json.dumps({
            "evidence": ["<script>alert(2)</script>"],
            "confidence": "<img src=x onerror=alert(2)>",
            "limitations": ["</div><svg onload=alert(2)>"]
        }),
    }
    rendered = _run_dashboard_script(
        f"process.stdout.write(renderReportCard({json.dumps(payload)}));"
    )

    assert "<script>alert(1)</script>" not in rendered
    assert "<img src=x onerror=alert(1)>" not in rendered
    assert "</textarea><img" not in rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered
    assert "&lt;img src=x onerror=alert(1)&gt;" in rendered
    assert "&lt;script&gt;alert(2)&lt;/script&gt;" in rendered
    assert "&lt;svg onload=alert(2)&gt;" in rendered
    assert "onclick=" not in rendered


def test_audit_event_renderer_escapes_stored_event_content():
    events = [{
        "event_type": "<img src=x onerror=alert(1)>",
        "timestamp": "2026-08-25T00:00:00+00:00",
        "actor_id": "<script>steal()</script>",
        "actor_type": "staff",
        "previous_status": "pending_verification",
        "new_status": "verified",
        "reason": "<svg onload=alert(1)>",
    }]
    rendered = _run_dashboard_script(
        f"process.stdout.write(renderAuditEvents({json.dumps(events)}));"
    )

    assert "<img src=x onerror=alert(1)>" not in rendered
    assert "<script>steal()</script>" not in rendered
    assert "<svg onload=alert(1)>" not in rendered
    assert "&lt;img src=x onerror=alert(1)&gt;" in rendered
    assert "&lt;script&gt;steal()&lt;/script&gt;" in rendered


def test_candidate_card_escapes_every_untrusted_candidate_field_at_the_rendering_boundary():
    payload = {
        "candidate_id": "cand_0123456789abcdef0123456789abcdef",
        "source_report_id": "rpt_0123456789ab",
        "status": "pending_operational_review",
        "created_at": "2026-08-26T00:00:00+00:00",
        "created_by": "<script>stealUser()</script>",
        "creation_reason": "</textarea><img src=x onerror=alert(1)>",
        "source_type": "citizen_report",
        "source_verification_status": "human_verified",
        "data_classification": "operational",
        "reviewed_at": "2026-08-26T01:00:00+00:00",
        "reviewed_by": "<svg onload=alert(2)>",
        "review_reason": "<script>stealReview()</script>",
        "current_source_report_status": "<img src=y onerror=alert(3)>",
    }
    rendered = _run_dashboard_script(
        f"process.stdout.write(renderCandidateCard({json.dumps(payload)}));"
    )

    assert "<script>stealUser()</script>" not in rendered
    assert "<img src=x onerror=alert(1)>" not in rendered
    assert "<svg onload=alert(2)>" not in rendered
    assert "<script>stealReview()</script>" not in rendered
    assert "<img src=y onerror=alert(3)>" not in rendered
    assert "&lt;script&gt;stealUser()&lt;/script&gt;" in rendered
    assert "&lt;img src=x onerror=alert(1)&gt;" in rendered
    assert "&lt;svg onload=alert(2)&gt;" in rendered
    assert "&lt;script&gt;stealReview()&lt;/script&gt;" in rendered
    assert "&lt;img src=y onerror=alert(3)&gt;" in rendered
    assert "onclick=" not in rendered
    assert "Internal Operational Candidate (Non-Authoritative)" in rendered


def test_candidate_audit_event_renderer_escapes_stored_candidate_event_content():
    events = [{
        "event_type": "<img src=x onerror=alert(1)>",
        "timestamp": "2026-08-26T00:00:00+00:00",
        "actor_id": "<script>steal()</script>",
        "previous_status": "pending_operational_review",
        "new_status": "accepted",
        "reason": "<svg onload=alert(1)>",
    }]
    rendered = _run_dashboard_script(
        f"process.stdout.write(renderCandidateAuditEvents({json.dumps(events)}));"
    )

    assert "<img src=x onerror=alert(1)>" not in rendered
    assert "<script>steal()</script>" not in rendered
    assert "<svg onload=alert(1)>" not in rendered
    assert "&lt;img src=x onerror=alert(1)&gt;" in rendered
    assert "&lt;script&gt;steal()&lt;/script&gt;" in rendered


def test_protected_dashboard_image_is_loaded_by_authorized_fetch_into_a_blob_url():
    output = _run_dashboard_script(
        """
const image = element();
elements.set("report-image-rpt_0123456789ab", image);
let request = null;
activeToken = "field-worker-secret";
fetch = async (url, options) => {
  request = { url, options };
  return { ok: true, blob: async () => ({ type: "image/jpeg" }) };
};
(async () => {
  await loadProtectedImage("rpt_0123456789ab", "/reports/rpt_0123456789ab/image");
  process.stdout.write(JSON.stringify({ request, src: image.src, hidden: image.hidden }));
})();
"""
    )
    result = json.loads(output)

    assert result["request"]["url"] == "https://dashboard.test/reports/rpt_0123456789ab/image"
    assert result["request"]["options"]["headers"] == {"Authorization": "Bearer field-worker-secret"}
    assert result["src"] == "blob:protected-image"
    assert result["hidden"] is False


def test_dashboard_never_persists_staff_token_or_uses_inline_event_handlers():
    html = DASHBOARD_PATH.read_text(encoding="utf-8")
    assert "sessionStorage" not in html
    assert "localStorage" not in html
    assert "onclick=" not in html
    assert "onerror=" not in html
    assert "loadProtectedImage" in html
    assert "URL.createObjectURL" in html


def test_dashboard_renders_honest_historical_ai_gap_and_correct_review_timing():
    output = _run_dashboard_script(
        """
const pending = reviewTiming(
  { status: "pending_verification", created_at: "2026-08-25T10:00:00+00:00" },
  Date.parse("2026-08-25T14:31:00+00:00")
);
const verified = reviewTiming({
  status: "verified", created_at: "2026-08-25T10:00:00+00:00",
  verified_at: "2026-08-25T12:05:00+00:00"
});
const legacy = renderReviewEvidence({ ai_assessment_snapshot: null });
process.stdout.write(JSON.stringify({ pending, verified, legacy }));
"""
    )
    result = json.loads(output)

    assert result["pending"] == {"label": "Pending", "value": "4h 31m"}
    assert result["verified"] == {"label": "Verified after review", "value": "2h 5m"}
    assert "AI assessment unavailable" in result["legacy"]
    assert "backfilled" in result["legacy"]


def test_verified_report_card_renders_candidate_proposal_box_and_pending_report_omits_it():
    verified_payload = {
        "report_id": "rpt_verified123",
        "created_at": "2026-08-25T00:00:00+00:00",
        "status": "verified",
        "user_query": "Confirmed larvae",
        "ai_visual_assessment": "Breeding site",
        "ai_risk_score": "High",
        "admin_notes": "Verified in field.",
        "verified_by": "staff_fw_001",
        "verified_at": "2026-08-25T01:00:00+00:00",
        "latitude": 19.9,
        "longitude": 73.8,
        "location_accuracy": 10.0,
        "image_url": None,
        "ai_assessment_snapshot": None,
    }
    pending_payload = dict(verified_payload, status="pending_verification", report_id="rpt_pending123")

    rendered_verified = _run_dashboard_script(
        f"process.stdout.write(renderReportCard({json.dumps(verified_payload)}));"
    )
    rendered_pending = _run_dashboard_script(
        f"process.stdout.write(renderReportCard({json.dumps(pending_payload)}));"
    )

    assert "candidate-proposal-box" in rendered_verified
    assert "Propose Hotspot Candidate" in rendered_verified
    assert "candidate-proposal-box" not in rendered_pending
    assert "Propose Hotspot Candidate" not in rendered_pending


def test_candidate_inspector_escapes_every_untrusted_field_at_the_rendering_boundary():
    payload = {
        "candidate_id": "cand_0123456789abcdef0123456789abcdef",
        "source_report_id": "rpt_0123456789ab",
        "status": "pending_operational_review",
        "current_source_report_status": "<img src=z onerror=alert(1)>",
        "detected_zone": "<script>alert(zone)</script>",
        "latitude": 19.9975,
        "longitude": 73.7898,
        "location_accuracy": 15.0,
        "has_coordinates": True,
        "creation_reason": "</textarea><img src=x onerror=alert(2)>",
        "created_at": "2026-08-26T00:00:00+00:00",
        "created_by": "<script>stealUser()</script>",
        "reviewed_at": "2026-08-26T01:00:00+00:00",
        "reviewed_by": "<svg onload=alert(3)>",
        "review_reason": "<script>stealReview()</script>",
        "source_type": "citizen_report",
        "source_verification_status": "human_verified",
        "data_classification": "operational",
    }
    rendered = _run_dashboard_script(
        f"process.stdout.write(renderCandidateInspector({json.dumps(payload)}));"
    )

    assert "<script>alert(zone)</script>" not in rendered
    assert "<img src=x onerror=alert(2)>" not in rendered
    assert "<script>stealUser()</script>" not in rendered
    assert "<svg onload=alert(3)>" not in rendered
    assert "<script>stealReview()</script>" not in rendered
    assert "<img src=z onerror=alert(1)>" not in rendered
    assert "&lt;script&gt;alert(zone)&lt;/script&gt;" in rendered
    assert "&lt;img src=x onerror=alert(2)&gt;" in rendered
    assert "&lt;script&gt;stealUser()&lt;/script&gt;" in rendered
    assert "&lt;svg onload=alert(3)&gt;" in rendered
    assert "&lt;script&gt;stealReview()&lt;/script&gt;" in rendered
    assert "onclick=" not in rendered
    assert "Internal Operational Data — NOT Official NMC Surveillance" in rendered


def test_unmapped_candidate_item_escapes_every_untrusted_field():
    payload = {
        "candidate_id": "cand_unmapped_0123456789",
        "source_report_id": "rpt_0123456789ab",
        "current_source_report_status": "<script>badStatus()</script>",
        "detected_zone": "<img src=zone onerror=alert(1)>",
        "creation_reason": "<svg onload=steal()>Drain blocked",
    }
    rendered = _run_dashboard_script(
        f"process.stdout.write(renderUnmappedItem({json.dumps(payload)}));"
    )

    assert "<script>badStatus()</script>" not in rendered
    assert "<img src=zone onerror=alert(1)>" not in rendered
    assert "<svg onload=steal()>" not in rendered
    assert "&lt;script&gt;badStatus()&lt;/script&gt;" in rendered
    assert "&lt;img src=zone onerror=alert(1)&gt;" in rendered
    assert "&lt;svg onload=steal()&gt;" in rendered
    assert "onclick=" not in rendered

