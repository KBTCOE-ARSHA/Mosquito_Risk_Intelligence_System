"""
Unified Response Schema (Phase 2.4.1)
Mosquito RAG Nashik

Canonical data structure returned by all pipeline routes.
Provides a single source of truth for response shape, ensuring
consistent keys across Conversational, General, RAG, Structured, Hybrid, System, Error,
and Refusal responses.

Design:
    - Pure data containers (dataclasses). No business logic.
    - to_dict() produces the exact dict shape that existing callers,
      tests, and logging expect: {answer, sources, metadata}.
    - Factory classmethods for each response type.
    - Forward-compatible: confidence and response_type fields support
      future Government/Citizen role switching without changes here.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

from src.provenance import (
    GENERAL_MODEL_KNOWLEDGE,
    REFERENCE_GUIDELINE_CORPUS,
    SYNTHETIC_DEMO_SURVEILLANCE_DATABASE,
    SYSTEM_CAPABILITIES_METADATA,
)


# ──────────────────────────────────────────────────────────────────────
# Source Entry
# ──────────────────────────────────────────────────────────────────────

@dataclass
class SourceEntry:
    """A single source attribution entry."""
    document: str
    chunk_id: Optional[int] = None
    page: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "document": self.document,
            "chunk_id": self.chunk_id,
            "page": self.page,
        }


# ──────────────────────────────────────────────────────────────────────
# Response Metadata
# ──────────────────────────────────────────────────────────────────────

@dataclass
class ResponseMetadata:
    """Pipeline execution metadata attached to every response."""
    model: str = "unknown"
    route: str = "unknown"
    latency_ms: float = 0.0
    retrieval_ms: float = 0.0
    rerank_ms: float = 0.0
    db_ms: float = 0.0
    llm_ms: float = 0.0
    total_ms: float = 0.0
    num_chunks_used: int = 0
    # Observability & tracing fields (Phase 3.4)
    request_id: Optional[str] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    cost_usd: Optional[float] = None
    top_rrf_score: Optional[float] = None
    top_rerank_score: Optional[float] = None
    # Optional fields for specific routes
    sql_query: Optional[str] = None
    version: Optional[str] = None
    intent_ms: Optional[float] = None
    retrieval_performed: Optional[bool] = None
    language: Optional[str] = None
    answer_mode: Optional[str] = None
    grounded: Optional[bool] = None
    # DataOutcome value: what the authorized data source could answer.
    data_outcome: Optional[str] = None
    verification_result: Optional[str] = None
    generation_attempts: Optional[int] = None
    retry_reason: Optional[str] = None
    localized_recovery: Optional[str] = None
    # Data provenance (Phase 5.2) — set from response_type by UnifiedResponse.
    data_provenance: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict, omitting None-valued optional fields."""
        result: Dict[str, Any] = {
            "model": self.model,
            "route": self.route,
            "latency_ms": self.latency_ms,
            "retrieval_ms": self.retrieval_ms,
            "rerank_ms": self.rerank_ms,
            "db_ms": self.db_ms,
            "llm_ms": self.llm_ms,
            "total_ms": self.total_ms,
            "num_chunks_used": self.num_chunks_used,
        }
        if self.request_id is not None:
            result["request_id"] = self.request_id
        if self.prompt_tokens is not None:
            result["prompt_tokens"] = self.prompt_tokens
        if self.completion_tokens is not None:
            result["completion_tokens"] = self.completion_tokens
        if self.total_tokens is not None:
            result["total_tokens"] = self.total_tokens
        if self.cost_usd is not None:
            result["cost_usd"] = self.cost_usd
        if self.top_rrf_score is not None:
            result["top_rrf_score"] = self.top_rrf_score
        if self.top_rerank_score is not None:
            result["top_rerank_score"] = self.top_rerank_score
        if self.sql_query is not None:
            result["sql_query"] = self.sql_query
        if self.version is not None:
            result["version"] = self.version
        if self.intent_ms is not None:
            result["intent_ms"] = self.intent_ms
        if self.retrieval_performed is not None:
            result["retrieval_performed"] = self.retrieval_performed
        if self.language is not None:
            result["language"] = self.language
        if self.answer_mode is not None:
            result["answer_mode"] = self.answer_mode
        if self.grounded is not None:
            result["grounded"] = self.grounded
        if self.data_outcome is not None:
            result["data_outcome"] = self.data_outcome
        if self.verification_result is not None:
            result["verification_result"] = self.verification_result
        if self.generation_attempts is not None:
            result["generation_attempts"] = self.generation_attempts
        if self.retry_reason is not None:
            result["retry_reason"] = self.retry_reason
        if self.localized_recovery is not None:
            result["localized_recovery"] = self.localized_recovery
        if self.data_provenance is not None:
            result["data_provenance"] = self.data_provenance
        return result


# ──────────────────────────────────────────────────────────────────────
# Unified Response
# ──────────────────────────────────────────────────────────────────────

# Valid response type identifiers
RESPONSE_TYPES = {
    "conversational", "general", "rag", "structured", "hybrid", "system", "error", "refusal"
}

# Standard refusal text (matches prompt_builder guardrail)
REFUSAL_ANSWER = "I don't have enough information in the provided documents."

# ── Data provenance labels (Phase 5.2; canonicalized in Phase 7C) ─────
# What the answer's facts actually came from, decided by the backend so no
# consumer has to infer it from the route string. The values are the single
# source of truth in src/provenance.py; these names are re-exported so existing
# callers and tests keep their imports.

# Ward/surveillance figures come from data/structured/hotspots.db, which
# src/seed_db.py generates with random.seed(42). Deliberately the same literal
# the /hotspots endpoint reports, so both surfaces name the same source.
PROVENANCE_SYNTHETIC_DEMO = SYNTHETIC_DEMO_SURVEILLANCE_DATABASE

# WHO / NCVBDC / field-manual reference material in the vector index.
PROVENANCE_REFERENCE_CORPUS = REFERENCE_GUIDELINE_CORPUS

# Help/capabilities/version answers. Describes the service, not any surveillance.
PROVENANCE_SYSTEM_METADATA = SYSTEM_CAPABILITIES_METADATA

PROVENANCE_BY_RESPONSE_TYPE = {
    "general": GENERAL_MODEL_KNOWLEDGE,
    "structured": PROVENANCE_SYNTHETIC_DEMO,
    "hybrid": PROVENANCE_SYNTHETIC_DEMO,
    "rag": PROVENANCE_REFERENCE_CORPUS,
    "system": PROVENANCE_SYSTEM_METADATA,
}

# Error answer templates
ERROR_TEMPLATES = {
    "llm_unavailable": (
        "The language model is temporarily unavailable. "
        "Please try again shortly."
    ),
    "retrieval_failed": (
        "I was unable to retrieve relevant information for your query. "
        "Please rephrase or try again."
    ),
    "db_error": (
        "There was a problem querying the surveillance database. "
        "Please try again or contact the system administrator."
    ),
    "general": (
        "An unexpected error occurred while processing your request. "
        "Please try again."
    ),
    "unsupported_capability": (
        "I cannot perform that action or access that capability from this interface."
    ),
    "workflow_mutation_not_executable": (
        "I cannot change records from this interface. Accepting, rejecting, verifying, "
        "dismissing or deleting reports and hotspot candidates is done only by authorised "
        "staff in the dedicated review workflow. I can answer questions about mosquito "
        "risk, surveillance statistics and prevention guidance instead."
    ),
}


@dataclass
class UnifiedResponse:
    """
    Canonical response object returned by all pipeline routes.

    Attributes:
        answer:         The answer text (raw from LLM or pre-formatted).
        response_type:  One of RESPONSE_TYPES.
        sources:        Deduplicated source attribution entries.
        metadata:       Pipeline execution metadata.
        confidence:     Optional confidence level (future use).
        query:          The original user query.
    """
    answer: str
    response_type: str
    sources: List[SourceEntry] = field(default_factory=list)
    metadata: ResponseMetadata = field(default_factory=ResponseMetadata)
    confidence: Optional[str] = None
    query: str = ""

    def __post_init__(self) -> None:
        """
        Stamp data_provenance from response_type.

        Lives here rather than in the factories so a response cannot be built
        without it — direct construction is covered too. An explicitly supplied
        value is left alone. Error and refusal responses carry no retrieved or
        queried facts, so they get no provenance label.
        """
        if self.metadata.data_provenance is None:
            self.metadata.data_provenance = PROVENANCE_BY_RESPONSE_TYPE.get(self.response_type)

    def to_dict(self) -> Dict[str, Any]:
        """
        Serialize to the legacy dict shape: {answer, sources, metadata}.

        This is the ONLY serialization format consumed by callers, tests,
        logging, and the future API layer.
        """
        return {
            "answer": self.answer,
            "sources": [s.to_dict() for s in self.sources],
            "metadata": self.metadata.to_dict(),
        }

    # ── Factory classmethods ────────────────────────────────────────

    @classmethod
    def create_conversational(
        cls,
        answer: str,
        metadata: ResponseMetadata,
        query: str = "",
    ) -> UnifiedResponse:
        """Create a short deterministic conversational response."""
        return cls(
            answer=answer,
            response_type="conversational",
            sources=[],
            metadata=metadata,
            query=query,
        )

    @classmethod
    def create_general(
        cls,
        answer: str,
        metadata: ResponseMetadata,
        query: str = "",
    ) -> UnifiedResponse:
        """Create a model-only general knowledge response."""
        return cls(
            answer=answer,
            response_type="general",
            sources=[],
            metadata=metadata,
            query=query,
        )

    @classmethod
    def create_rag(
        cls,
        answer: str,
        sources: List[SourceEntry],
        metadata: ResponseMetadata,
        query: str = "",
    ) -> UnifiedResponse:
        """Create a RAG pipeline response."""
        return cls(
            answer=answer,
            response_type="rag",
            sources=sources,
            metadata=metadata,
            query=query,
        )

    @classmethod
    def create_structured(
        cls,
        answer: str,
        metadata: ResponseMetadata,
        query: str = "",
    ) -> UnifiedResponse:
        """Create a Structured DB pipeline response."""
        return cls(
            answer=answer,
            response_type="structured",
            sources=[SourceEntry(document="hotspots.db (SQLite)")],
            metadata=metadata,
            query=query,
        )

    @classmethod
    def create_hybrid(
        cls,
        answer: str,
        sources: List[SourceEntry],
        metadata: ResponseMetadata,
        query: str = "",
    ) -> UnifiedResponse:
        """Create a Hybrid (RAG + Structured) pipeline response."""
        return cls(
            answer=answer,
            response_type="hybrid",
            sources=sources,
            metadata=metadata,
            query=query,
        )

    @classmethod
    def create_system(
        cls,
        answer: str,
        metadata: ResponseMetadata,
        query: str = "",
    ) -> UnifiedResponse:
        """Create a System Info response."""
        return cls(
            answer=answer,
            response_type="system",
            sources=[SourceEntry(document="System Metadata / Capabilities Registry")],
            metadata=metadata,
            query=query,
        )

    @classmethod
    def create_error(
        cls,
        error_type: str = "general",
        query: str = "",
        metadata: Optional[ResponseMetadata] = None,
    ) -> UnifiedResponse:
        """Create a standardized error response."""
        answer = ERROR_TEMPLATES.get(error_type, ERROR_TEMPLATES["general"])
        return cls(
            answer=answer,
            response_type="error",
            sources=[],
            metadata=metadata or ResponseMetadata(),
            query=query,
        )

    @classmethod
    def create_refusal(
        cls,
        query: str = "",
        metadata: Optional[ResponseMetadata] = None,
    ) -> UnifiedResponse:
        """Create a standardized out-of-domain refusal response."""
        return cls(
            answer=REFUSAL_ANSWER,
            response_type="refusal",
            sources=[],
            metadata=metadata or ResponseMetadata(),
            query=query,
        )
