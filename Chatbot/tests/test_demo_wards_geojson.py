"""
Regression guards for the SHIPPED demo GIS geometry: static/demo_wards.geojson.

This suite validates the artifact as committed. It deliberately does NOT import or run
scripts/gen_demo_wards.py — the generator already asserts its own output, and a test that
re-ran it would only prove the generator agrees with itself. What matters here is that the
file actually served to the browser keeps its synthetic/non-official provenance labelling.

The polygons are schematic demo tiles, not NMC ward boundaries. If a future edit strips a
disclaimer, drops a provenance flag, or changes the feature count, these tests fail.
"""

import json
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GEOJSON_PATH = PROJECT_ROOT / "static" / "demo_wards.geojson"

EXPECTED_WARDS = 31
EXPECTED_SOURCE = "SYNTHETIC — generated for demonstration"
EXPECTED_DISCLAIMER = "DEMO / SYNTHETIC DATA — NOT OFFICIAL NMC SURVEILLANCE"


@pytest.fixture(scope="module")
def geo():
    assert GEOJSON_PATH.exists(), f"shipped demo geometry missing: {GEOJSON_PATH}"
    return json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def features(geo):
    return geo["features"]


# ── 1. Container ──

def test_is_a_feature_collection(geo):
    assert geo["type"] == "FeatureCollection"
    assert isinstance(geo["features"], list)


# ── 2-4. Ward identity ──

def test_exactly_31_features(features):
    assert len(features) == EXPECTED_WARDS


def test_ward_ids_are_exactly_1_to_31(features):
    ward_ids = [f["properties"]["ward_id"] for f in features]
    assert all(isinstance(w, int) for w in ward_ids), "ward_id must be an integer"
    assert set(ward_ids) == set(range(1, EXPECTED_WARDS + 1))


def test_no_duplicate_ward_ids(features):
    ward_ids = [f["properties"]["ward_id"] for f in features]
    assert len(ward_ids) == len(set(ward_ids)), "duplicate ward_id present"


# ── 5. Per-feature provenance ──

def test_every_feature_declares_synthetic_source(features):
    for f in features:
        props = f["properties"]
        assert props["source"] == EXPECTED_SOURCE, f"ward {props['ward_id']}: source altered"


def test_every_feature_is_flagged_not_official(features):
    for f in features:
        props = f["properties"]
        assert props["not_official"] is True, f"ward {props['ward_id']}: not_official must be True"


def test_no_feature_claims_nmc_derivation(features):
    for f in features:
        props = f["properties"]
        assert props["nmc_derived"] is False, f"ward {props['ward_id']}: nmc_derived must be False"


# ── 6. Structural geometry validity (shape itself is not asserted) ──

def test_every_geometry_is_a_single_closed_polygon_ring(features):
    for f in features:
        ward_id = f["properties"]["ward_id"]
        geometry = f["geometry"]

        assert geometry["type"] == "Polygon", f"ward {ward_id}: not a Polygon"

        rings = geometry["coordinates"]
        assert len(rings) == 1, f"ward {ward_id}: expected exactly one ring, got {len(rings)}"

        ring = rings[0]
        assert len(ring) >= 4, f"ward {ward_id}: ring needs at least 4 positions, got {len(ring)}"
        assert ring[0] == ring[-1], f"ward {ward_id}: ring is not closed"

        for position in ring:
            assert len(position) == 2, f"ward {ward_id}: position is not a coordinate pair"
            assert all(isinstance(v, (int, float)) for v in position), \
                f"ward {ward_id}: non-numeric coordinate"


# ── 7. Top-level provenance ──

def test_top_level_provenance_flags(geo):
    assert geo["disclaimer"] == EXPECTED_DISCLAIMER
    assert geo["synthetic"] is True
    assert geo["not_official"] is True
    assert geo["nmc_derived"] is False


def test_top_level_records_its_generator_and_seed(geo):
    """Provenance is only checkable if the artifact says what produced it."""
    assert geo["generated_by"] == "scripts/gen_demo_wards.py"
    assert geo["seed"] == 42


# ── 8. Disclaimer wording actually present in the current artifact ──

def test_disclaimer_denies_official_nmc_surveillance(geo):
    disclaimer = geo["disclaimer"]
    assert "SYNTHETIC" in disclaimer
    assert "NOT OFFICIAL NMC SURVEILLANCE" in disclaimer


def test_description_denies_nmc_ward_boundaries(geo):
    description = geo["description"]
    assert "Schematic demo geometry" in description
    assert "NOT Nashik Municipal Corporation ward or prabhag boundaries" in description


def test_description_denies_third_party_boundary_derivation(geo):
    """OSM/GADM/DataMeet must never become an unlabelled substitute."""
    description = geo["description"]
    for banned_source in ("OSM", "GADM", "DataMeet"):
        assert banned_source in description, f"{banned_source} no longer explicitly disclaimed"
    assert "not derived from" in description


def test_features_describe_themselves_as_schematic_not_boundaries(geo):
    for f in geo["features"]:
        props = f["properties"]
        assert props["geometry_type"] == "schematic demo tile — not a ward boundary", \
            f"ward {props['ward_id']}: geometry_type wording altered"


def test_coordinates_are_declared_non_geographic(geo):
    """The coordinates must never be presented as real-world positions."""
    assert "NOT WGS84" in geo["coordinate_space"]
    assert "no real-world geographic meaning" in geo["coordinate_space"]
    for f in geo["features"]:
        assert f["properties"]["coordinate_space"] == "abstract layout units, NOT WGS84"


def test_ward_id_note_denies_verified_nmc_correspondence(geo):
    """ward_id 1-31 matching the demo DB is not evidence of NMC prabhag correspondence."""
    note = geo["ward_id_note"]
    assert "NOT been verified against NMC prabhag numbering" in note
    assert "not evidence of correspondence" in note


def test_replacement_path_points_at_the_acquisition_dossier(geo):
    replacement = geo["authoritative_replacement"]
    assert "dataset/knowledge/Government/README.md" in replacement
    assert "controlled migration" in replacement
