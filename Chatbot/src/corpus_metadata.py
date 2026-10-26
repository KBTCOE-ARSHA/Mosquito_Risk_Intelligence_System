"""
Governed Corpus Metadata Foundation (Phase 8A).

Provides the fundamental data model and validation rules for
adding governance metadata to the retrieval corpus.

This defines *what* metadata exists on a document and *how* it is validated.
Authorization filtering consumes this contract at retrieval time.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Iterable, List
from pydantic import BaseModel, Field

from src.auth import DataClassification, Role
from src.provenance import SourceType


REQUIRED_GOVERNANCE_FIELDS = frozenset({
    "document_id",
    "version_id",
    "classification",
    "allowed_roles",
    "lifecycle_status",
    "indexing_status",
    "source_type",
})

class DocumentLifecycleStatus(Enum):
    """Lifecycle status of a governed document."""
    DISCOVERED = "discovered"
    CLASSIFIED = "classified"
    INDEXED = "indexed"
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    UNKNOWN = "unknown"


class IndexingStatus(Enum):
    """The current status of the document in the vector index."""
    NOT_INDEXED = "not_indexed"
    INDEXING = "indexing"
    INDEXED = "indexed"
    FAILED = "failed"
    STALE = "stale"
    UNKNOWN = "unknown"


class AccessPolicy(BaseModel):
    """Who can retrieve this document."""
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
        description="Roles accepted by retrieval-time authorization."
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
        Represent legacy metadata without granting it retrieval authority.

        This method exists for inspection/migration only. Legacy chunks are always
        UNKNOWN, policy-less, and inactive until they are re-ingested by the governed
        pipeline. No metadata found on a legacy chunk is trusted as an access grant.
        """
        # doc_name is currently used as the closest proxy for a stable document identifier
        source_val = metadata.get("source", "unknown_source")
        doc_name = metadata.get("doc_name", source_val)
        stable_id = hashlib.sha256(doc_name.encode("utf-8")).hexdigest()[:16]
        
        return cls(
            document_id=stable_id,
            title=metadata.get("section", doc_name),
            source=source_val,
            source_type=SourceType.REFERENCE_DOCUMENT,
            classification=DataClassification.UNKNOWN,
            access_policy=AccessPolicy(allowed_roles=[]),
            lifecycle_status=DocumentLifecycleStatus.UNKNOWN,
            indexing_status=IndexingStatus.UNKNOWN,
        )

    @classmethod
    def from_index_metadata(cls, metadata: dict) -> GovernedDocument:
        """Strictly parse the complete flat governance contract from a vector chunk."""
        if not isinstance(metadata, dict):
            raise ValueError("Governance metadata must be a dictionary.")
        missing = REQUIRED_GOVERNANCE_FIELDS.difference(metadata)
        if missing:
            raise ValueError("Required governance metadata is missing.")

        def required_string(field: str) -> str:
            value = metadata.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Invalid governance field: {field}.")
            return value.strip()

        try:
            classification = DataClassification(required_string("classification"))
            source_type = SourceType(required_string("source_type"))
            lifecycle = DocumentLifecycleStatus(required_string("lifecycle_status"))
            indexing = IndexingStatus(required_string("indexing_status"))
        except ValueError as exc:
            raise ValueError("Invalid governed metadata vocabulary.") from exc

        if classification is DataClassification.UNKNOWN:
            raise ValueError("UNKNOWN classification is not retrievable governance metadata.")
        if lifecycle is DocumentLifecycleStatus.UNKNOWN:
            raise ValueError("UNKNOWN lifecycle is not retrievable governance metadata.")
        if indexing is IndexingStatus.UNKNOWN:
            raise ValueError("UNKNOWN indexing state is not retrievable governance metadata.")

        raw_roles = metadata.get("allowed_roles")
        if isinstance(raw_roles, str):
            roles = [role.strip() for role in raw_roles.split(",") if role.strip()]
        elif isinstance(raw_roles, (list, tuple)):
            if any(not isinstance(role, str) or not role.strip() for role in raw_roles):
                raise ValueError("Invalid allowed_roles governance metadata.")
            roles = [role.strip() for role in raw_roles]
        else:
            roles = []
        valid_roles = {role.value for role in Role}
        if not roles or any(role not in valid_roles for role in roles):
            raise ValueError("Invalid allowed_roles governance metadata.")

        source = metadata.get("source")
        if not isinstance(source, str) or not source.strip():
            source = "unknown"
        title = metadata.get("title") or metadata.get("doc_name") or source
        if not isinstance(title, str) or not title.strip():
            title = "unknown"

        return cls(
            document_id=required_string("document_id"),
            version_id=required_string("version_id"),
            title=title,
            source=source,
            source_type=source_type,
            classification=classification,
            access_policy=AccessPolicy(allowed_roles=roles),
            lifecycle_status=lifecycle,
            indexing_status=indexing,
            created_at=metadata.get("governance_created_at") or datetime.now(timezone.utc).isoformat(),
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


def govern_index_metadata(metadata: dict) -> dict:
    """Add and validate the complete governance contract for active ingestion.

    Missing governance values receive explicit ingestion defaults for the public
    reference corpus. Supplied governance values are preserved only when valid;
    invalid or UNKNOWN values abort ingestion instead of becoming ACTIVE/public.
    Existing source, page, section, parent, and chunk metadata is retained.
    """
    result = dict(metadata or {})
    source = result.get("source") or result.get("doc_name")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Ingested documents require source metadata.")
    source = source.strip()

    raw_roles: Any = result.get("allowed_roles", [Role.COMMUNITY.value])
    if isinstance(raw_roles, str):
        allowed_roles = [role.strip() for role in raw_roles.split(",") if role.strip()]
    elif isinstance(raw_roles, (list, tuple)):
        allowed_roles = list(raw_roles)
    else:
        raise ValueError("allowed_roles must be a string or list of role names.")

    try:
        classification = DataClassification(result.get("classification", DataClassification.PUBLIC.value))
        source_type = SourceType(result.get("source_type", SourceType.REFERENCE_DOCUMENT.value))
        lifecycle = DocumentLifecycleStatus(
            result.get("lifecycle_status", DocumentLifecycleStatus.ACTIVE.value)
        )
        indexing = IndexingStatus(result.get("indexing_status", IndexingStatus.INDEXED.value))
    except ValueError as exc:
        raise ValueError("Invalid governance metadata supplied for ingestion.") from exc

    if classification is DataClassification.UNKNOWN:
        raise ValueError("Ingestion cannot publish UNKNOWN classification metadata.")
    if lifecycle is DocumentLifecycleStatus.UNKNOWN:
        raise ValueError("Ingestion cannot publish UNKNOWN lifecycle metadata.")
    if indexing is IndexingStatus.UNKNOWN:
        raise ValueError("Ingestion cannot publish UNKNOWN indexing metadata.")

    if "document_id" in result:
        document_id = result["document_id"]
        if not isinstance(document_id, str) or not document_id.strip():
            raise ValueError("document_id must be a non-empty string when supplied.")
        document_id = document_id.strip()
    else:
        document_id = hashlib.sha256(source.encode("utf-8")).hexdigest()[:16]
    if "version_id" in result:
        version_id = result["version_id"]
        if not isinstance(version_id, (str, int)) or not str(version_id).strip():
            raise ValueError("version_id must be a non-empty string or integer when supplied.")
        version_id = str(version_id).strip()
    else:
        version_id = "1"
    title = result.get("title") or result.get("doc_name") or Path(source).name

    governed = GovernedDocument(
        document_id=document_id,
        version_id=str(version_id),
        title=str(title),
        source=source,
        source_type=source_type,
        classification=classification,
        access_policy=AccessPolicy(allowed_roles=allowed_roles),
        lifecycle_status=lifecycle,
        indexing_status=indexing,
        created_at=result.get("governance_created_at") or datetime.now(timezone.utc).isoformat(),
    )
    # Strict parsing validates role values and all required scalar fields.
    canonical = governed.to_index_metadata()
    GovernedDocument.from_index_metadata(canonical)
    result.update(canonical)
    return result


def govern_documents_for_index(documents: Iterable[Any]) -> list[Any]:
    """Apply governed metadata to chunks while preserving their existing metadata."""
    governed_documents = []
    for document in documents:
        document.metadata = govern_index_metadata(getattr(document, "metadata", {}) or {})
        governed_documents.append(document)
    return governed_documents
