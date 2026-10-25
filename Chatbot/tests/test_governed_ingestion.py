"""End-to-end contract tests for governed ingestion and retrieval metadata."""

from __future__ import annotations

import pytest
from langchain_core.documents import Document

from src.access_policy import CorpusAccessDecision, DenyReason, evaluate_access
from src.auth import ANONYMOUS_USER, Role, UserContext
from src.corpus_metadata import REQUIRED_GOVERNANCE_FIELDS, govern_index_metadata
from src.ingest import chunk_documents
from src.hybrid_retriever import HybridRetriever
from src.parent_child_retriever import ParentChildRetriever
from src.vectorstore import PineconeVectorStore, _ChromaBackendCompat


def _admin() -> UserContext:
    return UserContext(role=Role.ADMIN, user_id="admin", authenticated=True)


def _governed(document_id: str, **overrides) -> dict:
    metadata = govern_index_metadata({
        "source": f"raw/docs/{document_id}.txt",
        "doc_name": f"{document_id}.txt",
        "document_id": document_id,
        **overrides,
    })
    return metadata


def test_fresh_public_ingestion_is_retrievable_by_community(tmp_path):
    from langchain_community.vectorstores import Chroma

    source = Document(
        page_content="Drain standing water weekly to reduce mosquito breeding.",
        metadata={"source": "raw/docs/community.txt", "doc_name": "community.txt"},
    )

    chunks = chunk_documents([source])

    assert chunks
    assert REQUIRED_GOVERNANCE_FIELDS.issubset(chunks[0].metadata)
    decision, reason = evaluate_access(ANONYMOUS_USER, chunks[0].metadata)
    assert (decision, reason) == (CorpusAccessDecision.ALLOW, None)

    raw_store = Chroma.from_documents(
        documents=chunks,
        embedding=_TinyEmbeddings(),
        persist_directory=str(tmp_path / "fresh-ingestion"),
        collection_name="fresh_governed_ingestion",
    )
    wrapper = object.__new__(_ChromaBackendCompat)
    wrapper._store = raw_store
    wrapper._embeddings = _TinyEmbeddings()
    retrieved = HybridRetriever(vectorstore=wrapper).search(
        "mosquito water",
        top_k=1,
        fetch_k=1,
        user_context=ANONYMOUS_USER,
    )

    assert len(retrieved) == 1
    assert "mosquito breeding" in retrieved[0][0].page_content


def test_admin_only_ingestion_is_denied_to_community_and_allowed_to_admin():
    metadata = _governed(
        "admin-only",
        classification="sensitive",
        allowed_roles=["admin"],
    )

    community_decision, _ = evaluate_access(ANONYMOUS_USER, metadata)
    admin_decision, admin_reason = evaluate_access(_admin(), metadata)

    assert community_decision is CorpusAccessDecision.DENY
    assert (admin_decision, admin_reason) == (CorpusAccessDecision.ALLOW, None)


def test_missing_invalid_and_unknown_governance_metadata_is_denied():
    valid = _governed("valid")
    malformed = []
    for field in REQUIRED_GOVERNANCE_FIELDS:
        missing = dict(valid)
        missing.pop(field)
        malformed.append(missing)
    malformed.extend([
        {**valid, "classification": "unknown"},
        {**valid, "classification": "not-a-classification"},
        {**valid, "allowed_roles": "not-a-role"},
        {**valid, "source_type": "not-a-source"},
        {**valid, "lifecycle_status": "unknown"},
        {**valid, "lifecycle_status": "not-a-lifecycle"},
        {**valid, "indexing_status": "unknown"},
        {"source": "legacy.pdf", "doc_name": "legacy.pdf"},
    ])

    for metadata in malformed:
        decision, reason = evaluate_access(_admin(), metadata)
        assert decision is CorpusAccessDecision.DENY
        assert reason is DenyReason.MISSING_POLICY_METADATA


def test_only_active_lifecycle_is_retrievable():
    for lifecycle in ("discovered", "classified", "indexed", "deprecated"):
        decision, reason = evaluate_access(
            _admin(),
            _governed(f"state-{lifecycle}", lifecycle_status=lifecycle),
        )
        assert decision is CorpusAccessDecision.DENY
        assert reason is DenyReason.INACTIVE_DOCUMENT


@pytest.mark.parametrize("lifecycle", ["unknown", "not-a-lifecycle"])
def test_ingestion_never_defaults_invalid_lifecycle_to_active(lifecycle):
    with pytest.raises(ValueError):
        govern_index_metadata({
            "source": "raw/docs/invalid-lifecycle.txt",
            "lifecycle_status": lifecycle,
        })


def test_neighbouring_seeds_never_repeat_a_chunk_in_the_context():
    chunks = [
        Document(page_content=f"CHUNK {i}", metadata={**_governed("guide"), "chunk_id": i})
        for i in range(20)
    ]
    retriever = ParentChildRetriever(vectorstore=None, documents=chunks)

    # Rerankers routinely return adjacent chunks of the same section.
    seeds = [chunks[10], chunks[11], chunks[12], chunks[5], chunks[6]]
    context = retriever.expand_context(seeds, window_size=1, user_context=ANONYMOUS_USER)

    sent = [part for doc in context for part in doc.page_content.split("\n---\n")]
    assert len(sent) == len(set(sent))
    assert set(sent) == {f"CHUNK {i}" for i in (4, 5, 6, 9, 10, 11, 12, 13)}


def test_expanded_adjacent_chunks_cannot_bypass_authorization():
    public = Document(
        page_content="PUBLIC SEED",
        metadata={**_governed("mixed"), "chunk_id": 10, "doc_name": "mixed.txt"},
    )
    restricted = Document(
        page_content="ADMIN SECRET",
        metadata={
            **_governed("mixed", classification="sensitive", allowed_roles=["admin"]),
            "chunk_id": 11,
            "doc_name": "mixed.txt",
        },
    )
    malformed = Document(
        page_content="MALFORMED SECRET",
        metadata={"chunk_id": 9, "doc_name": "mixed.txt"},
    )
    retriever = ParentChildRetriever(
        vectorstore=None,
        documents=[malformed, public, restricted],
    )

    community = retriever.expand_context([public], window_size=1, user_context=ANONYMOUS_USER)
    admin = retriever.expand_context([public], window_size=1, user_context=_admin())

    assert len(community) == 1
    assert community[0].page_content == "PUBLIC SEED"
    assert "ADMIN SECRET" in admin[0].page_content
    assert "MALFORMED SECRET" not in admin[0].page_content


class _TinyEmbeddings:
    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text):
        lowered = text.lower()
        return [float("mosquito" in lowered), float("water" in lowered), 1.0]


def test_governance_metadata_survives_chroma_round_trip(tmp_path):
    from langchain_community.vectorstores import Chroma

    metadata = _governed("chroma-round-trip")
    original = Document(page_content="mosquito water guidance", metadata=metadata)
    raw_store = Chroma.from_documents(
        documents=[original],
        embedding=_TinyEmbeddings(),
        persist_directory=str(tmp_path / "chroma"),
        collection_name="governed_round_trip",
    )
    wrapper = object.__new__(_ChromaBackendCompat)
    wrapper._store = raw_store
    wrapper._embeddings = _TinyEmbeddings()

    stored = wrapper.list_all_documents()[0]
    retrieved = wrapper.similarity_search_with_score("mosquito water", k=1)[0][0]

    for field in REQUIRED_GOVERNANCE_FIELDS:
        assert stored.metadata[field] == metadata[field]
        assert retrieved.metadata[field] == metadata[field]


class _FakePineconeIndex:
    def __init__(self):
        self.vectors = []

    def upsert(self, *, vectors):
        self.vectors.extend(vectors)

    def query(self, **_kwargs):
        return {"matches": [{"score": 1.0, "metadata": dict(self.vectors[0]["metadata"])}]}


def test_governance_metadata_survives_pinecone_adapter_round_trip():
    metadata = _governed("pinecone-round-trip")
    store = object.__new__(PineconeVectorStore)
    store._index = _FakePineconeIndex()
    store._embeddings = _TinyEmbeddings()

    store.upsert_batch(
        ids=["vector-1"],
        texts=["mosquito water guidance"],
        metadatas=[metadata],
        embeddings=[[1.0, 1.0, 1.0]],
    )
    retrieved = store.similarity_search_with_score("mosquito water", k=1)[0][0]

    for field in REQUIRED_GOVERNANCE_FIELDS:
        assert store._index.vectors[0]["metadata"][field] == metadata[field]
        assert retrieved.metadata[field] == metadata[field]
    assert "text" not in retrieved.metadata


def test_enhanced_ingest_uses_relative_source_and_manifest_provenance(tmp_path):
    """Chunks carry a machine-independent source and the manifest's attribution."""
    from src import enhanced_ingest

    doc = enhanced_ingest.PROJECT_ROOT / "raw" / "docs" / "WHO_Example.txt"
    manifest = {"WHO_Example.txt": {"file": "WHO_Example.txt", "title": "WHO: Example",
                                    "organization": "WHO", "url": "https://www.who.int/x",
                                    "licence": "CC BY-NC-SA 3.0 IGO", "ignored": "x"}}
    meta = enhanced_ingest.infer_metadata(str(doc), manifest)
    assert meta["source"] == "raw/docs/WHO_Example.txt"
    assert meta["title"] == "WHO: Example" and meta["url"] == "https://www.who.int/x"
    assert "ignored" not in meta
    governed = govern_index_metadata(meta)
    assert governed["source_type"] == "reference_document" and governed["classification"] == "public"
    # Identity is derived from the relative source, so it matches on every clone.
    assert governed["document_id"] == govern_index_metadata(dict(meta))["document_id"]


def test_inline_chunk_headers_are_removed_from_answers():
    from src.response_formatter import sanitize_answer_text

    leaked = r"Fog at dawn and dusk. | Source: D:\x\guide.txt | Chunk ID: 50 | Page: 1"
    assert sanitize_answer_text(leaked) == "Fog at dawn and dusk."
    assert sanitize_answer_text("Breteau Index > 20 | high risk") == "Breteau Index > 20 | high risk"
