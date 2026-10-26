"""Focused contracts for opt-in retrieval-stage diagnostics."""

import pytest

from langchain_core.documents import Document

from src.hybrid_retriever import HybridRetriever, UNFILTERED_OFFLINE_EVALUATION
from src.reranker import CrossEncoderReranker
from src.retrieval_diagnostics import append_structured_source, document_identity


def _documents():
    return [
        Document(page_content="temephos container treatment", metadata={"source": "guidance.txt", "doc_name": "guidance.txt", "chunk_id": 10, "page": 1}),
        Document(page_content="outbreak response SOP", metadata={"source": "sop.txt", "doc_name": "sop.txt", "chunk_id": 11, "page": 1}),
        Document(page_content="mosquito larvae habitat", metadata={"source": "vector.txt", "doc_name": "vector.txt", "chunk_id": 12, "page": 1}),
    ]


class _VectorStore:
    def __init__(self, documents):
        self.documents = documents

    def list_all_documents(self):
        return self.documents

    def similarity_search_with_score(self, query, k):
        # A deliberately different order than BM25 makes stage boundaries visible.
        return [(self.documents[1], 0.2), (self.documents[0], 0.3), (self.documents[2], 0.4)][:k]


class _Scores:
    def predict(self, pairs):
        assert len(pairs) == 3
        return [0.2, 0.9, 0.4]


def _retriever():
    return HybridRetriever(vectorstore=_VectorStore(_documents()))


def _ids(results):
    return [document_identity(item[0]) for item in results]


def _reranker():
    reranker = CrossEncoderReranker.__new__(CrossEncoderReranker)
    reranker.model = _Scores()
    return reranker


def test_concurrent_reranks_never_overlap_on_the_cpu():
    """Overlapping predict() calls oversubscribe the cores and slow every request."""
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    active, peak, guard = 0, 0, threading.Lock()

    class SlowModel:
        def predict(self, pairs):
            nonlocal active, peak
            with guard:
                active += 1
                peak = max(peak, active)
            time.sleep(0.05)
            with guard:
                active -= 1
            return [0.0] * len(pairs)

    reranker = CrossEncoderReranker.__new__(CrossEncoderReranker)
    reranker.model = SlowModel()
    docs = [Document(page_content="chunk", metadata={"chunk_id": 1})]

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: reranker.rerank("q", docs), range(4)))

    assert peak == 1
    assert all(len(ranked) == 1 for ranked, _ in results)


def test_dense_diagnostics_have_stable_ids_ranks_and_existing_scores():
    diagnostics = {}
    _retriever().search("temephos container", top_k=3, fetch_k=3, diagnostics=diagnostics, user_context=UNFILTERED_OFFLINE_EVALUATION)

    assert [item["rank"] for item in diagnostics["dense"]] == [1, 2, 3]
    assert [item["id"] for item in diagnostics["dense"]] == [
        "sop.txt::chunk:11", "guidance.txt::chunk:10", "vector.txt::chunk:12",
    ]
    assert [item["score"] for item in diagnostics["dense"]] == [0.2, 0.3, 0.4]


def test_bm25_diagnostics_have_stable_ids_ranks_and_existing_scores():
    diagnostics = {}
    _retriever().search("temephos container", top_k=3, fetch_k=3, diagnostics=diagnostics, user_context=UNFILTERED_OFFLINE_EVALUATION)

    assert [item["rank"] for item in diagnostics["bm25"]] == [1, 2, 3]
    assert len({item["id"] for item in diagnostics["bm25"]}) == 3
    assert all(isinstance(item["score"], float) for item in diagnostics["bm25"])


def test_rrf_diagnostics_preserve_document_identity():
    diagnostics = {}
    results = _retriever().search("temephos container", top_k=3, fetch_k=3, diagnostics=diagnostics, user_context=UNFILTERED_OFFLINE_EVALUATION)

    assert [item["rank"] for item in diagnostics["rrf"]] == [1, 2, 3]
    assert [item["id"] for item in diagnostics["rrf"]] == _ids(results)
    assert all(isinstance(item["score"], float) for item in diagnostics["rrf"])


def test_reranker_diagnostics_preserve_identity_for_all_candidates():
    candidates = _documents()
    diagnostics = {}
    _reranker().rerank("query", candidates, top_k=2, diagnostics=diagnostics)

    assert [item["rank"] for item in diagnostics["reranker"]] == [1, 2, 3]
    assert [item["id"] for item in diagnostics["reranker"]] == [
        "sop.txt::chunk:11", "vector.txt::chunk:12", "guidance.txt::chunk:10",
    ]
    assert [item["score"] for item in diagnostics["reranker"]] == [0.9, 0.4, 0.2]


@pytest.mark.parametrize("query", ["temephos", "outbreak", "mosquito"])
def test_diagnostic_path_preserves_final_document_order(query):
    retriever = _retriever()
    normal_candidates = retriever.search(query, top_k=3, fetch_k=3, user_context=UNFILTERED_OFFLINE_EVALUATION)
    normal, _ = _reranker().rerank(query, [item[0] for item in normal_candidates], top_k=2)

    diagnostics = {}
    instrumented_candidates = retriever.search(query, top_k=3, fetch_k=3, diagnostics=diagnostics, user_context=UNFILTERED_OFFLINE_EVALUATION)
    instrumented, _ = _reranker().rerank(
        query,
        [item[0] for item in instrumented_candidates],
        top_k=2,
        diagnostics=diagnostics,
    )

    assert _ids(instrumented_candidates) == _ids(normal_candidates)
    assert _ids(instrumented) == _ids(normal)
    assert [item["id"] for item in diagnostics["reranker"][:2]] == _ids(normal)


def test_diagnostics_are_absent_in_the_normal_retriever_path():
    # The normal return contract is unchanged: only ranked (Document, score) pairs.
    result = _retriever().search("temephos container", top_k=3, fetch_k=3, user_context=UNFILTERED_OFFLINE_EVALUATION)
    assert isinstance(result, list)
    assert all(isinstance(item, tuple) and len(item) == 3 for item in result)


def test_structured_db_source_is_not_a_rag_candidate():
    diagnostics = {"final": [{"id": "sop.txt::chunk:11", "rank": 1}]}
    append_structured_source(diagnostics, "hotspots.db (SQLite)")

    db_source = diagnostics["post_retrieval_sources"][0]
    assert db_source["source_type"] == "structured_db"
    assert db_source["retrieval_stage"] == "post_retrieval"
    assert db_source["id"] not in {entry["id"] for entry in diagnostics["final"]}
