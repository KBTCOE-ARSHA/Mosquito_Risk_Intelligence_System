"""
Phase 7G — Unit tests for individual staff identity and staff CLI management.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import api, auth, reports, staff_cli
from src.auth import Role, UserContext, create_staff_user, hash_token, init_staff_db, is_staff_configured


@pytest.fixture(autouse=True)
def isolated_staff_runtime(tmp_path, monkeypatch):
    db_path = tmp_path / "reports.db"
    uploads_path = tmp_path / "uploads"
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", db_path)
    monkeypatch.setattr(reports, "UPLOADS_DIR", uploads_path)
    monkeypatch.setattr(staff_cli, "REPORTS_DB_PATH", db_path)
    reports.init_reports_db()


@pytest.fixture
def client():
    with TestClient(api.app) as test_client:
        yield test_client


def test_init_staff_db_creates_table_and_indexes():
    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "staff_users" in tables
        indexes = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        assert "idx_staff_users_token_hash" in indexes
        assert "idx_staff_users_active" in indexes


def test_raw_token_never_stored_in_database():
    raw_token = "super-secret-token-12345"
    create_staff_user(
        staff_id="staff_sec_01",
        name="Security Test Officer",
        role=Role.ADMIN,
        token=raw_token,
    )
    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM staff_users WHERE staff_id = 'staff_sec_01'").fetchone()
        row_dict = dict(row)

    assert raw_token not in str(row_dict.values())
    assert row_dict["token_hash"] == hash_token(raw_token)


def test_token_resolution_matches_individual_identity():
    create_staff_user(
        staff_id="staff_priya",
        name="Dr. Priya Deshmukh",
        role=Role.ADMIN,
        token="priya-admin-secret",
    )
    user, supplied = auth.resolve_user_from_headers(authorization="Bearer priya-admin-secret")
    assert supplied is True
    assert user.authenticated is True
    assert user.role == Role.ADMIN
    assert user.user_id == "staff_priya"
    assert user.display_name == "Dr. Priya Deshmukh"
    assert user.scope_zones is None


def test_revoked_token_fails_immediately():
    create_staff_user(
        staff_id="staff_ramesh",
        name="Ramesh Patil",
        role=Role.FIELD_WORKER,
        token="ramesh-field-secret",
        is_active=True,
    )
    user, supplied = auth.resolve_user_from_headers(authorization="Bearer ramesh-field-secret")
    assert user.authenticated is True

    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        conn.execute("UPDATE staff_users SET is_active = 0 WHERE staff_id = 'staff_ramesh'")

    user_revoked, supplied = auth.resolve_user_from_headers(authorization="Bearer ramesh-field-secret")
    assert user_revoked.authenticated is False
    assert user_revoked.user_id == "anonymous"
    assert supplied is True


def test_staff_cli_bootstrap(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ADMIN_TOKEN", "bootstrap-seed-secret")
    staff_cli.cmd_bootstrap(staff_cli.argparse.Namespace(name="Bootstrap Admin"))

    captured = capsys.readouterr()
    assert "Bootstrap admin created successfully" in captured.out
    assert "staff_id:  staff_" in captured.out

    with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
        admin_row = conn.execute("SELECT * FROM staff_users WHERE role = 'admin'").fetchone()
        assert admin_row is not None


def test_staff_cli_create_and_list(capsys):
    admin_tok = "admin-secret-token"
    create_staff_user(
        staff_id="staff_admin_root",
        name="Root Admin",
        role=Role.ADMIN,
        token=admin_tok,
    )

    create_args = staff_cli.argparse.Namespace(
        name="Sunil Gaikwad",
        role="field_worker",
        scope_zones="West,Central",
        admin_token=admin_tok,
    )
    staff_cli.cmd_create(create_args)
    captured = capsys.readouterr()
    assert "Staff user created successfully" in captured.out
    assert "Sunil Gaikwad" in captured.out

    list_args = staff_cli.argparse.Namespace(admin_token=admin_tok)
    staff_cli.cmd_list(list_args)
    list_captured = capsys.readouterr()
    assert "Root Admin" in list_captured.out
    assert "Sunil Gaikwad" in list_captured.out


def test_staff_cli_revoke_and_rotate(capsys):
    admin_tok = "admin-secret-token"
    create_staff_user(
        staff_id="staff_admin_root",
        name="Root Admin",
        role=Role.ADMIN,
        token=admin_tok,
    )
    create_staff_user(
        staff_id="staff_fw_target",
        name="Target Worker",
        role=Role.FIELD_WORKER,
        token="target-old-token",
    )

    rotate_args = staff_cli.argparse.Namespace(
        staff_id="staff_fw_target",
        admin_token=admin_tok,
    )
    staff_cli.cmd_rotate(rotate_args)
    rotate_cap = capsys.readouterr()
    assert "Token rotated for 'staff_fw_target'" in rotate_cap.out

    user_old, _ = auth.resolve_user_from_headers(authorization="Bearer target-old-token")
    assert user_old.authenticated is False

    revoke_args = staff_cli.argparse.Namespace(
        staff_id="staff_fw_target",
        admin_token=admin_tok,
    )
    staff_cli.cmd_revoke(revoke_args)
    revoke_cap = capsys.readouterr()
    assert "revoked successfully" in revoke_cap.out


def test_audit_event_records_individual_staff_id(client):
    create_staff_user(
        staff_id="staff_inspector_99",
        name="Inspector Suresh",
        role=Role.FIELD_WORKER,
        token="suresh-secret-99",
    )
    submit_resp = client.post("/reports", data={"user_query": "Ditch water in Panchavati"})
    assert submit_resp.status_code == 200
    report_id = submit_resp.json()["report_id"]

    patch_resp = client.patch(
        f"/reports/{report_id}",
        headers={"Authorization": "Bearer suresh-secret-99"},
        json={"status": "verified", "admin_notes": "Larvae confirmed in drain."},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["verified_by"] == "staff_inspector_99"

    events = reports.list_report_events(report_id)
    verified_events = [e for e in events if e["event_type"] == "verified"]
    assert len(verified_events) == 1
    assert verified_events[0]["actor_id"] == "staff_inspector_99"
    assert verified_events[0]["actor_type"] == "staff"
