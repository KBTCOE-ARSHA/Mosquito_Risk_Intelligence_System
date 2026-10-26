"""
First-class provenance model for Mosquito RAG Nashik (Phase 7C).

Single source of truth for two orthogonal dimensions that describe a piece of
information:

    SOURCE_TYPE         — where the information came from
    VERIFICATION_STATUS — how much it has been verified

They are deliberately kept separate. A citizen report
(``SOURCE_TYPE = citizen_report``) may be ``pending_verification``; a demo value
(``SOURCE_TYPE = synthetic_demo``) is always ``synthetic``; an authoritative NMC
record (``SOURCE_TYPE = authoritative_nmc``) is ``authoritative``. Neither
dimension is derivable from the other.

External compatibility is a hard requirement: established API labels are
reproduced byte-for-byte here (see the label constants). Structured responses
also carry their resolved origin so the current demo adapter and a future
authoritative adapter remain visibly distinct.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Optional


class SourceType(Enum):
    """Where a piece of information came from."""

    REFERENCE_DOCUMENT = "reference_document"
    SYNTHETIC_DEMO = "synthetic_demo"
    CITIZEN_REPORT = "citizen_report"
    AUTHORITATIVE_NMC = "authoritative_nmc"
    DERIVED_AI_ASSESSMENT = "derived_ai_assessment"
    SYSTEM_METADATA = "system_metadata"


class VerificationStatus(Enum):
    """How much a piece of information has been verified."""

    SYNTHETIC = "synthetic"
    UNVERIFIED = "unverified"
    PENDING_VERIFICATION = "pending_verification"
    HUMAN_VERIFIED = "human_verified"
    AUTHORITATIVE = "authoritative"


# ── External labels ───────────────────────────────────────────────────
# The strings the API already returns. These MUST NOT change: existing
# consumers (frontend labels, GIS metadata, report statuses, test expectations)
# depend on them verbatim.

SYNTHETIC_DEMO_SURVEILLANCE_DATABASE = "synthetic_demo_surveillance_database"
REFERENCE_GUIDELINE_CORPUS = "reference_guideline_corpus"
SYSTEM_CAPABILITIES_METADATA = "system_capabilities_metadata"
# Ungrounded local-model knowledge. This is intentionally distinct from the
# reference corpus and every municipal/operational source.
GENERAL_MODEL_KNOWLEDGE = "general"

# Stable labels reserved for non-demo provenance categories.
CITIZEN_REPORT_LABEL = "citizen_report"
AUTHORITATIVE_NMC_LABEL = "authoritative_nmc"
DERIVED_AI_ASSESSMENT_LABEL = "derived_ai_assessment"

# Deterministic, server-authored label for values read from the local seeded
# SQLite surveillance database. It is deliberately outside every LLM prompt
# response so model wording can never remove or weaken it.
SYNTHETIC_DEMO_ANSWER_NOTICE = (
    "Demo/synthetic data only: these values come from the local demo SQLite "
    "dataset and are not current or official NMC facts. ARSHA has no official "
    "NMC hotspot, ward case-count or larval-survey data."
)


# ── Source type → external label mapping ───────────────────────────────

SOURCE_TYPE_LABELS: Dict[SourceType, str] = {
    SourceType.REFERENCE_DOCUMENT: REFERENCE_GUIDELINE_CORPUS,
    SourceType.SYNTHETIC_DEMO: SYNTHETIC_DEMO_SURVEILLANCE_DATABASE,
    SourceType.CITIZEN_REPORT: CITIZEN_REPORT_LABEL,
    SourceType.AUTHORITATIVE_NMC: AUTHORITATIVE_NMC_LABEL,
    SourceType.DERIVED_AI_ASSESSMENT: DERIVED_AI_ASSESSMENT_LABEL,
    SourceType.SYSTEM_METADATA: SYSTEM_CAPABILITIES_METADATA,
}

_LABEL_TO_SOURCE_TYPE: Dict[str, SourceType] = {
    label: source_type for source_type, label in SOURCE_TYPE_LABELS.items()
}


def source_type_label(source_type: SourceType) -> str:
    """Return the external label for a known ``SourceType``, fail-closed on unknowns."""
    if not isinstance(source_type, SourceType):
        raise ValueError(f"Unknown source type: {source_type!r}")
    return SOURCE_TYPE_LABELS[source_type]


def source_type_for_label(label: str) -> Optional[SourceType]:
    """Return the ``SourceType`` for a known external label, or ``None`` if unknown."""
    return _LABEL_TO_SOURCE_TYPE.get(label)


def structured_query_provenance(
    *,
    source_type: SourceType = SourceType.SYNTHETIC_DEMO,
    verification_status: VerificationStatus = VerificationStatus.SYNTHETIC,
    origin: Optional[str] = None,
) -> Dict[str, str]:
    """Build the flat provenance carried by a structured-query result."""
    resolved_origin = origin or source_type_label(source_type)
    return {
        "origin": resolved_origin,
        "source_type": source_type.value,
        "trust": verification_status.value,
    }


def structured_result_provenance(result: Any) -> Dict[str, str]:
    """Resolve structured-result provenance, failing safely to local demo data.

    The only configured structured engine is the seeded demo SQLite database.
    A future authoritative adapter must therefore opt in explicitly with valid
    ``authoritative_nmc``/``authoritative`` metadata; missing or malformed
    metadata can never make demo values appear authoritative.
    """
    raw = result.get("provenance") if isinstance(result, dict) else None
    if not isinstance(raw, dict):
        return structured_query_provenance()

    try:
        source_type = SourceType(str(raw.get("source_type", "")))
        trust = VerificationStatus(str(raw.get("trust", "")))
    except ValueError:
        return structured_query_provenance()

    origin = raw.get("origin")
    if not isinstance(origin, str) or not origin.strip():
        origin = source_type_label(source_type)
    return structured_query_provenance(
        source_type=source_type,
        verification_status=trust,
        origin=origin.strip(),
    )


def is_synthetic_structured_provenance(provenance: Any) -> bool:
    """Return whether a canonical structured provenance record is synthetic/demo."""
    if not isinstance(provenance, dict):
        return True
    return (
        provenance.get("source_type") == SourceType.SYNTHETIC_DEMO.value
        or provenance.get("trust") == VerificationStatus.SYNTHETIC.value
        or provenance.get("origin") == SYNTHETIC_DEMO_SURVEILLANCE_DATABASE
    )
