"""Regression coverage for Pinecone failure isolation and corpus reuse."""

import sys
from pathlib import Path

import pytest
from langchain_core.documents import Document

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.hybrid_retriever import HybridRetriever, RetrievalUnavailableError, UNFILTERED_OFFLINE_EVALUATION
from src.parent_child_retriever import ParentChildRetriever


class DenseFailureVectorStore:
    def __init__(self, documents):
        self.documents = documents
        self.list_calls = 0
        self.dense_calls = 0

    def list_all_documents(self):
        self.list_calls += 1
        return self.documents

    def similarity_search_with_score(self, _query, k):
        self.dense_calls += 1
        raise RuntimeError("Pinecone query unavailable")


def _documents():
    return [
        Document(
            page_content="Aedes mosquitoes breed in water storage containers.",
            metadata={"chunk_id": 1, "doc_name": "guidance.pdf"},
        ),
        Document(
            page_content="Drain standing water every week to prevent breeding.",
            metadata={"chunk_id": 2, "doc_name": "guidance.pdf"},
        ),
    ]


def test_dense_failure_uses_matching_bm25_documents():
    vectorstore = DenseFailureVectorStore(_documents())
    retriever = HybridRetriever(vectorstore=vectorstore)

    results = retriever.search("Aedes water containers", top_k=3, fetch_k=3, user_context=UNFILTERED_OFFLINE_EVALUATION)

    assert vectorstore.dense_calls == 1
    assert results
    # All returned documents must contain at least one query token (grounded fallback guarantee).
    q_tokens = {"aedes", "water", "containers"}
    assert all(
        any(t in document.page_content.lower() for t in q_tokens)
        for document, _, _ in results
    )
    # At least one result must contain the most-specific query term.
    assert any("Aedes" in document.page_content for document, _, _ in results)



def test_dense_failure_without_a_lexical_match_fails_closed():
    retriever = HybridRetriever(vectorstore=DenseFailureVectorStore(_documents()))

    with pytest.raises(RetrievalUnavailableError):
        retriever.search("unrelated terminology", top_k=3, fetch_k=3, user_context=UNFILTERED_OFFLINE_EVALUATION)


def test_initial_vector_document_failure_is_reported_as_retrieval_unavailable():
    class UnavailableVectorStore:
        def list_all_documents(self):
            raise RuntimeError("Pinecone unavailable")

    with pytest.raises(RetrievalUnavailableError):
        HybridRetriever(vectorstore=UnavailableVectorStore())


def test_parent_child_reuses_bm25_corpus_without_second_vector_fetch():
    vectorstore = DenseFailureVectorStore(_documents())
    hybrid_retriever = HybridRetriever(vectorstore=vectorstore)

    parent_child = ParentChildRetriever(
        vectorstore=vectorstore,
        documents=hybrid_retriever.documents,
    )

    assert vectorstore.list_calls == 1
    assert set(parent_child._all_docs_by_id) == {1, 2}
