from enum import Enum
from pydantic import BaseModel
from typing import Optional

class Capability(str, Enum):
    CONVERSATIONAL = "CONVERSATIONAL"
    GENERAL = "GENERAL"
    RAG = "RAG"
    STRUCTURED_SQL = "STRUCTURED_SQL"
    HYBRID_RAG_SQL = "HYBRID_RAG_SQL"
    SYSTEM_INFO = "SYSTEM_INFO"
    CITIZEN_REPORT = "CITIZEN_REPORT"
    VISION_ASSESSMENT = "VISION_ASSESSMENT"
    HOTSPOT_CANDIDATE = "HOTSPOT_CANDIDATE"
    OPERATIONAL_GIS = "OPERATIONAL_GIS"
    UNSUPPORTED = "UNSUPPORTED"

class Intent(str, Enum):
    CONVERSATIONAL = "CONVERSATIONAL"
    GENERAL_QUESTION = "GENERAL_QUESTION"
    KNOWLEDGE_QUESTION = "KNOWLEDGE_QUESTION"
    STRUCTURED_STATISTIC = "STRUCTURED_STATISTIC"
    HYBRID_QUESTION = "HYBRID_QUESTION"
    VISUAL_ASSESSMENT = "VISUAL_ASSESSMENT"
    SYSTEM_GREETING = "SYSTEM_GREETING"
    OPERATIONAL_ACTION = "OPERATIONAL_ACTION"
    UNKNOWN = "UNKNOWN"

class RoutingDecision(BaseModel):
    capability: Capability
    intent: Intent
    confidence: float
    reason: str
    requires_clarification: bool = False

class CapabilityDefinition(BaseModel):
    name: Capability
    description: str
    execution_boundary: str
    is_public: bool
    requires_staff_auth: bool

CAPABILITY_REGISTRY = {
    Capability.CONVERSATIONAL: CapabilityDefinition(
        name=Capability.CONVERSATIONAL,
        description="Short greetings, thanks, and social conversation",
        execution_boundary="citizen_ask",
        is_public=True,
        requires_staff_auth=False
    ),
    Capability.GENERAL: CapabilityDefinition(
        name=Capability.GENERAL,
        description="General knowledge questions answered by the local language model",
        execution_boundary="citizen_ask",
        is_public=True,
        requires_staff_auth=False
    ),
    Capability.RAG: CapabilityDefinition(
        name=Capability.RAG,
        description="Knowledge retrieval for biology, guidelines, and prevention",
        execution_boundary="citizen_ask",
        is_public=True,
        requires_staff_auth=False
    ),
    Capability.STRUCTURED_SQL: CapabilityDefinition(
        name=Capability.STRUCTURED_SQL,
        description="Querying structured surveillance data and metrics",
        execution_boundary="citizen_ask",
        is_public=True,
        requires_staff_auth=False
    ),
    Capability.HYBRID_RAG_SQL: CapabilityDefinition(
        name=Capability.HYBRID_RAG_SQL,
        description="Combined knowledge and structured querying",
        execution_boundary="citizen_ask",
        is_public=True,
        requires_staff_auth=False
    ),
    Capability.SYSTEM_INFO: CapabilityDefinition(
        name=Capability.SYSTEM_INFO,
        description="System identity and greetings",
        execution_boundary="citizen_ask",
        is_public=True,
        requires_staff_auth=False
    ),
    Capability.CITIZEN_REPORT: CapabilityDefinition(
        name=Capability.CITIZEN_REPORT,
        description="Submission of citizen field reports (report review/verification requires staff auth)",
        execution_boundary="report_workflow",
        is_public=True,
        requires_staff_auth=False 
    ),
    Capability.VISION_ASSESSMENT: CapabilityDefinition(
        name=Capability.VISION_ASSESSMENT,
        description="AI analysis of uploaded images",
        execution_boundary="report_review_workflow",
        is_public=False,
        requires_staff_auth=True
    ),
    Capability.HOTSPOT_CANDIDATE: CapabilityDefinition(
        name=Capability.HOTSPOT_CANDIDATE,
        description="Proposing and reviewing operational hotspot candidates",
        execution_boundary="operational_workflow",
        is_public=False,
        requires_staff_auth=True
    ),
    Capability.OPERATIONAL_GIS: CapabilityDefinition(
        name=Capability.OPERATIONAL_GIS,
        description="Geographic Information System for operational staff",
        execution_boundary="operational_workflow",
        is_public=False,
        requires_staff_auth=True
    ),
    Capability.UNSUPPORTED: CapabilityDefinition(
        name=Capability.UNSUPPORTED,
        description="Unsupported or unrecognized capability",
        execution_boundary="none",
        is_public=False,
        requires_staff_auth=False
    )
}
