"""
Cross-Encoder Reranking Module (Priority 4)
For Mosquito RAG Nashik (Phase 1.5 Audit)

Reranks top-15 candidate chunks using 'cross-encoder/ms-marco-MiniLM-L-6-v2'
to produce high-precision top-5 results. Measures latency impact in milliseconds.
"""

import time
import sys
from threading import Lock
from typing import Any, List, Tuple
from pathlib import Path
from langchain_core.documents import Document

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.retrieval_diagnostics import stage_entry

# Each predict() already uses every CPU core; overlapping calls from the request
# threadpool oversubscribe them. Measured on 10 concurrent reranks (12 cores):
# unlocked p50 5.5 s / wall 7.3 s, serialized p50 3.2 s / wall 5.2 s.
# ponytail: one rerank at a time per process; batch queued requests if concurrency grows.
_PREDICT_LOCK = Lock()


class CrossEncoderReranker:
    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
        from sentence_transformers import CrossEncoder
        print(f"Loading Cross-Encoder model '{model_name}' on CPU...")
        start_time = time.time()
        try:
            self.model = CrossEncoder(
                model_name,
                max_length=512,
                device='cpu',
                local_files_only=True,
            )
        except Exception:
            self.model = CrossEncoder(model_name, max_length=512, device='cpu')
        load_time = (time.time() - start_time) * 1000
        print(f"Cross-Encoder loaded successfully in {load_time:.2f} ms.")

    def rerank(
        self,
        query: str,
        candidate_docs: List[Document],
        top_k: int = 5,
        diagnostics: dict[str, Any] | None = None,
    ) -> Tuple[List[Tuple[Document, float]], float]:
        """
        Reranks a list of candidate documents against the query.
        Returns ((Document, score), latency_ms).
        """
        if not candidate_docs:
            return [], 0.0

        start_time = time.time()
        pairs = [[query, doc.page_content] for doc in candidate_docs]
        with _PREDICT_LOCK:
            scores = self.model.predict(pairs)
        latency_ms = (time.time() - start_time) * 1000  # includes the wait for the lock
        from src.request_timing import current as current_timing
        trace = current_timing()
        if trace is not None:
            trace.add("reranking", latency_ms)

        doc_score_pairs = list(zip(candidate_docs, scores))
        doc_score_pairs.sort(key=lambda x: x[1], reverse=True)

        if diagnostics is not None:
            diagnostics["reranker"] = [
                stage_entry(doc, rank, score=score)
                for rank, (doc, score) in enumerate(doc_score_pairs, 1)
            ]

        return doc_score_pairs[:top_k], latency_ms
