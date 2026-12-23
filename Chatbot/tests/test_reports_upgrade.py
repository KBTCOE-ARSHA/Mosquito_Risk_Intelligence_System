from concurrent.futures import ThreadPoolExecutor
import sqlite3
import threading

import pytest

from src import reports


@pytest.fixture
def legacy(tmp_path, monkeypatch):
    path = tmp_path / "legacy.db"
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", path)
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "photos")
    with sqlite3.connect(path) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("CREATE TABLE citizen_reports (report_id TEXT PRIMARY KEY, created_at TEXT, status TEXT)")
        conn.execute("INSERT INTO citizen_reports VALUES ('demo','today','pending_verification')")
    return path


def test_simultaneous_upgrade(legacy):
    barrier = threading.Barrier(6)

    def migrate(_):
        barrier.wait(timeout=5)
        reports.init_reports_db()

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(migrate, range(6)))
    with sqlite3.connect(legacy) as conn:
        assert reports._reports_schema_ready(conn)
        assert conn.execute("SELECT report_id, updated_at FROM citizen_reports").fetchall() == [
            ("demo", "today")]


def test_invalid_legacy_row_rolls_back_schema_and_data(legacy):
    with sqlite3.connect(legacy) as conn:
        conn.execute("UPDATE citizen_reports SET status='unexpected'")
    with pytest.raises(sqlite3.IntegrityError):
        reports.init_reports_db()
    with sqlite3.connect(legacy) as conn:
        assert conn.execute("SELECT * FROM citizen_reports").fetchone() == ("demo", "today", "unexpected")


def test_expired_retry_mapping_preserves_report_and_event(legacy, monkeypatch):
    import uuid
    from datetime import datetime, timedelta, timezone

    key = str(uuid.uuid4())
    old = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat()
    with monkeypatch.context() as patch:
        patch.setattr(reports, "_utc_now", lambda: old)
        first = reports.save_report(user_query="test", idempotency_key=key)
    second = reports.save_report(user_query="test", idempotency_key=key)
    assert first["report_id"] != second["report_id"]
    with sqlite3.connect(legacy) as conn:
        assert conn.execute("SELECT count(*) FROM report_keys").fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM report_events").fetchone()[0] == 2
        assert conn.execute("SELECT count(*) FROM citizen_reports").fetchone()[0] == 3


def test_pre_expiry_mapping_is_migrated(legacy):
    with sqlite3.connect(legacy) as conn:
        conn.execute("CREATE TABLE report_keys (key_hash TEXT PRIMARY KEY, fingerprint TEXT, report_id TEXT UNIQUE)")
        conn.execute("INSERT INTO report_keys VALUES ('old','old','demo')")
        conn.execute("UPDATE citizen_reports SET created_at='2000-01-01'")
    reports.save_report(user_query="test", idempotency_key="11111111-1111-4111-8111-111111111111")
    with sqlite3.connect(legacy) as conn:
        assert conn.execute("SELECT count(*) FROM report_keys WHERE key_hash='old'").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM citizen_reports").fetchone()[0] == 2
