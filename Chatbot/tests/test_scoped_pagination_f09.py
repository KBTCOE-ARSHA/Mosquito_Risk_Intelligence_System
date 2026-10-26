"""F09: jurisdiction/RBAC filtering must happen before LIMIT, not after."""
from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from src import api, operations
from tests.test_authoritative_operational_gis import (  # noqa: F401  (fixtures + helpers)
    FIELD, ADMIN, _candidate, _promote, isolated_runtime,
)


@pytest.fixture
def client():
    with TestClient(api.app) as c:
        yield c


def _stamp(table, key_col, key, col, value):
    with sqlite3.connect(operations.OPERATIONS_DB_PATH) as conn:
        conn.execute(f"UPDATE {table} SET {col} = ? WHERE {key_col} = ?", (value, key))


def _seed(promote: bool):
    """One OLD in-scope West record, then three NEWER out-of-scope East records."""
    ids = []
    for i, zone in enumerate(["West", "East", "East", "East"]):
        _r, cid = _candidate(zone=zone, status=operations.ACCEPTED)
        stamp = f"2024-01-0{i + 1}T00:00:00+00:00"
        if promote:
            hotspot = _promote(cid)
            _stamp("operational_hotspots", "candidate_id", cid, "promoted_at", stamp)
        _stamp("hotspot_candidates", "candidate_id", cid, "created_at", stamp)
        ids.append(cid)
    return ids


def test_gis_returns_older_in_scope_record_despite_newer_out_of_scope(client):
    west, *_ = _seed(promote=True)
    body = client.get("/operational/hotspots/gis?limit=2", headers=FIELD).json()
    assert [h["candidate_id"] for h in body["hotspots"]] == [west]
    assert body["count"] == 1


def test_gis_zone_filter_applies_before_limit(client):
    west, *_ = _seed(promote=True)
    body = client.get("/operational/hotspots/gis?limit=1&zone=West", headers=ADMIN).json()
    assert [h["candidate_id"] for h in body["hotspots"]] == [west]


def test_gis_admin_limit_still_respected(client):
    _seed(promote=True)
    body = client.get("/operational/hotspots/gis?limit=2", headers=ADMIN).json()
    assert body["count"] == 2


def test_candidates_older_in_scope_listed_despite_newer_out_of_scope(client):
    west, *_ = _seed(promote=False)
    body = client.get("/hotspot-candidates?limit=2", headers=FIELD).json()
    assert [c["candidate_id"] for c in body["candidates"]] == [west]
    assert body["count"] == 1
