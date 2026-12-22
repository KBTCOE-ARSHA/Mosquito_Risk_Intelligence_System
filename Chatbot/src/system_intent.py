"""
System Intent Classifier Module (Phase 2.3.5)
Mosquito RAG Nashik — Grounded Orchestration Pipeline

Lightweight, sub-millisecond intent classification before Query Router.
Intercepts system-level meta queries (help, capabilities, version, document list, scope)
without calling retriever, vector store, structured database, or LLM.

Categories:
  - CONVERSATIONAL: Greetings, thanks, and brief social turns.
  - SYSTEM_INFO: System meta-requests (capabilities, docs, version, help, covered topics).
  - DOMAIN_QUERY: Domain knowledge queries (biology, guidelines, vector control).
  - STRUCTURED_QUERY: Statistical and surveillance data queries (ward cases, hotspots).
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, Tuple

from src.query_router import route_query


# Keywords and exact phrases for system meta queries
SYSTEM_EXACT_TERMS = {
    "what is arsha", "who is arsha", "how can you help me", "what can i ask you",
    "what can this chatbot do", "what can arsha do",
    "arsha क्या कर सकता है", "arsha क्या कर सकती है",
    "arsha काय करू शकते", "arsha काय करू शकतो",
    "तू काय करू शकतोस", "तुम्ही काय करू शकता", "आप क्या कर सकते हैं",
    "तू कशी मदत करू शकतोस", "आप मेरी मदद कैसे कर सकते हैं", "arsha काय आहे", "arsha क्या है",
    "help", "about", "version", "credits", "repository", "documentation",
    "docs", "capabilities", "features", "commands",
    "menu", "info", "manual", "usage", "supported questions", "example questions",
    "sample questions", "what can you do", "what can this do", "what do you do",
    "what do you know", "what information do you have", "what info do you have",
    "what data do you have", "what documents are available", "what documents do you have",
    "what documents do you contain", "which documents are available", "which diseases are covered",
    "what diseases are covered", "what diseases do you cover", "what topics do you cover",
    "what papers do you have", "what guidelines do you contain",
    "which mosquito species do you know", "what mosquito species do you know",
    "what statistics can you provide", "what stats can you provide", "what statistics do you have",
    "what can i ask", "how to use", "system info", "system version", "current version",
    "model info", "what model are you running", "which model are you running",
    "what model do you use", "what system is this", "which system is this",
    "which sources do you use", "what sources do you use",
    "available documents", "supported diseases", "supported species",
    "supported statistics", "knowledge sources", "sources list"
}

# Regex patterns for system intent
SYSTEM_PATTERNS = [
    r"^\s*(what|which)\s+(can\s+you|do\s+you|are\s+your)\s+(do|have|offer|provide|support|contain|know|cover)\s*\??\s*$",
    r"^\s*(what|which)\s+(information|info|data|documents|docs|diseases|species|statistics|stats|topics|papers|guidelines)\s+(do\s+you\s+have|are\s+available|do\s+you\s+contain|are\s+covered|do\s+you\s+know|can\s+you\s+provide|do\s+you\s+support|do\s+you\s+cover)\s*\??\s*$",
    r"^\s*(list|show|display|tell\s+me)\s+(all\s+)?(capabilities|features|documents|docs|sources|diseases|species|statistics|stats|topics|commands|questions)\s*\??\s*$",
    r"^\s*(how\s+to\s+use|usage\s+guide|user\s+manual|help\s+me|about\s+this\s+system|system\s+capabilities)\s*\??\s*$",
    r"^\s*(version|credits|repository|documentation)\s*\??\s*$",
    r"^\s*(what|which)\s+(system|assistant|chatbot)\s+is\s+this\s*\??\s*$",
    r"^\s*(what|which)\s+(model|sources?)\s+(are\s+you\s+running|do\s+you\s+use)\s*\??\s*$",
]

CONVERSATIONAL_EXACT_TERMS = {
    "hi", "hello", "hey", "hiya", "how are you", "how are you doing",
    "thanks", "thank you", "thank you very much", "good morning",
    "good afternoon", "good evening", "good night", "what's up", "whats up",
    "नमस्ते", "नमस्कार", "हाय", "धन्यवाद", "शुक्रिया", "सुप्रभात",
    "शुभ सकाळ", "शुभ संध्याकाळ",
}

CONVERSATIONAL_PATTERNS = [
    r"^(?:h+i+|hello+|he+y+|hiya)(?:\s+there)?$",
    r"^(?:how\s+are\s+you|how(?:'s|\s+is)\s+it\s+going)$",
    r"^(?:thanks|thank\s+you)(?:\s+(?:very\s+much|so\s+much))?$",
    r"^good\s+(?:morning|afternoon|evening|night)$",
]


def is_topic_prompt(query: str) -> bool:
    """A bare topic needs a question, not an evidence search or guessed answer."""
    return query.strip().casefold().rstrip("?.!").strip() in {
        "mosquito", "mosquitoes", "मच्छर", "डास",
    }


def system_info_topic(query: str) -> str | None:
    """Recognize narrow metadata questions without capturing source-based health queries."""
    text = query.strip().casefold().rstrip("?.!").strip()
    if re.fullmatch(
        r"(?:what|which) (?:llm|model|language model) "
        r"(?:are you(?: using| running)?|do you use)|model info", text
    ):
        return "model"
    if re.fullmatch(
        r"(?:what|which) (?:documents?|docs|sources?) "
        r"(?:are you referring(?: to)?|are being referred to|do you mean|"
        r"do you use|do you have|are available)|"
        r"(?:available documents|knowledge sources|sources list|"
        r"(?:list|show|display) (?:all )?(?:documents|docs|sources))", text
    ):
        return "sources"
    return None

# Patterns that indicate domain or structured specifics (override system classification)
SPECIFIC_DOMAIN_MARKERS = [
    r"ward\s*\d+", r"\b(2024|2025|2026)\b", r"breteau", r"house\s+index",
    r"container\s+index", r"pupal\s+index", r"hotspot", r"cases\s+in",
    r"symptom", r"treatment", r"dosage", r"temephos", r"fogging",
    r"larvicide", r"protocol\s+for", r"how\s+to\s+(treat|prevent|control|spray|apply)",
    r"difference\s+between", r"comparison\s+between",
    r"\bmosquito(es)?\b", r"\b(dengue|malaria|chikungunya|zika)\b",
    r"\b(breed|breeds|breeding|reproduce|reproduction|habitat|habitats)\b",
    r"\b(larva|larvae|pupae|vector|vectors)\b",
]


def is_system_intent(query: str) -> bool:
    """
    Lightweight rule-based detection for system-level queries.
    Executes in < 1ms using string matching and pre-compiled regexes.
    """
    if not query or not isinstance(query, str):
        return False

    q_clean = query.strip().lower()
    q_words = q_clean.rstrip("?.").split()

    if not q_words:
        return False

    # Check override markers (if query asks for specific domain/ward facts)
    for marker in SPECIFIC_DOMAIN_MARKERS:
        if re.search(marker, q_clean):
            return False

    if system_info_topic(query) is not None:
        return True

    # 1. Single word or simple exact match
    if q_clean.rstrip("?.") in SYSTEM_EXACT_TERMS:
        return True

    # 2. Key phrases in short query (use word-boundary matching to prevent
    #    substring false positives like "hi" matching inside "nashik")
    if len(q_words) <= 12:
        domain_exclusions = {
            "ward", "treatment", "symptom", "cases", "dosage", "formula",
            "mayor", "weather", "forecast", "mosquito", "mosquitoes",
            "dengue", "malaria", "breeding", "reproduce", "larvae",
        }
        if not any(k in q_clean for k in domain_exclusions):
            for term in SYSTEM_EXACT_TERMS:
                # Multi-word terms can safely use substring matching;
                # single-word terms under 5 chars need word boundaries to
                # avoid matching inside longer words ("hi" in "nashik").
                if len(term.split()) > 1:
                    if term in q_clean:
                        return True
                elif len(term) < 5:
                    if re.search(rf"\b{re.escape(term)}\b", q_clean):
                        return True
                else:
                    if term in q_clean:
                        return True

    # 3. Regex pattern match
    for pattern in SYSTEM_PATTERNS:
        if re.search(pattern, q_clean):
            return True

    return False


def is_conversational_intent(query: str) -> bool:
    """Detect a pure greeting/social turn without capturing a substantive question."""
    if not query or not isinstance(query, str):
        return False

    q_clean = re.sub(r"[!?.,]+$", "", query.strip().lower()).strip()
    # Addressing the assistant does not turn a pure greeting into a corpus query.
    # Only strip a trailing name; substantive questions still need normal routing.
    q_clean = re.sub(r"(?:\s*[,،]\s*|\s+)(?:arsha|अर्शा)$", "", q_clean).strip()
    if q_clean in CONVERSATIONAL_EXACT_TERMS:
        return True
    return any(re.fullmatch(pattern, q_clean) is not None for pattern in CONVERSATIONAL_PATTERNS)


class SystemIntentClassifier:
    """
    Sub-millisecond System Intent Layer Classifier.
    Decides whether a query is CONVERSATIONAL, SYSTEM_INFO, DOMAIN_QUERY, or STRUCTURED_QUERY.
    """

    def __init__(self):
        pass

    def classify(self, query: str) -> Tuple[str, float]:
        """
        Classifies the query intent.

        Returns:
            Tuple of (intent_category, execution_time_ms)
            where intent_category is one of:
              - 'CONVERSATIONAL'
              - 'SYSTEM_INFO'
              - 'DOMAIN_QUERY'
              - 'STRUCTURED_QUERY'
        """
        t0 = time.perf_counter()

        if not isinstance(query, str) or not query.strip():
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return "CONVERSATIONAL", round(elapsed_ms, 3)

        if is_conversational_intent(query) or is_topic_prompt(query):
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return "CONVERSATIONAL", round(elapsed_ms, 3)

        if is_system_intent(query):
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return "SYSTEM_INFO", round(elapsed_ms, 3)

        # Delegate non-system queries to Query Router for exact alignment
        route = route_query(query)
        intent_cat = "STRUCTURED_QUERY" if route in ("structured", "hybrid") else "DOMAIN_QUERY"

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return intent_cat, round(elapsed_ms, 3)
