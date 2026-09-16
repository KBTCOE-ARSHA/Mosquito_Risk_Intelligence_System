"""Regression coverage for deterministic, repeatable demo bootstrap state."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts import seed_demo
from src import operations, reports
from src.auth import Role, resolve_user_from_headers


@pytest.fixture
def isolated_demo_runtime(tmp_path, monkeypatch):
    reports_db = tmp_path / "reports.db"
    operations_db = tmp_path / "operations.db"
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", reports_db)
    monkeypatch.setattr(operations, "OPERATIONS_DB_PATH", operations_db)
    monkeypatch.setattr(seed_demo, "REPORTS_DB_PATH", reports_db)
    monkeypatch.setattr(seed_demo, "OPERATIONS_DB_PATH", operations_db)
    monkeypatch.setenv("DEMO_ADMIN_TOKEN", "demo-admin-test-token")
    monkeypatch.setenv("DEMO_FIELD_WORKER_TOKEN", "demo-field-test-token")
    return reports_db, operations_db


def _report_events(db_path: Path):
    with sqlite3.connect(db_path) as conn:
        return conn.execute(
            "SELECT report_id, event_type, previous_status, new_status, actor_type, actor_id, reason "
            "FROM report_events ORDER BY report_id, event_id"
        ).fetchall()


def _candidate_state(db_path: Path):
    with sqlite3.connect(db_path) as conn:
        candidates = conn.execute(
            "SELECT candidate_id, source_report_id, status, created_by, reviewed_by "
            "FROM hotspot_candidates ORDER BY candidate_id"
        ).fetchall()
        events = conn.execute(
            "SELECT candidate_id, event_type, previous_status, new_status, actor_id, reason "
            "FROM candidate_events ORDER BY candidate_id, event_id"
        ).fetchall()
    return candidates, events


def test_seed_demo_is_repeatable_and_preserves_demo_workflow(isolated_demo_runtime):
    reports_db, operations_db = isolated_demo_runtime

    first = seed_demo.seed_demo_environment()
    first_report_events = _report_events(reports_db)
    first_candidates, first_candidate_events = _candidate_state(operations_db)

    assert first["cand_1"] == seed_demo.DEMO_PENDING_CANDIDATE_ID
    assert first["cand_2"] == seed_demo.DEMO_ACCEPTED_CANDIDATE_ID
    assert len(first_report_events) == 3
    assert first_candidates == [
        (seed_demo.DEMO_PENDING_CANDIDATE_ID, "rep_demo_west_001", "pending_operational_review", "staff_demo_fw_west", None),
        (seed_demo.DEMO_ACCEPTED_CANDIDATE_ID, "rep_demo_west_002", "accepted", "staff_demo_fw_west", "staff_demo_admin"),
    ]
    assert [event[1] for event in first_candidate_events] == [
        "candidate_created", "candidate_created", "candidate_accepted",
    ]

    admin, admin_supplied = resolve_user_from_headers(
        authorization="Bearer demo-admin-test-token"
    )
    field, field_supplied = resolve_user_from_headers(
        authorization="Bearer demo-field-test-token"
    )
    assert admin_supplied and admin.authenticated and admin.role is Role.ADMIN
    assert admin.user_id == "staff_demo_admin"
    assert field_supplied and field.authenticated and field.role is Role.FIELD_WORKER
    assert field.scope_zones == frozenset({"West", "Central"})

    second = seed_demo.seed_demo_environment()
    assert second["cand_1"] == first["cand_1"]
    assert second["cand_2"] == first["cand_2"]
    assert _report_events(reports_db) == first_report_events
    assert _candidate_state(operations_db) == (first_candidates, first_candidate_events)
