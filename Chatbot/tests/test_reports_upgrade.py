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
