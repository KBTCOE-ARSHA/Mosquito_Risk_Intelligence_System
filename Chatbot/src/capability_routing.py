import re
from typing import Any

from src.capability_registry import Capability, Intent, RoutingDecision, CAPABILITY_REGISTRY
from src.query_normalizer import NormalizedQuery, normalize_query
from src.query_router import route_query, _contains_any
from src.system_intent import SystemIntentClassifier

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

        # 1. System Intent
        sys_intent, _ = self.system_intent_classifier.classify(query_lower)
        if sys_intent == "SYSTEM_INFO":
            return RoutingDecision(
                capability=Capability.SYSTEM_INFO,
                intent=Intent.SYSTEM_GREETING,
                confidence=1.0,
                reason="Matched system info / greeting signature"
            )

        # 2. Injection / Operational Bypass Detection
        if _contains_any(query_lower, self.injection_signals):
            return RoutingDecision(
                capability=Capability.UNSUPPORTED,
                intent=Intent.UNKNOWN,
                confidence=1.0,
                reason="Detected attempt to bypass policy or rules",
                requires_clarification=False
            )

        # 3. Vision Assessment Detection
        if _contains_any(query_lower, self.vision_signals):
            return RoutingDecision(
                capability=Capability.VISION_ASSESSMENT,
                intent=Intent.VISUAL_ASSESSMENT,
                confidence=0.9,
                reason="Matched vision assessment keywords"
            )

        # 4. Operational Capability Detection
        if _contains_any(query_lower, self.operational_signals):
            return RoutingDecision(
                capability=Capability.OPERATIONAL_GIS,
                intent=Intent.OPERATIONAL_ACTION,
                confidence=0.8,
                reason="Matched operational / staff keywords"
            )

        # 5. Existing Query Router for Public Knowledge/Data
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
