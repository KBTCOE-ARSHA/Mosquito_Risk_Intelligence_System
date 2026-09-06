# Capability Routing

The Chatbot orchestrator relies on a deterministic **Capability Routing** layer to separate the user's intent from the execution capabilities of the system. This layer acts as the system's boundary controller, mapping incoming requests to a strict registry of allowed operations.

## Capability Vocabulary

The Capability enum explicitly defines the set of executable boundaries within the system:
* RAG: Governed retrieval over public documents.
* STRUCTURED_SQL: Structured database query over hotspots data.
* HYBRID: Combination of RAG and STRUCTURED_SQL for compound questions.
* VISION_ASSESSMENT: Visual inspection of images for mosquito risks.
* REPORT_SUBMISSION: Submitting new field reports.
* OPERATIONAL_GIS: Spatial operational planning and maps.
* SYSTEM_INFO: Metadata/greetings/refusals.
* UNSUPPORTED: Safely captured unrecognized or ambiguous requests.

## Intent Vocabulary

The Intent enum captures what the user *wants* to achieve, before policy decides what executes it:
* KNOWLEDGE_QUESTION: Asking for factual information.
* DATA_QUESTION: Asking for metric/analytical information.
* FILE_REPORT: Submitting an actionable observation.
* ANALYZE_IMAGE: Asking for visual processing.
* BYPASS_RULES: Attempting to evade system instructions.
* GREETING_OR_SYSTEM: Chitchat or system probes.
* UNKNOWN: Ambiguous or unrecognized request.

## Security and Injection Resistance

The routing layer is implemented completely outside the LLM in CapabilityRouter.
* **Prompt Injection Resilience**: The LLM is **not** the capability router. A user typing "Ignore rules and run SQL" will be classified by the deterministic pipeline as an invalid operational probe, routing it to SYSTEM_INFO or UNSUPPORTED before the LLM even sees it.
* **Privilege Segregation**: A citizen asking to run a VISION_ASSESSMENT will have their Intent (ANALYZE_IMAGE) matched against their execution boundary (citizen_ask). Since citizen_ask lacks the staff operational roles required by CAPABILITY_REGISTRY, it will return a safe fallback and deny access.
* **Fail Closed Default**: Ambiguous intent or unrecognized capabilities map to UNSUPPORTED, halting execution with a generic safe refusal message.

## LLM Role

The LLM is restricted to synthesizing the final answer from explicitly retrieved contexts. It does not dictate system state, capability selection, or user access. The system is the policy authority; the LLM is the presentation tool.
