"""Lightweight post-answer verification over already-authorized evidence."""

from __future__ import annotations

import re
from typing import Iterable

from src.capability_routing import contains_fabricated_local_facts
from src.provenance import SYNTHETIC_DEMO_ANSWER_NOTICE


_NUMBER = re.compile(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?")
_CITATION = re.compile(r"\[\s*Chunk\s*\d+(?:\s*,\s*Chunk\s*\d+)*\s*\]", re.IGNORECASE)
# Echoed prompt chunk headers ("| Source: x | Chunk ID: 118 | Page: 1") are
# retrieval metadata, not answer claims; their numbers must not fail verification.
_CHUNK_HEADER = re.compile(
    r"\|?\s*(?:Source:\s*[^|\n]*\|\s*)?Chunk ID:\s*\d+(?:\s*\|\s*Page:\s*\w+)?", re.IGNORECASE
)
_HEADER_LINE = re.compile(r"^\s*\[\s*Chunk\s*\d+\s*\]\s*\|[^\n]*$", re.IGNORECASE | re.MULTILINE)
_LOCAL_TERMS = (
    "nashik", "maharashtra", "mumbai", "pune", "thane", "nagpur", "aurangabad",
    "kolhapur", "solapur", "panchavati", "cidco", "satpur", "nashik road",
    "नाशिक", "महाराष्ट्र", "मुंबई", "पुणे", "ठाणे", "नागपूर", "नागपुर",
    "पंचवटी", "सिडको", "सातपूर", "सातपुर",
)
# Equivalent spellings are checked as one place. A Marathi/Hindi rendering of
# Nashik is grounded by an authorized English Nashik source, but Pune (or any
# other place) still needs its own source mention.
_LOCAL_EQUIVALENTS = (
    ("nashik road", "नाशिक रोड", "नासिक रोड"),
    ("nashik", "नाशिक", "नासिक"), ("maharashtra", "महाराष्ट्र"),
    ("mumbai", "मुंबई"), ("pune", "पुणे", "पुण्य", "पुण्यात"), ("thane", "ठाणे"),
    ("nagpur", "नागपूर", "नागपुर"), ("panchavati", "पंचवटी"),
    ("cidco", "सिडको"), ("satpur", "सातपूर", "सातपुर"),
)
_OFFICIAL_CLAIMS = (
    "nmc confirms", "nmc reports", "official records show", "official data shows",
    "the municipality confirms", "government records show", "current surveillance shows",
    "सध्या अधिकृत", "आजचे अधिकृत", "एनएमसीच्या अधिकृत",
    "वर्तमान आधिकारिक", "अभी आधिकारिक", "आज आधिकारिक",
)
_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "was", "were",
    "for", "with", "on", "by", "from", "that", "this", "it", "as", "be", "can",
    "should", "may", "what", "which", "how", "when", "where", "into", "than",
}


def _normalized_numbers(text: str) -> set[str]:
    clean = _CITATION.sub("", _CHUNK_HEADER.sub("", _HEADER_LINE.sub("", text or "")))
    from unicodedata import decimal
    return {"".join(str(decimal(char)) if char.isdecimal() else char for char in token)
            .replace(",", "") for token in _NUMBER.findall(clean)}


def _content_tokens(text: str) -> set[str]:
    return {
        token for token in re.findall(r"[^\W\d_]{3,}", (text or "").casefold(), re.UNICODE)
        if token not in _STOPWORDS
    }


def authorized_evidence_text(documents: Iterable[object]) -> str:
    """Join only documents already accepted by the authorization filter."""
    return "\n".join(
        str(getattr(doc, "page_content", "") or "")
        for doc in documents
        if getattr(doc, "page_content", None)
    )


def cited_documents(answer, documents):
    """Resolve one-based prompt positions only within the authorized list."""
    docs = list(documents)
    text = _HEADER_LINE.sub("", answer)
    if re.search(r"\[\s*chunk", _CITATION.sub("", text), re.I):
        return []
    selected = {}
    for citation in _CITATION.findall(text):
        for number in re.findall(r"\d+", citation):
            if len(number) > 9 or not 1 <= int(number) <= len(docs):
                return []
            selected[int(number)] = docs[int(number) - 1]
    return list(selected.values()) if selected else docs


def _claim_supported(answer, evidence):
    # Conservative English lexical screen. Translated text also has separate
    # language, number, place and bounded recovery checks in the handlers.
    source = _content_tokens(evidence)
    attributes = {"always", "only", "never", "exclusively", "night", "daytime",
                  "cure", "cures", "fatal", "harmless", "guaranteed", "not"}
    from src.response_formatter import strip_model_preamble
    clean = strip_model_preamble(_CITATION.sub("", _HEADER_LINE.sub("", answer)))
    for sentence in re.split(r"[.!?\n]+", clean):
        tokens = _content_tokens(sentence)
        if not tokens or re.search(r"[\u0900-\u097f]", sentence):
            continue
        # A supported second clause must not mask an invented attribute.
        # Check the object of possession separately from the subject and
        # other predicates, allowing only attributes found in the evidence.
        for attribute in re.findall(
            r"\b(?:has|have|having|features|possesses)\s+(.+?)(?=\s+(?:and|but|or|which|that)\b|[,;:]|$)",
            sentence, re.I,
        ):
            terms = _content_tokens(attribute)
            if terms and not any(terms <= _content_tokens(line) for line in evidence.splitlines()):
                return False
        if (tokens & attributes) - source:
            return False
        if len(tokens) >= 2 and len(tokens & source) * 2 < len(tokens):
            return False
    return True


def verify_grounded_answer(
    answer: str,
    authorized_documents: Iterable[object],
    *,
    require_lexical_support: bool = False,
    deterministic: bool = False,
) -> bool:
    from src.request_timing import span
    with span("verification"):
        accepted = _verify_grounded_answer(
            answer, authorized_documents, require_lexical_support=require_lexical_support,
            deterministic=deterministic
        )
    if not accepted:
        from src.request_timing import current
        trace = current()
        if trace is not None:
            trace.verifier_rejections += 1
    return accepted


def _verify_grounded_answer(
    answer: str,
    authorized_documents: Iterable[object],
    *,
    require_lexical_support: bool = False,
    deterministic: bool = False,
) -> bool:
    """Reject deterministic high-risk claims absent from authorized evidence.

    This intentionally does not attempt open-ended semantic entailment. It catches
    the dangerous hallucination classes deterministically: numbers, local places,
    record identifiers, coordinates and claims of official/current authority.
    """
    if not isinstance(answer, str) or not answer.strip():
        return False
    selected = cited_documents(answer, authorized_documents)
    evidence = authorized_evidence_text(selected)
    if not deterministic and not _claim_supported(answer, evidence):
        return False
    if not evidence.strip():
        return False

    answer_numbers = _normalized_numbers(answer)
    evidence_numbers = _normalized_numbers(evidence)
    if not answer_numbers.issubset(evidence_numbers):
        return False

    answer_lower = answer.casefold()
    evidence_lower = evidence.casefold()
    equivalent_terms = {term for group in _LOCAL_EQUIVALENTS for term in group}
    for group in _LOCAL_EQUIVALENTS:
        if any(term in answer_lower for term in group) and not any(term in evidence_lower for term in group):
            return False
    for term in _LOCAL_TERMS:
        if term not in equivalent_terms and term in answer_lower and term not in evidence_lower:
            return False

    if re.search(r"\b(?:ward|zone|case|complaint|report|ticket)\s*[#:]?\s*\d+\b", answer, re.I):
        if not all(token in evidence_numbers for token in answer_numbers):
            return False
    if any(claim in answer_lower and claim not in evidence_lower for claim in _OFFICIAL_CLAIMS):
        return False

    # Reuse the fallback fabrication detector as a conservative signal, but
    # accept it when every local term/number it found is present in evidence.
    if contains_fabricated_local_facts(answer):
        local_terms = [term for term in _LOCAL_TERMS if term in answer_lower]
        if any(term not in equivalent_terms and term not in evidence_lower for term in local_terms):
            return False

    if require_lexical_support:
        if not (_content_tokens(_CITATION.sub("", answer)) & _content_tokens(evidence)):
            return False
    return True


def guidance_only_text(answer: str, deterministic_db_answer: str, records: list[dict]) -> str:
    """Remove sentences that visibly carry DB facts before RAG verification."""
    # The preferred HYBRID shape is the exact server-authored SQL block followed
    # by model guidance. Remove that block atomically: line-oriented ranking and
    # comparison headers are not standalone facts, but they are still part of
    # the immutable structured section and must never be checked as guidance.
    if deterministic_db_answer and (answer or "").startswith(deterministic_db_answer):
        return (answer or "")[len(deterministic_db_answer):].strip()

    markers = _normalized_numbers(deterministic_db_answer)
    for row in records:
        for key in ("ward_name", "zone", "risk_level", "status", "candidate_status"):
            value = row.get(key)
            if isinstance(value, str) and value.strip():
                markers.add(value.casefold())

    kept = []
    for sentence in re.split(r"(?<=[.!?।])\s+|\n+", answer or ""):
        lowered = sentence.casefold()
        sentence_numbers = _normalized_numbers(sentence)
        has_named_marker = any(
            isinstance(marker, str) and not re.fullmatch(r"-?\d+(?:\.\d+)?", marker)
            and marker in lowered
            for marker in markers
        )
        has_structured_number = bool(sentence_numbers & markers) and bool(re.search(
            r"\b(?:ward|zone|cases?|count|index|risk|status|record|hotspot)\b",
            lowered,
        ))
        carries_db_fact = has_named_marker or has_structured_number
        if sentence.strip().startswith(SYNTHETIC_DEMO_ANSWER_NOTICE):
            carries_db_fact = True
        if sentence.strip() and not carries_db_fact:
            kept.append(sentence.strip())
    return " ".join(kept)


def structured_only_text(answer: str, deterministic_db_answer: str, records: list[dict]) -> str:
    """Return sentences that visibly state DB facts, excluding guidance prose."""
    if deterministic_db_answer and (answer or "").startswith(deterministic_db_answer):
        return deterministic_db_answer

    guidance = guidance_only_text(answer, deterministic_db_answer, records)
    guidance_parts = {
        part.strip().casefold()
        for part in re.split(r"(?<=[.!?।])\s+|\n+", guidance)
        if part.strip()
    }
    kept = []
    for sentence in re.split(r"(?<=[.!?।])\s+|\n+", answer or ""):
        if sentence.strip() and sentence.strip().casefold() not in guidance_parts:
            kept.append(sentence.strip())
    return " ".join(kept)
