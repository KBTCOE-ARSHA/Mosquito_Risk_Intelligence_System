"""
Capability Handlers (Phase 8C / Task 5)
Mosquito RAG Nashik

Concrete domain handlers encapsulating RAG, Structured SQL, Hybrid, and System Info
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
from src.capability_contracts import CapabilityHandler, CapabilityRequest, CapabilityResult
from src.capability_registry import Capability
from src.hybrid_retriever import RetrievalUnavailableError
from src.response_schema import ResponseMetadata, SourceEntry, UnifiedResponse

logger = logging.getLogger(__name__)


# ── System Info Handler ───────────────────────────────────────────────

class SystemInfoHandler(CapabilityHandler):
    """
    Deterministic fast-path handler for system greetings, identity, and capabilities questions.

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


# ── Structured SQL Handler ───────────────────────────────────────────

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

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        from src.main import (
            StructuredIntentError,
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

        # 1. Map intent to parameterized SQL
        try:
            sql, params = map_sql_intent(norm_obj)
        except StructuredIntentError as mapping_error:
            response = UnifiedResponse.create_error(
                error_type="db_error",
                query=request.raw_query,
                metadata=ResponseMetadata(
                    request_id=req_id,
                    route="structured",
                    total_ms=round((time.time() - total_start) * 1000, 2),
                    language=lang,
                ),
            )
            formatted = response.to_dict()
            formatted["answer"] = get_error_answer("db_error", lang)
            write_log({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "request_id": req_id,
                "question": request.raw_query,
                "route": "structured",
                "semantic_validation_error": str(mapping_error),
                "final_response": formatted,
            })
            return CapabilityResult(
                success=False,
                capability=Capability.STRUCTURED_SQL,
                response_payload=formatted,
                error_type="db_error",
                metadata={"validation_error": str(mapping_error)},
            )

        # 2. Semantic SQL validation
        is_semantically_valid, validation_error = validate_sql_intent(norm_obj, sql, params)
        if not is_semantically_valid:
            response = UnifiedResponse.create_error(
                error_type="db_error",
                query=request.raw_query,
                metadata=ResponseMetadata(
                    request_id=req_id,
                    route="structured",
                    total_ms=round((time.time() - total_start) * 1000, 2),
                    sql_query=sql,
                    language=lang,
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
                "semantic_validation_error": validation_error,
                "final_response": formatted,
            })
            return CapabilityResult(
                success=False,
                capability=Capability.STRUCTURED_SQL,
                response_payload=formatted,
                error_type="db_error",
                metadata={"validation_error": validation_error},
            )

        # 3. Execute parameterized SQL query
        t0 = time.time()
        sql_res = self.structured_engine.execute_structured_query(sql, params)
        db_ms = (time.time() - t0) * 1000

        raw_data = sql_res.get("data", [])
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
            ),
            query=request.raw_query,
        )
        formatted = response.to_dict()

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
            metadata={"sql": sql, "db_ms": db_ms},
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
            metadata={"num_chunks": len(expanded_docs)},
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
