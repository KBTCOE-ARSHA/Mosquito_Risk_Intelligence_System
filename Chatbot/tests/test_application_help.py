"""Governed ARSHA help retrieval without a live model or HTTP event loop."""
import json
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from langchain_core.documents import Document

from src import auth, main
from src.application_help import (APPLICATION_HELP_DOMAIN, classify_application_help,
                                  document_domain)
from src.capability_registry import Capability
from src.capability_routing import CapabilityRouter
from src.corpus_metadata import GovernedDocument, govern_index_metadata
from src.hybrid_retriever import HybridRetriever
from src.location_chat import is_location_intent
from src.parent_child_retriever import ParentChildRetriever
from src.vectorstore import PineconeVectorStore, _ChromaBackendCompat
from tests.test_pipeline_routes import build_fake_pipeline


ROOT = Path(__file__).resolve().parent.parent
HELP_DIR = ROOT / "raw" / "docs" / "app_help"


@pytest.mark.parametrize("question,topic", [
    ("How do I report a mosquito hotspot?", "reporting"),
    ("What happens after I submit a report?", "reporting"),
    ("Can citizens see staff hotspot data?", "visibility"),
    ("Why can't I see operational hotspot coordinates?", "visibility"),
    ("How does verification work?", "review"),
    ("What languages are supported?", "scope_languages"),
    ("What does synthetic hotspot mean?", "hotspot_lifecycle"),
    ("Does the chatbot store my GPS?", "location_privacy"),
    ("Can the chatbot answer non-mosquito questions?", "scope_languages"),
    ("Why was my request denied?", "visibility"),
    ("मैं मच्छर हॉटस्पॉट की रिपोर्ट कैसे करूँ?", "reporting"),
    ("मी डासांच्या पैदाशीची तक्रार कशी करू?", "reporting"),
])
def test_explanatory_help_routes_to_governed_rag(question, topic):
    assert classify_application_help(question) == topic
    assert CapabilityRouter().route(question).capability is Capability.RAG


def test_fixed_capability_and_mutation_guards_remain_distinct():
    router = CapabilityRouter()
    assert router.route("What can this chatbot do?").capability is Capability.SYSTEM_INFO
    assert router.route("How can I prevent mosquito breeding sites?").capability is Capability.RAG
    assert classify_application_help("How can I prevent mosquito breeding sites?") is None
    assert classify_application_help("How does dengue verification work?") is None
    assert classify_application_help("Where are GPS hotspot records in Nashik?") is None
    assert router.route("How do I verify report 123?").capability is Capability.UNSUPPORTED
    assert router.route("Show all staff reports").capability is Capability.OPERATIONAL_GIS
    assert not is_location_intent("Does the chatbot store my GPS?")


def test_help_sources_have_complete_public_governance_and_no_fake_integration():
    from src.enhanced_ingest import process_txt_file
    entries = json.loads((HELP_DIR / "SOURCES.json").read_text(encoding="utf-8"))
    assert len(entries) == 4
    for entry in entries:
        content = (HELP_DIR / entry["file"]).read_text(encoding="utf-8")
        assert content.startswith("# ") and len(content) > 200
        metadata = govern_index_metadata({"source": f"raw/docs/app_help/{entry['file']}", **entry})
        parsed = GovernedDocument.from_index_metadata(metadata)
        assert parsed.classification is auth.DataClassification.PUBLIC
        assert metadata["corpus_domain"] == APPLICATION_HELP_DOMAIN
        assert metadata["allowed_roles"] == "community"
        assert "current official NMC hotspot feed is available" not in content
        assert "SSO is active" not in content
        sections = process_txt_file(str(HELP_DIR / entry["file"]))
        assert sections and all(section.metadata["corpus_domain"] == APPLICATION_HELP_DOMAIN
                                for section in sections)


def _doc(text, domain=None, classification="public", roles="community"):
    metadata = govern_index_metadata({
        "source": f"test/{domain or 'health'}/{text[:10]}",
        "classification": classification,
        "allowed_roles": roles,
        **({"corpus_domain": domain} if domain else {}),
    })
    return Document(page_content=text, metadata=metadata)


def test_retrieval_separates_health_and_help_and_filters_protected_staff_doc():
    public_help = _doc("ARSHA citizen report requires notes photo or location", APPLICATION_HELP_DOMAIN)
    protected_help = _doc("Private staff operational instruction secret", APPLICATION_HELP_DOMAIN,
                          "operational", "field_worker")
    health = _doc("Mosquito dengue prevention requires source reduction")
    store = Mock()
    store.list_all_documents.return_value = [public_help, protected_help, health]
    store.similarity_search_with_score.return_value = [(public_help, 0.1),
                                                       (protected_help, 0.2), (health, 0.3)]
    retriever = HybridRetriever(vectorstore=store)
    help_results = retriever.search("ARSHA citizen report", user_context=auth.ANONYMOUS_USER,
                                    corpus_domain=APPLICATION_HELP_DOMAIN)
    health_results = retriever.search("mosquito dengue prevention", user_context=auth.ANONYMOUS_USER)
    assert [doc.page_content for doc, _, _ in help_results] == [public_help.page_content]
    assert [doc.page_content for doc, _, _ in health_results] == [health.page_content]
    assert document_domain(health.metadata) == "public_health"


def test_help_dense_top_k_is_filtered_inside_backend_before_ranking():
    health = [_doc(f"public health guidance {i}") for i in range(25)]
    help_doc = _doc("ARSHA help on submitting a citizen report", APPLICATION_HELP_DOMAIN)

    class DomainStore:
        def __init__(self):
            self.documents = health + [help_doc]
            self.calls = []

        def list_all_documents(self):
            return self.documents

        def similarity_search_with_score(self, query, k=4, corpus_domain=None):
            self.calls.append((k, corpus_domain))
            pool = self.documents
            if corpus_domain is not None:
                pool = [doc for doc in pool if doc.metadata.get("corpus_domain") == corpus_domain]
            return [(doc, float(rank)) for rank, doc in enumerate(pool[:k])]

    store = DomainStore()
    retriever = HybridRetriever(vectorstore=store)
    diagnostics = {}
    found = retriever.search("probe", fetch_k=3, top_k=3,
                             user_context=auth.ANONYMOUS_USER,
                             corpus_domain=APPLICATION_HELP_DOMAIN,
                             diagnostics=diagnostics)
    assert store.calls == [(3, APPLICATION_HELP_DOMAIN)]
    assert found and all(document_domain(doc.metadata) == APPLICATION_HELP_DOMAIN
                         for doc, _, _ in found)
    assert [entry["source"] for entry in diagnostics["dense"]] == [help_doc.metadata["source"]]
    assert diagnostics["bm25"] and diagnostics["rrf"]
    assert all("application_help" in entry["source"] for entry in diagnostics["bm25"])
    assert all("application_help" in entry["source"] for entry in diagnostics["rrf"])


def test_vector_adapters_push_help_filter_into_query(tmp_path):
    from langchain_community.vectorstores import Chroma

    class Embeddings:
        def embed_documents(self, texts):
            return [[0.0, 1.0] if "help" in text else [1.0, 0.0] for text in texts]

        def embed_query(self, text):
            return [1.0, 0.0]

    health = [_doc(f"health guidance {i}") for i in range(12)]
    help_doc = _doc("application help guidance", APPLICATION_HELP_DOMAIN)
    raw = Chroma.from_documents(health + [help_doc], Embeddings(),
                                persist_directory=str(tmp_path / "help-domain"),
                                collection_name="help_domain_test")
    chroma = object.__new__(_ChromaBackendCompat)
    chroma._store = raw
    assert all(document_domain(doc.metadata) == "public_health"
               for doc, _ in chroma.similarity_search_with_score("probe", k=3))
    filtered = chroma.similarity_search_with_score(
        "probe", k=3, corpus_domain=APPLICATION_HELP_DOMAIN
    )
    assert [doc.page_content for doc, _ in filtered] == [help_doc.page_content]
    assert filtered[0][0].metadata["corpus_domain"] == APPLICATION_HELP_DOMAIN

    pinecone = object.__new__(PineconeVectorStore)
    pinecone._embeddings = Embeddings()
    pinecone._index = Mock()
    pinecone._index.query.return_value = {"matches": []}
    pinecone.similarity_search_with_score("probe", k=3,
                                          corpus_domain=APPLICATION_HELP_DOMAIN)
    assert pinecone._index.query.call_args.kwargs["filter"] == {
        "corpus_domain": {"$eq": APPLICATION_HELP_DOMAIN}
    }


def test_context_expansion_checks_domain_before_merging_neighbor_text():
    help_doc = _doc("HELP ONLY", APPLICATION_HELP_DOMAIN)
    health_doc = _doc("HEALTH ONLY")
    for chunk_id, doc in ((10, help_doc), (11, health_doc)):
        doc.metadata.update({"chunk_id": chunk_id, "doc_name": "shared.txt",
                             "source": "test/shared.txt"})
    expander = ParentChildRetriever(vectorstore=None, documents=[help_doc, health_doc])
    help_context = expander.expand_context([help_doc], user_context=auth.ANONYMOUS_USER,
                                           corpus_domain=APPLICATION_HELP_DOMAIN)
    health_context = expander.expand_context([health_doc], user_context=auth.ANONYMOUS_USER,
                                             corpus_domain="public_health")
    assert [doc.page_content for doc in help_context] == ["HELP ONLY"]
    assert [doc.page_content for doc in health_context] == ["HEALTH ONLY"]


def test_product_rag_uses_only_help_chunks_even_after_context_expansion():
    pipeline = build_fake_pipeline()
    help_doc = _doc("A citizen report starts pending_verification and needs human review.",
                    APPLICATION_HELP_DOMAIN)
    health_doc = _doc("Mosquitoes breed in standing water.")
    pipeline.hybrid_retriever.search.return_value = [(help_doc, 0.9, 0.1)]
    pipeline.reranker.rerank.return_value = ([(help_doc, 0.9)], 0.1)
    pipeline.parent_child.expand_context.return_value = [help_doc, health_doc]
    pipeline.llm.generate.return_value = {
        "success": True, "response": "A citizen report starts pending_verification and needs human review. [Chunk 1]",
        "model": "mock-model", "latency_ms": 0.1,
    }
    with patch.object(main, "write_log"):
        result = pipeline.answer("What happens after I submit a report?")
    assert result["capability"] == "RAG"
    assert pipeline.hybrid_retriever.search.call_args.kwargs["corpus_domain"] == APPLICATION_HELP_DOMAIN
    used = pipeline.prompt_builder.build.call_args.kwargs["chunks"]
    assert used == [help_doc]
    assert result["sources"] and all("application_help" in source["document"]
                                     for source in result["sources"])


def test_help_refuses_when_only_unrelated_health_chunks_are_returned():
    pipeline = build_fake_pipeline()
    health_doc = _doc("Mosquitoes breed in standing water.")
    pipeline.hybrid_retriever.search.return_value = [(health_doc, 0.9, 0.1)]
    pipeline.reranker.rerank.return_value = ([(health_doc, 0.9)], 0.1)
    pipeline.parent_child.expand_context.return_value = [health_doc]
    with patch.object(main, "write_log"):
        result = pipeline.answer("Does the chatbot store my GPS?")
    assert result["metadata"]["answer_mode"] == "grounded_insufficient"
    pipeline.llm.generate.assert_not_called()


@pytest.mark.parametrize("question", [
    "मैं मच्छर हॉटस्पॉट की रिपोर्ट कैसे करूँ?",
    "मी डासांच्या पैदाशीची तक्रार कशी करू?",
])
def test_multilingual_help_skips_pre_route_llm_translation(question):
    pipeline = build_fake_pipeline()
    help_doc = _doc("ARSHA citizen report submission requires notes photo or location.",
                    APPLICATION_HELP_DOMAIN)
    pipeline.hybrid_retriever.search.return_value = [(help_doc, 0.9, 0.1)]
    pipeline.reranker.rerank.return_value = ([(help_doc, 0.9)], 0.1)
    pipeline.parent_child.expand_context.return_value = [help_doc]
    with patch.object(main, "translate_query_to_english", side_effect=AssertionError("LLM translation used")):
        with patch.object(main, "write_log"):
            result = pipeline.answer(question)
    assert result["capability"] == "RAG"
    assert pipeline.hybrid_retriever.search.call_args.kwargs["corpus_domain"] == APPLICATION_HELP_DOMAIN


def test_chat_location_help_does_not_use_gps_or_create_report(monkeypatch):
    from fastapi import Response
    from src import api, conversation_context as context
    async def immediate(func, *args, **kwargs):
        return func(*args, **kwargs)
    def drive(coroutine):
        try:
            coroutine.send(None)
        except StopIteration as done:
            return done.value
        raise AssertionError("Unexpected asynchronous suspension")
    store = context.ConversationStore()
    monkeypatch.setattr(context, "CONVERSATIONS", store)
    monkeypatch.setattr(api, "run_in_threadpool", immediate)
    monkeypatch.setattr(api, "_answer_with_pipeline", lambda *args: {
        "answer": "Chat location is request scoped.", "sources": [], "evidence": [],
        "metadata": {"route": "rag"}, "capability": "RAG",
    })
    monkeypatch.setattr(api, "_get_location_provider", lambda: (_ for _ in ()).throw(
        AssertionError("Help accessed hotspot provider")))
    monkeypatch.setattr(api, "save_report", lambda *args, **kwargs: (_ for _ in ()).throw(
        AssertionError("Help created a report")))
    monkeypatch.setattr(api.request_timing, "write", lambda trace: None)
    answer = drive(api.ask(api.AskRequest(question="Does the chatbot store my GPS?",
                                          location={"latitude": 19.99, "longitude": 73.79}),
                           Response(), None, None))
    assert answer["capability"] == "RAG"
    assert "19.99" not in repr(store._entries)


def test_help_turn_does_not_cross_identity_transition():
    from src import conversation_context as context
    store = context.ConversationStore()
    admin = auth.UserContext(
        role=auth.Role.ADMIN, user_id="admin-1", authenticated=True,
        permissions=frozenset(auth.ROLE_PERMISSIONS[auth.Role.ADMIN]),
        scope_zones=None, session_id="session-1",
    )
    first = store.open(admin, "Bearer private", None, None)
    store.record(first, admin, "How do staff review reports?", {
        "answer": "STAFF_ONLY_MARKER", "capability": "RAG",
        "metadata": {"route": "rag"},
    }, "en")
    citizen = store.open(auth.ANONYMOUS_USER, None, None, first.conversation_id)
    assert citizen.reset and citizen.conversation_id != first.conversation_id
    assert citizen.topic is None and citizen.structured is None
    assert "STAFF_ONLY_MARKER" not in repr(store._entries)
