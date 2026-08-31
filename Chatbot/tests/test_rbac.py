"""
Phase 7D — Role-Based Access Control (RBAC) and Security Boundary Tests.

Validates:
1. Core RBAC domain model (Role, Permission, DataClassification, UserContext).
2. Permission matrix enforcement across COMMUNITY, FIELD_WORKER, and ADMIN roles.
3. Token-to-UserContext resolution for bearer tokens and legacy headers.
4. Server-side authorization enforcement across FastAPI endpoints.
5. Non-bypassability: calling APIs directly without credentials fails closed.
6. Public health and surveillance data boundaries under RBAC.
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import api, auth, reports, vision
from src.auth import (
    ANONYMOUS_USER,
    DataClassification,
    Permission,
    PermissionDeniedError,
    Role,
    UserContext,
    resolve_user_from_headers,
)
from src.vision import VisionAssessmentResult


def _image_bytes(fmt: str = "JPEG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), color="blue").save(buf, format=fmt)
    return buf.getvalue()


@pytest.fixture(autouse=True)
def isolated_rbac_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")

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
    auth.create_staff_user(
        staff_id="staff_admin_001",
        name="Admin Test User",
        role=Role.ADMIN,
        token="test-admin-secret",
        scope_zones=None,
    )
    auth.create_staff_user(
        staff_id="staff_fw_001",
        name="Field Worker Test User",
        role=Role.FIELD_WORKER,
        token="test-field-worker-secret",
        scope_zones=None,
    )


@pytest.fixture
def client():
    with TestClient(api.app) as c:
        yield c


@pytest.fixture
def admin_headers():
    return {"Authorization": "Bearer test-admin-secret"}


@pytest.fixture
def field_worker_headers():
    return {"Authorization": "Bearer test-field-worker-secret"}


@pytest.fixture
def legacy_admin_headers():
    return {api.REPORTS_ADMIN_HEADER: "test-admin-secret"}


# ── 1. RBAC Domain Model & Permission Matrix Tests ────────────────────────────

def test_roles_enum_members():
    assert Role.COMMUNITY.value == "community"
    assert Role.FIELD_WORKER.value == "field_worker"
    assert Role.ADMIN.value == "admin"


def test_community_permissions_are_public_safe():
    community_perms = auth.ROLE_PERMISSIONS[Role.COMMUNITY]
    assert Permission.ASK_PUBLIC in community_perms
    assert Permission.SUBMIT_REPORT in community_perms
    assert Permission.VIEW_OWN_REPORTS in community_perms
    assert Permission.VIEW_PUBLIC_GIS in community_perms

    # Negative checks: Community must NOT have staff/admin permissions
    assert Permission.VIEW_REPORTS not in community_perms
    assert Permission.VIEW_REPORT_IMAGES not in community_perms
    assert Permission.VERIFY_REPORTS not in community_perms
    assert Permission.MANAGE_REPORTS not in community_perms
    assert Permission.VIEW_OPERATIONAL_GIS not in community_perms
    assert Permission.VIEW_SENSITIVE_DATA not in community_perms
    assert Permission.VIEW_HOTSPOT_CANDIDATES not in community_perms
    assert Permission.CREATE_HOTSPOT_CANDIDATE not in community_perms
    assert Permission.REVIEW_HOTSPOT_CANDIDATE not in community_perms


def test_field_worker_has_operational_permissions():
    fw_perms = auth.ROLE_PERMISSIONS[Role.FIELD_WORKER]
    # Includes all community permissions
    for p in auth.ROLE_PERMISSIONS[Role.COMMUNITY]:
        assert p in fw_perms

    # Operational capabilities
    assert Permission.VIEW_REPORTS in fw_perms
    assert Permission.VIEW_REPORT_IMAGES in fw_perms
    assert Permission.VERIFY_REPORTS in fw_perms
    assert Permission.VIEW_OPERATIONAL_GIS in fw_perms
    assert Permission.ASK_OPERATIONAL in fw_perms
    assert Permission.VIEW_HOTSPOT_CANDIDATES in fw_perms
    assert Permission.CREATE_HOTSPOT_CANDIDATE in fw_perms

    # Negative checks: Field Worker must NOT have full Admin permissions
    assert Permission.MANAGE_REPORTS not in fw_perms
    assert Permission.VIEW_SENSITIVE_DATA not in fw_perms
    assert Permission.MANAGE_USERS not in fw_perms
    assert Permission.REVIEW_HOTSPOT_CANDIDATE not in fw_perms


def test_admin_has_all_permissions():
    admin_perms = auth.ROLE_PERMISSIONS[Role.ADMIN]
    for perm in Permission:
        assert perm in admin_perms


def test_data_classification_hierarchy():
    assert DataClassification.PUBLIC in auth.ROLE_MAX_CLASSIFICATION[Role.COMMUNITY]
    assert DataClassification.OPERATIONAL not in auth.ROLE_MAX_CLASSIFICATION[Role.COMMUNITY]
    assert DataClassification.SENSITIVE not in auth.ROLE_MAX_CLASSIFICATION[Role.COMMUNITY]

    assert DataClassification.OPERATIONAL in auth.ROLE_MAX_CLASSIFICATION[Role.FIELD_WORKER]
    assert DataClassification.SENSITIVE not in auth.ROLE_MAX_CLASSIFICATION[Role.FIELD_WORKER]

    assert DataClassification.SENSITIVE in auth.ROLE_MAX_CLASSIFICATION[Role.ADMIN]
    assert DataClassification.AUTHORITATIVE in auth.ROLE_MAX_CLASSIFICATION[Role.ADMIN]


# ── 2. UserContext Behavior ───────────────────────────────────────────────────

def test_user_context_require_permission_raises_on_missing():
    user = UserContext(
        role=Role.COMMUNITY,
        user_id="anon",
        permissions=frozenset(auth.ROLE_PERMISSIONS[Role.COMMUNITY]),
        authenticated=False,
    )
    assert user.has_permission(Permission.ASK_PUBLIC) is True
    assert user.has_permission(Permission.VERIFY_REPORTS) is False

    with pytest.raises(PermissionDeniedError) as exc_info:
        user.require_permission(Permission.VERIFY_REPORTS)
    assert "Role 'community' does not have permission 'verify_reports'" in str(exc_info.value)


def test_user_context_can_access_classification():
    community_user = ANONYMOUS_USER
    assert community_user.can_access_classification(DataClassification.PUBLIC) is True
    assert community_user.can_access_classification(DataClassification.OPERATIONAL) is False

    admin_user = UserContext(
        role=Role.ADMIN,
        user_id="admin_1",
        permissions=frozenset(auth.ROLE_PERMISSIONS[Role.ADMIN]),
        authenticated=True,
    )
    assert admin_user.can_access_classification(DataClassification.SENSITIVE) is True


# ── 3. Token Resolution & Identity Mapping ────────────────────────────────────

def test_resolve_unauthenticated_returns_anonymous_community():
    user, supplied = resolve_user_from_headers(None, None)
    assert user.role == Role.COMMUNITY
    assert user.authenticated is False
    assert user.user_id == "anonymous"
    assert supplied is False


def test_resolve_invalid_bearer_token_returns_anonymous():
    user, supplied = resolve_user_from_headers("Bearer wrong-token", None)
    assert user.role == Role.COMMUNITY
    assert user.authenticated is False
    assert supplied is True


def test_resolve_admin_bearer_token():
    user, supplied = resolve_user_from_headers("Bearer test-admin-secret", None)
    assert user.role == Role.ADMIN
    assert user.authenticated is True
    assert user.user_id == "staff_admin_001"
    assert user.display_name == "Admin Test User"
    assert user.has_permission(Permission.MANAGE_REPORTS)
    assert supplied is True


def test_resolve_field_worker_bearer_token():
    user, supplied = resolve_user_from_headers("Bearer test-field-worker-secret", None)
    assert user.role == Role.FIELD_WORKER
    assert user.authenticated is True
    assert user.user_id == "staff_fw_001"
    assert user.display_name == "Field Worker Test User"
    assert user.has_permission(Permission.VERIFY_REPORTS)
    assert not user.has_permission(Permission.MANAGE_REPORTS)
    assert supplied is True


def test_resolve_legacy_header():
    user, supplied = resolve_user_from_headers(None, "test-admin-secret")
    assert user.role == Role.ADMIN
    assert user.authenticated is True
    assert user.user_id == "staff_admin_001"
    assert supplied is True


# ── 4. Server-Side Enforcement (Endpoint Level) ───────────────────────────────

def _submit_sample_report(client: TestClient) -> str:
    r = client.post(
        "/reports",
        data={"user_query": "Stagnant water near Ward 12"},
        files={"photo": ("drain.jpg", _image_bytes("JPEG"), "image/jpeg")},
    )
    assert r.status_code == 200
    return r.json()["report_id"]


def test_community_cannot_list_reports(client):
    _submit_sample_report(client)
    # Direct unauthenticated GET /reports must fail with 401
    resp = client.get("/reports")
    assert resp.status_code == 401
    assert "Staff authorization is required" in resp.json()["detail"]
    assert "ai_assessment_snapshot" not in resp.text


def test_invalid_token_cannot_list_reports(client):
    _submit_sample_report(client)
    resp = client.get("/reports", headers={"Authorization": "Bearer bogus-token"})
    assert resp.status_code == 403
    assert "Staff authorization is invalid" in resp.json()["detail"]


def test_field_worker_can_list_reports(client, field_worker_headers):
    report_id = _submit_sample_report(client)
    resp = client.get("/reports", headers=field_worker_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] >= 1
    assert any(r["report_id"] == report_id for r in data["reports"])


def test_protected_report_image_api_requires_valid_staff_permission_and_returns_image_bytes(
    client, field_worker_headers, admin_headers
):
    report_id = _submit_sample_report(client)
    endpoint = f"/reports/{report_id}/image"

    no_token = client.get(endpoint)
    invalid_token = client.get(endpoint, headers={"Authorization": "Bearer bogus-token"})
    community = client.get(endpoint, headers={"Authorization": "Bearer community-token"})
    field_worker = client.get(endpoint, headers=field_worker_headers)
    admin = client.get(endpoint, headers=admin_headers)

    assert no_token.status_code == 401
    assert invalid_token.status_code == 403
    assert community.status_code == 403
    for authorized in (field_worker, admin):
        assert authorized.status_code == 200
        assert authorized.content.startswith(b"\xff\xd8\xff")
        assert authorized.headers["content-type"] == "image/jpeg"
        assert authorized.headers["x-content-type-options"] == "nosniff"


def test_field_worker_can_verify_report(client, field_worker_headers):
    report_id = _submit_sample_report(client)
    # Unauthenticated fails
    assert client.patch(f"/reports/{report_id}", json={"status": "verified"}).status_code == 401

    # Field worker updates status
    resp = client.patch(
        f"/reports/{report_id}",
        headers=field_worker_headers,
        json={"status": "verified", "admin_notes": "Field worker inspected and confirmed larvae."},
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["status"] == "verified"
    assert payload["verified_by"] == "staff_fw_001"
    assert payload["admin_notes"] == "Field worker inspected and confirmed larvae."


def test_admin_can_perform_all_operations(client, admin_headers):
    report_id = _submit_sample_report(client)

    # List
    assert client.get("/reports", headers=admin_headers).status_code == 200
    # Image
    assert client.get(f"/reports/{report_id}/image", headers=admin_headers).status_code == 200
    # Update
    patch_resp = client.patch(
        f"/reports/{report_id}",
        headers=admin_headers,
        json={"status": "verified", "admin_notes": "Admin approval."},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["verified_by"] == "staff_admin_001"
    # Events audit trail
    events_resp = client.get(f"/reports/{report_id}/events", headers=admin_headers)
    assert events_resp.status_code == 200
    assert events_resp.json()["count"] >= 2


def test_public_endpoints_accessible_without_auth(client):
    # Liveness & Readiness
    assert client.get("/health/live").status_code == 200
    assert client.get("/").status_code == 200
    # Hotspots public data
    hotspots_resp = client.get("/hotspots")
    assert hotspots_resp.status_code == 200
    assert hotspots_resp.json()["source"] == "synthetic_demo_surveillance_database"
    # Citizen report submission
    submit_resp = client.post("/reports", data={"user_query": "Mosquito issue in Cidco"})
    assert submit_resp.status_code == 200
    assert submit_resp.json()["status"] == "pending_verification"
