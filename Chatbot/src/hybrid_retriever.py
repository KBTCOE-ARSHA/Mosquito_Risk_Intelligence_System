"""
Hybrid Retrieval System (BM25 + Dense Vector Search + RRF) (Priority 3)
For Mosquito RAG Nashik (Phase 1.5 Audit)

Fuses rank-bm25 keyword search with ChromaDB dense vector search using
Reciprocal Rank Fusion (RRF):
    RRF_Score(d) = 1 / (60 + r_dense(d)) + 1 / (60 + r_bm25(d))

Solves technical acronym and keyword mismatch issues:
BI, HI, CI, IRS, BTI, WHO, NCVBDC, ICMR, Temephos, Abate.

Phase 8B: Authorization-aware retrieval — when a ``UserContext`` is supplied,
the fused result set is filtered through ``access_policy.filter_authorized_documents``
*before* being returned.  Unauthorized documents never reach the reranker or LLM.
"""

import logging
import os
import sys
import re
from time import perf_counter
from typing import List, Optional, Tuple, Dict, Any
from pathlib import Path
import numpy as np

from rank_bm25 import BM25Okapi
from langchain_core.documents import Document

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.vectorstore import get_vectorstore
from src.application_help import APPLICATION_HELP_DOMAIN, PUBLIC_HEALTH_DOMAIN, document_domain
from src.retrieval_diagnostics import stage_entry
from src.request_timing import current as current_timing


logger = logging.getLogger(__name__)


class RetrievalUnavailableError(RuntimeError):
    """Raised when neither dense retrieval nor a grounded BM25 fallback is usable."""


class RetrievalAuthorizationContextError(RuntimeError):
    """Raised when retrieval is attempted without an explicit authorization context.

    Deliberately NOT a ``RetrievalUnavailableError``: a missing context is a
    programming error at a security boundary and must never be swallowed as a
    transient retrieval outage.
    """


class _OfflineEvaluationContext:
    """Explicit marker for offline tooling that runs outside any user request."""

    def __repr__(self) -> str:
        return "UNFILTERED_OFFLINE_EVALUATION"


# The ONLY way to retrieve without document authorization. It exists for offline
# evaluation/audit scripts and retrieval-mechanics tests that have no caller
# identity. It is explicit and greppable by design: request paths must pass a
# real ``UserContext`` (``ANONYMOUS_USER`` for public callers). ``None`` is
# never treated as either anonymous or unfiltered.
UNFILTERED_OFFLINE_EVALUATION = _OfflineEvaluationContext()

_MISSING_CONTEXT_MESSAGE = "Retrieval requires an explicit authorization context."


def tokenize(text: str) -> List[str]:
    """Tokenizes text for BM25 keyword matching."""
    text_clean = re.sub(r'[^\w\s]', ' ', text.lower())
    return [t for t in text_clean.split() if t]


class HybridRetriever:
    def __init__(self, vectorstore=None, rrf_k: int = 60):
        self.vectorstore = vectorstore or get_vectorstore()
        self.rrf_k = rrf_k
        self.documents: List[Document] = []
        self.bm25 = None
        self._build_bm25_index()

    def _build_bm25_index(self):
        """Loads all documents from vector store to construct BM25 index."""
        try:
            all_docs = self.vectorstore.list_all_documents()
        except Exception as exc:
            logger.error("Unable to load documents for retrieval (%s)", type(exc).__name__)
            raise RetrievalUnavailableError("Vector documents are unavailable.") from exc

        self.documents = []
        tokenized_corpus = []

        for doc in all_docs:
            self.documents.append(doc)
            tokenized_corpus.append(tokenize(doc.page_content))

        # A mixed/legacy index may still contain governed health chunks without
        # corpus_domain. Keep its historical dense query until reingestion has
        # tagged every health chunk; newly built indexes can filter before top-K.
        self._health_dense_filterable = all(
            document_domain(doc.metadata) != PUBLIC_HEALTH_DOMAIN or
            (doc.metadata or {}).get("corpus_domain") == PUBLIC_HEALTH_DOMAIN
            for doc in self.documents
        )

        if tokenized_corpus:
            self.bm25 = BM25Okapi(tokenized_corpus)
            print(f"BM25 Index constructed successfully over {len(self.documents)} documents.")
        else:
            print("Warning: No documents found to construct BM25 index.")

    def search(
        self,
        query: str,
        top_k: int = 5,
        fetch_k: int = 20,
        diagnostics: Dict[str, Any] | None = None,
        user_context: Optional[object] = None,
        corpus_domain: str = PUBLIC_HEALTH_DOMAIN,
    ) -> List[Tuple[Document, float]]:
        """
        Executes dense vector search and sparse BM25 search, then fuses rankings via RRF.
        Returns list of (Document, rrf_score).

        When *user_context* (a ``UserContext`` instance) is provided, the fused
        result set is filtered through the corpus access policy before being
        returned.  Unauthorized documents are removed before they can reach the
        reranker or LLM.  This is the primary authorization enforcement point
        for hybrid retrieval.

        Task 10A: ``user_context=None`` (including omitting it) fails closed with
        ``RetrievalAuthorizationContextError`` before any retrieval work runs.
        Offline tooling that genuinely has no caller must pass
        ``UNFILTERED_OFFLINE_EVALUATION`` explicitly.
        """
        if user_context is None:
            raise RetrievalAuthorizationContextError(_MISSING_CONTEXT_MESSAGE)

        # 1. Dense Vector Search. A transient Pinecone failure must not discard
        # a locally constructed BM25 index, but fallback results need a lexical
        # match so an outage cannot turn into an unrelated answer.
        dense_failed = False
        dense_started = perf_counter()
        try:
            # Filter before top-k for explicit-domain indexes. An older index
            # containing untagged health chunks keeps the legacy dense query;
            # BM25 and the post-query filter still enforce its corpus boundary.
            filterable = (corpus_domain == APPLICATION_HELP_DOMAIN or
                          (corpus_domain == PUBLIC_HEALTH_DOMAIN and
                           self._health_dense_filterable))
            dense_kwargs = {"corpus_domain": corpus_domain} if filterable else {}
            dense_results = self.vectorstore.similarity_search_with_score(
                query, k=fetch_k, **dense_kwargs
            )
            dense_results = [(doc, score) for doc, score in dense_results
                             if document_domain(doc.metadata) == corpus_domain]
        except Exception as exc:
            logger.warning("Dense vector retrieval failed; trying BM25 (%s)", type(exc).__name__)
            dense_results = []
            dense_failed = True
        finally:
            trace = current_timing()
            if trace is not None:
                trace.add("dense_retrieval", (perf_counter() - dense_started) * 1000)

        if diagnostics is not None:
            diagnostics.clear()
            diagnostics.update({
                "schema_version": 1,
                "identity": "source + existing chunk_id (content digest fallback)",
                "dense_score_type": "cosine_distance",
                "dense_available": not dense_failed,
                "dense": [
                    stage_entry(doc, rank, score=dist_score)
                    for rank, (doc, dist_score) in enumerate(dense_results, 1)
                ],
                "bm25": [],
                "rrf": [],
                "reranker": [],
                "final": [],
                "post_retrieval_sources": [],
            })
        
        # 2. Sparse BM25 Search
        bm25_started = perf_counter()
        q_tokens = tokenize(query)
        bm25_scores = None
        if self.bm25 and q_tokens:
            bm25_scores = np.asarray(self.bm25.get_scores(q_tokens))
            eligible_indices = np.array([
                i for i, doc in enumerate(self.documents)
                if document_domain(doc.metadata) == corpus_domain
            ], dtype=np.intp)
            if dense_failed:
                # BM25Okapi scores can be negative in small corpora even for
                # matching documents. Use direct token membership to identify
                # documents that have grounded lexical overlap with the query.
                q_token_set = set(q_tokens)
                matched_indices = np.array([
                    i for i in eligible_indices
                    if q_token_set & set(tokenize(self.documents[i].page_content))
                ], dtype=np.intp)
                if matched_indices.size > 0:
                    bm25_top_indices = matched_indices[
                        np.argsort(bm25_scores[matched_indices])[::-1]
                    ][:fetch_k]
                else:
                    bm25_top_indices = np.array([], dtype=np.intp)
            else:
                bm25_top_indices = eligible_indices[
                    np.argsort(bm25_scores[eligible_indices])[::-1]
                ][:fetch_k]
        else:
            bm25_top_indices = []
        trace = current_timing()
        if trace is not None:
            trace.add("bm25", (perf_counter() - bm25_started) * 1000)

        if diagnostics is not None and bm25_scores is not None:
            diagnostics["bm25"] = [
                stage_entry(self.documents[idx], rank, score=bm25_scores[idx])
                for rank, idx in enumerate(bm25_top_indices, 1)
            ]

        if dense_failed and len(bm25_top_indices) == 0:
            raise RetrievalUnavailableError(
                "Dense retrieval failed and BM25 found no grounded fallback."
            )

        # Map document contents/ids to ranks
        doc_ranks: Dict[str, Dict[str, int]] = {}

        # Record dense ranks
        for rank, (doc, dist_score) in enumerate(dense_results, 1):
            key = doc.page_content.strip()
            if key not in doc_ranks:
                doc_ranks[key] = {"doc": doc, "dense_rank": rank, "bm25_rank": 9999, "dense_dist": dist_score}
            else:
                doc_ranks[key]["dense_rank"] = min(doc_ranks[key]["dense_rank"], rank)

        # Record BM25 ranks
        for rank, idx in enumerate(bm25_top_indices, 1):
            doc = self.documents[idx]
            key = doc.page_content.strip()
            if key not in doc_ranks:
                doc_ranks[key] = {"doc": doc, "dense_rank": 9999, "bm25_rank": rank, "dense_dist": 1.0}
            else:
                doc_ranks[key]["bm25_rank"] = min(doc_ranks[key]["bm25_rank"], rank)

        # Compute RRF score
        fused_results = []
        for key, entry in doc_ranks.items():
            dense_r = entry["dense_rank"]
            bm25_r = entry["bm25_rank"]
            rrf_score = (1.0 / (self.rrf_k + dense_r)) + (1.0 / (self.rrf_k + bm25_r))
            fused_results.append((entry["doc"], rrf_score, entry["dense_dist"]))

        # Sort by highest RRF score
        fused_results.sort(key=lambda x: x[1], reverse=True)
        if diagnostics is not None:
            diagnostics["rrf"] = [
                stage_entry(doc, rank, score=rrf_score)
                for rank, (doc, rrf_score, _) in enumerate(fused_results[:top_k], 1)
            ]

        # ── Phase 8B: Authorization filtering ──────────────────────────
        # Remove unauthorized documents from the fused result set.  This is the
        # primary security enforcement point: unauthorized content never reaches
        # the reranker or LLM.  ``None`` was already rejected above, so the only
        # unfiltered path is the explicit offline-evaluation marker.
        if user_context is not UNFILTERED_OFFLINE_EVALUATION:
            from src.access_policy import filter_authorized_documents
            pre_filter_count = len(fused_results)
            authorized_docs = filter_authorized_documents(
                user_context, [doc for doc, _, _ in fused_results]
            )
            authorized_contents = {doc.page_content.strip() for doc in authorized_docs}
            fused_results = [
                (doc, score, dist)
                for doc, score, dist in fused_results
                if doc.page_content.strip() in authorized_contents
            ]
            filtered_count = pre_filter_count - len(fused_results)
            if filtered_count > 0:
                logger.info(
                    "Authorization filter: %d/%d documents removed for user=%s role=%s",
                    filtered_count,
                    pre_filter_count,
                    getattr(user_context, "user_id", "unknown"),
                    getattr(getattr(user_context, "role", None), "value", "unknown"),
                )

        return fused_results[:top_k]
