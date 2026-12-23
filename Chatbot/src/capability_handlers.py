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
import os
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from src.llm import generate_public
from src.access_policy import filter_authorized_documents
from src.multilingual import retrieval_query
from src.hotspot_provider import HotspotProvider, HotspotQuery, HotspotState, SQLiteHotspotProvider, query_hotspots
from src.capability_contracts import (
    CapabilityHandler,
    CapabilityRequest,
    CapabilityResult,
    DataOutcome,
    VerificationResult,
)
from src.capability_registry import Capability
from src.hybrid_retriever import RetrievalUnavailableError
from src.provenance import (
    SourceType,
    VerificationStatus,
    is_synthetic_structured_provenance,
    structured_result_provenance,
)
from src.response_schema import ResponseMetadata, SourceEntry, UnifiedResponse
from src.llm import _env_float
from src.request_timing import span as timing_span

logger = logging.getLogger(__name__)


def _form_retry_has_budget(started_at: float, first_result: dict) -> bool:
    """One wording retry is useful only while it can still fit the chat budget."""
    if not first_result.get("success") or first_result.get("provider") == "compatible":
        return False
    budget = _env_float("OLLAMA_RETRY_BUDGET_SECONDS", 20.0)
    return budget > 0 and (time.time() - started_at) < budget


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
            request.raw_query, elapsed_ms=elapsed_ms, language=request.language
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

    def __init__(
        self,
        prompt_builder: Any,
        llm: Any,
        cost_tracker: Any,
        self_review_enabled: Optional[bool] = None,
    ) -> None:
        self.prompt_builder = prompt_builder
        self.llm = llm
        self.cost_tracker = cost_tracker
        self.self_review_enabled = (
            self_review_enabled
            if self_review_enabled is not None
            else os.getenv("GENERAL_SELF_REVIEW_ENABLED", "").strip().lower()
            in {"1", "true", "yes", "on"}
        )

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        from src.main import get_error_answer, write_log

        total_start = request.metadata.get("start_time", time.time())
        with timing_span("prompt_construction"):
            prompt, _ = self.prompt_builder.build_general(
                request.raw_query, language=request.language,
                normalized_question=request.normalized_query,
            )
        llm_result = generate_public(self.llm, prompt, request)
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
            llm_result.get("model", "unknown"), prompt_tokens, completion_tokens,
            provider=llm_result.get("provider"),
        )
        answer = llm_result["response"].strip()
        from src.localized_answers import language_instruction, language_problem
        generation_attempts = 1
        retry_reason = language_problem(answer, request.language, request.raw_query)
        if retry_reason and request.language in ("mr", "hi") and _form_retry_has_budget(total_start, llm_result):
            retry = self.llm.generate(prompt + "\n" + language_instruction(request.language, health_terms=False))
            generation_attempts = 2
            if retry.get("success") and retry.get("response"):
                candidate = retry["response"].strip()
                if not language_problem(candidate, request.language, request.raw_query):
                    answer, llm_result = candidate, retry
        if language_problem(answer, request.language, request.raw_query):
            answer = get_error_answer("general", request.language)
        verification_result = VerificationResult.SELF_REVIEW_DISABLED
        if self.self_review_enabled:
            try:
                review_prompt = self.prompt_builder.build_general_review(
                    request.raw_query, answer, language=request.language
                )
                review = self.llm.generate(review_prompt)
                verdict = (review.get("response") or "").strip().upper()
                verdict_token = verdict.split(maxsplit=1)[0].rstrip(":") if verdict else ""
                if review.get("success") and verdict_token == "PASS":
                    verification_result = VerificationResult.SELF_REVIEW_PASSED
                elif review.get("success") and verdict_token == "REJECT":
                    verification_result = VerificationResult.SELF_REVIEW_REJECTED
                    rejection = {
                        "en": "I can't verify that as reliable general information.",
                        "hi": "मैं इसे भरोसेमंद सामान्य जानकारी के रूप में सत्यापित नहीं कर सकता।",
                        "mr": "ही माहिती विश्वसनीय सामान्य माहिती म्हणून पडताळता येत नाही.",
                    }
                    answer = rejection.get(request.language, rejection["en"])
                else:
                    verification_result = VerificationResult.SELF_REVIEW_UNAVAILABLE
            except Exception:
                verification_result = VerificationResult.SELF_REVIEW_UNAVAILABLE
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
                verification_result=verification_result.value,
                generation_attempts=generation_attempts,
                retry_reason=retry_reason if generation_attempts == 2 else None,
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
            metadata={
                "handler": "GeneralHandler",
                "verification_result": verification_result.value,
            },
        )


# ── Structured SQL Handler ───────────────────────────────────────────

# Hotspot records are ward/zone rows with no coordinates, and /ask receives no
# GPS position, so distance ranking cannot be computed. Stating that plainly is
# the honest answer to "hotspots near me"; guessing a nearest ward is not.
PROXIMITY_UNAVAILABLE_NOTICE = {
    "en": (
        "The proximity ranking is unavailable because location coordinates aren't available. "
        "Here is the available ward-level surveillance data."
    ),
    "mr": (
        "ठिकाणांचे coordinates उपलब्ध नसल्यामुळे अंतरानुसार hotspot क्रमवारी देता येत नाही. "
        "उपलब्ध ward-level survey माहिती खाली दिली आहे."
    ),
    "hi": (
        "Location coordinates उपलब्ध नहीं हैं, इसलिए hotspots को दूरी के अनुसार नहीं दिखाया जा सकता। "
        "उपलब्ध ward-level survey data नीचे दिया गया है।"
    ),
}


# What the user is told when the surveillance database cannot answer. Selected by
# DataOutcome, never by parsing an error message.
STRUCTURED_LIMITATION_NOTICES = {
    DataOutcome.UNSUPPORTED_SCOPE: {
        "en": "Verified surveillance data for that area isn't available; the current dataset covers only Nashik demo wards and zones.",
        "mr": "त्या भागासाठी verified survey data उपलब्ध नाही; सध्याचा dataset फक्त नाशिकच्या demo wards आणि zonesपुरता आहे.",
        "hi": "उस क्षेत्र का verified survey data उपलब्ध नहीं है; मौजूदा dataset केवल नाशिक के demo wards और zones तक सीमित है।",
    },
    DataOutcome.NO_DATA: {
        "en": "No matching surveillance records are available, so I can't provide an official figure.",
        "mr": "जुळणाऱ्या survey records उपलब्ध नाहीत, त्यामुळे अधिकृत आकडा देता येत नाही.",
        "hi": "मिलते-जुलते survey records उपलब्ध नहीं हैं, इसलिए आधिकारिक आंकड़ा नहीं दिया जा सकता।",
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



def _provider_limitation(handler, request, result, total_start, search_q):
    """Shared deterministic limitation handling, before retrieval or inference."""
    from dataclasses import replace
    structured = request.capability is Capability.STRUCTURED_SQL
    route = "structured" if structured else "hybrid"
    outcomes = {
        HotspotState.EMPTY: DataOutcome.NO_DATA,
        HotspotState.UNSUPPORTED_SCOPE: DataOutcome.UNSUPPORTED_SCOPE,
        HotspotState.INVALID_REQUEST: DataOutcome.INVALID_REQUEST,
    }
    if structured and result.state in outcomes:
        limited = handler._data_limited_result(
            request, outcomes[result.state], total_start, search_q, sql=result.sql,
        )
    else:
        lang = request.language if request.language in ("en", "hi", "mr") else "en"
        notices = {
            HotspotState.STALE: {
                "en": "The available hotspot data is out of date. I cannot describe current conditions from it.",
                "hi": "उपलब्ध हॉटस्पॉट डेटा पुराना है। इससे वर्तमान स्थिति नहीं बताई जा सकती।",
                "mr": "उपलब्ध हॉटस्पॉट माहिती जुनी आहे. त्यावरून सध्याची स्थिती सांगता येत नाही.",
            },
            HotspotState.UNAVAILABLE: {
                "en": "The hotspot data provider is unavailable or not configured. Current hotspot information cannot be checked.",
                "hi": "हॉटस्पॉट डेटा सेवा उपलब्ध या कॉन्फ़िगर नहीं है। वर्तमान जानकारी जाँची नहीं जा सकती।",
                "mr": "हॉटस्पॉट माहिती सेवा उपलब्ध नाही किंवा जोडलेली नाही. सध्याची माहिती तपासता येत नाही.",
            },
            HotspotState.AUTH_DENIED: {
                "en": "You are not authorized to access this data.",
                "hi": "आपको इस डेटा तक पहुँचने की अनुमति नहीं है।",
                "mr": "ही माहिती पाहण्याची परवानगी नाही.",
            },
        }
        error = "db_error" if result.state in {HotspotState.ERROR, HotspotState.INVALID_REQUEST} else "provider_" + result.state.value
        outcome = outcomes.get(result.state)
        data_outcome = outcome.value if outcome else ("db_error" if result.state is HotspotState.ERROR else result.state.value)
        response = UnifiedResponse.create_error(
            error_type=error, query=request.raw_query,
            metadata=ResponseMetadata(request_id=request.request_id, route=route,
                language=lang, grounded=False, data_outcome=data_outcome,
                total_ms=round((time.time() - total_start) * 1000, 2)),
        ).to_dict()
        if result.state in notices:
            response["answer"] = notices[result.state][lang]
        elif result.state in outcomes:
            response["answer"] = STRUCTURED_LIMITATION_NOTICES[outcomes[result.state]][lang]
        else:
            from src.multilingual import get_error_answer
            response["answer"] = get_error_answer("db_error", lang)
        limited = CapabilityResult(success=False, capability=request.capability,
            response_payload=response, error_type=error,
            metadata={"data_outcome": data_outcome})
    limited.response_payload["metadata"]["provider_state"] = result.state.value
    return replace(limited, capability=request.capability)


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
        hotspot_provider: Optional[HotspotProvider] = None,
    ) -> None:
        self.structured_engine = structured_engine
        self.hotspot_provider = hotspot_provider if hotspot_provider is not None else SQLiteHotspotProvider(structured_engine)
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
            _ensure_structured_facts,
            _format_structured_answer,
            _label_structured_answer,
            _prepare_structured_data_context,
            get_error_answer,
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

        t0 = time.time()
        with timing_span("sql_provider"):
            provider_result = query_hotspots(
                self.hotspot_provider, HotspotQuery(norm_obj, request.raw_query),
                user=request.user_context,
            )
        db_ms = (time.time() - t0) * 1000
        sql = provider_result.sql
        if provider_result.state is not HotspotState.SUCCESS:
            return _provider_limitation(self, request, provider_result, total_start, search_q)
        raw_data = [record.values for record in provider_result.normalized_records]
        structured_provenance = structured_result_provenance(provider_result.as_structured_result())
        enriched_data = _prepare_structured_data_context(raw_data, norm_obj)
        data_str = json.dumps(enriched_data, indent=2)

        # 4. Build deterministic answer from validated DB records (zero LLM dependency)
        with timing_span("fallback_construction"):
            deterministic_answer = _format_structured_answer(
                enriched_data, norm_obj, request.raw_query, structured_provenance,
            )
        deterministic_answer = deterministic_answer or _label_structured_answer(
            f"Structured Surveillance Query Result:\n{data_str}",
            structured_provenance,
        )

        synthetic = is_synthetic_structured_provenance(structured_provenance)
        if synthetic:
            # Synthetic values and their disclosure are always rendered by
            # deterministic server code. Previously an expensive model answer
            # was generated and then unconditionally discarded here.
            prompt = ""
            llm_result = {"model": "structured_engine", "latency_ms": 0.0,
                          "prompt_tokens": None, "completion_tokens": None}
            llm_response = deterministic_answer
            raw_response = deterministic_answer
        else:
            with timing_span("prompt_construction"):
                prompt, _ = self.prompt_builder.build_structured(request.raw_query, data_str, language=lang)
            llm_result = self.llm.generate(prompt)
            llm_response = (llm_result["response"] if llm_result.get("success")
                            else deterministic_answer or f"Structured Surveillance Query Result:\n{data_str}")
            # Reinjection verifies model prose against authoritative values.
            with timing_span("verification"):
                raw_response = _ensure_structured_facts(
                    llm_response, deterministic_answer, enriched_data, norm_obj,
                    strict_numeric_fidelity=True, structured_provenance=structured_provenance,
                )
        llm_ms = llm_result.get("latency_ms", 0.0)
        verification_result = (
            VerificationResult.DETERMINISTIC_SQL_FALLBACK
            if deterministic_answer
            and raw_response == deterministic_answer
            and (llm_response or "").strip() != deterministic_answer.strip()
            else VerificationResult.VERIFIED
        )
        if verification_result is VerificationResult.DETERMINISTIC_SQL_FALLBACK and not synthetic:
            from src.request_timing import current as current_timing
            trace = current_timing()
            if trace is not None:
                trace.verifier_rejections += 1

        prompt_tokens = llm_result.get("prompt_tokens")
        completion_tokens = llm_result.get("completion_tokens")
        total_tokens = (prompt_tokens + completion_tokens) if (prompt_tokens is not None and completion_tokens is not None) else None
        cost_usd = self.cost_tracker.calculate_cost(
            llm_result.get("model", "structured_engine"), prompt_tokens, completion_tokens,
            provider=llm_result.get("provider"),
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
                verification_result=verification_result.value,
                generation_attempts=0 if synthetic else 1,
                data_provenance=structured_provenance["origin"],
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
                source_id=provider_result.source_id,
                summary=f"SQL query: {sql}" if sql else f"Provider data: {provider_result.source_id}",
                record_count=len(raw_data),
                source_kind=SourceType(structured_provenance["source_type"]),
                verification_status=VerificationStatus(structured_provenance["trust"]),
            ),
        )
        if llm_result.get("success") and raw_response != deterministic_answer:
            evidence_items += (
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
                "verification_result": verification_result.value,
                "structured_provenance": structured_provenance,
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
        verification_result: VerificationResult = VerificationResult.VERIFIED,
    ) -> Optional[CapabilityResult]:
        """Generate an ungrounded educational answer after RAG is exhausted."""
        from src.evidence import Evidence
        from src.main import write_log

        total_start = request.metadata.get("start_time", time.time())
        with timing_span("prompt_construction"):
            prompt, _ = self.prompt_builder.build_general(
                request.raw_query, language=request.language
            )
        llm_result = self.llm.generate(prompt)
        if not llm_result.get("success") or not llm_result.get("response"):
            return None

        answer = llm_result["response"].strip()
        from src.capability_routing import contains_fabricated_local_facts
        from src.localized_answers import language_instruction, language_problem

        generation_attempts = 1
        retry_reason = language_problem(answer, request.language, request.raw_query)
        if retry_reason and request.language in ("mr", "hi") and _form_retry_has_budget(total_start, llm_result):
            retry = self.llm.generate(prompt + "\n" + language_instruction(request.language))
            generation_attempts = 2
            if retry.get("success") and retry.get("response"):
                candidate = retry["response"].strip()
                if not language_problem(candidate, request.language, request.raw_query):
                    answer, llm_result = candidate, retry

        # The prompt forbids local/official claims; this deterministic backstop
        # prevents a model-only answer from leaking through if the model ignores it.
        if contains_fabricated_local_facts(answer) or language_problem(answer, request.language, request.raw_query):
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
            llm_result.get("model", "unknown"), prompt_tokens, completion_tokens,
            provider=llm_result.get("provider"),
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
                verification_result=verification_result.value,
                generation_attempts=generation_attempts,
                retry_reason=retry_reason if generation_attempts == 2 else None,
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
                "verification_result": verification_result.value,
            },
        )

    @staticmethod
    def _insufficient_evidence_result(
        request: CapabilityRequest,
        retrieval_ms: float,
        rerank_ms: float,
        top_rrf_score: Optional[float],
        top_rerank_score: Optional[float],
        verification_result: Optional[VerificationResult] = None,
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
                verification_result=(verification_result.value if verification_result else None),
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
                **({"verification_result": verification_result.value} if verification_result else {}),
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
        from src.application_help import (APPLICATION_HELP_DOMAIN, PUBLIC_HEALTH_DOMAIN,
                                          classify_application_help, document_domain,
                                          help_retrieval_query)
        help_topic = classify_application_help(request.raw_query)
        corpus_domain = APPLICATION_HELP_DOMAIN if help_topic else PUBLIC_HEALTH_DOMAIN
        retrieval_text = help_retrieval_query(help_topic) if help_topic else retrieval_query(search_q)
        domain_filter = {"corpus_domain": APPLICATION_HELP_DOMAIN} if help_topic else {}

        # 1. Authorization-aware Hybrid Retrieval (Dense + BM25 + RRF)
        retrieval_start = time.time()
        try:
            if _retrieval_diagnostics is None:
                hybrid_results = self.hybrid_retriever.search(
                    query=retrieval_text,
                    top_k=15,
                    fetch_k=20,
                    user_context=effective_user,
                    **domain_filter,
                )
            else:
                hybrid_results = self.hybrid_retriever.search(
                    query=retrieval_text,
                    top_k=15,
                    fetch_k=20,
                    diagnostics=_retrieval_diagnostics,
                    user_context=effective_user,
                    **domain_filter,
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
                query=retrieval_text,
                candidate_docs=candidate_docs,
                top_k=5,
            )
        else:
            reranked_docs_scores, rerank_ms = self.reranker.rerank(
                query=retrieval_text,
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
            retrieved_docs=reranked_docs, window_size=1,
            user_context=effective_user, corpus_domain=corpus_domain,
        )

        # 4. Mandatory Re-apply Authorization Filter (Task 3.1 invariant)
        expanded_docs = filter_authorized_documents(effective_user, expanded_docs)
        expanded_docs = [doc for doc in expanded_docs
                         if document_domain(doc.metadata) == corpus_domain]

        # Retrieval always happens first.  Only an empty authorized context may
        # use model knowledge, and only through the independent deterministic
        # safety gate. Protected/local/structured questions remain grounded.
        if not expanded_docs:
            from src.capability_routing import can_general_fallback

            if not help_topic and can_general_fallback(search_q):
                fallback = self._general_fallback(
                    request, retrieval_ms, rerank_ms, top_rrf_score, top_rerank_score
                )
                if fallback is not None:
                    return fallback
            return self._insufficient_evidence_result(
                request, retrieval_ms, rerank_ms, top_rrf_score, top_rerank_score
            )

        # 5. Build Prompt
        with timing_span("prompt_construction"):
            prompt, _ = self.prompt_builder.build(
                question=request.raw_query, chunks=expanded_docs, language=lang
            )

        # 6. LLM Generation
        llm_result = generate_public(self.llm, prompt, request, expanded_docs)
        llm_ms = llm_result.get("latency_ms", 0.0)
        generation_attempts = 1
        retry_reason = None
        localized_recovery = None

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
        from src.localized_answers import (
            bounded_rag_answer, language_instruction, language_problem, prevention_facts,
            prevention_problem, application_help_answer, water_context_answer,
        )
        from src.answer_verification import verify_grounded_answer
        with timing_span("fallback_construction"):
            facts = prevention_facts(request.raw_query, expanded_docs, lang)
            water_answer = water_context_answer(request.raw_query, expanded_docs, lang)
            bounded_answer = water_answer or bounded_rag_answer(request.raw_query, expanded_docs, lang)
            help_answer = application_help_answer(request.raw_query, expanded_docs, lang) if help_topic else None
        nmc_excerpt_only = (
            bool(re.search(r"\bnmc\b|महानगरपालिका", request.raw_query, re.I))
            and bool(re.search(r"सल्ला|advice|सलाह", request.raw_query, re.I))
            and not facts and bool(bounded_answer)
        )
        factual_ok = llm_result.get("success") and verify_grounded_answer(raw_response, expanded_docs)
        form_issue = (language_problem(raw_response, lang, request.raw_query)
                      or prevention_problem(raw_response, facts)) if factual_ok else None
        if water_answer and not (
                re.search(r"\bwater\b", raw_response, re.I)
                and re.search(r"\b(?:eggs?|larvae|breeding|breed)\b", raw_response, re.I)):
            form_issue = "off_topic_water_answer"
        if factual_ok and lang in ("mr", "hi") and not re.search(r"\[Chunk\s+\d+\]", raw_response, re.I):
            form_issue = form_issue or "missing_evidence_citation"
        if (form_issue and lang in ("mr", "hi") and not nmc_excerpt_only and not help_answer
                and _form_retry_has_budget(total_start, llm_result)
                and not (form_issue == "missing_evidence_citation" and bounded_answer)):
            retry_reason = form_issue
            retry_prompt = prompt + "\n" + language_instruction(lang) + "\nRevise only the wording. Keep the same evidence, citations and facts; add no claims."
            retry = self.llm.generate(retry_prompt)
            generation_attempts = 2
            if retry.get("success") and retry.get("response"):
                candidate = retry["response"].strip()
                if (verify_grounded_answer(candidate, expanded_docs)
                        and not language_problem(candidate, lang, request.raw_query)
                        and not prevention_problem(candidate, facts)
                        and re.search(r"\[Chunk\s+\d+\]", candidate, re.I)):
                    raw_response, llm_result = candidate, retry
                    factual_ok = True
                    form_issue = None

        # A malformed or unsupported multilingual answer may be replaced only
        # by short statements whose positive meaning is in authorized chunks.
        # This never promotes rejected model claims into source facts.
        if help_answer:
            raw_response = help_answer
            localized_recovery = "authorized_application_help"
            factual_ok = True
            form_issue = None
        if bounded_answer and (nmc_excerpt_only or not factual_ok or form_issue
                or self._is_insufficient_answer(raw_response, lang)):
            raw_response = bounded_answer
            localized_recovery = "authorized_excerpt_limit" if nmc_excerpt_only else "authorized_bounded_facts"
            factual_ok = True
            form_issue = None

        if self._is_insufficient_answer(raw_response, lang):
            from src.capability_routing import can_general_fallback

            if (not help_topic and can_general_fallback(search_q) and generation_attempts == 1
                    and _form_retry_has_budget(total_start, llm_result)):
                fallback = self._general_fallback(
                    request, retrieval_ms, rerank_ms, top_rrf_score, top_rerank_score
                )
                if fallback is not None:
                    return fallback
            return self._insufficient_evidence_result(
                request, retrieval_ms, rerank_ms, top_rrf_score, top_rerank_score
            )

        # Verify only against the already-authorized, post-filter context. No
        # rejected chunk is available to this check.
        from src.capability_routing import can_general_fallback

        deterministic = bool(localized_recovery) or not llm_result.get("success")
        if (not verify_grounded_answer(raw_response, expanded_docs, deterministic=deterministic)
                or language_problem(raw_response, lang, request.raw_query)
                or prevention_problem(raw_response, facts)
                or (lang in ("mr", "hi") and not re.search(r"\[Chunk\s+\d+\]", raw_response, re.I))):
            if lang in ("mr", "hi"):
                return self._insufficient_evidence_result(
                    request, retrieval_ms, rerank_ms, top_rrf_score, top_rerank_score,
                    verification_result=VerificationResult.REJECTED_GROUNDING,
                )
            return self._insufficient_evidence_result(
                request,
                retrieval_ms,
                rerank_ms,
                top_rrf_score,
                top_rerank_score,
                verification_result=VerificationResult.REJECTED_GROUNDING,
            )

        prompt_tokens = llm_result.get("prompt_tokens")
        completion_tokens = llm_result.get("completion_tokens")
        total_tokens = (prompt_tokens + completion_tokens) if (prompt_tokens is not None and completion_tokens is not None) else None
        cost_usd = self.cost_tracker.calculate_cost(
            llm_result.get("model", "unknown"), prompt_tokens, completion_tokens,
            provider=llm_result.get("provider"),
        )

        from src.answer_verification import cited_documents
        expanded_docs = cited_documents(raw_response, expanded_docs)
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
            verification_result=VerificationResult.VERIFIED.value,
            generation_attempts=generation_attempts,
            retry_reason=retry_reason,
            localized_recovery=localized_recovery,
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

        evidence_items = tuple(doc_evidence)
        if not deterministic:
            evidence_items += (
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
                "verification_result": VerificationResult.VERIFIED.value,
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
        hotspot_provider: Optional[HotspotProvider] = None,
    ) -> None:
        self.structured_engine = structured_engine
        self.hotspot_provider = hotspot_provider if hotspot_provider is not None else SQLiteHotspotProvider(structured_engine)
        self.hybrid_retriever = hybrid_retriever
        self.reranker = reranker
        self.parent_child = parent_child
        self.prompt_builder = prompt_builder
        self.llm = llm
        self.cost_tracker = cost_tracker

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        from src.main import (
            _ensure_structured_facts,
            _format_structured_answer,
            _label_structured_answer,
            _hybrid_rag_clause,
            _prepare_structured_data_context,
            _union_candidates,
            append_structured_source,
            get_error_answer,
            stage_entry,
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

        t0 = time.time()
        with timing_span("sql_provider"):
            provider_result = query_hotspots(
                self.hotspot_provider, HotspotQuery(norm_obj, request.raw_query),
                user=effective_user,
            )
        db_ms = (time.time() - t0) * 1000
        sql = provider_result.sql
        if provider_result.state is not HotspotState.SUCCESS:
            return _provider_limitation(self, request, provider_result, total_start, search_q)

        # 2. Retrieval Pass 1 (Full query)
        retrieval_start = time.time()
        try:
            if _retrieval_diagnostics is None:
                hybrid_results = self.hybrid_retriever.search(
                    query=retrieval_query(search_q),
                    top_k=15,
                    fetch_k=20,
                    user_context=effective_user,
                )
            else:
                hybrid_results = self.hybrid_retriever.search(
                    query=retrieval_query(search_q),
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
                query=retrieval_query(search_q),
                candidate_docs=candidate_docs,
                top_k=5,
            )
        else:
            reranked_docs_scores, rerank_ms = self.reranker.rerank(
                query=retrieval_query(search_q),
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
        from src.application_help import PUBLIC_HEALTH_DOMAIN, document_domain
        expanded_docs = self.parent_child.expand_context(
            retrieved_docs=reranked_docs, window_size=1,
            user_context=effective_user, corpus_domain=PUBLIC_HEALTH_DOMAIN,
        )
        expanded_docs = filter_authorized_documents(effective_user, expanded_docs)
        expanded_docs = [doc for doc in expanded_docs
                         if document_domain(doc.metadata) == PUBLIC_HEALTH_DOMAIN]

        # Authorized provider records are the only source of structured facts.
        raw_data = [record.values for record in provider_result.normalized_records]
        structured_provenance = structured_result_provenance(provider_result.as_structured_result())
        enriched_data = _prepare_structured_data_context(raw_data, norm_obj)
        data_str = json.dumps(enriched_data, indent=2)

        with timing_span("fallback_construction"):
            deterministic_db_answer = _format_structured_answer(
                enriched_data, norm_obj, request.raw_query, structured_provenance,
            )
        deterministic_db_answer = deterministic_db_answer or _label_structured_answer(
            f"Structured Surveillance Query Result:\n{data_str}",
            structured_provenance,
        )
        database_facts = deterministic_db_answer or data_str
        with timing_span("prompt_construction"):
            prompt, _ = self.prompt_builder.build_hybrid(
                request.raw_query, database_facts, expanded_docs, language=lang,
            )

        # 6. LLM Synthesis
        llm_result = self.llm.generate(prompt)
        llm_ms = llm_result.get("latency_ms", 0.0)
        verification_result = VerificationResult.VERIFIED

        if llm_result.get("success"):
            generated_response = llm_result["response"]
            raw_response = generated_response
            if deterministic_db_answer:
                with timing_span("verification"):
                    raw_response = _ensure_structured_facts(
                        raw_response, deterministic_db_answer, enriched_data,
                        norm_obj, structured_provenance=structured_provenance,
                    )
                if raw_response == deterministic_db_answer and generated_response.strip() != deterministic_db_answer.strip():
                    verification_result = VerificationResult.DETERMINISTIC_SQL_FALLBACK
        else:
            # A model outage must not leak raw English chunks as a purported
            # answer. The verified provider facts still stand on their own.
            raw_response = deterministic_db_answer
            verification_result = VerificationResult.DETERMINISTIC_SQL_FALLBACK

        # Verify the guidance only against the authorized post-filter documents.
        # A failed guidance check drops only the guidance; deterministic DB facts
        # remain available with their actual (synthetic or authoritative) provenance.
        if deterministic_db_answer:
            from src.answer_verification import (
                guidance_only_text,
                structured_only_text,
                verify_grounded_answer,
            )

            verification_source = raw_response
            if (
                llm_result.get("success")
                and is_synthetic_structured_provenance(structured_provenance)
            ):
                # The model cannot author the synthetic SQL block, but grounded
                # guidance remains useful even when it omitted or rewrote that
                # block. Split guidance from the original generation, verify it,
                # then append it to the canonical server-authored facts below.
                verification_source = generated_response

            structured_prose = structured_only_text(
                verification_source, deterministic_db_answer, enriched_data
            )
            checked_structured = _ensure_structured_facts(
                structured_prose,
                deterministic_db_answer,
                enriched_data,
                norm_obj,
                strict_numeric_fidelity=True,
                structured_provenance=structured_provenance,
            )
            if checked_structured == deterministic_db_answer and structured_prose.strip() != deterministic_db_answer.strip():
                raw_response = deterministic_db_answer
                verification_result = VerificationResult.DETERMINISTIC_SQL_FALLBACK

            guidance = guidance_only_text(
                verification_source, deterministic_db_answer, enriched_data
            )
            if not verify_grounded_answer(
                guidance, expanded_docs, require_lexical_support=True
            ):
                raw_response = deterministic_db_answer
                verification_result = VerificationResult.REJECTED_GROUNDING
            elif (
                is_synthetic_structured_provenance(structured_provenance)
            ):
                # Reassemble outside the model: the SQL section is always the
                # canonical deterministic block, while only verified RAG guidance
                # may follow it.
                raw_response = deterministic_db_answer
                if guidance.strip():
                    raw_response = f"{deterministic_db_answer}\n\n{guidance.strip()}"

        model_guidance = bool(llm_result.get("success") and raw_response != deterministic_db_answer)
        if lang in ("mr", "hi") and deterministic_db_answer:
            from src.localized_answers import language_problem, prevention_facts, prevention_problem, render_prevention_facts
            from src.answer_verification import guidance_only_text, verify_grounded_answer
            guidance = guidance_only_text(raw_response, deterministic_db_answer, enriched_data)
            facts = prevention_facts(request.raw_query, expanded_docs, lang)
            if (not guidance or language_problem(guidance, lang, request.raw_query)
                    or prevention_problem(guidance, facts)
                    or not re.search(r"\[Chunk\s+\d+\]", guidance, re.I)):
                raw_response = deterministic_db_answer
                model_guidance = False
                if facts:
                    supported = render_prevention_facts(facts)
                    if verify_grounded_answer(supported, expanded_docs):
                        raw_response = f"{deterministic_db_answer}\n\n{supported}"

        prompt_tokens = llm_result.get("prompt_tokens")
        completion_tokens = llm_result.get("completion_tokens")
        total_tokens = (prompt_tokens + completion_tokens) if (prompt_tokens is not None and completion_tokens is not None) else None
        cost_usd = self.cost_tracker.calculate_cost(
            llm_result.get("model", "unknown"), prompt_tokens, completion_tokens,
            provider=llm_result.get("provider"),
        )

        from src.answer_verification import cited_documents
        expanded_docs = cited_documents(raw_response, expanded_docs)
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

        source_label = provider_result.source_label or provider_result.source_id
        sources.append(SourceEntry(document=source_label))
        if _retrieval_diagnostics is not None:
            append_structured_source(_retrieval_diagnostics, source_label)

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
            verification_result=verification_result.value,
            data_provenance=structured_provenance["origin"],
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
                source_id=provider_result.source_id,
                summary=f"SQL query: {sql}" if sql else f"Provider data: {provider_result.source_id}",
                record_count=len(raw_data),
                source_kind=SourceType(structured_provenance["source_type"]),
                verification_status=VerificationStatus(structured_provenance["trust"]),
            ),
        )
        if model_guidance:
            evidence_items += (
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
            metadata={
                "db_ms": db_ms,
                "num_chunks": len(expanded_docs),
                "verification_result": verification_result.value,
                "structured_provenance": structured_provenance,
            },
        )
