"""
Query Router (Phase 2.3) — Rule-based, no LLM.

Decides whether a user question should be answered from:

1. RAG            (unstructured path: biology, guidelines, control measures)
2. Structured DB  (structured path: ward hotspot statistics / cases / indices)
3. Hybrid         (both: knowledge + statistics needed together)

Implementation is pure keyword/signal rules. No LLM is called.

Route decision (checked in priority order):
  1. TYPE GUARD          — non-string input returns 'rag' safely.
  2. DEFINITION override — "Define X.", "Meaning of X.",
                           "What does X mean?", "Difference between A and B".
                           "What is <short concept>?" where remainder is
                           <=6 NON-data words and no geographic scoping.
  3. HYBRID              — structured signal AND knowledge signal both
                           present and not a pure definition.
  4. STRUCTURED          — structured signal present.
  5. RAG                 — default.
"""

from __future__ import annotations

import re
from typing import Any


from src.query_normalizer import NormalizedQuery, normalize_query


# ──────────────────────────────────────────────────────────────────────────
# Signal groups
# ──────────────────────────────────────────────────────────────────────────

# Supported entomological metric phrases. Citizens write both "house index" and
# "house indices" for the same metric, and the structured extractor already reads both
# (LARVAL_INDEX_COLUMNS in src/main.py), so routing has to agree. Plural forms are
# derived from the singular list rather than typed out, so the two cannot drift apart.
METRIC_INDEX_PHRASES = (
    "larval index",
    "house index",
    "breteau index",
    "container index",
    "pupal index",
)

METRIC_SIGNALS = [
    *METRIC_INDEX_PHRASES,
    *(phrase.replace("index", "indices") for phrase in METRIC_INDEX_PHRASES),
    # Bare forms kept symmetric: "index" was already a signal on its own.
    "index",
    "indices",
]

STRUCTURED_SIGNALS = [
    "how many", "number of", "count", "cases", "reported",
    "statistics", "stats", "numbers", "figure", "figures",
    "ward", "wards", "zone", "zones", "hotspot", "hotspots",
    "district", "municipal", "municipality",
    *METRIC_SIGNALS,
    "survey", "surveys",
    "july", "august", "september", "october", "november", "december",
    "january", "february", "march", "april", "june",
    "this month", "last month", "this year", "last year",
    "2024", "2025", "2026", "week", "weeks", "monthly", "annual",
    "highest", "lowest", "most", "least", "top",
    "compared", "comparison", "compare", "rank", "ranking",
    "total", "trend", "trends", "increase", "decreased",
    "distribution", "breakdown",
]

DATA_MARKERS = [
    "how many", "number of", "count", "cases", "reported",
    "statistics", "stats", "numbers", "total", "sum", "average", "avg", "mean",
    "breakdown", "distribution",
    "highest", "lowest", "ranking", "rank", "trend", "trends",
    "compared", "comparison", "compare",
    "increase", "decreased", "figures",
]

GEO_SCOPING = [
    "ward", "wards", "zone", "zones", "district",
    "municipal", "municipality",
    "panchavati", "nashik east", "nashik west", "cidco", "satpur", "nashik road",
    # The city itself scopes a question to local records: "what are mosquito
    # hotspots in Nashik" asks for data, not for the definition of a hotspot.
    "nashik",
    # Proximity is location scoping too — "nearby hotspots" is a lookup.
    "nearby", "near me", "near my", "nearest", "closest", "around me",
    "around here", "in my area", "my location",
]

TEMPORAL_SCOPING = [
    "this month", "last month", "this year", "last year",
    "july", "august", "september", "october", "november", "december",
    "january", "february", "march", "april", "june",
    "2024", "2025", "2026",
    "week", "weeks", "monthly", "annual",
]

KNOWLEDGE_SIGNALS = [
    "explain", "describe", "why",
    "recommend", "recommended", "recommendation", "recommendations",
    "advised", "advise", "should be",
    "prevention", "prevent", "treatment", "treat",
    "dosage", "dose", "dosing",
    "symptom", "symptoms",
    "guideline", "guidelines", "protocol", "protocols",
    "policy", "manual",
    "indicated", "contraindicated",
    "action", "actions", "required", "steps", "procedure",
    "method", "methodology", "approach", "strategy", "strategies",
    "effective", "efficacy", "deploy", "deployment",
    "schedule", "scheduling", "frequency",
    "sop", "sops", "standard operating procedure",
    "management", "manage",
    "trigger", "triggers", "fogging", "emergency", "outbreak", "residential",
]

DEFINITION_PREFIXES = ("what is ", "what are ", "what's ", "whats ")

NEUTRAL_VOCAB = [
    "dengue", "malaria", "chikungunya", "zika", "fever",
    "mosquito", "mosquitoes", "species", "aedes", "aegypti", "albopictus",
    "anopheles", "culex", "quinquefasciatus", "larvae", "larva", "pupae",
    "breeding", "breeds", "habitat", "habitats", "biology", "life cycle",
    "vector", "vectors", "transmission", "transmit", "infection",
    "disease", "diseases", "control", "control measures", "measure",
    "measures", "chemical", "chemicals", "who", "nvbdcp", "government",
    "ministry", "bites", "bite", "temephos", "larvicide", "larvicides",
    "insecticide", "insecticides", "fogging", "spray", "spraying",
    "source reduction", "stagnant water", "standing water", "repellent",
    "repellents", "bed net", "bed nets",
]


# ──────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────

def _contains_any(text: str, keywords: list[str]) -> bool:
    """Return True if any keyword appears in the lower-cased text using regex word boundaries for single words."""
    for kw in keywords:
        if " " in kw or "-" in kw:
            if kw in text:
                return True
        else:
            if re.search(rf"\b{re.escape(kw)}\b", text):
                return True
    return False


def _contains_data_marker(text: str) -> bool:
    """Match data markers as phrases so ``mean`` does not misread ``meaning``."""
    return any(
        re.search(rf"\b{re.escape(marker)}\b", text) is not None
        for marker in DATA_MARKERS
    )


def _is_pure_definition(query_lower: str) -> bool:
    """
    Detect PURE definitional, procedural, or explanatory questions that do NOT ask for numerical data.

    Returns True for:
      - "Define X.", "Meaning of X."
      - "What does X mean?"
      - "Difference between A and B.", "Comparison between A and B."
      - "How is X calculated?", "How to conduct X?", "Explain methodology..."
      - "What triggers emergency fogging...", "What is the protocol..."
      - "What is <concept>?" where remainder has no data markers, ward numbers, or dates.
    """
    stripped = query_lower.strip()

    # 1. Procedural/methodology questions without geo or temporal scoping
    procedural_prefixes = (
        "how is ", "how to ", "how do ", "how does ", "explain ", "describe ", "define ",
        "meaning of ", "formula for ", "protocol for ", "what triggers ", "what trigger "
    )
    if any(stripped.startswith(p) for p in procedural_prefixes):
        if any(term in stripped for term in ("calculated", "calculate", "conducted", "conduct", "measured", "defined", "surveyed", "sample size", "methodology", "protocol", "procedure", "guideline", "standard", "affect", "coordinate", "direct", "fogging", "emergency", "outbreak", "trigger", "triggers", "identified", "identify", "determined", "determine", "classified", "classify")):
            if not _contains_data_marker(stripped) and not re.search(r"\bward\s+\d+\b", stripped) and not _contains_any(stripped, TEMPORAL_SCOPING):
                return True

    # 2. Explicit definition prefixes
    for prefix in ("define ", "meaning of "):
        if stripped.startswith(prefix):
            return True
    # "Explain/Describe <concept>" without data, place or time scoping is a definition.
    for prefix in ("explain ", "describe "):
        if stripped.startswith(prefix):
            remainder = stripped[len(prefix):]
            if not (_contains_data_marker(remainder) or _contains_any(remainder, GEO_SCOPING)
                    or _contains_any(remainder, TEMPORAL_SCOPING)):
                return True

    # 3. Difference and comparison queries
    if " difference between " in f" {stripped} " or " comparison between " in f" {stripped} " or " size comparison " in stripped:
        return True

    if " mean" in stripped and ("what does" in stripped or "what do" in stripped):
        return True

    # 4. Standard "What is ..." concept queries
    for prefix in DEFINITION_PREFIXES:
        if not stripped.startswith(prefix):
            continue
        remainder = stripped[len(prefix):].strip()
        # If remainder contains explicit data request markers, geographic scoping, or temporal filters -> structured
        if _contains_data_marker(remainder):
            return False
        if _contains_any(remainder, GEO_SCOPING):
            return False
        if _contains_any(remainder, TEMPORAL_SCOPING):
            return False
        if len(remainder.split()) <= 10:
            return True

    return False


def _is_hybrid_query(query_lower: str) -> bool:
    """Detect queries needing BOTH structure and knowledge."""
    if _is_pure_definition(query_lower):
        return False

    has_structured = _contains_any(query_lower, STRUCTURED_SIGNALS)
    has_knowledge = _contains_any(query_lower, KNOWLEDGE_SIGNALS)
    return has_structured and has_knowledge


# ──────────────────────────────────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────────────────────────────────

def route_query(user_query: Any) -> str:
    """
    Determine the retrieval route for a user query.

    Returns 'structured', 'rag', or 'hybrid'.
    Non-string inputs return 'rag' safely.
    """
    if not isinstance(user_query, (str, NormalizedQuery)):
        return "rag"

    query_lower = normalize_query(user_query).normalized

    # Standalone metric alias routing
    if query_lower.strip() in ("density", "larval density"):
        return "structured"

    if _is_pure_definition(query_lower):
        return "rag"

    if _is_hybrid_query(query_lower):
        return "hybrid"

    if _contains_any(query_lower, STRUCTURED_SIGNALS):
        return "structured"

    return "rag"
