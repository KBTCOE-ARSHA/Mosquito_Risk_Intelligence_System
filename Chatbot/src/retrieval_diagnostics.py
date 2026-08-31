"""Internal, opt-in retrieval-stage diagnostics.

This module only serializes values already produced by retrieval. It contains no
retrieval, ranking, or scoring logic.
"""

from __future__ import annotations

import hashlib
from typing import Any

from langchain_core.documents import Document


def document_identity(doc: Document) -> str:
    """Return a deterministic identity shared by every retrieval stage."""
    metadata = doc.metadata or {}
    source = str(metadata.get("source") or metadata.get("doc_name") or "unknown")
    chunk_id = metadata.get("chunk_id")
    if chunk_id is not None:
        return f"{source}::chunk:{chunk_id}"

    page = metadata.get("page")
    content_digest = hashlib.sha256(
        doc.page_content.strip().encode("utf-8")
    ).hexdigest()[:16]
    return f"{source}::page:{page if page is not None else 'unknown'}::content:{content_digest}"


def stage_entry(doc: Document, rank: int, score: Any = None) -> dict[str, Any]:
    """Return a JSON-serializable trace entry without changing ``doc``."""
    metadata = doc.metadata or {}
    entry: dict[str, Any] = {
        "id": document_identity(doc),
        "source": metadata.get("source") or metadata.get("doc_name") or "Unknown",
        "doc_name": metadata.get("doc_name"),
        "chunk_id": metadata.get("chunk_id"),
        "page": metadata.get("page"),
        "rank": rank,
    }
    if score is not None:
        entry["score"] = float(score)
    return entry


def append_structured_source(diagnostics: dict[str, Any], source: str) -> None:
    """Record a source appended after RAG retrieval, not as a RAG candidate."""
    diagnostics.setdefault("post_retrieval_sources", []).append(
        {
            "id": f"structured_db::{source}",
            "source": source,
            "source_type": "structured_db",
            "retrieval_stage": "post_retrieval",
        }
    )
