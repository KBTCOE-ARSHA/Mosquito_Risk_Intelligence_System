"""Offline contracts for storage adapters and the standalone retrieval chain."""

from unittest.mock import Mock

import pytest
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda


def test_pinecone_selection_and_count_without_network(monkeypatch):
    import pinecone
    from src import vectorstore

    client = Mock()
    client.list_indexes.return_value = [{"name": "offline-index"}]
    index = client.Index.return_value
    monkeypatch.setattr(pinecone, "Pinecone", Mock(return_value=client))
    monkeypatch.setattr(vectorstore, "_get_embedding_model", Mock())
    monkeypatch.setattr(vectorstore, "PINECONE_API_KEY", "offline-test")
    monkeypatch.setattr(vectorstore, "PINECONE_INDEX_NAME", "offline-index")
    store = vectorstore.get_vectorstore()
    assert isinstance(store, vectorstore.PineconeVectorStore)
    client.Index.assert_called_once_with("offline-index")
    client.create_index.assert_not_called()
    index.describe_index_stats.return_value = {"namespaces": {"other": {"vector_count": 9}}}
    assert store.count() == 0
    index.describe_index_stats.return_value = {"namespaces": {"__default__": {"vector_count": 3}}}
    assert store.count() == 3


def test_basic_loader_preserves_unicode_and_pdf_page_sources(tmp_path):
    from pypdf import PdfWriter
    from src.ingest import load_documents

    text = tmp_path / "guide.txt"
    text.write_text("पाणी", encoding="utf-8")
    nested = tmp_path / "manuals"
    nested.mkdir()
    pdf = nested / "reference.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.write(str(pdf))
    page, guide = load_documents(str(tmp_path))
    assert page.metadata["source"] == str(pdf)
    assert page.metadata["page"] == 0
    assert guide.page_content == "पाणी"
    assert guide.metadata["source"] == str(text)


def test_standalone_chain_passes_context_and_propagates_failure(monkeypatch):
    from src import rag_chain

    model = Mock()
    monkeypatch.setattr(rag_chain, "create_text_generator", lambda: model)
    chain = rag_chain.build_rag_chain(RunnableLambda(lambda _: [Document(page_content="Public guide")]))
    model.generate.return_value = {"success": True, "response": "Answer"}
    assert chain.invoke("Question text") == "Answer"
    prompt = model.generate.call_args.args[0]
    assert "Question text" in prompt and "Public guide" in prompt
    model.generate.return_value = {"success": False}
    with pytest.raises(RuntimeError, match="generation failed"):
        chain.invoke("Question text")
