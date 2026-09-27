"""Focused contracts for the ARSHA client-facing UI polish."""

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.system_responses import SYSTEM_METADATA, SystemResponseGenerator


STATIC = ROOT / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
APP = (STATIC / "app.js").read_text(encoding="utf-8")
CSS = (STATIC / "style.css").read_text(encoding="utf-8")
DASHBOARD = (STATIC / "dashboard.html").read_text(encoding="utf-8")
DEMO_MAP = (STATIC / "map.html").read_text(encoding="utf-8")


def test_primary_client_surfaces_use_arsha_branding():
    for surface in (INDEX, DASHBOARD, DEMO_MAP):
        assert "ARSHA" in surface
        assert "Mosquito RAG" not in surface
    assert "<title>ARSHA" in INDEX
    assert '<span class="brand-name">ARSHA</span>' in INDEX
    assert SYSTEM_METADATA["name"] == "ARSHA"
    assert "I am ARSHA" in SystemResponseGenerator().get_capabilities_response()


def test_existing_send_upload_and_location_contracts_remain_wired():
    for control_id in ("askForm", "questionInput", "sendBtn", "photoBtn", "photoInput", "cameraBtn", "gpsBtn"):
        assert f'id="{control_id}"' in INDEX
        assert f'getElementById("{control_id}")' in APP
    assert 'askForm.addEventListener("submit"' in APP
    assert 'fetch("/ask"' in APP
    assert 'fetch("/reports"' in APP
    assert 'formData.append("photo", attachedPhotoFile)' in APP
    assert 'formData.append("latitude", attachedGpsLocation.latitude)' in APP
    assert 'formData.append("longitude", attachedGpsLocation.longitude)' in APP


def test_role_auth_failure_and_logout_clear_protected_state():
    assert 'fetch("/auth/session"' in APP
    assert 'sessionStorage.removeItem(STAFF_TOKEN_KEY)' in APP
    assert 'currentRole = "citizen"' in APP
    assert "resetConversationContextForRole();" in APP
    assert "function invalidateStaffSession(status)" in DASHBOARD
    assert 'activeToken = ""' in DASHBOARD
    assert "releaseProtectedImages();" in DASHBOARD
    assert 'logoutBtn.addEventListener("click"' in DASHBOARD


def test_role_sensitive_navigation_keeps_backend_authorization_authoritative():
    assert 'currentRole === "field_worker"' in APP
    assert 'currentRole === "administrator"' in APP
    assert 'headers.Authorization = `Bearer ${staffToken}`' in APP
    assert 'dashboardHref + "#reports"' in APP
    assert 'dashboardHref + "#candidates"' in APP
    assert 'dashboardHref + "#gis"' in APP
    assert "safeCitizenAssistantData" in APP
    assert "safeCitizenConversation" in APP
    assert "image_url" not in APP[APP.index("function safeCitizenConversation"):APP.index("function loadConversationsFromStorage")]


def test_disclosures_and_evidence_remain_available_without_dominating_chat():
    assert 'id="sovereigntyPanel"' in INDEX
    assert 'id="sovereigntyToggleBtn"' in INDEX
    assert "synthetic demo figures" in INDEX
    assert "AI output is advisory" in INDEX
    assert "evidence-details" in APP
    assert "data_provenance" in APP
    assert "not official Nashik surveillance records" in APP
    assert "NOT OFFICIAL NMC SURVEILLANCE" in DEMO_MAP
    assert "transform: translateX(100%)" in CSS
    assert ".sovereignty-panel.open" in CSS


def test_drawers_and_dialogs_are_keyboard_accessible():
    assert 'aria-controls="sidebar"' in INDEX
    assert 'aria-controls="sovereigntyPanel"' in INDEX
    assert INDEX.count('aria-expanded="false"') >= 2
    assert 'aria-modal="true"' in INDEX
    assert 'event.key !== "Escape"' in APP
    assert 'sovereigntyCloseBtn.focus()' in APP
    assert 'sidebarCloseBtn.focus()' in APP
    assert 'setAttribute("aria-hidden", "false")' in APP
    assert 'setAttribute("aria-hidden", "true")' in APP


def test_responsive_structure_uses_collapsible_drawers_not_three_columns():
    assert ".sidebar.open" in CSS
    assert "transform: translateX(-100%)" in CSS
    assert "@media (max-width: 768px)" in CSS
    assert "@media (max-width: 520px)" in CSS
    assert "min-width: 0" in CSS
    assert "grid-template-columns: repeat(2, minmax(0, 1fr))" in CSS
    assert "grid-template-columns: 1fr" in CSS
    assert "chatStream.scrollTop = 0" in APP

