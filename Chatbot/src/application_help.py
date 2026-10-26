"""Small deterministic boundary for questions about using ARSHA itself.

These topic labels select a governed corpus lane, never a permission or action.
"""
from __future__ import annotations

import re


APPLICATION_HELP_DOMAIN = "application_help"
PUBLIC_HEALTH_DOMAIN = "public_health"

_TOPICS = (
    ("reporting", re.compile(
        r"(?:\b(?:how|where|what happens|after)\b.{0,90}\b(?:report|submit|reporting|complaint)\b.{0,65}\b(?:mosquito|hotspot|breeding|citizen|report|site)\b|"
        r"\b(?:report|submit)\b.{0,55}\b(?:chatbot|arsha|breeding site|mosquito hotspot)\b|"
        r"रिपोर्ट(?![^?]{0,45}सत्यापन).{0,45}(?:कैसे|बाद|जमा)|शिकायत.{0,45}(?:कैसे|बाद)|"
        r"तक्रार.{0,45}(?:कशी|नंतर|अहवाल)|अहवाल.{0,45}(?:कसा|नंतर))", re.I)),
    ("review", re.compile(
        r"(?:^\s*how\s+does\s+verification\s+work\s*\??\s*$|"
        r"\b(?:report verification|verify reports?|staff review|review reports?|after i submit|after submitting)\b|"
        r"\bwhat happens\b.{0,55}\breport\b|"
        r"सत्यापन|पडताळणी|पडताळ|कर्मचारी.{0,35}रिपोर्ट|अधिकारी.{0,35}अहवाल)", re.I)),
    ("visibility", re.compile(
        r"(?:\b(?:citizens?|public)\b.{0,65}\b(?:see|view|access)\b.{0,65}\b(?:staff|operational|hotspot|report)\b|"
        r"\b(?:why|can|cannot|can't)\b.{0,75}\b(?:operational hotspot|staff hotspot|staff data|coordinates|access denied|request denied)\b|"
        r"\b(?:role|jurisdiction|permission|access)\b.{0,50}\b(?:arsha|chatbot|staff|report|hotspot)\b|"
        r"नागरिक.{0,55}(?:कर्मचारी|डेटा|हॉटस्पॉट)|प्रवेश.{0,30}(?:नकार|परवानगी)|"
        r"अनुमति.{0,30}(?:रिपोर्ट|डेटा)|अधिकार.{0,30}(?:रिपोर्ट|डेटा))", re.I)),
    ("hotspot_lifecycle", re.compile(
        r"(?:\b(?:difference between|meaning of|what is a|what does)\b.{0,85}\b(?:synthetic hotspot|hotspot candidate|operational hotspot|citizen report)\b|"
        r"\b(?:candidate|promotion|promoted)\b.{0,50}\b(?:hotspot|report)\b|"
        r"सिंथेटिक.{0,35}हॉटस्पॉट|कृत्रिम.{0,35}हॉटस्पॉट|उमेदवार.{0,35}हॉटस्पॉट)", re.I)),
    ("location_privacy", re.compile(
        r"(?:\b(?:my location|location unavailable|location is unavailable)\b.{0,70}\b(?:chatbot|arsha|store|stored|unavailable|privacy)\b|"
        r"\bgps\b.{0,70}\b(?:chatbot|arsha|store|stored|privacy)\b|"
        r"\b(?:chatbot|arsha)\b.{0,60}\b(?:gps|location|conversation|history|privacy)\b|"
        r"जीपीएस.{0,40}(?:साठव|जमा|स्टोर)|स्थान.{0,40}(?:उपलब्ध|चैटबॉट|संग्रह)|"
        r"लोकेशन.{0,40}(?:उपलब्ध|चैटबॉट|स्टोर))", re.I)),
    ("scope_languages", re.compile(
        r"(?:\b(?:what languages are supported|supported languages|which languages|non.mosquito questions|out.of.domain|unsupported questions)\b|"
        r"\b(?:chatbot|arsha)\b.{0,65}\b(?:languages|non.mosquito|other questions|scope|limitations)\b|"
        r"भाषा.{0,35}(?:समर्थित|सहायता|उपलब्ध)|कोणत्या भाषा|इतर प्रश्न)", re.I)),
)

_EXPLANATORY = re.compile(
    r"(?i)\b(?:how|what|why|can|does|do|which|explain|difference|after)\b|"
    r"(?:कैसे|क्या|क्यों|बाद|कौन|समझा|कशी|कसा|काय|का|नंतर|फरक|सांगा)"
)
_RECORD_ID = re.compile(r"(?i)\b(?:report|hotspot|candidate|ticket|complaint)\s*[#:]?\s*\d+\b")
_ACTION_REQUEST = re.compile(
    r"(?i)^\s*(?:(?:can|could|would|will)\s+(?:you|arsha|(?:the|this)\s+chatbot)\s+"
    r"(?:please\s+)?(?:submit|file|create|verify|approve|reject|promote|delete|update)\b|"
    r"(?:क्या|कृपया).{0,35}आप.{0,90}(?:जमा|दर्ज|सत्यापित|मंजूर|हटा)|"
    r"(?:तुम्ही|कृपया).{0,90}(?:तक्रार|अहवाल|रिपोर्ट).{0,50}(?:नोंदव|सादर|पडताळ|मंजूर|हटव))"
)


def is_application_action_request(question: str) -> bool:
    """A request for ARSHA to change a record is not product-help guidance."""
    return isinstance(question, str) and bool(_ACTION_REQUEST.search(question))


def classify_application_help(question: str) -> str | None:
    """Return a public help topic only for an explanatory product question."""
    if not isinstance(question, str) or len(question) > 400 or not _EXPLANATORY.search(question):
        return None
    if _RECORD_ID.search(question) or is_application_action_request(question):
        return None
    normalized = question.casefold()
    for topic, pattern in _TOPICS:
        if pattern.search(normalized):
            return topic
    return None


_SEARCH_QUERIES = {
    "reporting": "ARSHA citizen report submission breeding site separate chat",
    "review": "ARSHA citizen report staff human verification review pending",
    "visibility": "ARSHA citizen staff access operational hotspot GIS role jurisdiction",
    "hotspot_lifecycle": "ARSHA synthetic demo hotspot citizen report candidate promotion operational",
    "location_privacy": "ARSHA location aware chat GPS conversation context privacy",
    "scope_languages": "ARSHA chatbot supported languages questions scope limitations",
}


def help_retrieval_query(topic: str) -> str:
    return _SEARCH_QUERIES[topic]


def document_domain(metadata: dict | None) -> str:
    """Legacy governed health chunks have no domain field."""
    return (metadata or {}).get("corpus_domain") or PUBLIC_HEALTH_DOMAIN
