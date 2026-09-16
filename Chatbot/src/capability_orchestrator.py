"""
Capability Orchestration Boundary (Phase 8C / Task 5)
Mosquito RAG Nashik

Deterministic dispatcher that executes already-authorized capabilities through
statically registered handlers. Enforces fail-closed boundaries, capability-level
authorization, and zero-downstream-execution guarantees for blocked requests.
"""

from __future__ import annotations

import logging
from typing import Dict, Optional, Set

from src.capability_contracts import (
    CapabilityHandler,
    CapabilityRequest,
    CapabilityResult,
    DataOutcome,
)
from src.capability_registry import (
    CAPABILITY_REGISTRY,
    Capability,
    Intent,
)
from src.response_schema import ResponseMetadata, UnifiedResponse

logger = logging.getLogger(__name__)

# Capabilities that represent dedicated external or staff workflows and are
# explicitly not callable through generic chatbot /ask orchestration.
WORKFLOW_ONLY_CAPABILITIES: Set[Capability] = {
    Capability.CITIZEN_REPORT,
    Capability.VISION_ASSESSMENT,
    Capability.HOTSPOT_CANDIDATE,
    Capability.OPERATIONAL_GIS,
}


class CapabilityOrchestrator:
    """
    Deterministic Capability Orchestrator.

    Acts as the dispatch boundary between capability routing/policy and domain execution.
    Contains zero LLM tool-calling, zero dynamic reflection (no getattr/eval/exec),
    and strictly fails closed on missing, unauthorized, or unsupported capabilities.
    """

    def __init__(self) -> None:
        self._handlers: Dict[Capability, CapabilityHandler] = {}

    def register_handler(self, capability: Capability, handler: CapabilityHandler) -> None:
        """
        Statically bind a capability to its concrete execution handler.

        Only capabilities with real domain implementations are registered.
        Workflow-only capabilities remain unregistered.
        """
        if not isinstance(capability, Capability):
            raise TypeError(f"capability must be an instance of Capability enum, got {type(capability)}")
        self._handlers[capability] = handler
        logger.info("Registered capability handler for %s: %s", capability.value, type(handler).__name__)

    def get_handler(self, capability: Capability) -> Optional[CapabilityHandler]:
        """Return the registered handler for a capability if present."""
        return self._handlers.get(capability)

    def is_registered(self, capability: Capability) -> bool:
        """Check whether a capability has an active handler."""
        return capability in self._handlers

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        """
        Dispatch the request to the statically registered handler.

        Enforces:
          1. Valid capability and registry definition.
          2. Server-side capability-level authorization check.
          3. Rejection of workflow-only capabilities.
          4. Immediate rejection of UNSUPPORTED capability with zero execution.
          5. Fail-closed rejection of unregistered/missing handlers with zero execution.
        """
        cap = request.capability
        cap_def = CAPABILITY_REGISTRY.get(cap)

        # 1. Centralized Policy Evaluation (Policy Decision Point)
        from src.policy_engine import PolicyDenyReason, get_policy_engine

        policy_engine = get_policy_engine()
        decision = policy_engine.evaluate_capability(
            request.user_context, cap, boundary="citizen_ask"
        )

        if not decision.is_allowed:
            if decision.deny_reason == PolicyDenyReason.WORKFLOW_ONLY_CAPABILITY:
                logger.info("Workflow-only capability %s requested through ask orchestrator; rejecting", cap.value)
                payload = UnifiedResponse.create_error(
                    error_type="workflow_capability_not_executable",
                    query=request.raw_query,
                    metadata=ResponseMetadata(
                        request_id=request.request_id,
                        route="workflow_only",
                        language=request.language,
                    ),
                ).to_dict()
                payload["answer"] = (
                    f"Capability '{cap.value}' belongs to a dedicated workflow and cannot be executed "
                    "from this general question interface."
                )
                payload["metadata"]["capability"] = cap.value
                return CapabilityResult(
                    success=False,
                    capability=cap,
                    response_payload=payload,
                    error_type="workflow_capability_not_executable",
                    metadata={"reason": f"Capability {cap.value} is workflow-only"},
                )

            elif decision.deny_reason in (
                PolicyDenyReason.UNAUTHENTICATED,
                PolicyDenyReason.INSUFFICIENT_ROLE,
                PolicyDenyReason.MISSING_PERMISSION,
                PolicyDenyReason.INSUFFICIENT_CLASSIFICATION,
            ):
                # A missing UserContext is logged as an absent actor (None), never
                # as a fabricated or anonymous identity, and must not crash here.
                logger.warning(
                    "Capability %s denied for caller %s (zero execution)",
                    cap.value,
                    getattr(request.user_context, "user_id", None),
                )
                payload = UnifiedResponse.create_error(
                    error_type="unauthorized_capability",
                    query=request.raw_query,
                    metadata=ResponseMetadata(
                        request_id=request.request_id,
                        route="unauthorized",
                        language=request.language,
                        data_outcome=DataOutcome.AUTH_DENIED.value,
                    ),
                ).to_dict()
                payload["answer"] = "You are not authorized to access this capability."
                payload["metadata"]["capability"] = cap.value
                return CapabilityResult(
                    success=False,
                    capability=cap,
                    response_payload=payload,
                    error_type="unauthorized_capability",
                    metadata={
                        "reason": f"Capability {cap.value} requires staff authorization",
                        "data_outcome": DataOutcome.AUTH_DENIED.value,
                    },
                )

            else:
                # Unsupported or unrecognized capability.
                # Task 10C: a request the router classified as a workflow state
                # change is refused with a redirect to the authenticated
                # workflow, not with the generic capability message. The
                # refusal itself is unchanged — nothing executes either way.
                is_mutation = request.intent == Intent.OPERATIONAL_ACTION
                error_type = "workflow_mutation_not_executable" if is_mutation else "unsupported_capability"
                payload = UnifiedResponse.create_error(
                    error_type=error_type,
                    query=request.raw_query,
                    metadata=ResponseMetadata(
                        request_id=request.request_id,
                        route="workflow_mutation" if is_mutation else "unsupported",
                        language=request.language,
                    ),
                ).to_dict()
                if cap_def:
                    payload["metadata"]["capability"] = cap.value
                return CapabilityResult(
                    success=False,
                    capability=cap,
                    response_payload=payload,
                    error_type=error_type,
                    metadata={"reason": decision.message},
                )

        # 5. Fail-closed on missing handler (Never fallback to RAG, Never ask LLM)
        handler = self._handlers.get(cap)
        if not handler:
            logger.error("No handler registered for executable capability %s; failing closed", cap.value)
            payload = UnifiedResponse.create_error(
                error_type="missing_handler",
                query=request.raw_query,
                metadata=ResponseMetadata(
                    request_id=request.request_id,
                    route="unsupported",
                    language=request.language,
                ),
            ).to_dict()
            payload["answer"] = f"Execution handler for capability '{cap.value}' is not registered."
            payload["metadata"]["capability"] = cap.value
            return CapabilityResult(
                success=False,
                capability=cap,
                response_payload=payload,
                error_type="missing_handler",
                metadata={"reason": f"Missing handler for {cap.value}"},
            )

        # 6. Construct immutable execution context carrying the policy decision (Task 7)
        from src.evidence import CapabilityExecutionContext

        execution_context = CapabilityExecutionContext(
            request_id=request.request_id or "",
            capability=cap,
            intent=request.intent,
            user_context=request.user_context,
            policy_decision=decision,
        )
        # Inject into request metadata (frozen dict workaround: handlers read from metadata)
        request.metadata["execution_context"] = execution_context

        # 7. Dispatch to concrete capability handler
        return handler.execute(request)
