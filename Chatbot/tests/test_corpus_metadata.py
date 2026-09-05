"""
Tests for the governed corpus metadata foundation.
Verifies correct instantiation, validation, and legacy metadata handling.
"""

import pytest
from src.corpus_metadata import (
    GovernedDocument,
    DocumentLifecycleStatus,
    IndexingStatus,
    AccessPolicy
)
from src.auth import DataClassification
from src.provenance import SourceType

def test_governed_document_defaults():
    doc = GovernedDocument(
        title="Test Doc",
        source="http://example.com/test.pdf"
    )
    
    assert doc.document_id is not None
    assert len(doc.document_id) > 0
    assert doc.version_id == "1"
    assert doc.source_type == SourceType.REFERENCE_DOCUMENT
    assert doc.classification == DataClassification.PUBLIC
    assert "community" in doc.access_policy.allowed_roles
    assert doc.lifecycle_status == DocumentLifecycleStatus.ACTIVE
    assert doc.indexing_status == IndexingStatus.NOT_INDEXED

def test_governed_document_from_legacy_metadata():
    legacy_meta = {
        "source": "raw/docs/WHO_Dengue_Guidelines.pdf",
        "doc_name": "WHO_Dengue_Guidelines.pdf",
        "organization": "WHO",
        "doc_type": "Guideline",
        "section": "1.2 Pathogenesis",
        "page": 5
    }
    
    doc = GovernedDocument.from_legacy_metadata(legacy_meta)
    
    # Stable ID generation check
    assert doc.document_id is not None
    assert len(doc.document_id) == 16
    
    # Mappings
    assert doc.title == "1.2 Pathogenesis"
    assert doc.source == "raw/docs/WHO_Dengue_Guidelines.pdf"
    assert doc.source_type == SourceType.REFERENCE_DOCUMENT
    assert doc.classification == DataClassification.PUBLIC
    assert "community" in doc.access_policy.allowed_roles
    assert doc.lifecycle_status == DocumentLifecycleStatus.ACTIVE
    assert doc.indexing_status == IndexingStatus.INDEXED

def test_governed_document_serialization():
    doc = GovernedDocument(
        document_id="doc_123",
        title="Restricted SOP",
        source="internal_drive/sop.pdf",
        source_type=SourceType.AUTHORITATIVE_NMC,
        classification=DataClassification.OPERATIONAL,
        access_policy=AccessPolicy(allowed_roles=["admin", "field_worker"]),
        lifecycle_status=DocumentLifecycleStatus.ACTIVE,
        indexing_status=IndexingStatus.INDEXED
    )
    
    index_meta = doc.to_index_metadata()
    
    assert index_meta["document_id"] == "doc_123"
    assert index_meta["version_id"] == "1"
    assert index_meta["title"] == "Restricted SOP"
    assert index_meta["source"] == "internal_drive/sop.pdf"
    assert index_meta["source_type"] == "authoritative_nmc"
    assert index_meta["classification"] == "operational"
    assert index_meta["lifecycle_status"] == "active"
    assert index_meta["indexing_status"] == "indexed"
    assert index_meta["allowed_roles"] == "admin,field_worker"
    assert "governance_created_at" in index_meta

def test_legacy_fallback_unknown_source():
    legacy_meta = {}
    doc = GovernedDocument.from_legacy_metadata(legacy_meta)
    
    assert doc.source == "unknown_source"
    assert doc.title == "unknown_source"  # Because section and doc_name fallback to source
    assert doc.classification == DataClassification.PUBLIC
    assert doc.source_type == SourceType.REFERENCE_DOCUMENT

def test_governed_document_validation_failure():
    from pydantic import ValidationError
    
    with pytest.raises(ValidationError):
        # Missing required title and source
        GovernedDocument()
