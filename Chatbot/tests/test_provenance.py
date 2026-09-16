"""
Phase 7C — first-class provenance model tests.

These tests pin the source-type / verification-status model introduced in
``src/provenance.py`` and, critically, assert that the externally emitted strings
are byte-for-byte identical to their pre-refactor values. No database, retrieval,
GIS, or citizen-report behaviour may change.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import provenance
from src.provenance import (
    SourceType,
    VerificationStatus,
    SYNTHETIC_DEMO_SURVEILLANCE_DATABASE,
    REFERENCE_GUIDELINE_CORPUS,
    SYSTEM_CAPABILITIES_METADATA,
    source_type_label,
    source_type_for_label,
)


# ── 1. Every existing provenance category maps correctly ──────────────

def test_existing_labels_are_preserved():
    assert SYNTHETIC_DEMO_SURVEILLANCE_DATABASE == "synthetic_demo_surveillance_database"
    assert REFERENCE_GUIDELINE_CORPUS == "reference_guideline_corpus"
    assert SYSTEM_CAPABILITIES_METADATA == "system_capabilities_metadata"


def test_source_type_label_mapping():
    assert source_type_label(SourceType.SYNTHETIC_DEMO) == "synthetic_demo_surveillance_database"
    assert source_type_label(SourceType.REFERENCE_DOCUMENT) == "reference_guideline_corpus"
    assert source_type_label(SourceType.SYSTEM_METADATA) == "system_capabilities_metadata"
    # Forward-reference categories carry their proposed labels.
    assert source_type_label(SourceType.CITIZEN_REPORT) == "citizen_report"
    assert source_type_label(SourceType.AUTHORITATIVE_NMC) == "authoritative_nmc"
    assert source_type_label(SourceType.DERIVED_AI_ASSESSMENT) == "derived_ai_assessment"


def test_label_to_source_type_roundtrip():
    for source_type in SourceType:
        label = source_type_label(source_type)
        assert source_type_for_label(label) is source_type


# ── 2. Existing synthetic surveillance label ───────────────────────────

def test_synthetic_demo_label_is_unchanged():
    assert SYNTHETIC_DEMO_SURVEILLANCE_DATABASE == "synthetic_demo_surveillance_database"


# ── 3. Existing citizen-report semantics unchanged ─────────────────────

def test_citizen_report_status_values_unchanged():
    # The report status vocabulary lives in src.reports and must not have been
    # touched by the provenance refactor. It was deliberately extended with the
    # human review decisions (rejected, needs_inspection, duplicate); the original
    # three values keep their exact spelling and meaning.
    from src.reports import ALLOWED_REPORT_STATUSES

    assert ALLOWED_REPORT_STATUSES == {
        "pending_verification", "verified", "dismissed",
        "rejected", "needs_inspection", "duplicate",
    }


# ── 4. Existing AI-assessment semantics unchanged ──────────────────────

def test_vision_assessment_enums_unchanged():
    from src.vision import ALLOWED_ASSESSMENTS, ALLOWED_RISK_SCORES

    assert ALLOWED_ASSESSMENTS == {
        "possible_breeding_evidence",
        "potential_breeding_environment",
        "no_breeding_evidence",
        "indeterminate",
    }
    assert ALLOWED_RISK_SCORES == {"High", "Medium", "Low", "Indeterminate"}


# ── 5. Existing GIS provenance metadata unchanged ──────────────────────

def test_gis_provenance_metadata_unchanged():
    geojson_path = PROJECT_ROOT / "static" / "demo_wards.geojson"
    import json

    collection = json.loads(geojson_path.read_text(encoding="utf-8"))
    assert collection["synthetic"] is True
    assert collection["not_official"] is True
    assert collection["nmc_derived"] is False
    assert collection["disclaimer"].startswith("DEMO / SYNTHETIC DATA")
    for feature in collection["features"]:
        props = feature["properties"]
        assert props["not_official"] is True
        assert props["nmc_derived"] is False
        assert props["source"].startswith("SYNTHETIC")


# ── 6. Unknown/invalid provenance handled deliberately ────────────────

def test_unknown_source_type_fails_closed():
    with pytest.raises(ValueError):
        source_type_label(None)
    with pytest.raises(ValueError):
        source_type_label("not-a-source-type")


def test_unknown_label_returns_none():
    assert source_type_for_label("nonexistent_label") is None
    assert source_type_for_label("official_surveillance_database") is None


# ── 7. Source type and verification status remain independent ─────────

def test_source_type_and_verification_status_are_distinct_dimensions():
    source_values = {s.value for s in SourceType}
    status_values = {s.value for s in VerificationStatus}
    # No value is shared across the two dimensions, so they cannot be confused.
    assert source_values.isdisjoint(status_values)


def test_citizen_report_can_be_pending_verification():
    # A citizen report is a source type; pending verification is its status.
    # These are independent facts and are not conflated.
    assert SourceType.CITIZEN_REPORT.value == "citizen_report"
    assert VerificationStatus.PENDING_VERIFICATION.value == "pending_verification"
    assert VerificationStatus.HUMAN_VERIFIED.value == "human_verified"
    assert VerificationStatus.AUTHORITATIVE.value == "authoritative"
    assert VerificationStatus.SYNTHETIC.value == "synthetic"


# ── 8. Existing API responses remain compatible ───────────────────────

def test_response_schema_re_exports_preserved_names():
    from src.response_schema import (
        PROVENANCE_SYNTHETIC_DEMO,
        PROVENANCE_REFERENCE_CORPUS,
        PROVENANCE_SYSTEM_METADATA,
    )

    assert PROVENANCE_SYNTHETIC_DEMO == "synthetic_demo_surveillance_database"
    assert PROVENANCE_REFERENCE_CORPUS == "reference_guideline_corpus"
    assert PROVENANCE_SYSTEM_METADATA == "system_capabilities_metadata"


def test_response_schema_emits_identical_values():
    from src.response_schema import ResponseMetadata, UnifiedResponse

    structured = UnifiedResponse.create_structured(
        answer="x", metadata=ResponseMetadata(route="structured")
    ).to_dict()
    assert structured["metadata"]["data_provenance"] == "synthetic_demo_surveillance_database"

    hybrid = UnifiedResponse.create_hybrid(
        answer="x", sources=[], metadata=ResponseMetadata(route="hybrid")
    ).to_dict()
    assert hybrid["metadata"]["data_provenance"] == "synthetic_demo_surveillance_database"

    rag = UnifiedResponse.create_rag(
        answer="x", sources=[], metadata=ResponseMetadata(route="rag")
    ).to_dict()
    assert rag["metadata"]["data_provenance"] == "reference_guideline_corpus"

    system = UnifiedResponse.create_system(
        answer="x", metadata=ResponseMetadata(route="system")
    ).to_dict()
    assert system["metadata"]["data_provenance"] == "system_capabilities_metadata"


def test_hotspots_source_is_unchanged():
    from src.db import get_official_hotspots_data

    data = get_official_hotspots_data(limit=1)
    assert data["source"] == "synthetic_demo_surveillance_database"
