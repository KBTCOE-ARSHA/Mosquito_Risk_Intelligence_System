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
    script = match.group(1)
    startup_call = script.rfind("\n    updateAuthUI();")
    assert startup_call >= 0, "dashboard startup call not found"
    return script[:startup_call] + script[startup_call:].replace("\n    updateAuthUI();", "", 1)


def _run_dashboard_script(appended_js: str) -> str:
    script = _dashboard_script()
    driver = f"""
const elements = new Map();
function element() {{
  return {{style: {{}}, hidden: false, src: "", value: "", innerHTML: "", textContent: "", className: "",
    children: [], attributes: {{}}, dataset: {{}},
    replaceChildren(...nodes) {{ this.children = nodes; this.innerHTML = ""; }},
    appendChild(node) {{ this.children.push(node); }}, addEventListener() {{}},
    setAttribute(name, value) {{ this.attributes[name] = String(value); }},
    getAttribute(name) {{ return this.attributes[name] || ""; }}, querySelector() {{ return null; }},
    scrollIntoView() {{}}, closest() {{ return null; }},
    classList: {{ add() {{}}, remove() {{}} }}}};
}}
["staffTokenInput", "authBtn", "logoutBtn", "authStatusText", "tabReportsBtn", "tabCandidatesBtn", "tabGisBtn",
 "reportsSection", "candidatesSection", "gisSection", "reportsList", "reportsLoading", "refreshBtn",
 "candidatesList", "candidatesLoading", "refreshCandidatesBtn", "gisLoading", "refreshGisBtn",
 "operationalMapSvg", "gisMarkersLayer", "gisAccuracyLayer", "mapGrid", "gisInspectorContent",
 "unmappedList", "gisTotalCount", "gisMappedCount", "gisUnmappedCount", "unmappedCountBadge",
 "gisState", "gisStateTitle", "gisStateDetail", "gisLayout", "gisBrowserCount", "gisSelectedLabel"]
  .forEach((id) => elements.set(id, element()));
global.window = {{ location: {{ origin: "https://dashboard.test" }} }};
global.document = {{
  getElementById(id) {{ return elements.get(id) || null; }},
  createElement() {{ return element(); }},
  createElementNS() {{ return element(); }},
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


def test_logout_or_auth_failure_clears_all_protected_dashboard_state():
    output = _run_dashboard_script(
        """
activeToken = "expired-token";
verifiedSession = {user_id: "staff_admin", role: "admin"};
gisCandidatesCache = [{operational_hotspot_id: "ophs_secret", latitude: 19.9, longitude: 73.8}];
selectedCandidateId = "ophs_secret";
elements.get("reportsList").innerHTML = "protected report reviewer notes";
elements.get("candidatesList").innerHTML = "protected candidate provenance";
elements.get("gisMarkersLayer").innerHTML = "protected marker coordinates";
elements.get("gisAccuracyLayer").innerHTML = "protected accuracy geometry";
elements.get("mapGrid").innerHTML = "protected coordinate labels";
elements.get("unmappedList").innerHTML = "protected unmapped provenance";
elements.get("gisInspectorContent").innerHTML = "protected promoter identity";
elements.get("gisTotalCount").textContent = "7";
elements.get("gisMappedCount").textContent = "6";
elements.get("gisUnmappedCount").textContent = "1";
elements.get("gisBrowserCount").textContent = "7";
elements.get("gisSelectedLabel").textContent = "ophs_secret";
invalidateStaffSession(401);
process.stdout.write(JSON.stringify({
  activeToken,
  verifiedSession,
  cache: gisCandidatesCache,
  selectedCandidateId,
  reports: elements.get("reportsList").innerHTML,
  candidates: elements.get("candidatesList").innerHTML,
  markers: elements.get("gisMarkersLayer").innerHTML,
  accuracy: elements.get("gisAccuracyLayer").innerHTML,
  grid: elements.get("mapGrid").innerHTML,
  unmapped: elements.get("unmappedList").innerHTML,
  inspector: elements.get("gisInspectorContent").innerHTML,
  counts: [elements.get("gisTotalCount").textContent, elements.get("gisMappedCount").textContent,
           elements.get("gisUnmappedCount").textContent, elements.get("unmappedCountBadge").textContent,
           elements.get("gisBrowserCount").textContent],
  selectedLabel: elements.get("gisSelectedLabel").textContent,
}));
"""
    )
    state = json.loads(output)

    assert state["activeToken"] == ""
    assert state["verifiedSession"] is None
    assert state["cache"] == []
    assert state["selectedCandidateId"] is None
    for key in ("reports", "candidates", "markers", "accuracy", "grid", "unmapped", "inspector"):
        assert "protected" not in state[key]
    assert state["counts"] == ["0", "0", "0", "0", "0"]
    assert state["selectedLabel"] == "None"


def test_delayed_protected_responses_cannot_repopulate_dashboard_after_logout():
    """Responses authorized under an old page session must become inert after logout."""
    output = _run_dashboard_script(
        """
(async () => {
  const releases = {};
  global.fetch = (url) => new Promise((resolve) => {
    if (url.includes("/operational/hotspots/gis")) releases.gis = resolve;
    else if (url.includes("/hotspot-candidates")) releases.candidates = resolve;
    else releases.reports = resolve;
  });
  activeToken = "staff-token";
  verifiedSession = {user_id: "staff_admin", role: "admin"};

  const pending = Promise.all([loadReports(), loadCandidates(), loadGisData()]);
  activeToken = "";
  verifiedSession = null;
  updateAuthUI();

  releases.reports({
    status: 200,
    ok: true,
    json: async () => ({
      reports: [{
        report_id: "rpt_0123456789ab",
        created_at: "2026-09-28T00:00:00+00:00",
        status: "pending_verification",
        user_query: "PROTECTED_DELAYED_REPORT",
        image_url: null,
        ai_assessment_snapshot: null,
      }],
    }),
  });
  releases.candidates({
    status: 200,
    ok: true,
    json: async () => ({candidates: [{
      candidate_id: "cand_0123456789abcdef0123456789abcdef",
      source_report_id: "rpt_0123456789ab",
      status: "pending_operational_review",
      creation_reason: "PROTECTED_DELAYED_CANDIDATE",
    }]}),
  });
  releases.gis({
    status: 200,
    ok: true,
    json: async () => ({hotspots: [{
      operational_hotspot_id: "ophs_delayed",
      candidate_id: "cand_0123456789abcdef0123456789abcdef",
      source_report_id: "rpt_0123456789ab",
      status: "promoted",
      detected_zone: "West",
      has_coordinates: false,
      promotion_reason: "PROTECTED_DELAYED_GIS",
    }]}),
  });
  await pending;
  process.stdout.write(JSON.stringify({
    reports: elements.get("reportsList").innerHTML,
    candidates: elements.get("candidatesList").innerHTML,
    gis: elements.get("unmappedList").innerHTML,
    inspector: elements.get("gisInspectorContent").innerHTML,
    gisCache: gisCandidatesCache,
  }));
})().catch((error) => {
  process.stderr.write(error.stack || String(error));
  process.exitCode = 1;
});
"""
    )

    state = json.loads(output)
    serialized = json.dumps(state)
    assert "PROTECTED_DELAYED_REPORT" not in serialized
    assert "PROTECTED_DELAYED_CANDIDATE" not in serialized
    assert "PROTECTED_DELAYED_GIS" not in serialized
    assert "report-card" not in state["reports"]
    assert "candidate-card" not in state["candidates"]
    assert state["gisCache"] == []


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


def test_admin_report_card_supports_explicit_jurisdiction_assignment_without_coordinate_inference():
    report = {
        "report_id": "rpt_unassigned001",
        "created_at": "2026-09-26T00:00:00+00:00",
        "status": "pending_verification",
        "user_query": "Standing water reported",
        "detected_zone": None,
        "zone_source": None,
        "assigned_at": None,
        "assigned_by": None,
        "latitude": 19.9975,
        "longitude": 73.7898,
        "location_accuracy": 9.5,
        "image_url": None,
        "ai_assessment_snapshot": None,
    }
    rendered = _run_dashboard_script(
        "verifiedSession = {role: 'admin'}; assignableReportZones = ['East', 'West']; "
        f"process.stdout.write(renderReportCard({json.dumps(report)}));"
    )

    assert "Assign Jurisdiction" in rendered
    assert 'data-action="assign-jurisdiction"' in rendered
    assert '<option value="West">West</option>' in rendered
    assert "coordinates are not used to infer a zone" in rendered
    assert "Zone: <code>Unassigned</code>" in rendered

    field_rendered = _run_dashboard_script(
        "verifiedSession = {role: 'field_worker'}; assignableReportZones = ['West']; "
        f"process.stdout.write(renderReportCard({json.dumps(report)}));"
    )
    assert 'data-action="assign-jurisdiction"' not in field_rendered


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
verifiedSession = {user_id: "field_worker_1", role: "field_worker"};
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
        "operational_hotspot_id": "ophs_<img src=z onerror=alert(1)>",
        "candidate_id": "cand_<script>badCandidate()</script>",
        "source_report_id": "rpt_<svg onload=badReport()>",
        "status": "<script>badStatus()</script>",
        "detected_zone": "<script>alert(zone)</script>",
        "latitude": 19.9975,
        "longitude": 73.7898,
        "location_accuracy": 15.0,
        "has_coordinates": True,
        "promotion_reason": "</textarea><img src=x onerror=alert(2)>",
        "candidate_decision_reason": "<script>stealReview()</script>",
        "promoted_at": "2026-08-26T00:00:00+00:00",
        "promoted_by": "<script>stealUser()</script>",
        "source_type": "<svg onload=alert(3)>",
        "verification_status": "authoritative",
        "data_classification": "authoritative",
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
    assert "Authoritative operational hotspot" in rendered


def test_unmapped_candidate_item_escapes_every_untrusted_field():
    payload = {
        "operational_hotspot_id": "ophs_<script>badStatus()</script>",
        "candidate_id": "cand_unmapped_0123456789",
        "detected_zone": "<img src=zone onerror=alert(1)>",
        "promotion_reason": "<svg onload=steal()>Drain blocked",
    }
    rendered = _run_dashboard_script(
        f"process.stdout.write(renderUnmappedItem({json.dumps(payload)}));"
    )

    assert "<script>badStatus()</script>" not in rendered
    assert "<img src=zone onerror=alert(1)>" not in rendered
    assert "<svg onload=steal()>" not in rendered
    assert "ophs_&lt;script&gt;badStatus()&lt;/script&gt;" in rendered
    assert "&lt;img src=zone onerror=alert(1)&gt;" in rendered
    assert "&lt;svg onload=steal()&gt;" in rendered
    assert "onclick=" not in rendered


def test_operational_gis_frontend_plots_only_valid_coordinates_and_lists_every_record():
    hotspots = [
        {
            "operational_hotspot_id": "ophs_mapped",
            "candidate_id": "cand_mapped",
            "source_report_id": "rpt_mapped",
            "status": "promoted",
            "detected_zone": "West",
            "latitude": 19.9975,
            "longitude": 73.7898,
            "location_accuracy": 12.5,
            "has_coordinates": True,
            "promotion_reason": "Mapped promotion",
        },
        {
            "operational_hotspot_id": "ophs_missing",
            "candidate_id": "cand_missing",
            "source_report_id": "rpt_missing",
            "status": "promoted",
            "detected_zone": "West",
            "latitude": None,
            "longitude": None,
            "has_coordinates": False,
            "promotion_reason": "Missing coordinates",
        },
        {
            "operational_hotspot_id": "ophs_invalid",
            "candidate_id": "cand_invalid",
            "source_report_id": "rpt_invalid",
            "status": "promoted",
            "detected_zone": "West",
            "latitude": 95,
            "longitude": 73.8,
            "has_coordinates": True,
            "promotion_reason": "Malformed legacy coordinates",
        },
    ]
    output = _run_dashboard_script(
        f"""
activeToken = "authorized-token";
verifiedSession = {{user_id: "staff_admin", role: "admin"}};
fetch = async () => ({{ok: true, status: 200, json: async () => ({{hotspots: {json.dumps(hotspots)}}})}});
(async () => {{
  await loadGisData();
  process.stdout.write(JSON.stringify({{
    cacheSize: gisCandidatesCache.length,
    markerCount: elements.get("gisMarkersLayer").children.length,
    counts: [elements.get("gisTotalCount").textContent, elements.get("gisMappedCount").textContent,
             elements.get("gisUnmappedCount").textContent, elements.get("gisBrowserCount").textContent],
    list: elements.get("unmappedList").innerHTML,
    state: elements.get("gisStateTitle").textContent,
    selected: elements.get("gisSelectedLabel").textContent,
    inspector: elements.get("gisInspectorContent").innerHTML,
  }}));
}})();
"""
    )
    result = json.loads(output)

    assert result["cacheSize"] == 3
    assert result["markerCount"] == 1
    assert result["counts"] == ["3", "1", "2", "3"]
    for hotspot_id in ("ophs_mapped", "ophs_missing", "ophs_invalid"):
        assert hotspot_id in result["list"]
    assert result["list"].count(">Mapped<") == 1
    assert result["list"].count(">Not plotted<") == 2
    assert result["state"] == "1 of 3 hotspots mapped"
    assert result["selected"] == "ophs_mapped"
    assert "ophs_mapped" in result["inspector"]


def test_operational_gis_frontend_renders_snapshot_details_and_selection():
    hotspot = {
        "operational_hotspot_id": "ophs_snapshot",
        "candidate_id": "cand_snapshot",
        "source_report_id": "rpt_snapshot",
        "status": "promoted",
        "detected_zone": "West",
        "zone_source": "human_assigned",
        "assigned_by": "dispatcher_01",
        "assigned_at": "2026-09-26T09:30:00+00:00",
        "boundary_version": None,
        "latitude": None,
        "longitude": None,
        "has_coordinates": False,
        "promotion_reason": "Human promotion after review",
        "candidate_decision_reason": "Accepted after field inspection",
        "promoted_by": "admin_01",
        "promoted_at": "2026-09-26T10:00:00+00:00",
        "source_type": "authoritative_nmc",
        "verification_status": "authoritative",
        "data_classification": "authoritative",
    }
    rendered = _run_dashboard_script(
        f"gisCandidatesCache = [{json.dumps(hotspot)}]; "
        "selectGisCandidate('ophs_snapshot'); "
        "process.stdout.write(JSON.stringify({html: elements.get('gisInspectorContent').innerHTML, "
        "selected: elements.get('gisSelectedLabel').textContent}));"
    )
    result = json.loads(rendered)

    assert result["selected"] == "ophs_snapshot"
    for expected in (
        "Stored jurisdiction",
        "West",
        "human_assigned",
        "dispatcher_01",
        "Not plotted",
        "cand_snapshot",
        "rpt_snapshot",
        "Human promotion after review",
        "Accepted after field inspection",
        "admin_01",
        "authoritative_nmc",
    ):
        assert expected in result["html"]


def test_operational_gis_frontend_has_honest_empty_and_error_states_without_stale_data():
    empty_output = _run_dashboard_script(
        """
activeToken = "authorized-token";
verifiedSession = {user_id: "staff_admin", role: "admin"};
fetch = async () => ({ok: true, status: 200, json: async () => ({hotspots: []})});
(async () => {
  await loadGisData();
  process.stdout.write(JSON.stringify({
    title: elements.get("gisStateTitle").textContent,
    detail: elements.get("gisStateDetail").textContent,
    list: elements.get("unmappedList").innerHTML,
    markers: elements.get("gisMarkersLayer").children.map(node => node.textContent),
  }));
})();
"""
    )
    empty = json.loads(empty_output)
    assert empty["title"] == "No operational hotspots in your current scope"
    assert "server returned no promoted hotspot records" in empty["detail"]
    assert "No promoted operational hotspots" in empty["list"]
    assert "No operational hotspots to map" in empty["markers"]

    error_output = _run_dashboard_script(
        """
activeToken = "authorized-token";
verifiedSession = {user_id: "staff_admin", role: "admin"};
gisCandidatesCache = [{operational_hotspot_id: "ophs_protected"}];
selectedCandidateId = "ophs_protected";
elements.get("gisMarkersLayer").innerHTML = "protected coordinates";
elements.get("unmappedList").innerHTML = "protected provenance";
elements.get("gisInspectorContent").innerHTML = "protected promoter";
fetch = async () => { throw new Error("network offline"); };
(async () => {
  await loadGisData();
  process.stdout.write(JSON.stringify({
    cache: gisCandidatesCache,
    selectedCandidateId,
    title: elements.get("gisStateTitle").textContent,
    detail: elements.get("gisStateDetail").textContent,
    list: elements.get("unmappedList").innerHTML,
    inspector: elements.get("gisInspectorContent").innerHTML,
    markerHtml: elements.get("gisMarkersLayer").innerHTML,
    counts: [elements.get("gisTotalCount").textContent, elements.get("gisMappedCount").textContent,
             elements.get("gisUnmappedCount").textContent],
  }));
})();
"""
    )
    error = json.loads(error_output)
    assert error["cache"] == []
    assert error["selectedCandidateId"] is None
    assert error["title"] == "Unable to load operational GIS"
    assert "network offline" in error["detail"]
    assert error["counts"] == ["0", "0", "0"]
    for field in ("list", "inspector", "markerHtml"):
        assert "protected" not in error[field]


def test_dashboard_cards_render_the_complete_protected_workflow_provenance():
    report_payload = {
        "report_id": "rpt_0123456789ab",
        "created_at": "2026-08-25T00:00:00+00:00",
        "status": "verified",
        "user_query": "Standing water reported",
        "ai_visual_assessment": "Possible breeding evidence",
        "ai_risk_score": "High",
        "ai_assessment_snapshot": {
            "evidence": ["Larvae-shaped objects visible"],
            "confidence": "medium",
            "limitations": ["Image resolution"],
        },
        "admin_notes": "Field inspection confirmed larvae",
        "reviewed_by": "staff_reviewer",
        "reviewed_at": "2026-08-25T01:00:00+00:00",
        "image_url": None,
        "hotspot_candidate": {
            "candidate_id": "cand_0123456789abcdef",
            "status": "accepted",
            "created_by": "staff_proposer",
            "reviewed_by": "staff_decider",
            "reviewed_at": "2026-08-25T02:00:00+00:00",
            "review_reason": "Accepted after inspection",
            "operational_hotspot_id": "ophs_0123456789abcdef",
            "promotion_status": "promoted",
            "promoted_by": "staff_promoter",
            "promoted_at": "2026-08-25T03:00:00+00:00",
            "promotion_reason": "Explicit human promotion",
        },
    }
    candidate_payload = {
        **report_payload["hotspot_candidate"],
        "source_report_id": report_payload["report_id"],
        "created_at": "2026-08-25T01:30:00+00:00",
        "creation_reason": "Verified source",
        "source_type": "citizen_report",
        "source_verification_status": "human_verified",
        "source_verification_status_at_creation": "human_verified",
        "data_classification": "operational",
        "current_source_report_status": "verified",
    }

    rendered_report = _run_dashboard_script(
        f"process.stdout.write(renderReportCard({json.dumps(report_payload)}));"
    )
    rendered_candidate = _run_dashboard_script(
        f"process.stdout.write(renderCandidateCard({json.dumps(candidate_payload)}));"
    )

    for value in (
        "Possible breeding evidence",
        "Larvae-shaped objects visible",
        "Human Review Decision",
        "staff_reviewer",
        "Field inspection confirmed larvae",
        "cand_0123456789abcdef",
        "staff_decider",
        "Accepted after inspection",
        "ophs_0123456789abcdef",
        "staff_promoter",
        "Explicit human promotion",
    ):
        assert value in rendered_report

    for value in (
        "rpt_0123456789ab",
        "Candidate Decision",
        "staff_decider",
        "Accepted after inspection",
        "ophs_0123456789abcdef",
        "staff_promoter",
        "Explicit human promotion",
    ):
        assert value in rendered_candidate

    assert 'data-action="view-candidate"' in rendered_report
    assert 'data-action="view-operational-hotspot"' in rendered_report
    assert 'data-action="view-source-report"' in rendered_candidate
    assert 'data-action="view-operational-hotspot"' in rendered_candidate


def test_missing_optional_workflow_provenance_renders_safe_explicit_fallbacks():
    report = {
        "report_id": "rpt_legacy000001",
        "created_at": "2026-08-25T00:00:00+00:00",
        "status": "pending_verification",
        "user_query": "Legacy report",
        "ai_visual_assessment": None,
        "ai_risk_score": None,
        "ai_assessment_snapshot": None,
        "admin_notes": None,
        "reviewed_by": None,
        "reviewed_at": None,
        "image_url": None,
    }
    candidate = {
        "candidate_id": "cand_legacy000001",
        "source_report_id": "rpt_legacy000001",
        "status": "pending_operational_review",
        "created_at": "2026-08-25T01:00:00+00:00",
        "created_by": "staff_proposer",
        "creation_reason": "Legacy candidate",
        "source_type": "citizen_report",
        "source_verification_status": "human_verified",
        "source_verification_status_at_creation": "human_verified",
        "data_classification": "operational",
        "current_source_report_status": "verified",
        "reviewed_by": None,
        "reviewed_at": None,
        "review_reason": None,
        "operational_hotspot_id": None,
    }

    output = _run_dashboard_script(
        f"process.stdout.write(renderReportCard({json.dumps(report)}) + renderCandidateCard({json.dumps(candidate)}));"
    )

    assert "AI assessment unavailable for this historical report" in output
    assert "Reviewed by: <code>Not recorded</code>" in output
    assert "Reviewed at: Not recorded" in output
    assert "Admin notes: None recorded" in output
    assert "Decision actor: <code>Not recorded</code>" in output
    assert "Decision time: Not recorded" in output
    assert "Decision reason:</strong> None recorded" in output
    assert ">undefined<" not in output
    assert ">null<" not in output


def test_server_verified_admin_sees_explicit_promotion_action_only_when_eligible():
    candidate = {
        "candidate_id": "cand_promote_012345",
        "source_report_id": "rpt_promote_012345",
        "status": "accepted",
        "created_at": "2026-09-22T00:00:00+00:00",
        "created_by": "staff_proposer",
        "creation_reason": "Human verified source",
        "source_type": "citizen_report",
        "source_verification_status": "human_verified",
        "source_verification_status_at_creation": "human_verified",
        "data_classification": "operational",
        "current_source_report_status": "verified",
        "reviewed_by": "staff_admin",
        "reviewed_at": "2026-09-22T00:05:00+00:00",
        "review_reason": "Accepted after review",
        "operational_hotspot_id": None,
    }
    encoded = json.dumps(candidate)
    output = _run_dashboard_script(
        f"verifiedSession = {{role: 'admin'}}; process.stdout.write(renderCandidateCard({encoded}));"
    )
    community_output = _run_dashboard_script(
        f"verifiedSession = null; process.stdout.write(renderCandidateCard({encoded}));"
    )

    assert "Promote to Authoritative Operational Hotspot" in output
    assert 'data-action="promote-candidate"' in output
    assert 'data-expected-status="accepted"' in output
    assert "does not publish the hotspot to public GIS" in output
    assert "Promote to Authoritative Operational Hotspot" not in community_output


def test_promoted_candidate_card_labels_only_the_linked_hotspot_authoritative():
    candidate = {
        "candidate_id": "cand_promoted_012345",
        "source_report_id": "rpt_promoted_012345",
        "status": "accepted",
        "created_at": "2026-09-22T00:00:00+00:00",
        "created_by": "staff_proposer",
        "creation_reason": "Human verified source",
        "source_type": "citizen_report",
        "source_verification_status": "human_verified",
        "source_verification_status_at_creation": "human_verified",
        "data_classification": "operational",
        "current_source_report_status": "verified",
        "reviewed_by": "staff_admin",
        "reviewed_at": "2026-09-22T00:05:00+00:00",
        "review_reason": "Accepted after review",
        "operational_hotspot_id": "ophs_promoted_012345",
        "promotion_status": "promoted",
        "promoted_by": "staff_admin",
        "promoted_at": "2026-09-22T00:06:00+00:00",
        "promotion_reason": "Explicit human promotion",
    }

    output = _run_dashboard_script(
        f"verifiedSession = {{role: 'admin'}}; process.stdout.write(renderCandidateCard({json.dumps(candidate)}));"
    )

    assert "Explicitly promoted" in output
    assert "linked operational hotspot below is authoritative" in output
    assert "is not automatically public" in output
    assert "Not in hotspots.db or public GIS" not in output
    assert "Promote to Authoritative Operational Hotspot" not in output

