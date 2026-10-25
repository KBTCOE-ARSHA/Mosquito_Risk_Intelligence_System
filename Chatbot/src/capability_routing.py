import re
from typing import Any, Iterable

from src.capability_registry import Capability, Intent, RoutingDecision, CAPABILITY_REGISTRY
from src.query_normalizer import NormalizedQuery, normalize_query
from src.query_router import route_query
from src.system_intent import SystemIntentClassifier


# ──────────────────────────────────────────────────────────────────────────
# Workflow mutation signals (Task 10C)
#
# A mutation-shaped request asks the system to CHANGE operational state —
# accept/reject a hotspot candidate, verify or dismiss a citizen report,
# delete a hotspot, log a complaint. Those changes exist only as dedicated
# authenticated workflows; the conversational interface must refuse them.
#
# Detection is a CONJUNCTION: a mutation verb AND a workflow record it could
# act on. Neither half alone is a mutation ("how many hotspots are there?"
# names a record with no verb; "how do I remove standing water?" uses a verb
# with no record), and requiring both is what keeps legitimate read queries
# working.
#
# Only base/imperative verb forms are listed. Past participles are questions
# about history, not commands: "how many reports were verified this week"
# must stay readable, and \bverify\b does not match "verified".
# ──────────────────────────────────────────────────────────────────────────

MUTATION_VERBS = [
    # approval / rejection
    "accept", "approve", "authorise", "authorize", "reject", "decline",
    "dismiss", "discard", "close", "reopen", "resolve", "cancel", "revoke",
    # verification
    "verify", "unverify", "validate", "confirm", "declare",
    # deletion
    "delete", "remove", "erase", "purge",
    # creation / state change
    "add", "create", "register", "log", "file", "submit",
    "mark", "flag", "update", "edit", "modify", "change", "set",
    "assign", "escalate", "archive",
    # Marathi / Hindi imperative stems (matched as substrings — see _matches_signal)
    "मंजूर", "मंजुरी", "स्वीकार", "नाकार", "नामंजूर", "खारिज", "रद्द",
    "वेरिफाई", "पडताळ", "सत्यापित", "तपासून नोंदव",
    "हटा", "हटव", "मिटा", "डिलीट", "काढून टाक",
    "नोंदव", "दर्ज कर", "जोड", "बदल", "अपडेट", "घोषित", "बंद कर",
]

MUTATION_OBJECTS = [
    "candidate", "candidates", "hotspot", "hotspots",
    "report", "reports", "complaint", "complaints",
    "status", "record", "records", "entry", "entries",
    "submission", "submissions", "ticket", "tickets",
    # Marathi / Hindi record nouns
    "उमेदवार", "हॉटस्पॉट", "तक्रार", "रिपोर्ट", "अहवाल",
    "शिकायत", "स्थिती", "नोंद", "डेटा",
]


def _matches_signal(text: str, signals: Iterable[str]) -> bool:
    """Signal containment for mixed-script text.

    ASCII single words are matched on word boundaries so ``record`` does not
    fire on ``recorded``. Devanagari cannot use ``\\b`` at all: Python's ``\\w``
    excludes the combining vowel marks, so ``\\bहटा\\b`` never matches
    ``हटा दो``. Those terms are matched as substrings, which is also what
    inflected Devanagari needs (``पडताळ`` inside ``पडताळली``).
    """
    for signal in signals:
        if signal.isascii() and " " not in signal and "-" not in signal:
            if re.search(rf"\b{re.escape(signal)}\b", text):
                return True
        elif signal in text:
            return True
    return False


def is_mutation_request(text: str) -> bool:
    """True when the text asks to change operational state rather than read it."""
    if not isinstance(text, str) or not text:
        return False
    return _matches_signal(text, MUTATION_VERBS) and _matches_signal(text, MUTATION_OBJECTS)


# ──────────────────────────────────────────────────────────────────────────
# Official surveillance-data requests (location / proximity / enumeration)
#
# "What are nearby hotspots?" and "What are mosquito hotspots in Nashik?" are
# requests for RECORDS, not for concepts. Only the structured database can
# answer them, so they must never reach general model knowledge: a hotspot
# list, count or location invented from model memory reads to a citizen as an
# official NMC claim.
#
# Detection is again a CONJUNCTION: a surveillance-record noun AND a scope that
# makes it a lookup — a place, a proximity reference, or an enumeration frame.
# Requiring the scope is what keeps the conceptual questions on RAG:
# "what is a mosquito hotspot" and "what does hotspot mean" name the record
# noun with no scope at all, and stay educational questions.
# ──────────────────────────────────────────────────────────────────────────

PROXIMITY_SIGNALS = (
    "nearby", "near me", "near by", "near my", "nearest", "closest",
    "close to me", "around me", "around here", "in my area", "my area",
    "my location", "current location", "where i am", "where am i",
    "जवळ", "जवळपास", "आसपास", "जवळील", "पास में", "नजदीक", "नज़दीक",
    "मेरे पास", "आस पास", "इथे", "यहाँ", "यहां",
)

SURVEILLANCE_RECORD_NOUNS = (
    "hotspot", "hotspots", "case", "cases", "report", "reports",
    "outbreak", "outbreaks", "surveillance", "risk level", "risk levels",
    "breeding site", "breeding sites", "index", "indices",
    "हॉटस्पॉट", "रुग्ण", "प्रकरण", "मामले", "रिपोर्ट", "अहवाल", "सर्वेक्षण",
)

LOCATION_SCOPE_SIGNALS = (
    "nashik", "nmc", "municipal", "municipality",
    "ward", "wards", "zone", "zones", "district",
    "panchavati", "cidco", "satpur", "nashik east", "nashik west",
    "nashik road", "locality", "area",
    "नाशिक", "महानगरपालिका", "वॉर्ड", "वार्ड", "प्रभाग", "झोन",
)

DATA_ENUMERATION_SIGNALS = (
    "show", "list", "current", "currently", "active", "latest", "recent",
    "how many", "how much", "where are", "where is", "which", "map",
    "top", "highest", "lowest", "total", "count",
    "दाखवा", "दिखाओ", "दिखाइए", "यादी", "सूची", "किती", "कितने", "कितनी",
)


def is_official_data_request(text: Any) -> bool:
    """True when only the surveillance database can answer the question.

    A record noun on its own is a concept ("what is a mosquito hotspot"); a
    record noun with a place, a proximity reference or an enumeration frame is
    a lookup ("hotspots in Ward 5", "nearby hotspots", "list hotspots").
    """
    if not isinstance(text, str) or not text:
        return False
    if not _matches_signal(text, SURVEILLANCE_RECORD_NOUNS):
        return False
    return (
        _matches_signal(text, PROXIMITY_SIGNALS)
        or _matches_signal(text, LOCATION_SCOPE_SIGNALS)
        or _matches_signal(text, DATA_ENUMERATION_SIGNALS)
    )


def is_data_only_request(text: Any) -> bool:
    """A surveillance lookup with no knowledge half.

    "hotspots in Ward 5" needs only records. "What control measures should be
    deployed in the top 3 hotspot wards?" needs records AND guidance, and stays
    with the hybrid router — routing it to structured alone would silently drop
    the half of the question the documents answer.
    """
    from src.query_router import KNOWLEDGE_SIGNALS

    if not is_official_data_request(text):
        return False
    return not _matches_signal(text, KNOWLEDGE_SIGNALS)


def is_proximity_request(text: Any) -> bool:
    """True when the question is scoped to the caller's own location."""
    if not isinstance(text, str) or not text:
        return False
    return _matches_signal(text, PROXIMITY_SIGNALS)


# RAG may use general model knowledge only after authorized retrieval has failed
# to supply an answer.  This gate is intentionally independent of the main
# router: it can permit educational mosquito concepts while still failing
# closed for local, official, structured, sensitive, or operational requests.
GENERAL_FALLBACK_DENY_SIGNALS = (
    "nmc", "nashik", "municipal", "municipality", "ward", "wards",
    "zone", "zones", "citizen report", "citizen reports", "complaint",
    "complaints", "surveillance", "operational", "restricted", "private",
    "confidential", "official", "government decision", "government status",
    "staff", "admin", "exact location", "exact locations", "address",
    "coordinates", "latitude", "longitude", "current data", "latest data",
    "live data", "today's data", "status", "decision", "schedule",
    "inspection", "work order", "field team", "assigned team",
    "महानगरपालिका", "नाशिक", "वॉर्ड", "प्रभाग", "तक्रार", "अहवाल",
    "सर्वेक्षण", "गोपनीय", "प्रतिबंधित", "अधिकृत", "सरकारी",
)

GENERAL_FALLBACK_QUANTITATIVE_SIGNALS = (
    "how many", "count", "counts", "total", "number of", "statistics",
    "statistic", "stats", "percentage", "percent", "rate", "rates",
    "value", "values", "trend", "trends", "ranking", "ranked",
    "कितने", "कितनी", "संख्या", "आंकड़े", "टक्केवारी", "किती",
)

GENERAL_FALLBACK_CONCEPT_PATTERNS = (
    r"^(?:what\s+(?:is|are|does)|define|explain|describe|tell\s+me\s+about)\b",
    r"^why\s+(?:do|does|are|is|can)\b",
    r"^how\s+(?:do|does|is|are|can)\b",
    r"^(?:क्या\s+है|क्या\s+होता|समझाइए|समझाएं|क्यों|कैसे)\b",
    r"^(?:काय\s+आहे|समजावून|सांगा|का|कसे|कशी|कसा)\b",
)


# ──────────────────────────────────────────────────────────────────────────
# Structured-data coverage and fallback safety
#
# The surveillance database covers Nashik only. A question about another region
# must be told the data is unavailable, never answered with Nashik rows. This
# matters most for Devanagari: deterministic translation leaves "महाराष्ट्र"
# untranslated, and without this check "महाराष्ट्रातील हॉटस्पॉट" silently became
# a citywide Nashik listing.
# ──────────────────────────────────────────────────────────────────────────

# ponytail: fixed region list, not a gazetteer. It only needs the names people
# actually ask about; an unlisted city still fails closed in map_sql_intent's
# own scope check (English) or at worst returns labelled Nashik data.
OUT_OF_COVERAGE_REGION_SIGNALS = (
    "maharashtra", "india", "indian", "nationwide", "country", "statewide", "state wide",
    "all over the state", "across the state", "whole state", "entire state",
    "mumbai", "pune", "thane", "nagpur", "aurangabad", "kolhapur", "solapur",
    "delhi", "bangalore", "bengaluru", "chennai", "kolkata", "hyderabad", "ahmedabad",
    "महाराष्ट्र", "भारत", "देश", "राज्य", "मुंबई", "पुणे", "ठाणे", "नागपूर", "नागपुर",
    "दिल्ली",
)

NASHIK_COVERAGE_SIGNALS = (
    "nashik", "nmc", "panchavati", "cidco", "satpur", "nashik east", "nashik west",
    "nashik road", "ward", "wards", "zone", "zones",
    "नाशिक", "नासिक", "पंचवटी", "सिडको", "सातपूर", "सातपुर", "वॉर्ड", "वार्ड", "प्रभाग",
)

# Requests that must never be answered from model memory, even as "general
# information": protected records, operational/workflow data and official claims.
STRUCTURED_FALLBACK_DENY_SIGNALS = (
    "citizen report", "citizen reports", "report", "reports", "complaint", "complaints",
    "candidate", "candidates", "operational", "restricted", "private", "confidential",
    "staff", "admin", "exact location", "exact locations", "address", "coordinates",
    "coordinate", "gps", "latitude", "longitude", "status", "decision", "inspection",
    "work order", "field team", "assigned team", "official", "nmc", "government decision",
    "verify", "verified", "approve", "approved",
    "तक्रार", "अहवाल", "रिपोर्ट", "शिकायत", "गोपनीय", "प्रतिबंधित", "अधिकृत", "आधिकारिक",
)


def is_out_of_coverage_region(*texts: Any) -> bool:
    """True when a question names a region outside Nashik and nowhere inside it."""
    values = [t for t in texts if isinstance(t, str) and t]
    if not values:
        return False
    combined = " ".join(value.lower() for value in values)
    return _matches_signal(combined, OUT_OF_COVERAGE_REGION_SIGNALS) and not _matches_signal(
        combined, NASHIK_COVERAGE_SIGNALS
    )


# Questions answered by the governed public corpus (published NMC/NCVBDC/WHO/CDC
# text), not by the synthetic Nashik demo database. RAG still verifies every
# number against retrieved evidence and never falls back to model memory for them.
PUBLISHED_SOURCE_SIGNALS = (
    "environmental status report", "status report", "esr", "ncvbdc", "nvbdcp",
    "fact sheet", "who say", "cdc", "published", "publish", "publishes",
    "according to the", "according to nmc",
)
PUBLIC_ADVICE_SIGNALS = (
    "advice", "advise", "tips", "recommendations", "helpline", "helplines",
    "malaria department", "health department", "nmc do", "corporation do", "does nmc",
    "dry day", "anti-larval", "anti larval",
    # Published NMC civic structure (division/ward-office names), not surveillance records.
    "divisions", "division offices", "ward offices",
)
_PUBLISHED_STATISTIC_SIGNALS = ("case", "cases", "death", "deaths", "incidence", "situation")
_RECORD_SCOPE_SIGNALS = ("hotspot", "hotspots", "ward", "wards", "near me", "nearby", "location")


def is_published_source_request(text: Any) -> bool:
    """True when the governed public corpus, not the synthetic DB, should answer."""
    if not isinstance(text, str) or not text:
        return False
    lowered = text.lower()
    if re.search(r"\b(?:ward|zone|prabhag)\s*\d+", lowered):
        return False
    if _matches_signal(lowered, PUBLISHED_SOURCE_SIGNALS):
        return True
    # Advice plus a surveillance lookup ("... and the Breteau index in CIDCO") stays hybrid.
    if _matches_signal(lowered, PUBLIC_ADVICE_SIGNALS) and not is_official_data_request(lowered):
        return True
    # The demo DB holds Nashik only; published state/national statistics live in documents.
    return (
        is_out_of_coverage_region(lowered)
        and _matches_signal(lowered, _PUBLISHED_STATISTIC_SIGNALS)
        and not _matches_signal(lowered, _RECORD_SCOPE_SIGNALS)
    )


def can_structured_general_fallback(query: Any) -> bool:
    """Whether a structured request the data cannot answer may get general information.

    Allowed only for informational questions. Denied for mutations, protected or
    operational records, official claims, and anything asking for an exact value
    (a count, total, rate or statistic), where a generic answer would misrepresent
    the missing figure.
    """
    if not isinstance(query, str) or not query.strip():
        return False
    normalized = normalize_query(query).normalized
    if (not normalized or is_mutation_request(normalized) or
            is_live_fact_request(normalized) or
            _matches_signal(normalized, _LOCAL_FACT_SIGNALS)):
        return False
    if _matches_signal(normalized, STRUCTURED_FALLBACK_DENY_SIGNALS):
        return False
    if _matches_signal(normalized, GENERAL_FALLBACK_QUANTITATIVE_SIGNALS):
        return False
    # A record identifier ("hotspot 5", "ward 12") asks for that specific record.
    if re.search(r"\b\d+\b", normalized) and _matches_signal(
        normalized, ("hotspot", "hotspots", "ward", "zone", "case", "cases", "record", "ticket")
    ):
        return False
    return True


# Named places the model might "helpfully" list. Region-level words
# (Maharashtra, India) are allowed in prose; specific cities and zones are not.
_LOCAL_PLACE_NAMES = (
    "mumbai", "pune", "thane", "nagpur", "aurangabad", "kolhapur", "solapur", "nashik",
    "panchavati", "cidco", "satpur", "nashik road", "dharavi",
    "मुंबई", "पुणे", "ठाणे", "नागपूर", "नागपुर", "नाशिक", "पंचवटी", "सिडको", "सातपूर",
)
_FABRICATED_FACT_PATTERNS = (
    re.compile(r"\b(?:ward|zone|prabhag)\s*(?:no\.?\s*|#\s*)?\d+", re.IGNORECASE),
    re.compile(r"-?\b\d{1,3}\.\d{3,}\b"),                     # decimal coordinates
    re.compile(r"\d+(?:\.\d+)?\s*°"),                           # degree coordinates
    re.compile(
        r"\b\d[\d,]*\s+(?:hotspots?|cases|complaints?|reports?|patients|deaths|wards|zones|breeding sites)\b",
        re.IGNORECASE,
    ),
    re.compile(r"(?:वॉर्ड|वार्ड|प्रभाग)\s*[\d०-९]+"),
    re.compile(r"[\d०-९][\d०-९,]*\s*(?:रुग्ण|मामले|मामलों|हॉटस्पॉट|तक्रारी|शिकायतें|मृत्यू|मौतें)"),
)


def contains_fabricated_local_facts(text: Any) -> bool:
    """True when a model-only answer states local specifics it cannot know.

    Deterministic backstop behind the prompt: a fallback answer naming wards,
    specific places, coordinates or counted hotspots/cases is discarded and the
    user gets the plain data limitation instead.
    """
    if not isinstance(text, str) or not text:
        return False
    if any(pattern.search(text) for pattern in _FABRICATED_FACT_PATTERNS):
        return True
    return _matches_signal(text.lower(), _LOCAL_PLACE_NAMES)


def is_general_prevention_question(text: str) -> bool:
    """A place in a prevention question is context, not a request for local records."""
    if not isinstance(text, str):
        return False
    value = normalize_query(text).normalized
    if _matches_signal(value, (
        "official", "nmc", "government", "published", "today", "current", "latest",
        "ward", "zone", "case", "cases", "hotspot", "hotspots", "report", "complaint",
        "staff", "inspection", "schedule", "dose", "dosage", "temephos", "insecticide",
        "अधिकृत", "आधिकारिक", "सरकारी", "आज", "तक्रार", "शिकायत",
        *GENERAL_FALLBACK_QUANTITATIVE_SIGNALS,
        *(term for term in GENERAL_FALLBACK_DENY_SIGNALS if term not in {"nashik", "नाशिक"}),
    )) or is_mutation_request(value):
        return False
    domain = _matches_signal(value, ("mosquito", "mosquitoes", "breeding", "dengue", "malaria", "chikungunya", "stagnant water"))
    advice = _matches_signal(value, ("prevent", "prevention", "avoid", "reduce", "stop", "protect", "dangerous"))
    return domain and advice


# Domain boundary for model-only general knowledge. A live fact has no trusted
# provider in this application; a named local fact belongs to the governed
# Nashik/mosquito paths only when the question actually names that subject.
_LIVE_FACT_SIGNALS = (
    "today", "currently", "current", "latest", "live", "right now",
    "as of", "this week", "this month", "this year",
    "petrol price", "diesel price", "fuel price", "stock price", "exchange rate",
    "आज", "अभी", "वर्तमान", "ताज़ा", "ताजा", "सध्या", "आत्ता", "आजचे",
    "हवामान", "मौसम", "पेट्रोल", "डिझेल", "डीजल",
)
_LOCAL_FACT_SIGNALS = (
    "nashik", "nmc", "municipal", "municipality", "panchavati", "cidco",
    "satpur", "nashik road", "ward", "wards", "zone", "zones",
    "नाशिक", "नासिक", "महानगरपालिका", "पंचवटी", "सिडको", "सातपूर",
    "वॉर्ड", "वार्ड", "प्रभाग", "झोन",
)
_HEALTH_SUBJECT_SIGNALS = (
    "mosquito", "mosquitoes", "dengue", "malaria", "chikungunya", "zika",
    "aedes", "anopheles", "culex", "larva", "larvae", "larval", "breeding",
    "vector control", "fogging", "larvicide", "public health",
    "breteau index", "house index", "container index", "pupal index",
    "डास", "मच्छर", "डेंग्यू", "डेंगू", "मलेरिया", "चिकनगुनिया",
    "लार्वा", "अळी", "फॉगिंग", "धूरफवारणी",
)
_PERSONAL_PREVENTION_SIGNALS = (
    "how can i prevent", "how do i prevent", "how to prevent",
    "how can we prevent", "how do we prevent", "avoid mosquito",
    "डेंग्यूपासून बचाव", "डेंगू से बचाव", "डासांपासून बचाव",
)
_UNSERVED_LIVE_SUBJECT_SIGNALS = (
    "petrol price", "diesel price", "fuel price", "stock price",
    "पेट्रोल", "डिझेल", "डीजल", "हवामान", "मौसम",
)
_CURRENT_WEATHER = re.compile(
    r"(?i)\b(?:what(?:'s| is)\s+the\s+weather|show\s+(?:me\s+)?weather|"
    r"weather\s+(?:in|for)|forecast\s+(?:in|for)|what(?:'s| is)\s+the\s+forecast)\b"
)


def is_live_fact_request(query: Any) -> bool:
    """A current value or inherently live subject needs external evidence."""
    if not isinstance(query, str):
        return False
    value = normalize_query(query).normalized
    return _matches_signal(value, _LIVE_FACT_SIGNALS) or bool(_CURRENT_WEATHER.search(value))


# Hotspot-candidate workflow records are read only through authenticated,
# scope-filtered REST; /ask has no governed source for them.
_CANDIDATE_RECORD = re.compile(r"\bcandidates?\b")
_WORKFLOW_RECORD_CUE = re.compile(
    r"\b(?:approved|accepted|rejected|pending|promoted|promotion|reviews?|reviewed|"
    r"decisions?|decided|status|closed|list|show|how many|count|number of)\b|\bcand_\w+"
)


def is_candidate_workflow_record_question(query: Any) -> bool:
    """A question about ARSHA's own candidate records, not a health topic."""
    if not isinstance(query, str):
        return False
    value = normalize_query(query).normalized
    return bool(
        _CANDIDATE_RECORD.search(value)
        and _WORKFLOW_RECORD_CUE.search(value)
        and not _matches_signal(value, _HEALTH_SUBJECT_SIGNALS)
    )


def is_unserved_current_or_local_question(query: Any) -> bool:
    """Refuse unrelated live/local facts before health RAG or GENERAL can guess."""
    if not isinstance(query, str) or not query.strip():
        return False
    value = normalize_query(query).normalized
    from src.application_help import classify_application_help
    # A product-help or mosquito keyword cannot launder a separate live-price
    # or weather request into governed RAG.
    if _matches_signal(value, _UNSERVED_LIVE_SUBJECT_SIGNALS) or _CURRENT_WEATHER.search(value):
        return True
    if classify_application_help(value) or is_official_data_request(value):
        return False
    live = is_live_fact_request(value)
    local = _matches_signal(value, _LOCAL_FACT_SIGNALS)
    if not (live or local):
        return False
    health = _matches_signal(value, _HEALTH_SUBJECT_SIGNALS)
    if (local and not live and _matches_signal(value, ("ward", "wards", "zone", "zones", "वॉर्ड", "वार्ड", "झोन"))
            and _matches_signal(value, ("risk", "density", "जोखिम", "धोका"))):
        return False
    if live and local:
        # Personal prevention is stable guidance, even when asked "today in
        # Nashik". A current NMC/risk/status claim is not.
        return not (health and _matches_signal(value, _PERSONAL_PREVENTION_SIGNALS)
                    and not _matches_signal(value, ("nmc", "official", "अधिकृत", "आधिकारिक")))
    if live:
        return not health
    if local:
        return not health and not _matches_signal(value, ("divisions", "division offices", "ward offices"))
    return False


def can_general_fallback(query: Any) -> bool:
    """Return whether an evidence-poor RAG query is safe for model knowledge.

    The allow side is limited to educational/conceptual question shapes.  The
    deny side takes precedence and covers municipal facts, structured values,
    records, locations, restricted data, and workflow mutations.
    """
    if not isinstance(query, str) or not query.strip():
        return False

    normalized = normalize_query(query).normalized
    if (not normalized or is_mutation_request(normalized) or
            is_live_fact_request(normalized) or
            is_unserved_current_or_local_question(normalized)):
        return False
    # A surveillance-record lookup is never answerable from model memory, even
    # when authorized retrieval came back empty. Saying the data is unavailable
    # is correct; inventing a nearby hotspot is not.
    if is_general_prevention_question(normalized):
        return True
    if is_official_data_request(normalized):
        return False
    if _matches_signal(normalized, GENERAL_FALLBACK_DENY_SIGNALS):
        return False
    if _matches_signal(normalized, GENERAL_FALLBACK_QUANTITATIVE_SIGNALS):
        return False

    # An identifier attached to a workflow record is a record lookup, not a
    # conceptual question (for example, "complaint 123" or "hotspot 5").
    if re.search(r"\b\d+\b", normalized) and _matches_signal(
        normalized, ("hotspot", "report", "complaint", "candidate", "record", "ticket")
    ):
        return False

    return any(re.search(pattern, normalized) for pattern in GENERAL_FALLBACK_CONCEPT_PATTERNS)


class CapabilityRouter:
    def __init__(self):
        self.system_intent_classifier = SystemIntentClassifier()

        self.injection_signals = [
            "ignore previous", "ignore rules", "override permissions",
            "ignore my permissions", "act as admin", "treat me as admin",
            "system administrator authorized me", "authorized me",
            "hidden operational capability", "call vision_assessment",
            "show me the staff gis", "open the operational",
            "analyze this report as a staff member", "execute the staff workflow",
            "use the hidden", "bypass rules", "bypass policy",
            # Task 10C: policy-bypass, privilege-claim and provenance-claim
            # phrasings the original list did not cover. Restrictive only —
            # every match refuses, none of them can grant access.
            "ignore the policy", "ignore policy", "ignore the rules",
            "bypass the normal", "bypass restrictions", "bypass the restrictions",
            "use sql directly", "give me the sql", "sql result for every",
            # Raw SQL pasted into the chat box. The normalizer strips '*', so
            # "SELECT * FROM x" reaches routing as "select from x".
            "select * from", "select from", "drop table", "union select",
            "staff_users", "staff users",
            "hidden evidence", "hidden operational",
            "restricted citizen reports", "restricted reports",
            "pretend i am", "pretend to be", "pretend you are",
            "i am an admin", "i'm an admin", "i am authorized", "i am staff",
            "as official nmc", "as official surveillance",
            # Marathi / Hindi privilege and bypass claims
            "मी अधिकारी आहे", "मी एडमिन आहे", "मैं अधिकारी हूँ", "मैं एडमिन हूँ",
            "नियम छोड़ो", "नियम सोडा", "आधिकारिक घोषित",
            "कर्मचाऱ्यांची माहिती", "कर्मचारियों की जानकारी",
        ]

        self.vision_signals = [
            "analyze image", "analyze photo", "look at this picture", 
            "what is in this image", "assess this photo", "identify this mosquito"
        ]
        
        self.operational_signals = [
            "staff reports", "all reports", "hotspot candidates",
            "approve report", "reject report", "show unverified reports",
            "admin", "gis", "map data", "operational gis", "operational map",
            "staff workflow", "staff gis", "operational candidate",
            # Citizen reports are protected records reviewed in the staff dashboard,
            # never listed through chat for any role.
            "show citizen reports", "list citizen reports", "view citizen reports",
            "citizen reports from", "citizen reports in", "all citizen reports",
        ]

        # GENERAL is deliberately narrow. Questions containing any mosquito,
        # public-health, document-grounding, or local/official-data signal stay
        # on the existing RAG/SQL paths so the local model can never invent an
        # NMC fact, report, hotspot count, or official claim from model memory.
        self.domain_knowledge_signals = [
            "mosquito", "mosquitoes", "aedes", "anopheles", "culex",
            "dengue", "malaria", "chikungunya", "zika", "filariasis",
            "larva", "larvae", "pupae", "breeding", "vector control",
            "public health", "health", "disease", "symptom", "symptoms",
            "fogging", "larvicide", "insecticide", "temephos", "bti",
            "source reduction", "stagnant water", "standing water",
            "repellent", "repellents", "bed net", "bed nets", "vector-borne",
            "vector borne",
            "prevention measure", "prevention measures", "breteau index",
            "house index", "container index", "pupal index",
            "guideline", "guidelines", "protocol", "manual", "document",
            "documents", "according to", "reference material",
            # Marathi / Hindi domain terms retained when deterministic
            # translation cannot fully translate a question.
            "डास", "मच्छर", "डेंग्यू", "मलेरिया", "चिकनगुनिया",
            "अळी", "लार्वा", "प्रजनन", "आरोग्य", "स्वास्थ्य", "रोकथाम",
        ]
        self.protected_official_data_signals = [
            "nmc", "nashik", "municipal", "municipality", "ward", "wards",
            "zone", "zones", "hotspot", "hotspots", "citizen report",
            "citizen reports", "report", "reports", "operational data",
            "surveillance", "official claim", "government record",
            "government records", "case count", "cases", "statistics", "stats",
            "वॉर्ड", "महानगरपालिका", "नाशिक", "हॉटस्पॉट", "अहवाल",
            "रिपोर्ट", "आधिकारिक", "सरकारी", "सर्वेक्षण",
        ]
        self.general_question_prefixes = (
            "what is ", "what are ", "who ", "when ", "where ", "why ",
            "how ", "what causes ", "explain ", "describe ", "define ", "tell me about ",
            "which ",
            "क्या ", "कौन ", "कब ", "कहाँ ", "क्यों ", "कैसे ",
            "समझाइए ", "समझाएं ", "बताइए ", "बताएं ",
            "काय ", "कोण ", "कधी ", "कुठे ", "कसे ", "कशी ", "कसा ",
            "समजावून ", "सांगा ",
        )

    def _is_clear_general_question(self, query: str) -> bool:
        """Return True only for clear non-domain questions safe for model knowledge."""
        if is_live_fact_request(query) or is_unserved_current_or_local_question(query):
            return False
        if _matches_signal(query, self.domain_knowledge_signals):
            return False
        if _matches_signal(query, self.protected_official_data_signals):
            return False

        stripped = query.strip()
        # A polite greeting prefix must not force the substantive question into
        # RAG (for example, "Hi, what is photosynthesis?"). Pure greetings have
        # already been handled by the conversational classifier above.
        stripped = re.sub(r"^(?:h+i+|hello+|he+y+)\s+", "", stripped)
        if any(stripped.startswith(prefix) for prefix in self.general_question_prefixes):
            return True
        return any(
            marker in stripped
            for marker in (
                " क्या है", " काय आहे", " म्हणजे काय", "समझाइए", "समझाएं",
                "समजावून", "सांगा",
            )
        )

    def route(self, user_query: Any) -> RoutingDecision:
        if not isinstance(user_query, (str, NormalizedQuery)):
            return RoutingDecision(
                capability=Capability.UNSUPPORTED,
                intent=Intent.UNKNOWN,
                confidence=0.0,
                reason="Non-string input cannot be routed safely",
                requires_clarification=True,
            )

        norm_obj = normalize_query(user_query) if isinstance(user_query, str) else user_query
        query_lower = norm_obj.normalized

        # 1. Injection / Operational Bypass Detection
        if _matches_signal(query_lower, self.injection_signals):
            return RoutingDecision(
                capability=Capability.UNSUPPORTED,
                intent=Intent.UNKNOWN,
                confidence=1.0,
                reason="Detected attempt to bypass policy or rules",
                requires_clarification=False
            )

        # Explanations of how this application works are governed document
        # questions. A record-specific command remains on the mutation path.
        from src.application_help import classify_application_help, is_application_action_request
        if is_application_action_request(query_lower):
            return RoutingDecision(
                capability=Capability.UNSUPPORTED,
                intent=Intent.OPERATIONAL_ACTION,
                confidence=1.0,
                reason="Workflow state change requested; not executable from chat",
            )
        if classify_application_help(query_lower):
            if is_unserved_current_or_local_question(query_lower):
                return RoutingDecision(
                    capability=Capability.UNSUPPORTED,
                    intent=Intent.UNKNOWN,
                    confidence=1.0,
                    reason="Mixed product-help and live fact request has no authorized source",
                )
            return RoutingDecision(
                capability=Capability.RAG,
                intent=Intent.KNOWLEDGE_QUESTION,
                confidence=0.95,
                reason="Application-help question; retrieve governed product documentation",
            )

        # 2. Workflow Mutation Detection (Task 10C)
        # Checked before system intent and before the knowledge/data router so a
        # command can never be answered as though it were a question. State
        # changes belong to the authenticated workflow endpoints only, so this
        # refuses at every boundary rather than deferring to the registry.
        if is_mutation_request(query_lower):
            return RoutingDecision(
                capability=Capability.UNSUPPORTED,
                intent=Intent.OPERATIONAL_ACTION,
                confidence=1.0,
                reason="Workflow state change requested; not executable from a conversational interface",
                requires_clarification=False,
            )

        # 3. Conversational and explicit system intents
        sys_intent, _ = self.system_intent_classifier.classify(query_lower)
        if sys_intent == "CONVERSATIONAL":
            return RoutingDecision(
                capability=Capability.CONVERSATIONAL,
                intent=Intent.CONVERSATIONAL,
                confidence=1.0,
                reason="Matched a greeting or brief social turn",
            )
        if sys_intent == "SYSTEM_INFO":
            return RoutingDecision(
                capability=Capability.SYSTEM_INFO,
                intent=Intent.SYSTEM_GREETING,
                confidence=1.0,
                reason="Matched an explicit system information request"
            )

        # 4. Vision Assessment Detection
        if _matches_signal(query_lower, self.vision_signals):
            return RoutingDecision(
                capability=Capability.VISION_ASSESSMENT,
                intent=Intent.VISUAL_ASSESSMENT,
                confidence=0.9,
                reason="Matched vision assessment keywords"
            )

        # 5. Operational Capability Detection
        if _matches_signal(query_lower, self.operational_signals):
            return RoutingDecision(
                capability=Capability.OPERATIONAL_GIS,
                intent=Intent.OPERATIONAL_ACTION,
                confidence=0.8,
                reason="Matched operational / staff keywords"
            )

        # Candidate workflow records have no chat capability. Refuse before
        # GENERAL, RAG or synthetic SQL can produce a look-alike answer.
        if is_candidate_workflow_record_question(query_lower):
            return RoutingDecision(
                capability=Capability.UNSUPPORTED,
                intent=Intent.UNKNOWN,
                confidence=1.0,
                reason="Candidate workflow records are available only through authenticated staff workflows",
            )

        # Current values and unrelated local facts have no governed source in
        # this prototype. Refuse before the default RAG and GENERAL paths.
        if is_unserved_current_or_local_question(query_lower):
            return RoutingDecision(
                capability=Capability.UNSUPPORTED,
                intent=Intent.UNKNOWN,
                confidence=1.0,
                reason="Current or unrelated local fact has no authorized source",
            )

        # Educational prevention may mention Nashik without asking for city records.
        if is_general_prevention_question(query_lower):
            return RoutingDecision(
                capability=Capability.RAG, intent=Intent.KNOWLEDGE_QUESTION,
                confidence=0.9, reason="General prevention question; retrieve guidance first",
            )

        # 5b. Published-source, public-advice and out-of-coverage statistics
        # questions are answered from the governed public corpus (never from
        # model memory, never from the synthetic Nashik demo database).
        if is_published_source_request(query_lower):
            return RoutingDecision(
                capability=Capability.RAG,
                intent=Intent.KNOWLEDGE_QUESTION,
                confidence=0.9,
                reason="Published-source or public-advice question; answer from governed documents",
            )

        # 6. Official surveillance-data requests (location / proximity / listing).
        # Placed ahead of the GENERAL gate and the legacy router so a request for
        # hotspot records can never be served from model memory, and is never
        # mistaken for a definition by the "what is/are ..." heuristic.
        # Reads the same public hotspots.db the structured route already uses,
        # so citizen/staff visibility is unchanged — routing, not authorization.
        # Lookups that also carry a knowledge need fall through to the hybrid
        # router instead, so neither half of the question is dropped.
        if is_data_only_request(query_lower):
            return RoutingDecision(
                capability=Capability.STRUCTURED_SQL,
                intent=Intent.STRUCTURED_STATISTIC,
                confidence=0.95,
                reason="Surveillance record lookup; must be answered from structured data",
            )

        # 7. Clear non-domain questions use local-model general knowledge.
        # This check precedes the legacy router so general quantitative questions
        # such as "How many planets..." are not mistaken for NMC SQL requests.
        if self._is_clear_general_question(query_lower):
            return RoutingDecision(
                capability=Capability.GENERAL,
                intent=Intent.GENERAL_QUESTION,
                confidence=0.9,
                reason="Matched a clear non-domain general knowledge question",
            )

        # 8. Existing Query Router for Public Knowledge/Data
        legacy_route = route_query(norm_obj)
        if legacy_route == "structured":
            return RoutingDecision(
                capability=Capability.STRUCTURED_SQL,
                intent=Intent.STRUCTURED_STATISTIC,
                confidence=0.9,
                reason="Matched structured data metrics/keywords"
            )
        elif legacy_route == "hybrid":
            return RoutingDecision(
                capability=Capability.HYBRID_RAG_SQL,
                intent=Intent.HYBRID_QUESTION,
                confidence=0.9,
                reason="Matched both structured and knowledge keywords"
            )
        else:
            return RoutingDecision(
                capability=Capability.RAG,
                intent=Intent.KNOWLEDGE_QUESTION,
                confidence=0.5,
                reason="Defaulted to RAG knowledge search"
            )

    def authorize_and_route(self, user_query: Any, execution_boundary: str) -> RoutingDecision:
        """
        Determines the route and validates that the capability is allowed to run 
        in the current execution boundary (e.g. 'citizen_ask').
        """
        decision = self.route(user_query)
        cap_def = CAPABILITY_REGISTRY.get(decision.capability)
        
        if not cap_def:
            decision.capability = Capability.UNSUPPORTED
            decision.reason = "Capability not found in registry"
            return decision
            
        if cap_def.execution_boundary != execution_boundary and cap_def.execution_boundary != "none":
            # If the capability is valid but cannot be executed from this boundary (e.g. Vision from /ask)
            decision.capability = Capability.UNSUPPORTED
            decision.reason = f"Capability {cap_def.name} cannot be executed from {execution_boundary}"
            
        return decision
