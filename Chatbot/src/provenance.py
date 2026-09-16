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

External compatibility is a hard requirement: the strings the API already emits
are reproduced byte-for-byte here (see the label constants). This module changes
no database schema and no API response. Categories that have no emitted value
yet (``citizen_report``, ``authoritative_nmc``, ``derived_ai_assessment``) are
modelled for forward reference only — nothing returns them today.
"""

from __future__ import annotations

from enum import Enum
from typing import Dict, Optional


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

# Proposed labels for categories with no emitted value yet. Defined for forward
# reference only — no endpoint returns these today.
CITIZEN_REPORT_LABEL = "citizen_report"
AUTHORITATIVE_NMC_LABEL = "authoritative_nmc"
DERIVED_AI_ASSESSMENT_LABEL = "derived_ai_assessment"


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
