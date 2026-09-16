"""
Capability Handlers (Phase 8C / Task 5)
Mosquito RAG Nashik

Concrete domain handlers encapsulating Conversational, General, RAG, Structured SQL, Hybrid, and System Info
capabilities behind the typed CapabilityRequest/CapabilityResult contract.
Preserves existing authorization policies, SQL safety guards, and LLM roles.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from src.access_policy import filter_authorized_documents
from src.capability_contracts import CapabilityHandler, CapabilityRequest, CapabilityResult, DataOutcome
from src.capability_registry import Capability
from src.hybrid_retriever import RetrievalUnavailableError
from src.response_schema import ResponseMetadata, SourceEntry, UnifiedResponse

logger = logging.getLogger(__name__)


# ── System Info Handler ───────────────────────────────────────────────

class SystemInfoHandler(CapabilityHandler):
    """
    Deterministic fast-path handler for system identity and capabilities questions.

    Executes without vector retrieval, database queries, or LLM generation.
    """

    def __init__(self, system_response_generator: Any) -> None:
        self.system_response_generator = system_response_generator

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        from src.main import write_log

        start_time = request.metadata.get("start_time", time.time())
        elapsed_ms = (time.time() - start_time) * 1000.0

        formatted = self.system_response_generator.get_formatted_response(
            request.raw_query, elapsed_ms=elapsed_ms
        )
        formatted["metadata"]["request_id"] = request.request_id
        formatted["metadata"]["intent_ms"] = 0.0
        formatted["metadata"]["language"] = request.language
        formatted["metadata"]["capability"] = Capability.SYSTEM_INFO.value

        norm_q = (
            request.normalized_query.normalized
            if hasattr(request.normalized_query, "normalized")
            else request.raw_query
        )

        write_log({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": request.request_id,
            "question": request.raw_query,
            "normalized_question": norm_q,
            "intent": request.intent.value,
            "route": "system",
            "handler": "SystemResponseGenerator",
            "retrieval_performed": False,
            "latency_ms": formatted["metadata"]["total_ms"],
            "final_response": formatted,
        })

        # Task 7: Attach structured evidence
        from src.evidence import Evidence

        evidence_items = (Evidence.for_system_metadata(),)

        return CapabilityResult(
            success=True,
            capability=Capability.SYSTEM_INFO,
            response_payload=formatted,
            evidence=evidence_items,
            metadata={"handler": "SystemInfoHandler"},
        )


# ── Conversational Handler ───────────────────────────────────────────

class ConversationalHandler(CapabilityHandler):
    """Short deterministic social responses with no RAG, SQL, or LLM call."""

    @staticmethod
    def _response_for(text: str, language: str) -> str:
        lowered = text.strip().lower()
        is_thanks = any(term in lowered for term in ("thank", "thanks", "धन्यवाद", "शुक्रिया"))
        is_how_are_you = "how are you" in lowered or "how is it going" in lowered or "how's it going" in lowered
        is_morning = "good morning" in lowered or "सुप्रभात" in lowered or "शुभ सकाळ" in lowered

        if language == "hi":
            if is_thanks:
                return "आपका स्वागत है!"
            if is_how_are_you:
                return "मैं ठीक हूँ, धन्यवाद! मैं आपकी कैसे मदद कर सकता हूँ?"
            if is_morning:
                return "सुप्रभात! मैं आपकी कैसे मदद कर सकता हूँ?"
            return "नमस्ते! मैं आपकी कैसे मदद कर सकता हूँ?"

        if language == "mr":
            if is_thanks:
                return "स्वागत आहे!"
            if is_how_are_you:
                return "मी छान आहे, धन्यवाद! तुम्हाला कशात मदत हवी आहे?"
            if is_morning:
                return "शुभ सकाळ! तुम्हाला कशात मदत हवी आहे?"
            return "नमस्कार! तुम्हाला कशात मदत हवी आहे?"

        if is_thanks:
            return "You're welcome!"
        if is_how_are_you:
            return "I'm doing well, thanks! How can I help?"
        if is_morning:
            return "Good morning! How can I help?"
        return "Hello! How can I help?"

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        from src.main import write_log

        start_time = request.metadata.get("start_time", time.time())
        answer = self._response_for(request.raw_query, request.language)
        formatted = UnifiedResponse.create_conversational(
            answer=answer,
            metadata=ResponseMetadata(
                request_id=request.request_id,
                model="deterministic_conversation",
                route="conversational",
                total_ms=round((time.time() - start_time) * 1000, 2),
                retrieval_performed=False,
                language=request.language,
            ),
            query=request.raw_query,
        ).to_dict()
        write_log({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": request.request_id,
            "question": request.raw_query,
            "route": "conversational",
            "retrieval_performed": False,
            "final_response": formatted,
        })
        return CapabilityResult(
            success=True,
            capability=Capability.CONVERSATIONAL,
            response_payload=formatted,
            evidence=(),
            metadata={"handler": "ConversationalHandler"},
        )


# ── General Knowledge Handler ────────────────────────────────────────

class GeneralHandler(CapabilityHandler):
    """Model-only handler for clear questions outside the mosquito/NMC domain."""

    def __init__(self, prompt_builder: Any, llm: Any, cost_tracker: Any) -> None:
        self.prompt_builder = prompt_builder
        self.llm = llm
        self.cost_tracker = cost_tracker

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        from src.main import get_error_answer, write_log

        total_start = request.metadata.get("start_time", time.time())
        prompt, _ = self.prompt_builder.build_general(
            request.raw_query, language=request.language
        )
        llm_result = self.llm.generate(prompt)
        llm_ms = llm_result.get("latency_ms", 0.0)

        if not llm_result.get("success") or not llm_result.get("response"):
            response = UnifiedResponse.create_error(
                error_type="llm_unavailable",
                query=request.raw_query,
                metadata=ResponseMetadata(
                    request_id=request.request_id,
                    model=llm_result.get("model", "unknown"),
                    route="general",
                    latency_ms=round(llm_ms, 2),
                    llm_ms=round(llm_ms, 2),
                    total_ms=round((time.time() - total_start) * 1000, 2),
                    retrieval_performed=False,
                    language=request.language,
                ),
            )
            formatted = response.to_dict()
            formatted["answer"] = get_error_answer("llm_unavailable", request.language)
            write_log({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "request_id": request.request_id,
                "question": request.raw_query,
                "route": "general",
                "llm_error": llm_result.get("error"),
                "final_response": formatted,
            })
            return CapabilityResult(
                success=False,
                capability=Capability.GENERAL,
                response_payload=formatted,
                error_type="llm_unavailable",
            )

        prompt_tokens = llm_result.get("prompt_tokens")
        completion_tokens = llm_result.get("completion_tokens")
        total_tokens = (
            prompt_tokens + completion_tokens
            if prompt_tokens is not None and completion_tokens is not None
            else None
        )
        cost_usd = self.cost_tracker.calculate_cost(
            llm_result.get("model", "unknown"), prompt_tokens, completion_tokens
        )
        answer = llm_result["response"].strip()
        response = UnifiedResponse.create_general(
            answer=answer,
            metadata=ResponseMetadata(
                request_id=request.request_id,
                model=llm_result.get("model", "unknown"),
                route="general",
                latency_ms=round(llm_ms, 2),
                llm_ms=round(llm_ms, 2),
                total_ms=round((time.time() - total_start) * 1000, 2),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                cost_usd=cost_usd,
                retrieval_performed=False,
                language=request.language,
            ),
            query=request.raw_query,
        )
        formatted = response.to_dict()

        write_log({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": request.request_id,
            "question": request.raw_query,
            "route": "general",
            "prompt": prompt,
            "raw_llm_response": answer,
            "tokens": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
            },
            "cost_usd": cost_usd,
            "final_response": formatted,
        })

        from src.evidence import Evidence

        evidence_items = (
            Evidence.for_model_output(
                model_name=llm_result.get("model", "unknown"),
                capability=Capability.GENERAL.value,
            ),
        )
        return CapabilityResult(
            success=True,
            capability=Capability.GENERAL,
            response_payload=formatted,
            evidence=evidence_items,
            metadata={"handler": "GeneralHandler"},
        )


# ── Structured SQL Handler ───────────────────────────────────────────

# Hotspot records are ward/zone rows with no coordinates, and /ask receives no
# GPS position, so distance ranking cannot be computed. Stating that plainly is
# the honest answer to "hotspots near me"; guessing a nearest ward is not.
PROXIMITY_UNAVAILABLE_NOTICE = {
    "en": (
        "I cannot sort hotspots by distance from you: this system holds no map "
        "coordinates for hotspot records and receives no location from your device, "
        "so proximity ranking is unavailable. Here is the ward-level surveillance "
        "data I do have — search by your ward or zone name for a local answer."
    ),
    "mr": (
        "तुमच्या ठिकाणापासूनच्या अंतरानुसार हॉटस्पॉट क्रमवारी लावता येत नाही: या प्रणालीकडे "
        "हॉटस्पॉट नोंदींचे नकाशा-निर्देशांक नाहीत, त्यामुळे जवळीकनुसार क्रमवारी उपलब्ध नाही. "
        "खाली वॉर्डनिहाय सर्वेक्षण माहिती दिली आहे — स्थानिक उत्तरासाठी तुमच्या वॉर्डाचे नाव विचारा."
    ),
    "hi": (
        "मैं आपकी दूरी के अनुसार हॉटस्पॉट क्रमबद्ध नहीं कर सकता: इस प्रणाली के पास हॉटस्पॉट "
        "रिकॉर्ड के नक्शा-निर्देशांक नहीं हैं, इसलिए निकटता के अनुसार क्रम उपलब्ध नहीं है। "
        "नीचे वार्ड-स्तरीय सर्वेक्षण डेटा है — स्थानीय उत्तर के लिए अपने वार्ड का नाम पूछें।"
    ),
}


# What the user is told when the surveillance database cannot answer. Selected by
# DataOutcome, never by parsing an error message.
STRUCTURED_LIMITATION_NOTICES = {
    DataOutcome.UNSUPPORTED_SCOPE: {
        "en": "I don't have verified surveillance records for that area. The available data covers only Nashik's demo wards and zones.",
        "mr": "त्या भागासाठी सत्यापित सर्वेक्षण नोंदी उपलब्ध नाहीत. उपलब्ध माहिती फक्त नाशिकमधील डेमो वॉर्ड आणि झोनपुरती आहे.",
        "hi": "उस क्षेत्र के लिए सत्यापित सर्वेक्षण रिकॉर्ड उपलब्ध नहीं हैं। उपलब्ध डेटा केवल नाशिक के डेमो वार्ड और ज़ोन तक सीमित है।",
    },
    DataOutcome.NO_DATA: {
        "en": "I found no matching records for that request in the available surveillance data, so I can't give a figure for it.",
        "mr": "उपलब्ध सर्वेक्षण माहितीत या विनंतीशी जुळणाऱ्या नोंदी सापडल्या नाहीत, त्यामुळे यासाठी आकडा देता येत नाही.",
        "hi": "उपलब्ध सर्वेक्षण डेटा में इस अनुरोध से मेल खाने वाले रिकॉर्ड नहीं मिले, इसलिए इसका आंकड़ा नहीं दिया जा सकता।",
    },
    DataOutcome.INVALID_REQUEST: {
        "en": "I couldn't match that to a supported surveillance query. Try naming a Nashik ward or zone and a metric such as dengue cases or the Breteau index.",
        "mr": "ही विनंती समर्थित सर्वेक्षण प्रश्नाशी जुळवता आली नाही. नाशिकमधील वॉर्ड किंवा झोन आणि डेंग्यू रुग्ण किंवा ब्रेटो इंडेक्स यांसारखे मापक नमूद करून पुन्हा विचारा.",
        "hi": "यह अनुरोध किसी समर्थित सर्वेक्षण प्रश्न से मेल नहीं खा सका। नाशिक का वार्ड या ज़ोन और डेंगू मामले या ब्रेटो इंडेक्स जैसा मापदंड बताकर फिर से पूछें।",
    },
}
# Short reason handed to the model so it answers generally, not with data.
STRUCTURED_LIMITATION_REASONS = {
    DataOutcome.UNSUPPORTED_SCOPE: "the requested area is outside the available Nashik surveillance data",
    DataOutcome.NO_DATA: "no matching surveillance records exist for this request",
}


class StructuredSQLHandler(CapabilityHandler):
    """
    Handler for structured surveillance queries over SQLite hotspots.db.

    Preserves strict parameterization, intent extraction, semantic validation,
    and deterministic fact protection (no arbitrary SQL generation).
    """

    def __init__(
        self,
        structured_engine: Any,
        prompt_builder: Any,
        llm: Any,
        cost_tracker: Any,
    ) -> None:
        self.structured_engine = structured_engine
        self.prompt_builder = prompt_builder
        self.llm = llm
        self.cost_tracker = cost_tracker

    def _data_limited_result(
        self,
        request: CapabilityRequest,
        outcome: DataOutcome,
        total_start: float,
        search_q: str,
        sql: Optional[str] = None,
        detail: Optional[str] = None,
    ) -> CapabilityResult:
        """Answer honestly when the structured data cannot.

        The limitation is always stated first. UNSUPPORTED_SCOPE and NO_DATA may add
        safe general information, but only when the deterministic gate allows it and
        the model's text passes the fabricated-local-facts check; otherwise the user
        gets the limitation alone. INVALID_REQUEST never reaches the model.
        """
        from src.capability_routing import (
            can_structured_general_fallback,
            contains_fabricated_local_facts,
        )
        from src.evidence import Evidence
        from src.main import write_log

        lang = request.language if request.language in ("en", "mr", "hi") else "en"
        notice = STRUCTURED_LIMITATION_NOTICES[outcome][lang]
        answer = notice
        answer_mode = "structured_data_unavailable"
        model = "structured_engine"
        llm_ms = 0.0
        evidence: tuple = ()
        general_rejected = False

        if outcome in STRUCTURED_LIMITATION_REASONS and can_structured_general_fallback(search_q):
            prompt, _ = self.prompt_builder.build_general(
                request.raw_query,
                language=request.language,
                data_limitation=STRUCTURED_LIMITATION_REASONS[outcome],
            )
            llm_result = self.llm.generate(prompt)
            general = (llm_result.get("response") or "").strip() if llm_result.get("success") else ""
            if general and contains_fabricated_local_facts(general):
                general_rejected = True
            elif general:
                answer = f"{notice}\n\n{general}"
                answer_mode = "structured_general_fallback"
                model = llm_result.get("model", "unknown")
                llm_ms = llm_result.get("latency_ms", 0.0)
                evidence = (Evidence.for_model_output(
                    model_name=model, capability=Capability.GENERAL.value,
                ),)

        metadata = ResponseMetadata(
            request_id=request.request_id,
            model=model,
            route="structured",
            llm_ms=round(llm_ms, 2),
            total_ms=round((time.time() - total_start) * 1000, 2),
            sql_query=sql,
            retrieval_performed=False,
            language=request.language,
            answer_mode=answer_mode,
            grounded=False,
            data_outcome=outcome.value,
        )
        if outcome is DataOutcome.INVALID_REQUEST:
            response = UnifiedResponse.create_error(
                error_type="general", query=request.raw_query, metadata=metadata,
            )
        elif answer_mode == "structured_general_fallback":
            response = UnifiedResponse.create_general(
                answer=answer, query=request.raw_query, metadata=metadata,
            )
        else:
            response = UnifiedResponse.create_refusal(query=request.raw_query, metadata=metadata)
        formatted = response.to_dict()
        formatted["answer"] = answer

        write_log({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": request.request_id,
            "question": request.raw_query,
            "route": "structured",
            "data_outcome": outcome.value,
            "answer_mode": answer_mode,
            "detail": detail,
            "general_answer_rejected_for_local_facts": general_rejected,
            "final_response": formatted,
        })
        is_invalid = outcome is DataOutcome.INVALID_REQUEST
        return CapabilityResult(
            success=not is_invalid,
            capability=Capability.STRUCTURED_SQL,
            response_payload=formatted,
            error_type="invalid_structured_request" if is_invalid else None,
            evidence=evidence,
            metadata={"handler": "StructuredSQLHandler", "data_outcome": outcome.value,
                      "answer_mode": answer_mode, "detail": detail},
        )

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        from src.main import (
            StructuredIntentError,
            StructuredScopeError,
            _ensure_structured_facts,
            _format_structured_answer,
            _prepare_structured_data_context,
            get_error_answer,
            map_sql_intent,
            validate_sql_intent,
            write_log,
        )
        from src.query_normalizer import normalize_query

        total_start = request.metadata.get("start_time", time.time())
        norm_obj = (
            request.normalized_query
            if request.normalized_query is not None
            else normalize_query(request.raw_query)
        )
        req_id = request.request_id
        lang = request.language
        search_q = request.search_query or getattr(norm_obj, "normalized", "") or request.raw_query

        # 0. Coverage: the database holds Nashik only. Another region is told so
        # rather than answered with Nashik rows (untranslated Devanagari region
        # names would otherwise leave an unscoped, citywide query).
        from src.capability_routing import is_out_of_coverage_region

        if is_out_of_coverage_region(request.raw_query, search_q):
            return self._data_limited_result(
                request, DataOutcome.UNSUPPORTED_SCOPE, total_start, search_q,
                detail="region outside Nashik coverage",
            )

        # 1. Map intent to parameterized SQL
        try:
            sql, params = map_sql_intent(norm_obj)
        except StructuredScopeError as scope_error:
            return self._data_limited_result(
                request, DataOutcome.UNSUPPORTED_SCOPE, total_start, search_q,
                detail=str(scope_error),
            )
        except StructuredIntentError as mapping_error:
            return self._data_limited_result(
                request, DataOutcome.INVALID_REQUEST, total_start, search_q,
                detail=str(mapping_error),
            )

        # 2. Semantic SQL validation
        is_semantically_valid, validation_error = validate_sql_intent(norm_obj, sql, params)
        if not is_semantically_valid:
            return self._data_limited_result(
                request, DataOutcome.INVALID_REQUEST, total_start, search_q,
                sql=sql, detail=validation_error,
            )

        # 3. Execute parameterized SQL query. A real database failure is a system
        # error: reported as such, never replaced by a model-written answer.
        t0 = time.time()
        try:
            sql_res = self.structured_engine.execute_structured_query(sql, params)
        except Exception as db_exc:
            logger.error("Structured query execution failed (type=%s)", type(db_exc).__name__)
            response = UnifiedResponse.create_error(
                error_type="db_error",
                query=request.raw_query,
                metadata=ResponseMetadata(
                    request_id=req_id,
                    route="structured",
                    total_ms=round((time.time() - total_start) * 1000, 2),
                    sql_query=sql,
                    language=lang,
                    grounded=False,
                    data_outcome=DataOutcome.DB_ERROR.value,
                ),
            )
            formatted = response.to_dict()
            formatted["answer"] = get_error_answer("db_error", lang)
            write_log({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "request_id": req_id,
                "question": request.raw_query,
                "route": "structured",
                "sql_query": sql,
                "data_outcome": DataOutcome.DB_ERROR.value,
                "db_error_type": type(db_exc).__name__,
                "final_response": formatted,
            })
            return CapabilityResult(
                success=False,
                capability=Capability.STRUCTURED_SQL,
                response_payload=formatted,
                error_type="db_error",
                metadata={"data_outcome": DataOutcome.DB_ERROR.value},
            )
        db_ms = (time.time() - t0) * 1000

        raw_data = sql_res.get("data", [])
        # 3b. No rows: say so deterministically. Letting the model phrase an empty
        # result is how a "how many" question could come back with a number.
        if not raw_data:
            return self._data_limited_result(
                request, DataOutcome.NO_DATA, total_start, search_q, sql=sql,
                detail="query returned no rows",
            )
        enriched_data = _prepare_structured_data_context(raw_data, norm_obj)
        data_str = json.dumps(enriched_data, indent=2)

        # 4. Build deterministic answer from validated DB records (zero LLM dependency)
        deterministic_answer = _format_structured_answer(enriched_data, norm_obj, request.raw_query)

        prompt, _ = self.prompt_builder.build_structured(request.raw_query, data_str, language=lang)

        # 5. LLM Synthesis
        llm_result = self.llm.generate(prompt)
        llm_ms = llm_result.get("latency_ms", 0.0)
        if llm_result.get("success"):
            llm_response = llm_result["response"]
        else:
            llm_response = deterministic_answer or f"Structured Surveillance Query Result:\n{data_str}"

        # 6. Fact reinjection / protection
        raw_response = _ensure_structured_facts(llm_response, deterministic_answer, enriched_data, norm_obj)

        prompt_tokens = llm_result.get("prompt_tokens")
        completion_tokens = llm_result.get("completion_tokens")
        total_tokens = (prompt_tokens + completion_tokens) if (prompt_tokens is not None and completion_tokens is not None) else None
        cost_usd = self.cost_tracker.calculate_cost(
            llm_result.get("model", "structured_engine"), prompt_tokens, completion_tokens
        )

        response = UnifiedResponse.create_structured(
            answer=raw_response,
            metadata=ResponseMetadata(
                request_id=req_id,
                model=llm_result.get("model", "structured_engine"),
                route="structured",
                latency_ms=round(llm_ms, 2),
                db_ms=round(db_ms, 2),
                llm_ms=round(llm_ms, 2),
                total_ms=round((time.time() - total_start) * 1000, 2),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                cost_usd=cost_usd,
                sql_query=sql,
                language=lang,
                data_outcome=DataOutcome.SUCCESS_WITH_DATA.value,
            ),
            query=request.raw_query,
        )
        formatted = response.to_dict()

        # A "nearby / near me" question was answered from ward-level records,
        # because no hotspot record carries coordinates and /ask receives none.
        # Say the proximity ranking is unavailable rather than let the returned
        # wards read as "the hotspots closest to you".
        from src.capability_routing import is_proximity_request

        if is_proximity_request(norm_obj.normalized):
            notice = PROXIMITY_UNAVAILABLE_NOTICE.get(lang, PROXIMITY_UNAVAILABLE_NOTICE["en"])
            formatted["answer"] = f"{notice}\n\n{formatted['answer']}"
            formatted["metadata"]["proximity_filtering"] = "unavailable_no_coordinates"

        write_log({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": req_id,
            "question": request.raw_query,
            "route": "structured",
            "prompt": prompt,
            "raw_llm_response": raw_response,
            "tokens": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
            },
            "cost_usd": cost_usd,
            "final_response": formatted,
        })

        # Task 7: Attach structured evidence
        from src.evidence import Evidence

        evidence_items = (
            Evidence.for_structured_query(
                source_id="hotspots.db",
                summary=f"SQL query: {sql}",
                record_count=len(raw_data),
            ),
            Evidence.for_model_output(
                model_name=llm_result.get("model", "structured_engine"),
                capability=Capability.STRUCTURED_SQL.value,
            ),
        )

        return CapabilityResult(
            success=True,
            capability=Capability.STRUCTURED_SQL,
            response_payload=formatted,
            evidence=evidence_items,
            metadata={
                "sql": sql,
                "db_ms": db_ms,
                "data_outcome": DataOutcome.SUCCESS_WITH_DATA.value,
            },
        )


# ── RAG Handler ───────────────────────────────────────────────────────

class RAGHandler(CapabilityHandler):
    """
    Handler for biological, clinical, and guideline knowledge queries.

    Preserves Task 3.1 invariant: unauthorized documents are filtered at the
    retriever level and never enter the prompt context or reach the LLM.
    """

    def __init__(
        self,
        hybrid_retriever: Any,
        reranker: Any,
        parent_child: Any,
        prompt_builder: Any,
        llm: Any,
        cost_tracker: Any,
    ) -> None:
        self.hybrid_retriever = hybrid_retriever
        self.reranker = reranker
        self.parent_child = parent_child
        self.prompt_builder = prompt_builder
        self.llm = llm
        self.cost_tracker = cost_tracker

    @staticmethod
    def _is_insufficient_answer(answer: str, language: str) -> bool:
        """Recognize only the canonical grounded-RAG refusal texts."""
        from src.multilingual import get_refusal_answer

        value = (answer or "").strip()
        return value in {
            "I don't have enough information in the provided documents.",
            get_refusal_answer(language),
        }

    def _general_fallback(
        self,
        request: CapabilityRequest,
        retrieval_ms: float,
        rerank_ms: float,
        top_rrf_score: Optional[float],
        top_rerank_score: Optional[float],
    ) -> Optional[CapabilityResult]:
        """Generate an ungrounded educational answer after RAG is exhausted."""
        from src.evidence import Evidence
        from src.main import write_log

        total_start = request.metadata.get("start_time", time.time())
        prompt, _ = self.prompt_builder.build_general(
            request.raw_query, language=request.language
        )
        llm_result = self.llm.generate(prompt)
        if not llm_result.get("success") or not llm_result.get("response"):
            return None

        answer = llm_result["response"].strip()
        from src.capability_routing import contains_fabricated_local_facts

        # The prompt forbids local/official claims; this deterministic backstop
        # prevents a model-only answer from leaking through if the model ignores it.
        if contains_fabricated_local_facts(answer):
            return None
        llm_ms = llm_result.get("latency_ms", 0.0)
        prompt_tokens = llm_result.get("prompt_tokens")
        completion_tokens = llm_result.get("completion_tokens")
        total_tokens = (
            prompt_tokens + completion_tokens
            if prompt_tokens is not None and completion_tokens is not None
            else None
        )
        cost_usd = self.cost_tracker.calculate_cost(
            llm_result.get("model", "unknown"), prompt_tokens, completion_tokens
        )
        formatted = UnifiedResponse.create_general(
            answer=answer,
            metadata=ResponseMetadata(
                request_id=request.request_id,
                model=llm_result.get("model", "unknown"),
                route="rag",
                latency_ms=round(llm_ms, 2),
                retrieval_ms=round(retrieval_ms, 2),
                rerank_ms=round(rerank_ms, 2),
                llm_ms=round(llm_ms, 2),
                total_ms=round((time.time() - total_start) * 1000, 2),
                num_chunks_used=0,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                cost_usd=cost_usd,
                top_rrf_score=top_rrf_score,
                top_rerank_score=top_rerank_score,
                retrieval_performed=True,
                language=request.language,
                answer_mode="general_fallback",
                grounded=False,
                data_outcome=DataOutcome.INSUFFICIENT_RAG_EVIDENCE.value,
            ),
            query=request.raw_query,
        ).to_dict()
        write_log({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": request.request_id,
            "question": request.raw_query,
            "route": "rag",
            "answer_mode": "general_fallback",
            "grounded": False,
            "prompt": prompt,
            "raw_llm_response": answer,
            "final_response": formatted,
        })
        return CapabilityResult(
            success=True,
            capability=Capability.RAG,
            response_payload=formatted,
            evidence=(Evidence.for_model_output(
                model_name=llm_result.get("model", "unknown"),
                capability=Capability.GENERAL.value,
            ),),
            metadata={
                "handler": "RAGHandler",
                "answer_mode": "general_fallback",
                "data_outcome": DataOutcome.INSUFFICIENT_RAG_EVIDENCE.value,
            },
        )

    @staticmethod
    def _insufficient_evidence_result(
        request: CapabilityRequest,
        retrieval_ms: float,
        rerank_ms: float,
        top_rrf_score: Optional[float],
        top_rerank_score: Optional[float],
    ) -> CapabilityResult:
        """Fail closed when no authorized evidence exists and fallback is unsafe."""
        from src.main import get_refusal_answer, write_log

        total_start = request.metadata.get("start_time", time.time())
        formatted = UnifiedResponse.create_refusal(
            query=request.raw_query,
            metadata=ResponseMetadata(
                request_id=request.request_id,
                route="rag",
                retrieval_ms=round(retrieval_ms, 2),
                rerank_ms=round(rerank_ms, 2),
                total_ms=round((time.time() - total_start) * 1000, 2),
                num_chunks_used=0,
                top_rrf_score=top_rrf_score,
                top_rerank_score=top_rerank_score,
                retrieval_performed=True,
                language=request.language,
                answer_mode="grounded_insufficient",
                data_outcome=DataOutcome.INSUFFICIENT_RAG_EVIDENCE.value,
            ),
        ).to_dict()
        formatted["answer"] = get_refusal_answer(request.language)
        write_log({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": request.request_id,
            "question": request.raw_query,
            "route": "rag",
            "answer_mode": "grounded_insufficient",
            "final_response": formatted,
        })
        return CapabilityResult(
            success=True,
            capability=Capability.RAG,
            response_payload=formatted,
            evidence=(),
            metadata={
                "handler": "RAGHandler",
                "answer_mode": "grounded_insufficient",
                "data_outcome": DataOutcome.INSUFFICIENT_RAG_EVIDENCE.value,
            },
        )

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        from src.main import get_error_answer, stage_entry, write_log

        total_start = request.metadata.get("start_time", time.time())
        search_q = (
            request.search_query
            if request.search_query is not None
            else (
                request.normalized_query.normalized
                if hasattr(request.normalized_query, "normalized")
                else request.raw_query
            )
        )
        req_id = request.request_id
        lang = request.language
        effective_user = request.user_context
        _retrieval_diagnostics = request.diagnostics

        # 1. Authorization-aware Hybrid Retrieval (Dense + BM25 + RRF)
        retrieval_start = time.time()
        try:
            if _retrieval_diagnostics is None:
                hybrid_results = self.hybrid_retriever.search(
                    query=search_q,
                    top_k=15,
                    fetch_k=20,
                    user_context=effective_user,
                )
            else:
                hybrid_results = self.hybrid_retriever.search(
                    query=search_q,
                    top_k=15,
                    fetch_k=20,
                    diagnostics=_retrieval_diagnostics,
                    user_context=effective_user,
                )
        except RetrievalUnavailableError:
            response = UnifiedResponse.create_error(
                error_type="retrieval_failed",
                query=request.raw_query,
                metadata=ResponseMetadata(
                    request_id=req_id,
                    route="rag",
                    total_ms=round((time.time() - total_start) * 1000, 2),
                    language=lang,
                    data_outcome=DataOutcome.SYSTEM_ERROR.value,
                ),
            )
            formatted = response.to_dict()
            formatted["answer"] = get_error_answer("retrieval_failed", lang)
            write_log({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "request_id": req_id,
                "question": request.raw_query,
                "route": "rag",
                "retrieval_unavailable": True,
                "final_response": formatted,
            })
            return CapabilityResult(
                success=False,
                capability=Capability.RAG,
                response_payload=formatted,
                error_type="retrieval_failed",
                metadata={"data_outcome": DataOutcome.SYSTEM_ERROR.value},
            )

        candidate_docs = [doc for doc, _, _ in hybrid_results]
        top_rrf_score = round(float(hybrid_results[0][1]), 4) if hybrid_results else None
        retrieval_ms = (time.time() - retrieval_start) * 1000

        # 2. Cross-Encoder Reranking
        if _retrieval_diagnostics is None:
            reranked_docs_scores, rerank_ms = self.reranker.rerank(
                query=search_q,
                candidate_docs=candidate_docs,
                top_k=5,
            )
        else:
            reranked_docs_scores, rerank_ms = self.reranker.rerank(
                query=search_q,
                candidate_docs=candidate_docs,
                top_k=5,
                diagnostics=_retrieval_diagnostics,
            )
        top_rerank_score = round(float(reranked_docs_scores[0][1]), 4) if reranked_docs_scores else None
        reranked_docs = [doc for doc, _ in reranked_docs_scores]

        if _retrieval_diagnostics is not None:
            _retrieval_diagnostics["final"] = [
                stage_entry(doc, rank) for rank, doc in enumerate(reranked_docs, 1)
            ]

        # 3. Context Expansion (Parent-Child)
        expanded_docs = self.parent_child.expand_context(
            retrieved_docs=reranked_docs, window_size=1
        )

        # 4. Mandatory Re-apply Authorization Filter (Task 3.1 invariant)
        expanded_docs = filter_authorized_documents(effective_user, expanded_docs)

        # Retrieval always happens first.  Only an empty authorized context may
        # use model knowledge, and only through the independent deterministic
        # safety gate. Protected/local/structured questions remain grounded.
        if not expanded_docs:
            from src.capability_routing import can_general_fallback

            if can_general_fallback(search_q):
                fallback = self._general_fallback(
                    request, retrieval_ms, rerank_ms, top_rrf_score, top_rerank_score
                )
                if fallback is not None:
                    return fallback
            return self._insufficient_evidence_result(
                request, retrieval_ms, rerank_ms, top_rrf_score, top_rerank_score
            )

        # 5. Build Prompt
        prompt, _ = self.prompt_builder.build(
            question=request.raw_query, chunks=expanded_docs, language=lang
        )

        # 6. LLM Generation
        llm_result = self.llm.generate(prompt)
        llm_ms = llm_result.get("latency_ms", 0.0)

        if llm_result.get("success"):
            raw_response = llm_result["response"]
        else:
            chunk_texts = [d.page_content.strip() for d in expanded_docs[:3]]
            raw_response = "Retrieved Technical Guidance:\n\n" + "\n\n---\n\n".join(
                f"[Chunk {i+1}] {t}" for i, t in enumerate(chunk_texts)
            )

        # The grounded model can determine that retrieved chunks are not useful.
        # In that narrow case, educational questions get one safe model-only
        # retry; municipal/official/sensitive requests keep the refusal.
        if self._is_insufficient_answer(raw_response, lang):
            from src.capability_routing import can_general_fallback

            if can_general_fallback(search_q):
                fallback = self._general_fallback(
                    request, retrieval_ms, rerank_ms, top_rrf_score, top_rerank_score
                )
                if fallback is not None:
                    return fallback
            return self._insufficient_evidence_result(
                request, retrieval_ms, rerank_ms, top_rrf_score, top_rerank_score
            )

        prompt_tokens = llm_result.get("prompt_tokens")
        completion_tokens = llm_result.get("completion_tokens")
        total_tokens = (prompt_tokens + completion_tokens) if (prompt_tokens is not None and completion_tokens is not None) else None
        cost_usd = self.cost_tracker.calculate_cost(
            llm_result.get("model", "unknown"), prompt_tokens, completion_tokens
        )

        # 7. Deduplicated Source Entries
        sources: List[SourceEntry] = []
        seen_sources: Set[tuple] = set()
        for doc in expanded_docs:
            meta = doc.metadata or {}
            doc_name = meta.get("source") or meta.get("doc_name") or "Unknown"
            chunk_id = meta.get("chunk_id")
            page = meta.get("page")
            dedup_key = (doc_name, chunk_id)
            if dedup_key not in seen_sources:
                seen_sources.add(dedup_key)
                sources.append(SourceEntry(
                    document=doc_name,
                    chunk_id=chunk_id,
                    page=str(page) if page is not None else None,
                ))

        response_meta = ResponseMetadata(
            request_id=req_id,
            model=llm_result.get("model", "unknown"),
            route="rag",
            latency_ms=round(llm_ms, 2),
            retrieval_ms=round(retrieval_ms, 2),
            rerank_ms=round(rerank_ms, 2),
            db_ms=0.0,
            llm_ms=round(llm_ms, 2),
            total_ms=round((time.time() - total_start) * 1000, 2),
            num_chunks_used=len(expanded_docs),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost_usd=cost_usd,
            top_rrf_score=top_rrf_score,
            top_rerank_score=top_rerank_score,
            language=lang,
            data_outcome=DataOutcome.SUCCESS_WITH_DATA.value,
        )

        response = UnifiedResponse.create_rag(
            answer=raw_response,
            sources=sources,
            metadata=response_meta,
            query=request.raw_query,
        )
        formatted = response.to_dict()

        write_log({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": req_id,
            "question": request.raw_query,
            "route": "rag",
            "prompt": prompt,
            "raw_llm_response": raw_response,
            "tokens": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
            },
            "cost_usd": cost_usd,
            "retrieval_scores": {
                "top_rrf_score": top_rrf_score,
                "top_rerank_score": top_rerank_score,
            },
            "final_response": formatted,
        })

        # Task 7: Attach structured evidence
        from src.evidence import Evidence
        from src.auth import DataClassification as _DC

        doc_evidence = []
        seen_doc_ids = set()
        for doc in expanded_docs:
            meta = doc.metadata or {}
            doc_id = meta.get("document_id") or meta.get("source") or meta.get("doc_name") or "unknown"
            chunk_id_val = meta.get("chunk_id")
            dedup_key = (doc_id, chunk_id_val)
            if dedup_key not in seen_doc_ids:
                seen_doc_ids.add(dedup_key)
                try:
                    cls_val = _DC(meta.get("classification", "public"))
                except ValueError:
                    cls_val = _DC.PUBLIC
                doc_evidence.append(Evidence.for_document_chunk(
                    document_id=str(doc_id),
                    chunk_id=chunk_id_val,
                    page=str(meta.get("page")) if meta.get("page") is not None else None,
                    document_name=meta.get("source") or meta.get("doc_name"),
                    classification=cls_val,
                ))

        evidence_items = tuple(doc_evidence) + (
            Evidence.for_model_output(
                model_name=llm_result.get("model", "unknown"),
                capability=Capability.RAG.value,
            ),
        )

        return CapabilityResult(
            success=True,
            capability=Capability.RAG,
            response_payload=formatted,
            evidence=evidence_items,
            metadata={
                "num_chunks": len(expanded_docs),
                "data_outcome": DataOutcome.SUCCESS_WITH_DATA.value,
            },
        )


# ── Hybrid RAG + SQL Handler ──────────────────────────────────────────

class HybridHandler(CapabilityHandler):
    """
    Handler for compound inquiries requiring both structured surveillance metrics
    and grounded guideline context.

    Preserves strict separation of RAG authorization and SQL access.
    """

    def __init__(
        self,
        structured_engine: Any,
        hybrid_retriever: Any,
        reranker: Any,
        parent_child: Any,
        prompt_builder: Any,
        llm: Any,
        cost_tracker: Any,
    ) -> None:
        self.structured_engine = structured_engine
        self.hybrid_retriever = hybrid_retriever
        self.reranker = reranker
        self.parent_child = parent_child
        self.prompt_builder = prompt_builder
        self.llm = llm
        self.cost_tracker = cost_tracker

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        from src.main import (
            MAX_LISTED_RECORDS,
            StructuredIntentError,
            _ensure_structured_facts,
            _format_structured_answer,
            _hybrid_rag_clause,
            _prepare_structured_data_context,
            _union_candidates,
            append_structured_source,
            get_error_answer,
            map_sql_intent,
            stage_entry,
            validate_sql_intent,
            write_log,
        )
        from src.query_normalizer import normalize_query

        total_start = request.metadata.get("start_time", time.time())
        norm_obj = (
            request.normalized_query
            if request.normalized_query is not None
            else normalize_query(request.raw_query)
        )
        search_q = (
            request.search_query
            if request.search_query is not None
            else (
                request.normalized_query.normalized
                if hasattr(request.normalized_query, "normalized")
                else request.raw_query
            )
        )
        req_id = request.request_id
        lang = request.language
        effective_user = request.user_context
        _retrieval_diagnostics = request.diagnostics

        # 1. SQL Mapping & Semantic Validation
        try:
            sql, params = map_sql_intent(norm_obj)
        except StructuredIntentError as mapping_error:
            response = UnifiedResponse.create_error(
                error_type="db_error",
                query=request.raw_query,
                metadata=ResponseMetadata(
                    request_id=req_id,
                    route="hybrid",
                    total_ms=round((time.time() - total_start) * 1000, 2),
                    language=lang,
                ),
            )
            formatted = response.to_dict()
            formatted["answer"] = get_error_answer("db_error", lang)
            return CapabilityResult(
                success=False,
                capability=Capability.HYBRID_RAG_SQL,
                response_payload=formatted,
                error_type="db_error",
            )

        is_semantically_valid, validation_error = validate_sql_intent(norm_obj, sql, params)
        if not is_semantically_valid:
            response = UnifiedResponse.create_error(
                error_type="db_error",
                query=request.raw_query,
                metadata=ResponseMetadata(
                    request_id=req_id,
                    route="hybrid",
                    total_ms=round((time.time() - total_start) * 1000, 2),
                    sql_query=sql,
                    language=lang,
                ),
            )
            formatted = response.to_dict()
            formatted["answer"] = get_error_answer("db_error", lang)
            return CapabilityResult(
                success=False,
                capability=Capability.HYBRID_RAG_SQL,
                response_payload=formatted,
                error_type="db_error",
            )

        # 2. Retrieval Pass 1 (Full query)
        retrieval_start = time.time()
        try:
            if _retrieval_diagnostics is None:
                hybrid_results = self.hybrid_retriever.search(
                    query=search_q,
                    top_k=15,
                    fetch_k=20,
                    user_context=effective_user,
                )
            else:
                hybrid_results = self.hybrid_retriever.search(
                    query=search_q,
                    top_k=15,
                    fetch_k=20,
                    diagnostics=_retrieval_diagnostics,
                    user_context=effective_user,
                )
        except RetrievalUnavailableError:
            response = UnifiedResponse.create_error(
                error_type="retrieval_failed",
                query=request.raw_query,
                metadata=ResponseMetadata(
                    request_id=req_id,
                    route="hybrid",
                    total_ms=round((time.time() - total_start) * 1000, 2),
                    language=lang,
                ),
            )
            formatted = response.to_dict()
            formatted["answer"] = get_error_answer("retrieval_failed", lang)
            return CapabilityResult(
                success=False,
                capability=Capability.HYBRID_RAG_SQL,
                response_payload=formatted,
                error_type="retrieval_failed",
            )

        # Retrieval Pass 2 (Knowledge clause union)
        candidate_docs = [doc for doc, _, _ in hybrid_results]
        rag_clause_used = _hybrid_rag_clause(search_q)
        if rag_clause_used:
            try:
                clause_results = self.hybrid_retriever.search(
                    query=rag_clause_used,
                    top_k=15,
                    fetch_k=20,
                    user_context=effective_user,
                )
                candidate_docs = _union_candidates(
                    candidate_docs, [doc for doc, _, _ in clause_results]
                )
            except RetrievalUnavailableError:
                pass

        top_rrf_score = round(float(hybrid_results[0][1]), 4) if hybrid_results else None
        retrieval_ms = (time.time() - retrieval_start) * 1000

        # 3. Cross-Encoder Reranking
        if _retrieval_diagnostics is None:
            reranked_docs_scores, rerank_ms = self.reranker.rerank(
                query=search_q,
                candidate_docs=candidate_docs,
                top_k=5,
            )
        else:
            reranked_docs_scores, rerank_ms = self.reranker.rerank(
                query=search_q,
                candidate_docs=candidate_docs,
                top_k=5,
                diagnostics=_retrieval_diagnostics,
            )
        top_rerank_score = round(float(reranked_docs_scores[0][1]), 4) if reranked_docs_scores else None
        reranked_docs = [doc for doc, _ in reranked_docs_scores]

        if _retrieval_diagnostics is not None:
            _retrieval_diagnostics["final"] = [
                stage_entry(doc, rank) for rank, doc in enumerate(reranked_docs, 1)
            ]

        # 4. Context Expansion & Re-apply Document Authorization Filter
        expanded_docs = self.parent_child.expand_context(
            retrieved_docs=reranked_docs, window_size=1
        )
        expanded_docs = filter_authorized_documents(effective_user, expanded_docs)

        # 5. Execute Structured SQL
        t0 = time.time()
        sql_res = self.structured_engine.execute_structured_query(sql, params)
        db_ms = (time.time() - t0) * 1000
        raw_data = sql_res.get("data", [])
        enriched_data = _prepare_structured_data_context(raw_data, norm_obj)
        data_str = json.dumps(enriched_data, indent=2)

        deterministic_db_answer = _format_structured_answer(enriched_data, norm_obj, request.raw_query)
        if deterministic_db_answer:
            db_section = f"DATABASE RESULT (VERIFIED):\n{deterministic_db_answer}"
            if len(enriched_data) <= MAX_LISTED_RECORDS:
                db_section += f"\n\nRaw data: {data_str}"
        else:
            db_section = f"DATABASE METRICS:\n{data_str}"

        guidance_text = "\n---\n".join(d.page_content for d in expanded_docs)
        prompt, _ = self.prompt_builder.build_structured(
            request.raw_query,
            f"{db_section}\n\nRELEVANT GUIDANCE CHUNKS:\n{guidance_text}",
            language=lang,
        )

        # 6. LLM Synthesis
        llm_result = self.llm.generate(prompt)
        llm_ms = llm_result.get("latency_ms", 0.0)

        if llm_result.get("success"):
            raw_response = llm_result["response"]
            if deterministic_db_answer:
                raw_response = _ensure_structured_facts(
                    raw_response, deterministic_db_answer, enriched_data, norm_obj
                )
        else:
            chunk_texts = [d.page_content.strip() for d in expanded_docs[:3]]
            fallback_rag = "Retrieved Technical Guidance:\n\n" + "\n\n---\n\n".join(
                f"[Chunk {i+1}] {t}" for i, t in enumerate(chunk_texts)
            )
            if deterministic_db_answer:
                raw_response = f"{deterministic_db_answer}\n\n{fallback_rag}"
            else:
                raw_response = fallback_rag

        prompt_tokens = llm_result.get("prompt_tokens")
        completion_tokens = llm_result.get("completion_tokens")
        total_tokens = (prompt_tokens + completion_tokens) if (prompt_tokens is not None and completion_tokens is not None) else None
        cost_usd = self.cost_tracker.calculate_cost(
            llm_result.get("model", "unknown"), prompt_tokens, completion_tokens
        )

        # 7. Deduplicated Source Entries (documents + database)
        sources: List[SourceEntry] = []
        seen_sources: Set[tuple] = set()
        for doc in expanded_docs:
            meta = doc.metadata or {}
            doc_name = meta.get("source") or meta.get("doc_name") or "Unknown"
            chunk_id = meta.get("chunk_id")
            page = meta.get("page")
            dedup_key = (doc_name, chunk_id)
            if dedup_key not in seen_sources:
                seen_sources.add(dedup_key)
                sources.append(SourceEntry(
                    document=doc_name,
                    chunk_id=chunk_id,
                    page=str(page) if page is not None else None,
                ))

        sources.append(SourceEntry(document="hotspots.db (SQLite)"))
        if _retrieval_diagnostics is not None:
            append_structured_source(_retrieval_diagnostics, "hotspots.db (SQLite)")

        response_meta = ResponseMetadata(
            request_id=req_id,
            model=llm_result.get("model", "unknown"),
            route="hybrid",
            latency_ms=round(llm_ms, 2),
            retrieval_ms=round(retrieval_ms, 2),
            rerank_ms=round(rerank_ms, 2),
            db_ms=round(db_ms, 2),
            llm_ms=round(llm_ms, 2),
            total_ms=round((time.time() - total_start) * 1000, 2),
            num_chunks_used=len(expanded_docs),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost_usd=cost_usd,
            top_rrf_score=top_rrf_score,
            top_rerank_score=top_rerank_score,
            language=lang,
        )

        response = UnifiedResponse.create_hybrid(
            answer=raw_response,
            sources=sources,
            metadata=response_meta,
            query=request.raw_query,
        )
        formatted = response.to_dict()

        write_log({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": req_id,
            "question": request.raw_query,
            "route": "hybrid",
            "prompt": prompt,
            "raw_llm_response": raw_response,
            "tokens": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
            },
            "cost_usd": cost_usd,
            "retrieval_scores": {
                "top_rrf_score": top_rrf_score,
                "top_rerank_score": top_rerank_score,
            },
            "final_response": formatted,
        })

        # Task 7: Attach structured evidence (both RAG and SQL sources)
        from src.evidence import Evidence
        from src.auth import DataClassification as _DC

        doc_evidence = []
        seen_doc_ids = set()
        for doc in expanded_docs:
            meta = doc.metadata or {}
            doc_id = meta.get("document_id") or meta.get("source") or meta.get("doc_name") or "unknown"
            chunk_id_val = meta.get("chunk_id")
            dedup_key = (doc_id, chunk_id_val)
            if dedup_key not in seen_doc_ids:
                seen_doc_ids.add(dedup_key)
                try:
                    cls_val = _DC(meta.get("classification", "public"))
                except ValueError:
                    cls_val = _DC.PUBLIC
                doc_evidence.append(Evidence.for_document_chunk(
                    document_id=str(doc_id),
                    chunk_id=chunk_id_val,
                    page=str(meta.get("page")) if meta.get("page") is not None else None,
                    document_name=meta.get("source") or meta.get("doc_name"),
                    classification=cls_val,
                ))

        evidence_items = tuple(doc_evidence) + (
            Evidence.for_structured_query(
                source_id="hotspots.db",
                summary=f"SQL query: {sql}",
                record_count=len(raw_data),
            ),
            Evidence.for_model_output(
                model_name=llm_result.get("model", "unknown"),
                capability=Capability.HYBRID_RAG_SQL.value,
            ),
        )

        return CapabilityResult(
            success=True,
            capability=Capability.HYBRID_RAG_SQL,
            response_payload=formatted,
            evidence=evidence_items,
            metadata={"db_ms": db_ms, "num_chunks": len(expanded_docs)},
        )
