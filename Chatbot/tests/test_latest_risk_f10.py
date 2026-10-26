"""F10: current-risk filter must apply AFTER the latest record per ward is chosen."""
import sqlite3

import pytest

from src.db import get_official_hotspots_data
from src.seed_db import create_tables

# (ward_id, zone, risk, survey_date)
ROWS = [
    (1, "Nashik Road", "High", "2024-01-10"),
    (1, "Nashik Road", "Low", "2024-06-10"),   # High -> Low: currently Low
    (2, "Panchavati", "Low", "2024-01-15"),
    (2, "Panchavati", "High", "2024-06-15"),   # Low -> High: currently High
    (3, "Panchavati", "High", "2024-03-01"),   # High throughout
    (3, "Panchavati", "High", "2024-07-01"),
]


@pytest.fixture()
def db(tmp_path):
    path = tmp_path / "hotspots.db"
    conn = sqlite3.connect(path)
    create_tables(conn)
    for ward, zone, risk, date in ROWS:
        conn.execute(
            "INSERT INTO hotspots (ward_id, ward_name, zone, locality, risk_level, house_index,"
            " breteau_index, container_index, pupal_index, primary_species, dengue_cases,"
            " malaria_cases, chikungunya_cases, survey_date, month, year)"
            " VALUES (?,?,?,?,?,1,1,1,1,'Aedes',0,0,0,?,'X',?)",
            (ward, f"Ward {ward}", zone, "L", risk, date, int(date[:4])),
        )
    conn.commit()
    conn.close()
    return path


def wards(db, **kw):
    return sorted(r["ward_id"] for r in get_official_hotspots_data(db_path=db, **kw)["data"])


def test_high_to_low_ward_not_current_high(db):
    assert wards(db, risk_level="High") == [2, 3]


def test_current_low(db):
    assert wards(db, risk_level="low") == [1]


def test_scoped_zone_and_ward(db):
    assert wards(db, risk_level="High", zone="Nashik Road") == []
    assert wards(db, risk_level="High", zone="Panchavati") == [2, 3]
    assert wards(db, risk_level="Low", ward_id=1) == [1]
    assert wards(db, risk_level="High", ward_id=1) == []


def test_historical_semantics_preserved(db):
    d = get_official_hotspots_data(db_path=db, risk_level="High", latest_only=False)["data"]
    assert sorted((r["ward_id"], r["survey_date"]) for r in d) == [
        (1, "2024-01-10"), (2, "2024-06-15"), (3, "2024-03-01"), (3, "2024-07-01")]


def test_limit_applies_after_filter(db):
    assert wards(db, risk_level="High", limit=1) == [2]
