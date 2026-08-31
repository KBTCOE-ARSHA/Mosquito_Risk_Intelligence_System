"""
Regression test suite for Official Hotspots Map Data Endpoint (Phase 5.1).
Mosquito RAG Nashik

Verifies:
  - GET /api/hotspots and GET /hotspots respond 200 with OfficialHotspotsResponse schema
  - Only official structured surveillance data from hotspots.db is returned
  - Citizen reports from reports.db are never mixed into hotspot surveillance data
  - No internal retrieval metadata, chunk IDs, SQL strings, or diagnostic timings are exposed
  - Filter parameters (zone, risk_level, ward_id, latest_only, limit) function accurately
  - Read-only enforcement: POST, PUT, DELETE, PATCH return 405 Method Not Allowed
  - Missing/null geographic coordinates are handled safely without coordinate fabrication
"""

import sys
import pytest
from pathlib import Path
from unittest.mock import MagicMock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Mock heavy pipeline dependencies so tests run fast without Ollama/Pinecone
for mod in [
    "src.llm", "src.vectorstore",
    "langchain", "langchain_community", "chromadb", "pinecone",
    "sentence_transformers", "rank_bm25",
]:
    sys.modules.setdefault(mod, MagicMock())

# Stub only a mock this module installed itself. Another test module may already
# have imported the real src.vectorstore, and mutating that module would leak a
# fake Pinecone key into every later test in the session.
_vectorstore = sys.modules["src.vectorstore"]
if isinstance(_vectorstore, MagicMock):
    _vectorstore.PINECONE_API_KEY = "fake"
    _vectorstore.PINECONE_INDEX_NAME = "fake-index"
    _vectorstore.get_vectorstore = MagicMock()

from fastapi.testclient import TestClient
from src.api import app
from src.db import get_official_hotspots_data, query_db

client = TestClient(app, raise_server_exceptions=False)


# ── 1. Endpoint Availability & Alias Routing ──

def test_hotspots_endpoint_returns_200():
    """Both /api/hotspots and /hotspots return 200 OK."""
    r1 = client.get("/hotspots")
    assert r1.status_code == 200, f"/hotspots failed: {r1.status_code}"
    
    r2 = client.get("/api/hotspots")
    assert r2.status_code == 200, f"/api/hotspots failed: {r2.status_code}"
    
    # Both alias endpoints return identical structured payload
    assert r1.json() == r2.json()


def test_root_advertises_hotspots_endpoint():
    """GET / metadata advertises the /hotspots endpoint."""
    r = client.get("/")
    assert r.status_code == 200
    payload = r.json()
    assert payload.get("hotspots") == "/hotspots"
    assert payload.get("ui") == "/ui"


# ── 2. Response Schema & Structured Integrity ──

def test_hotspots_response_schema():
    """Response conforms to OfficialHotspotsResponse specification."""
    r = client.get("/hotspots")
    assert r.status_code == 200
    data = r.json()
    
    # Top-level required contract fields
    assert data["status"] == "success"
    assert data["source"] == "synthetic_demo_surveillance_database"
    assert isinstance(data["count"], int)
    assert isinstance(data["total_wards"], int)
    assert isinstance(data["data"], list)
    assert isinstance(data["has_geographic_coordinates"], bool)
    assert data["count"] > 0
    assert data["total_wards"] == 31  # 31 synthetic/demo wards in hotspots.db
    
    # Item-level contract fields
    first_item = data["data"][0]
    expected_keys = {
        "id", "ward_id", "ward_name", "zone", "locality", "risk_level",
        "house_index", "breteau_index", "container_index", "pupal_index",
        "primary_species", "dengue_cases", "malaria_cases", "chikungunya_cases",
        "survey_date", "month", "year", "latitude", "longitude", "has_coordinates"
    }
    assert set(first_item.keys()) == expected_keys
    
    # Field types and bounds
    assert isinstance(first_item["id"], int)
    assert isinstance(first_item["ward_id"], int)
    assert isinstance(first_item["ward_name"], str)
    assert isinstance(first_item["zone"], str)
    assert first_item["risk_level"] in ["High", "Medium", "Low"]
    assert isinstance(first_item["breteau_index"], (int, float))
    assert isinstance(first_item["dengue_cases"], int)
    assert isinstance(first_item["has_coordinates"], bool)


def test_hotspots_latest_only_default():
    """Default latest_only=True returns exactly 1 record per ward (31 records total)."""
    r = client.get("/hotspots")
    assert r.status_code == 200
    data = r.json()
    assert data["count"] == 31
    assert data["total_wards"] == 31
    
    ward_ids = [item["ward_id"] for item in data["data"]]
    assert len(ward_ids) == len(set(ward_ids)), "Each ward must appear only once when latest_only=True"


# ── 3. Parameter Filtering ──

def test_filter_by_zone():
    """Filtering by zone returns records scoped strictly to that zone."""
    r = client.get("/hotspots?zone=Satpur")
    assert r.status_code == 200
    data = r.json()
    assert data["count"] > 0
    for item in data["data"]:
        assert item["zone"] == "Satpur"


def test_filter_by_risk_level():
    """Filtering by risk_level returns only matching classifications."""
    r = client.get("/hotspots?risk_level=High")
    assert r.status_code == 200
    data = r.json()
    assert data["count"] > 0
    for item in data["data"]:
        assert item["risk_level"] == "High"


def test_filter_by_ward_id():
    """Filtering by ward_id returns only the specific requested ward."""
    r = client.get("/hotspots?ward_id=12")
    assert r.status_code == 200
    data = r.json()
    assert data["count"] == 1
    assert data["data"][0]["ward_id"] == 12
    assert "Gangapur Road" in data["data"][0]["ward_name"]


def test_filter_latest_only_false_returns_history():
    """latest_only=False returns historical records up to limit."""
    r = client.get("/hotspots?ward_id=12&latest_only=false&limit=50")
    assert r.status_code == 200
    data = r.json()
    assert data["count"] > 1
    assert data["total_wards"] == 1
    for item in data["data"]:
        assert item["ward_id"] == 12


def test_nonexistent_filter_returns_empty_cleanly():
    """Non-existent zone returns empty list with 0 count, not 500 error."""
    r = client.get("/hotspots?zone=NonExistentZone")
    assert r.status_code == 200
    data = r.json()
    assert data["count"] == 0
    assert data["total_wards"] == 0
    assert data["data"] == []


# ── 4. Strict Data Boundary & Citizen Isolation Invariant ──

def test_citizen_reports_never_appear_in_hotspots():
    """Unverified citizen reports from reports.db must never appear in /hotspots."""
    r = client.get("/hotspots?latest_only=false&limit=1000")
    assert r.status_code == 200
    data = r.json()
    
    for item in data["data"]:
        # Verify no citizen report UUIDs or report table columns leaked
        assert "report_id" not in item
        assert "user_query" not in item
        assert "ai_visual_assessment" not in item
        assert "ai_risk_score" not in item
        assert "image_filename" not in item
        assert "admin_notes" not in item


def test_internal_diagnostics_never_exposed():
    """Internal RAG, chunk, SQL, and timing metadata must not be exposed."""
    r = client.get("/hotspots")
    assert r.status_code == 200
    payload = r.json()
    
    # Top-level should not contain internal diagnostics
    assert "sql_query" not in payload
    assert "latency_ms" not in payload
    assert "llm_ms" not in payload
    assert "retrieval_ms" not in payload
    assert "chunk_id" not in payload
    assert "model" not in payload
    
    for item in payload["data"]:
        assert "sql" not in item
        assert "chunk_id" not in item
        assert "source_path" not in item
        assert "embeddings" not in item


# ── 5. Read-Only Method Enforcement ──

def test_hotspots_read_only_methods():
    """POST, PUT, DELETE, PATCH on /hotspots must be rejected with 405 Method Not Allowed."""
    assert client.post("/hotspots", json={"ward_name": "Fake Ward"}).status_code == 405
    assert client.put("/hotspots", json={"ward_name": "Fake Ward"}).status_code == 405
    assert client.delete("/hotspots").status_code == 405
    assert client.patch("/hotspots", json={"ward_name": "Fake Ward"}).status_code == 405


# ── 5b. Provenance Labelling (regression guard) ──

def test_source_never_claims_official_surveillance():
    """
    Regression guard: hotspots.db is synthetic/demo data generated by src/seed_db.py.

    The API must never label it "official_surveillance_database". If NMC surveillance data is
    ever actually acquired, replacing the database is the prerequisite for changing this label
    — not the other way round.
    """
    r = client.get("/hotspots")
    assert r.status_code == 200
    data = r.json()

    assert data["source"] == "synthetic_demo_surveillance_database"
    assert data["source"] != "official_surveillance_database"
    assert "official" not in data["source"]


def test_response_model_forbids_official_surveillance_label():
    """The declared schema itself must not permit the old provenance value."""
    from pydantic import ValidationError

    from src.api import OfficialHotspotsResponse

    allowed = OfficialHotspotsResponse.model_fields["source"].annotation.__args__
    assert allowed == ("synthetic_demo_surveillance_database",)
    assert "official_surveillance_database" not in allowed

    with pytest.raises(ValidationError):
        OfficialHotspotsResponse(
            source="official_surveillance_database",
            count=0,
            total_wards=0,
            data=[],
            has_geographic_coordinates=False,
        )


def test_openapi_schema_advertises_synthetic_source():
    """The published contract advertises the synthetic label, not the official one."""
    schema = client.get("/openapi.json").json()
    source_schema = schema["components"]["schemas"]["OfficialHotspotsResponse"]["properties"]["source"]
    assert "official_surveillance_database" not in str(source_schema)
    assert "synthetic_demo_surveillance_database" in str(source_schema)


# ── 6. Geographic Coordinate Handling ──

def test_geographic_coordinates_handling():
    """Verify that unmapped structured records have null coordinates without fabrication."""
    r = client.get("/hotspots")
    assert r.status_code == 200
    data = r.json()
    
    # The demo DB stores ward/zone names without explicit lat/lon columns
    assert data["has_geographic_coordinates"] is False
    for item in data["data"]:
        assert item["latitude"] is None
        assert item["longitude"] is None
        assert item["has_coordinates"] is False
