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
            "staff workflow", "staff gis", "operational candidate"
        ]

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

        # 3. System Intent
        sys_intent, _ = self.system_intent_classifier.classify(query_lower)
        if sys_intent == "SYSTEM_INFO":
            return RoutingDecision(
                capability=Capability.SYSTEM_INFO,
                intent=Intent.SYSTEM_GREETING,
                confidence=1.0,
                reason="Matched system info / greeting signature"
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

        # 6. Existing Query Router for Public Knowledge/Data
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
