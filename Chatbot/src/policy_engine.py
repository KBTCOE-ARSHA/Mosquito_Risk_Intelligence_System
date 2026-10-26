"""
Centralized Policy & Governance Enforcement Boundary (Phase 8D / Task 6)
Mosquito RAG Nashik

Establishes a unified, deterministic Policy Decision Point (PDP) and Policy
Enforcement Point (PEP) layer for:
  1. Capability Execution Authorization
  2. Resource & Object Access with Server-Side Jurisdiction Scoping
  3. Governed Knowledge Retrieval Access
  4. Governance Invariants (Human Authority, Non-Enumeration, Safe Error Masking,
     Mandatory Audit Logging, and Zero-Execution Guarantees)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, FrozenSet, Optional, Set, Tuple

from src.auth import (
    ANONYMOUS_USER,
    DataClassification,
    Permission,
    PermissionDeniedError,
    Role,
    UserContext,
)
from src.capability_registry import (
    CAPABILITY_REGISTRY,
    Capability,
    CapabilityDefinition,
)

logger = logging.getLogger(__name__)


# ── Policy Actions ────────────────────────────────────────────────────────────

class PolicyAction(Enum):
    """Actions subject to centralized policy evaluation."""

    # Capability dispatch
    EXECUTE_CAPABILITY = "execute_capability"

    # Corpus / Document retrieval
    RETRIEVE_DOCUMENT = "retrieve_document"

    # Public citizen interactions
    ASK_PUBLIC = "ask_public"
    SUBMIT_REPORT = "submit_report"
    READ_OFFICIAL_HOTSPOTS = "read_official_hotspots"

    # Operational citizen reports
    LIST_REPORTS = "list_reports"
    READ_REPORT = "read_report"
    READ_REPORT_IMAGE = "read_report_image"
    VERIFY_REPORT = "verify_report"
    ASSIGN_REPORT_JURISDICTION = "assign_report_jurisdiction"
    READ_REPORT_EVENTS = "read_report_events"

    # Operational hotspot candidates
    LIST_HOTSPOT_CANDIDATES = "list_hotspot_candidates"
    READ_HOTSPOT_CANDIDATE = "read_hotspot_candidate"
    CREATE_HOTSPOT_CANDIDATE = "create_hotspot_candidate"
    REVIEW_HOTSPOT_CANDIDATE = "review_hotspot_candidate"
    PROMOTE_HOTSPOT_CANDIDATE = "promote_hotspot_candidate"
    READ_CANDIDATE_EVENTS = "read_candidate_events"

    # Operational GIS
    READ_OPERATIONAL_GIS = "read_operational_gis"


# ── Resource Types ────────────────────────────────────────────────────────────

class ResourceType(Enum):
    """Types of resources protected by the policy boundary."""

    CAPABILITY = "capability"
    DOCUMENT = "document"
    CITIZEN_REPORT = "citizen_report"
    REPORT_IMAGE = "report_image"
    REPORT_EVENT = "report_event"
    HOTSPOT_CANDIDATE = "hotspot_candidate"
    CANDIDATE_EVENT = "candidate_event"
    OPERATIONAL_HOTSPOT = "operational_hotspot"
    OPERATIONAL_GIS = "operational_gis"
    OFFICIAL_HOTSPOTS = "official_hotspots"


# ── Decision & Deny Types ─────────────────────────────────────────────────────

class DecisionType(Enum):
    """Core outcome of policy evaluation."""

    ALLOW = "allow"
    DENY = "deny"
    NOT_FOUND = "not_found"  # Non-enumerating refusal for out-of-scope or missing resources


class PolicyDenyReason(Enum):
    """
    Granular diagnostic reasons for a policy refusal.

    Internal-only; must NEVER be exposed directly to untrusted clients.
    """

    UNAUTHENTICATED = "unauthenticated"
    INVALID_AUTHENTICATION = "invalid_authentication"
    INSUFFICIENT_ROLE = "insufficient_role"
    MISSING_PERMISSION = "missing_permission"
    INSUFFICIENT_CLASSIFICATION = "insufficient_classification"
    OUT_OF_SCOPE = "out_of_scope"
    HUMAN_AUTHORITY_VIOLATION = "human_authority_violation"
    WORKFLOW_ONLY_CAPABILITY = "workflow_only_capability"
    UNSUPPORTED_CAPABILITY = "unsupported_capability"
    MISSING_HANDLER = "missing_handler"
    INVALID_SOURCE_STATE = "invalid_source_state"
    MISSING_AUDIT_ATTRIBUTION = "missing_audit_attribution"
    RESOURCE_NOT_FOUND = "resource_not_found"
    SERVICE_UNCONFIGURED = "service_unconfigured"


# ── Target & Decision Dataclasses ─────────────────────────────────────────────

@dataclass(frozen=True)
class ResourceTarget:
    """
    Immutable descriptor of the resource being accessed or operated upon.
    """

    resource_type: ResourceType
    resource_id: Optional[str] = None
    zone: Optional[str] = None
    classification: DataClassification = DataClassification.PUBLIC
    source_status: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PolicyDecision:
    """
    Structured outcome returned by the Policy Decision Point (PDP).
    """

    decision: DecisionType
    deny_reason: Optional[PolicyDenyReason] = None
    audit_required: bool = False
    message: str = ""
    diagnostics: Dict[str, Any] = field(default_factory=dict)

    @property
    def is_allowed(self) -> bool:
        return self.decision == DecisionType.ALLOW

    @property
    def is_not_found(self) -> bool:
        return self.decision == DecisionType.NOT_FOUND

    @classmethod
    def allow(cls, audit_required: bool = False, message: str = "Access permitted.") -> PolicyDecision:
        return cls(decision=DecisionType.ALLOW, audit_required=audit_required, message=message)

    @classmethod
    def deny(
        cls,
        reason: PolicyDenyReason,
        message: str = "Access denied by policy.",
        diagnostics: Optional[Dict[str, Any]] = None,
    ) -> PolicyDecision:
        return cls(
            decision=DecisionType.DENY,
            deny_reason=reason,
            audit_required=False,
            message=message,
            diagnostics=diagnostics or {},
        )

    @classmethod
    def not_found(
        cls,
        reason: PolicyDenyReason = PolicyDenyReason.OUT_OF_SCOPE,
        message: str = "Resource not found.",
        diagnostics: Optional[Dict[str, Any]] = None,
    ) -> PolicyDecision:
        return cls(
            decision=DecisionType.NOT_FOUND,
            deny_reason=reason,
            audit_required=False,
            message=message,
            diagnostics=diagnostics or {},
        )


class PolicyEnforcementError(Exception):
    """Raised by the Policy Enforcement Point (PEP) when access is refused."""

    def __init__(self, decision: PolicyDecision) -> None:
        self.decision = decision
        super().__init__(decision.message)


# ── Action Requirements Mapping ───────────────────────────────────────────────

ACTION_PERMISSION_REQUIREMENTS: Dict[PolicyAction, Tuple[Permission, ...]] = {
    PolicyAction.ASK_PUBLIC: (Permission.ASK_PUBLIC,),
    PolicyAction.SUBMIT_REPORT: (Permission.SUBMIT_REPORT,),
    PolicyAction.READ_OFFICIAL_HOTSPOTS: (Permission.ASK_PUBLIC,),
    PolicyAction.LIST_REPORTS: (Permission.VIEW_REPORTS,),
    PolicyAction.READ_REPORT: (Permission.VIEW_REPORTS,),
    PolicyAction.READ_REPORT_IMAGE: (Permission.VIEW_REPORT_IMAGES, Permission.VIEW_REPORTS),
    PolicyAction.VERIFY_REPORT: (Permission.VERIFY_REPORTS, Permission.VIEW_REPORTS),
    PolicyAction.ASSIGN_REPORT_JURISDICTION: (Permission.MANAGE_REPORTS, Permission.VIEW_REPORTS),
    PolicyAction.READ_REPORT_EVENTS: (Permission.VIEW_REPORTS,),
    PolicyAction.LIST_HOTSPOT_CANDIDATES: (Permission.VIEW_HOTSPOT_CANDIDATES, Permission.VIEW_REPORTS),
    PolicyAction.READ_HOTSPOT_CANDIDATE: (Permission.VIEW_HOTSPOT_CANDIDATES, Permission.VIEW_REPORTS),
    PolicyAction.CREATE_HOTSPOT_CANDIDATE: (Permission.CREATE_HOTSPOT_CANDIDATE, Permission.VIEW_REPORTS),
    PolicyAction.REVIEW_HOTSPOT_CANDIDATE: (Permission.REVIEW_HOTSPOT_CANDIDATE, Permission.VIEW_REPORTS),
    PolicyAction.PROMOTE_HOTSPOT_CANDIDATE: (Permission.PROMOTE_HOTSPOT_CANDIDATE, Permission.VIEW_REPORTS),
    PolicyAction.READ_CANDIDATE_EVENTS: (Permission.VIEW_HOTSPOT_CANDIDATES, Permission.VIEW_REPORTS),
    PolicyAction.READ_OPERATIONAL_GIS: (Permission.VIEW_OPERATIONAL_GIS, Permission.VIEW_REPORTS),
}

ACTION_MIN_CLASSIFICATION: Dict[PolicyAction, DataClassification] = {
    PolicyAction.ASK_PUBLIC: DataClassification.PUBLIC,
    PolicyAction.SUBMIT_REPORT: DataClassification.PUBLIC,
    PolicyAction.READ_OFFICIAL_HOTSPOTS: DataClassification.PUBLIC,
    PolicyAction.LIST_REPORTS: DataClassification.OPERATIONAL,
    PolicyAction.READ_REPORT: DataClassification.OPERATIONAL,
    PolicyAction.READ_REPORT_IMAGE: DataClassification.OPERATIONAL,
    PolicyAction.VERIFY_REPORT: DataClassification.OPERATIONAL,
    PolicyAction.ASSIGN_REPORT_JURISDICTION: DataClassification.OPERATIONAL,
    PolicyAction.READ_REPORT_EVENTS: DataClassification.OPERATIONAL,
    PolicyAction.LIST_HOTSPOT_CANDIDATES: DataClassification.OPERATIONAL,
    PolicyAction.READ_HOTSPOT_CANDIDATE: DataClassification.OPERATIONAL,
    PolicyAction.CREATE_HOTSPOT_CANDIDATE: DataClassification.OPERATIONAL,
    PolicyAction.REVIEW_HOTSPOT_CANDIDATE: DataClassification.OPERATIONAL,
    PolicyAction.PROMOTE_HOTSPOT_CANDIDATE: DataClassification.AUTHORITATIVE,
    PolicyAction.READ_CANDIDATE_EVENTS: DataClassification.OPERATIONAL,
    PolicyAction.READ_OPERATIONAL_GIS: DataClassification.OPERATIONAL,
}

# Actions that strictly require a human staff identity (Human Authority invariant)
HUMAN_AUTHORITY_ACTIONS: Set[PolicyAction] = {
    PolicyAction.VERIFY_REPORT,
    PolicyAction.ASSIGN_REPORT_JURISDICTION,
    PolicyAction.CREATE_HOTSPOT_CANDIDATE,
    PolicyAction.REVIEW_HOTSPOT_CANDIDATE,
    PolicyAction.PROMOTE_HOTSPOT_CANDIDATE,
}

# Workflow-only capabilities (explicitly blocked from conversational /ask pipeline)
WORKFLOW_ONLY_CAPABILITIES: Set[Capability] = {
    Capability.CITIZEN_REPORT,
    Capability.VISION_ASSESSMENT,
    Capability.HOTSPOT_CANDIDATE,
    Capability.OPERATIONAL_GIS,
}


# ── Governance Boundary Invariant Checks ──────────────────────────────────────

class GovernanceBoundary:
    """
    Asserts core systemic governance invariants:
      1. Human Authority Invariant: AI is strictly advisory; operational transitions
         require verified human staff members.
      2. Safe Non-Enumeration: Out-of-scope objects return NOT_FOUND (404) to prevent
         cross-jurisdiction identifier enumeration.
      3. Fail-Closed Default: Unknown/unrecognized states or missing metadata deny access.
      4. Mandatory Audit Invariant: State mutations require caller attribution and audit trails.
    """

    @staticmethod
    def validate_human_authority(user: UserContext, action: PolicyAction) -> bool:
        """
        Verify that an action designated as requiring Human Authority is performed
        by an authenticated human staff user and not an automated/synthetic agent.
        """
        if action not in HUMAN_AUTHORITY_ACTIONS:
            return True

        if not user or not user.authenticated:
            return False

        # Authoritative actor type check. A missing, null, or non-string actor_type
        # denies: an identity that cannot state what kind of actor it is must never
        # inherit human authority by default.
        actor_type = getattr(user, "actor_type", None)
        if not isinstance(actor_type, str) or actor_type != "human":
            return False

        # Staff user IDs are formatted as 'staff_<id>' or admin tokens
        # Reject automated/synthetic agents, anonymous users, or models
        uid = (getattr(user, "user_id", "") or "").lower()
        if uid in ("anonymous", "model", "qwen", "llama", "ai_agent", "bot", "assistant", "system"):
            return False
        if any(uid.startswith(prefix) for prefix in ("ai_", "model_", "bot_", "agent_")):
            return False

        # Role must be FIELD_WORKER or ADMIN
        return user.role in (Role.FIELD_WORKER, Role.ADMIN)

    @staticmethod
    def validate_audit_attribution(user: UserContext, reason: Optional[str] = None) -> bool:
        """
        Verify that state-modifying actions contain non-empty actor attribution and reason.
        """
        if not user or not user.user_id or user.user_id == "anonymous":
            return False
        if reason is not None and not str(reason).strip():
            return False
        return True

    @staticmethod
    def mask_denial_to_http(decision: PolicyDecision) -> Tuple[int, str]:
        """
        Map a PolicyDecision to a client-safe HTTP status code and error message.

        Prevents leaking internal policy diagnostics or revealing whether an
        out-of-scope resource exists in another zone.
        """
        if decision.decision == DecisionType.NOT_FOUND:
            return 404, "Resource not found."

        reason = decision.deny_reason
        if reason == PolicyDenyReason.UNAUTHENTICATED:
            return 401, "Staff authorization is required."
        elif reason == PolicyDenyReason.INVALID_AUTHENTICATION:
            return 401, "Invalid authorization token."
        elif reason == PolicyDenyReason.SERVICE_UNCONFIGURED:
            return 503, "Service is not configured."
        elif reason == PolicyDenyReason.OUT_OF_SCOPE:
            # Non-enumerating 404
            return 404, "Resource not found."
        elif reason in (PolicyDenyReason.INVALID_SOURCE_STATE, PolicyDenyReason.MISSING_AUDIT_ATTRIBUTION):
            return 422, decision.message or "Invalid operational request."
        elif reason in (
            PolicyDenyReason.HUMAN_AUTHORITY_VIOLATION,
            PolicyDenyReason.INSUFFICIENT_ROLE,
            PolicyDenyReason.MISSING_PERMISSION,
            PolicyDenyReason.INSUFFICIENT_CLASSIFICATION,
        ):
            return 403, "Insufficient permissions."
        elif reason in (PolicyDenyReason.WORKFLOW_ONLY_CAPABILITY, PolicyDenyReason.UNSUPPORTED_CAPABILITY):
            return 400, "Capability cannot be executed from this interface."
        else:
            return 403, "Access denied by policy."


# ── Policy Engine (PDP & PEP) ─────────────────────────────────────────────────

class PolicyEngine:
    """
    Centralized Policy Decision Point (PDP) and Policy Enforcement Point (PEP).

    Evaluates and enforces:
      - Capability authorization
      - Resource & object-level authorization (reports, candidates, images, GIS)
      - Document-level retrieval authorization
      - Server-side jurisdiction scope
      - Human authority & governance invariants
    """

    def __init__(self, governance: Optional[GovernanceBoundary] = None) -> None:
        self.governance = governance or GovernanceBoundary()

    # ── PDP: Capability Evaluation ────────────────────────────────────────────

    def evaluate_capability(
        self,
        user: UserContext,
        capability: Capability,
        boundary: str = "citizen_ask",
    ) -> PolicyDecision:
        """
        Policy Decision Point for capability dispatch.

        Rules:
          1. Capability must exist in CAPABILITY_REGISTRY.
          2. Explicit rejection of UNSUPPORTED capability.
          3. If boundary is 'citizen_ask', WORKFLOW_ONLY_CAPABILITIES are rejected.
          4. If capability requires staff auth, user must be authenticated.
          5. If user has explicit permissions, verify any capability-level permission.
        """
        if user is None:
            return PolicyDecision.deny(
                reason=PolicyDenyReason.UNAUTHENTICATED,
                message="User context is missing; access denied.",
            )

        if capability is None:
            return PolicyDecision.deny(
                reason=PolicyDenyReason.UNSUPPORTED_CAPABILITY,
                message="Capability is missing or null; access denied.",
            )

        cap_def = CAPABILITY_REGISTRY.get(capability)
        if not cap_def:
            logger.warning("Capability %s not registered in CAPABILITY_REGISTRY", capability)
            return PolicyDecision.deny(
                reason=PolicyDenyReason.UNSUPPORTED_CAPABILITY,
                message=f"Capability '{capability}' is not recognized.",
            )

        if capability == Capability.UNSUPPORTED:
            return PolicyDecision.deny(
                reason=PolicyDenyReason.UNSUPPORTED_CAPABILITY,
                message="I cannot perform that action or access that capability from this interface.",
            )

        if boundary == "citizen_ask" and capability in WORKFLOW_ONLY_CAPABILITIES:
            logger.info("Workflow-only capability %s requested through ask interface; blocked", capability.value)
            return PolicyDecision.deny(
                reason=PolicyDenyReason.WORKFLOW_ONLY_CAPABILITY,
                message=(
                    f"Capability '{capability.value}' belongs to a dedicated workflow and cannot be executed "
                    "from this general question interface."
                ),
                diagnostics={"capability": capability.value},
            )

        if cap_def.requires_staff_auth and not getattr(user, "authenticated", False):
            logger.warning("Staff-only capability %s denied for unauthenticated caller %s", capability.value, getattr(user, "user_id", "unknown"))
            return PolicyDecision.deny(
                reason=PolicyDenyReason.UNAUTHENTICATED,
                message="You are not authorized to access this capability.",
                diagnostics={"capability": capability.value},
            )

        return PolicyDecision.allow(message=f"Capability {capability.value} allowed.")

    # ── PDP: Resource & Object Evaluation ─────────────────────────────────────

    def evaluate_resource(
        self,
        user: UserContext,
        action: PolicyAction,
        target: Optional[ResourceTarget] = None,
    ) -> PolicyDecision:
        """
        Policy Decision Point for resource and object access.

        Evaluates:
          1. Permissions required for action.
          2. Classification required for action.
          3. Human Authority invariant for operational mutations.
          4. Jurisdiction scope: target.zone must be in user.scope_zones.
          5. Source status prerequisite (e.g. candidate creation requires verified source).
        """
        if user is None:
            return PolicyDecision.deny(
                reason=PolicyDenyReason.UNAUTHENTICATED,
                message="User context is missing; access denied.",
            )

        # 1. Permission checks
        required_permissions = ACTION_PERMISSION_REQUIREMENTS.get(action, ())
        for perm in required_permissions:
            if not getattr(user, "has_permission", lambda p: False)(perm):
                logger.warning("User %s lacking required permission %s for action %s", getattr(user, "user_id", "unknown"), perm.value, getattr(action, "value", str(action)))
                return PolicyDecision.deny(
                    reason=PolicyDenyReason.MISSING_PERMISSION,
                    message=f"Missing required permission: {perm.value}",
                    diagnostics={"missing_permission": perm.value, "action": getattr(action, "value", str(action))},
                )

        # 2. Data Classification checks
        min_classification = ACTION_MIN_CLASSIFICATION.get(action, DataClassification.PUBLIC)
        target_classification = getattr(target, "classification", min_classification) if target else min_classification

        effective_classification = (
            target_classification
            if target_classification != DataClassification.PUBLIC
            else min_classification
        )

        if not getattr(user, "can_access_classification", lambda c: False)(effective_classification):
            logger.warning(
                "User %s cannot access classification %s for action %s",
                getattr(user, "user_id", "unknown"),
                effective_classification.value,
                getattr(action, "value", str(action)),
            )
            return PolicyDecision.deny(
                reason=PolicyDenyReason.INSUFFICIENT_CLASSIFICATION,
                message=f"Access to {effective_classification.value} data is restricted.",
                diagnostics={"classification": effective_classification.value},
            )

        # 3. Human Authority Invariant
        if not self.governance.validate_human_authority(user, action):
            logger.error("Human authority violation by caller %s for action %s", getattr(user, "user_id", "unknown"), getattr(action, "value", str(action)))
            return PolicyDecision.deny(
                reason=PolicyDenyReason.HUMAN_AUTHORITY_VIOLATION,
                message="Operational review and verification actions require an authenticated human officer.",
                diagnostics={"action": getattr(action, "value", str(action)), "user_id": getattr(user, "user_id", "unknown")},
            )

        # 4. Jurisdiction Scoping (Target Object Check)
        if target is not None:
            target_zone = getattr(target, "zone", None)
            # Report managers act as the unassigned-report dispatcher. This narrow
            # exception lets them triage records that have no jurisdiction yet;
            # assigned out-of-scope objects remain non-enumerating.
            may_dispatch_unassigned = (
                target_zone is None
                and getattr(target, "resource_type", None) == ResourceType.CITIZEN_REPORT
                and getattr(user, "has_permission", lambda p: False)(Permission.MANAGE_REPORTS)
            )
            if not may_dispatch_unassigned and not getattr(user, "is_in_scope", lambda z: False)(target_zone):
                logger.info(
                    "Target zone %s out of scope for user %s (scope_zones=%s); non-enumerating 404",
                    target_zone,
                    getattr(user, "user_id", "unknown"),
                    getattr(user, "scope_zones", None),
                )
                return PolicyDecision.not_found(
                    reason=PolicyDenyReason.OUT_OF_SCOPE,
                    message="Resource not found.",
                    diagnostics={"target_zone": target_zone, "user_scope": list(getattr(user, "scope_zones", None) or ())},
                )

            # Check source status prerequisites
            if action == PolicyAction.CREATE_HOTSPOT_CANDIDATE:
                if target.source_status is not None and target.source_status != "verified":
                    return PolicyDecision.deny(
                        reason=PolicyDenyReason.INVALID_SOURCE_STATE,
                        message=f"Source report must be verified, but is '{target.source_status}'.",
                        diagnostics={"source_status": target.source_status},
                    )

        audit_required = action in HUMAN_AUTHORITY_ACTIONS
        return PolicyDecision.allow(audit_required=audit_required, message="Resource access permitted.")

    # ── PDP: Document Retrieval Evaluation ────────────────────────────────────

    def evaluate_document(self, user: UserContext, doc_metadata: dict) -> PolicyDecision:
        """
        Policy Decision Point for governed knowledge retrieval.
        Integrates with src.access_policy.
        """
        from src.access_policy import CorpusAccessDecision, evaluate_access

        decision, deny_reason = evaluate_access(user, doc_metadata)
        if decision == CorpusAccessDecision.ALLOW:
            return PolicyDecision.allow(message="Document retrieval permitted.")
        else:
            reason_map = {
                "insufficient_classification": PolicyDenyReason.INSUFFICIENT_CLASSIFICATION,
                "role_not_allowed": PolicyDenyReason.INSUFFICIENT_ROLE,
                "missing_policy_metadata": PolicyDenyReason.UNSUPPORTED_CAPABILITY,
                "inactive_document": PolicyDenyReason.RESOURCE_NOT_FOUND,
            }
            mapped_reason = reason_map.get(
                deny_reason.value if deny_reason else "", PolicyDenyReason.INSUFFICIENT_ROLE
            )
            return PolicyDecision.deny(
                reason=mapped_reason,
                message="Document retrieval denied by corpus policy.",
                diagnostics={"raw_reason": deny_reason.value if deny_reason else None},
            )

    # ── PEP: Policy Enforcement Points (raise on denial) ──────────────────────

    def enforce_capability(
        self,
        user: UserContext,
        capability: Capability,
        boundary: str = "citizen_ask",
    ) -> None:
        """Enforce capability policy; raise PolicyEnforcementError if denied."""
        decision = self.evaluate_capability(user, capability, boundary)
        if not decision.is_allowed:
            raise PolicyEnforcementError(decision)

    def enforce_resource(
        self,
        user: UserContext,
        action: PolicyAction,
        target: Optional[ResourceTarget] = None,
    ) -> None:
        """Enforce resource policy; raise PolicyEnforcementError if denied."""
        decision = self.evaluate_resource(user, action, target)
        if not decision.is_allowed:
            raise PolicyEnforcementError(decision)


# ── Singleton Policy Engine Instance ──────────────────────────────────────────

_policy_engine: Optional[PolicyEngine] = None


def get_policy_engine() -> PolicyEngine:
    """Return the global PolicyEngine singleton."""
    global _policy_engine
    if _policy_engine is None:
        _policy_engine = PolicyEngine()
    return _policy_engine
