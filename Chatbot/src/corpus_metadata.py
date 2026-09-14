"""
Governed Corpus Metadata Foundation (Phase 8A).

Provides the fundamental data model and validation rules for
adding governance metadata to the retrieval corpus.

This defines *what* metadata exists on a document and *how* it is validated.
It does NOT implement authorization filtering; that is a later retrieval-time concern.
"""

from __future__ import annotations
import uuid
import hashlib
from datetime import datetime, timezone
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field

from src.auth import DataClassification
from src.provenance import SourceType

class DocumentLifecycleStatus(Enum):
    """Lifecycle status of a governed document."""
    DISCOVERED = "discovered"
    CLASSIFIED = "classified"
    INDEXED = "indexed"
    ACTIVE = "active"
    DEPRECATED = "deprecated"


class IndexingStatus(Enum):
    """The current status of the document in the vector index."""
    NOT_INDEXED = "not_indexed"
    INDEXING = "indexing"
    INDEXED = "indexed"
    FAILED = "failed"
    STALE = "stale"


class AccessPolicy(BaseModel):
    """
    Who can retrieve this document?
    Currently a placeholder representing required roles, pending full Auth-Aware Retrieval.
    """
    allowed_roles: List[str] = Field(
        default_factory=lambda: ["community"], 
        description="List of Role enum values permitted to access this document."
    )
    # Future extensibility: scope_zones, etc.


class GovernedDocument(BaseModel):
    """
    The minimal governed document representation.
    """
    document_id: str = Field(
        default_factory=lambda: str(uuid.uuid4()),
        description="Stable unique identity for the document as a whole."
    )
    version_id: str = Field(
        default="1",
        description="Version identity for provenance and updates."
    )
    title: str = Field(
        ...,
        description="Human-readable title of the document."
    )
    source: str = Field(
        ...,
        description="File path, URL, or origin string."
    )
    source_type: SourceType = Field(
        default=SourceType.REFERENCE_DOCUMENT,
        description="Provenance source authority from src/provenance.py."
    )
    classification: DataClassification = Field(
        default=DataClassification.PUBLIC,
        description="Data sensitivity classification from src/auth.py."
    )
    access_policy: AccessPolicy = Field(
        default_factory=AccessPolicy,
        description="Access policy for future retrieval authorization."
    )
    lifecycle_status: DocumentLifecycleStatus = Field(
        default=DocumentLifecycleStatus.ACTIVE,
        description="Lifecycle state."
    )
    indexing_status: IndexingStatus = Field(
        default=IndexingStatus.NOT_INDEXED,
        description="Vector indexing state."
    )
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="When this governance record was created."
    )
    
    # ── Legacy compat ──
    @classmethod
    def from_legacy_metadata(cls, metadata: dict) -> GovernedDocument:
        """
        Safely construct a GovernedDocument from legacy chunk metadata.
        Legacy documents missing governance are explicitly marked with safe fallbacks.
        """
        # doc_name is currently used as the closest proxy for a stable document identifier
        source_val = metadata.get("source", "unknown_source")
        doc_name = metadata.get("doc_name", source_val)
        stable_id = hashlib.sha256(doc_name.encode("utf-8")).hexdigest()[:16]
        
        # Determine classification. Legacy documents missing explicit metadata must not be implicitly trusted.
        try:
            classification = DataClassification(metadata.get("classification", DataClassification.UNKNOWN.value))
        except ValueError:
            classification = DataClassification.UNKNOWN
            
        allowed_roles_val = metadata.get("allowed_roles", [])
        if isinstance(allowed_roles_val, str):
            allowed_roles = [r.strip() for r in allowed_roles_val.split(",") if r.strip()]
        else:
            allowed_roles = list(allowed_roles_val)
            
        # For legacy data missing explicit roles, fail closed.
        if "classification" not in metadata and not allowed_roles:
            classification = DataClassification.UNKNOWN
            allowed_roles = []
            
        # Reconstruct source type based on legacy 'organization' or default
        source_type = SourceType.REFERENCE_DOCUMENT
        
        return cls(
            document_id=stable_id,
            title=metadata.get("section", doc_name),
            source=source_val,
            source_type=source_type,
            classification=classification,
            access_policy=AccessPolicy(allowed_roles=allowed_roles),
            lifecycle_status=DocumentLifecycleStatus.ACTIVE,
            indexing_status=IndexingStatus.INDEXED
        )
        
    def to_index_metadata(self) -> dict:
        """
        Serialize governance metadata into a flat dictionary suitable for Pinecone/Chroma.
        """
        return {
            "document_id": self.document_id,
            "version_id": self.version_id,
            "title": self.title,
            "source": self.source,
            "source_type": self.source_type.value,
            "classification": self.classification.value,
            "lifecycle_status": self.lifecycle_status.value,
            "indexing_status": self.indexing_status.value,
            "allowed_roles": ",".join(self.access_policy.allowed_roles),
            "governance_created_at": self.created_at
        }
