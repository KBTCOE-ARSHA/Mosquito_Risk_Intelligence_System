"""
Query Normalizer (Phase 2.3.x) — Pure, deterministic text normalization layer.

Provides safe normalization for query routing and structured intent mapping:
- Lowercase & whitespace normalization (Unicode combining marks are preserved)
- Hyphen and punctuation standardization (e.g., 'high-risk' -> 'high risk', 'ward-12' -> 'ward 12')
- Ward designation canonicalization (e.g., 'ward no. 12', 'ward #12', 'w12' -> 'ward 12')
- Strict domain typo mapping (e.g., 'hostpot(s)' -> 'hotspot(s)', 'denge' -> 'dengue')
- Phonetic deduplication for repeated consonants in domain stems
- Preserves the raw user query intact for logging, display, and RAG context.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class NormalizedQuery:
    raw: str
    normalized: str


# ---------------------------------------------------------------------------
# Strict domain-specific typo mappings (whitelist only — zero word guessing)
#
# Design rules:
# - Each entry maps exactly one misspelling to exactly one canonical term
# - Only unambiguous mappings in the mosquito surveillance domain
# - Never map ambiguous/common words
# - Numbers, ward IDs, dates, and metric values are never altered
# ---------------------------------------------------------------------------
DOMAIN_TYPO_MAP: Dict[str, str] = {
    # ── Nashik city name variants ──
    "nashi": "nashik",
    "nasik": "nashik",
    "naashik": "nashik",
    "nashk": "nashik",
    "nashick": "nashik",
    "nasheek": "nashik",
    "nashiik": "nashik",
    "naashick": "nashik",
    "nasick": "nashik",
    "nask": "nashik",
    # ── Zone / locality typos ──
    "panchwati": "panchavati",
    "panchvati": "panchavati",
    "panchawati": "panchavati",
    "pancavati": "panchavati",
    "panchvatti": "panchavati",
    "cidko": "cidco",
    "sidco": "cidco",
    "sidko": "cidco",
    "satpoor": "satpur",
    "saatpur": "satpur",
    "satpure": "satpur",
    "nashikroad": "nashik road",
    "nasikroad": "nashik road",
    # ── Disease name typos ──
    "denge": "dengue",
    "dengu": "dengue",
    "denguu": "dengue",
    "dengoo": "dengue",
    "dangue": "dengue",
    "denuge": "dengue",
    "dngue": "dengue",
    "maleria": "malaria",
    "malearia": "malaria",
    "malariya": "malaria",
    "mallaria": "malaria",
    "malarya": "malaria",
    "chikunguniya": "chikungunya",
    "chikungunyaa": "chikungunya",
    "chikungunia": "chikungunya",
    "chickungunya": "chikungunya",
    "chikangunia": "chikungunya",
    "chikungnia": "chikungunya",
    "chickengunia": "chikungunya",
    "chickenguniya": "chikungunya",
    # ── Hotspot / metric typos ──
    "hostpot": "hotspot",
    "hostpots": "hotspots",
    "hotspat": "hotspot",
    "hotspats": "hotspots",
    "hotsposts": "hotspots",
    "hotsopt": "hotspot",
    "breto": "breteau",
    "breteu": "breteau",
    "bretau": "breteau",
    "brteau": "breteau",
    "bretaeu": "breteau",
    "bretto": "breteau",
    "larvel": "larval",
    "larvle": "larval",
    "lrval": "larval",
    "containr": "container",
    "containar": "container",
    "contaner": "container",
    "pupall": "pupal",
    "survay": "survey",
    "survillance": "surveillance",
    "survelance": "surveillance",
    "surveilance": "surveillance",
    # ── Vector / biology typos ──
    "mosqito": "mosquito",
    "mosquto": "mosquito",
    "masquito": "mosquito",
    "mosqutio": "mosquito",
    "mosqutto": "mosquito",
    "musquito": "mosquito",
    "aedis": "aedes",
    "ades": "aedes",
    "anophles": "anopheles",
    "anofeles": "anopheles",
    "anophlese": "anopheles",
    "culek": "culex",
    "culeks": "culex",
    "temephs": "temephos",
    "temphos": "temephos",
    "temefos": "temephos",
    # ── Transliterated terms (unambiguous, high-frequency) ──
    "machar": "mosquito",
    "machhar": "mosquito",
    "machchhar": "mosquito",
    "bukhar": "fever",
    "bukhaar": "fever",
}


# ---------------------------------------------------------------------------
# Phonetic deduplication patterns
#
# Collapses repeated consonants ONLY within tokens that look like domain terms
# after deduplication. Prevents "denngue" → "dengue" without needing an
# explicit entry for every doubled-letter variant.
# ---------------------------------------------------------------------------
# Domain stems that are valid targets for dedup (lowercase)
_DEDUP_TARGETS = frozenset({
    "nashik", "dengue", "malaria", "chikungunya", "hotspot", "hotspots",
    "breteau", "larval", "container", "pupal", "mosquito", "aedes",
    "anopheles", "culex", "temephos", "panchavati", "cidco", "satpur",
    "survey", "surveillance", "ward", "zone", "fever",
})

# Regex to collapse any repeated ASCII consonant (not vowels — avoids mangling)
_REPEATED_CONSONANT_RE = re.compile(r'([bcdfghjklmnpqrstvwxyz])\1+')


def _dedup_consonants(token: str) -> str:
    """Collapse repeated consonants if the result is a known domain term."""
    candidate = _REPEATED_CONSONANT_RE.sub(r'\1', token)
    if candidate != token and candidate in _DEDUP_TARGETS:
        return candidate
    return token


# ---------------------------------------------------------------------------
# Boundary punctuation stripping
#
# Python's \w covers Unicode letters and digits but NOT combining marks
# (categories Mn/Mc/Me), so Devanagari vowel signs and anusvara were being
# classified as punctuation and deleted: "पंचवटी" -> "पंचवट". The runs are still
# matched the same way; marks inside a matched run are simply kept.
# ---------------------------------------------------------------------------
_BOUNDARY_PUNCT_RE = re.compile(r"(?<!\w)[^\w\s']+|[^\w\s']+(?!\w)")


def _is_combining_mark(char: str) -> bool:
    """True for Unicode marks (Mn/Mc/Me) — general, not per-script or per-word."""
    return unicodedata.category(char).startswith("M")


def _strip_boundary_punctuation(text: str) -> str:
    """Blank out boundary punctuation runs while preserving any combining marks."""
    def keep_marks(match: re.Match) -> str:
        marks = "".join(char for char in match.group(0) if _is_combining_mark(char))
        return marks or " "

    return _BOUNDARY_PUNCT_RE.sub(keep_marks, text)


def normalize_query(user_query: str | NormalizedQuery) -> NormalizedQuery:
    """
    Safely normalize a user query string while preserving the raw input.

    Returns a NormalizedQuery containing both `raw` and `normalized` strings.
    Handles non-string inputs safely.
    """
    if isinstance(user_query, NormalizedQuery):
        return user_query

    if not isinstance(user_query, str):
        return NormalizedQuery(raw="" if user_query is None else str(user_query), normalized="")

    raw_text = user_query
    text = user_query.strip()
    if not text:
        return NormalizedQuery(raw=raw_text, normalized="")

    # 1. Basic lowercasing
    lowered = text.lower().replace("\u2019", "'")

    # 2. Canonical domain spelling and ward designations.
    normalized_hotspots = re.sub(
        r'\bhot-spots?\b',
        lambda match: "hotspots" if match.group(0).endswith("s") else "hotspot",
        lowered,
    )
    normalized_short_ward = re.sub(r'\bw\s*(\d+)\b', r'ward \1', normalized_hotspots)
    normalized_ward = re.sub(
        r'\bward\s*(?:no\.?|#|-)?\s*(\d+)\b', r'ward \1', normalized_short_ward
    )

    # 3. Hyphen & punctuation standardization for compound terms
    # Replace hyphens in known patterns (high-risk, low-risk, nashik-east, etc.) or between letters/digits with spaces
    normalized_hyphens = re.sub(r'(?<=\w)-(?=\w)', ' ', normalized_ward)

    # Keep meaningful interior punctuation, including contractions such as "what's".
    without_boundary_apostrophes = re.sub(r"(?<!\w)'|'(?!\w)", " ", normalized_hyphens)
    cleaned_punct = _strip_boundary_punctuation(without_boundary_apostrophes)

    # Collapse multi-spaces
    collapsed = re.sub(r'\s+', ' ', cleaned_punct).strip()

    # 4. Token-level domain typo mapping (strict whitelist)
    words = collapsed.split()
    normalized_words = [DOMAIN_TYPO_MAP.get(w, w) for w in words]

    # 5. Phonetic deduplication — collapse repeated consonants only when
    #    the result is a known domain term (safe, deterministic)
    deduped_words = [_dedup_consonants(w) for w in normalized_words]

    final_normalized = " ".join(deduped_words)

    return NormalizedQuery(raw=raw_text, normalized=final_normalized)
