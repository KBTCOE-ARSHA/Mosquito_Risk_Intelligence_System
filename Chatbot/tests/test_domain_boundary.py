"""Deterministic cross-domain routing and retrieval without a live model."""
from unittest.mock import Mock, patch

import pytest
from langchain_core.documents import Document

from src.application_help import APPLICATION_HELP_DOMAIN, PUBLIC_HEALTH_DOMAIN
from src.auth import ANONYMOUS_USER
from src.capability_registry import Capability
from src.capability_routing import CapabilityRouter, can_general_fallback
from src.conversation_context import ConversationStore, resolve_followup
from src.corpus_metadata import govern_index_metadata
from src.enhanced_ingest import infer_metadata
from src.hybrid_retriever import HybridRetriever
from src.location_chat import is_location_intent
from src.system_intent import SystemIntentClassifier
from tests.test_pipeline_routes import build_fake_pipeline


@pytest.mark.parametrize("question,capability", [
    ("How do mosquitoes breed?", Capability.RAG),
    ("How can I prevent dengue?", Capability.RAG),
    ("What does NMC do for mosquito control?", Capability.RAG),
    ("What can ARSHA do?", Capability.SYSTEM_INFO),
    ("How does ARSHA handle chat location?", Capability.RAG),
    ("What happens after I submit a hotspot report?", Capability.RAG),
    ("Show demo hotspot risks", Capability.STRUCTURED_SQL),
    ("Show current official NMC hotspots", Capability.STRUCTURED_SQL),
    ("Which hotspot is closest to me?", Capability.STRUCTURED_SQL),
    ("What is photosynthesis?", Capability.GENERAL),
    ("What is the capital of Australia?", Capability.GENERAL),
    ("What causes weather?", Capability.GENERAL),
    ("What is today's petrol price in Nashik?", Capability.UNSUPPORTED),
    ("What is today's petrol price?", Capability.UNSUPPORTED),
    ("What is the current weather in Nashik?", Capability.UNSUPPORTED),
    ("What is today's petrol price in Nashik and how does ARSHA handle chat location?", Capability.UNSUPPORTED),
    ("Which ward has the highest risk in Nashik?", Capability.STRUCTURED_SQL),
    ("Which ward has high larval density in Nashik?", Capability.STRUCTURED_SQL),
    ("What is photosynthesis and show current NMC hotspots?", Capability.STRUCTURED_SQL),
    ("Can you submit a mosquito hotspot report?", Capability.UNSUPPORTED),
    ("How do I submit a mosquito hotspot report?", Capability.RAG),
    ("How does ARSHA prevent dengue?", Capability.RAG),
])
def test_cross_domain_route(question, capability):
    assert CapabilityRouter().route(question).capability is capability


@pytest.mark.parametrize("question,capability", [
    ("ARSHA क्या कर सकता है?", Capability.SYSTEM_INFO),
    ("ARSHA काय करू शकते?", Capability.SYSTEM_INFO),
    ("मैं मच्छर हॉटस्पॉट की रिपोर्ट कैसे करूँ?", Capability.RAG),
    ("मी डासांच्या पैदाशीची तक्रार कशी करू?", Capability.RAG),
    ("नाशिक में आज पेट्रोल की कीमत क्या है?", Capability.UNSUPPORTED),
    ("नाशिकमध्ये आज पेट्रोलची किंमत काय आहे?", Capability.UNSUPPORTED),
])
def test_multilingual_domain_route(question, capability):
    assert CapabilityRouter().route(question).capability is capability


@pytest.mark.parametrize("question", [
    "क्या आप मेरी रिपोर्ट जमा कर सकते हैं?",
    "तुम्ही माझी तक्रार नोंदवू शकता का?",
])
def test_multilingual_action_requests_are_not_product_help(question):
    assert CapabilityRouter().route(question).capability is Capability.UNSUPPORTED


def test_live_and_official_queries_never_use_general_fallback():
    for question in (
        "What is today's petrol price in Nashik?",
        "What is the current weather?",
        "What does NMC do for mosquito control?",
        "What are the latest dengue cases in Nashik?",
    ):
        assert not can_general_fallback(question)


def test_current_local_question_stops_before_model_retrieval_or_provider():
    pipeline = build_fake_pipeline()
    pipeline.system_intent_classifier.classify.side_effect = SystemIntentClassifier().classify
    with patch("src.main.write_log"):
        answer = pipeline.answer("What is today's petrol price in Nashik?")
    assert answer["capability"] == Capability.UNSUPPORTED.value
    pipeline.llm.generate.assert_not_called()
    pipeline.hybrid_retriever.search.assert_not_called()
    pipeline.structured_engine.execute_structured_query.assert_not_called()


@pytest.mark.parametrize("question", [
    "नाशिक में आज पेट्रोल की कीमत क्या है?",
    "नाशिकमध्ये आज पेट्रोलची किंमत काय आहे?",
])
def test_multilingual_live_local_query_never_calls_translation_or_answer_model(question):
    pipeline = build_fake_pipeline()
    pipeline.system_intent_classifier.classify.side_effect = SystemIntentClassifier().classify
    with patch("src.main.translate_query_to_english", side_effect=AssertionError("model translation")):
        with patch("src.main.write_log"):
            answer = pipeline.answer(question)
    assert answer["capability"] == Capability.UNSUPPORTED.value
    pipeline.llm.generate.assert_not_called()
    pipeline.hybrid_retriever.search.assert_not_called()


def test_arsha_capability_question_keeps_model_free_system_path():
    pipeline = build_fake_pipeline()
    pipeline.system_intent_classifier.classify.side_effect = SystemIntentClassifier().classify
    pipeline.system_response_generator.get_formatted_response.return_value = {
        "answer": "ARSHA can help with mosquito questions.",
        "sources": [], "metadata": {"route": "system", "total_ms": 0.1},
    }
    with patch("src.main.write_log"):
        answer = pipeline.answer("What can ARSHA do?")
    assert answer["capability"] == Capability.SYSTEM_INFO.value
    pipeline.llm.generate.assert_not_called()
    pipeline.hybrid_retriever.search.assert_not_called()


def test_location_and_workflow_boundaries_stay_separate():
    assert is_location_intent("Which hotspot is closest to me?")
    assert not is_location_intent("How does ARSHA handle chat location?")
    assert CapabilityRouter().route("Verify report 123").capability is Capability.UNSUPPORTED
    assert CapabilityRouter().route("Can you submit a mosquito hotspot report?").capability is Capability.UNSUPPORTED


def test_conversation_hint_cannot_rewrite_new_live_local_domain():
    store = ConversationStore()
    first = store.open(ANONYMOUS_USER, None, None, None)
    store.record(first, ANONYMOUS_USER, "What does NMC do for mosquito control?",
                 {"capability": "RAG", "metadata": {"route": "rag"}}, "en")
    followup = store.open(ANONYMOUS_USER, None, None, first.conversation_id)
    question = "What is today's petrol price in Nashik?"
    effective, context_used, clarification = resolve_followup(question, followup, "en")
    assert (effective, context_used, clarification) == (question, False, False)
    assert CapabilityRouter().route(effective).capability is Capability.UNSUPPORTED


def _doc(text, domain=None):
    meta = govern_index_metadata({"source": f"test/{text}.txt",
                                  **({"corpus_domain": domain} if domain else {})})
    return Document(page_content=text, metadata=meta)


def test_health_dense_query_filters_before_top_k_when_index_is_tagged():
    help_docs = [_doc(f"application help {i}", APPLICATION_HELP_DOMAIN) for i in range(25)]
    health = _doc("mosquito prevention", PUBLIC_HEALTH_DOMAIN)
    store = Mock()
    store.list_all_documents.return_value = help_docs + [health]
    store.similarity_search_with_score.side_effect = (
        lambda query, k, corpus_domain=None: [
            (doc, float(i)) for i, doc in enumerate(
                [d for d in help_docs + [health]
                 if corpus_domain is None or d.metadata.get("corpus_domain") == corpus_domain][:k]
            )
        ]
    )
    retriever = HybridRetriever(vectorstore=store)
    diagnostics = {}
    results = retriever.search("mosquito", fetch_k=3, top_k=3,
                               user_context=ANONYMOUS_USER, diagnostics=diagnostics)
    assert store.similarity_search_with_score.call_args.kwargs["corpus_domain"] == PUBLIC_HEALTH_DOMAIN
    assert [entry["source"] for entry in diagnostics["dense"]] == [health.metadata["source"]]
    assert all(doc.metadata.get("corpus_domain") == PUBLIC_HEALTH_DOMAIN for doc, _, _ in results)


def test_legacy_health_dense_query_keeps_untagged_documents():
    legacy = _doc("mosquito prevention")
    store = Mock()
    store.list_all_documents.return_value = [legacy]
    store.similarity_search_with_score.return_value = [(legacy, 0.1)]
    retriever = HybridRetriever(vectorstore=store)
    results = retriever.search("mosquito", user_context=ANONYMOUS_USER)
    assert results and results[0][0] is legacy
    assert "corpus_domain" not in store.similarity_search_with_score.call_args.kwargs


def test_domain_wording_does_not_expose_protected_health_chunk_to_citizen():
    protected = Document(page_content="staff-only NMC mosquito operations",
                         metadata=govern_index_metadata({
                             "source": "test/staff.txt", "corpus_domain": PUBLIC_HEALTH_DOMAIN,
                             "classification": "sensitive", "allowed_roles": "admin",
                         }))
    store = Mock()
    store.list_all_documents.return_value = [protected]
    store.similarity_search_with_score.return_value = [(protected, 0.1)]
    retriever = HybridRetriever(vectorstore=store)
    assert retriever.search("NMC mosquito operations", user_context=ANONYMOUS_USER) == []


def test_hybrid_prompt_excludes_help_chunk_after_context_expansion():
    pipeline = build_fake_pipeline()
    health = _doc("Mosquito control guidance", PUBLIC_HEALTH_DOMAIN)
    help_doc = _doc("ARSHA staff workflow help", APPLICATION_HELP_DOMAIN)
    pipeline.hybrid_retriever.search.return_value = [(health, 0.9, 0.1)]
    pipeline.reranker.rerank.return_value = ([(health, 0.9)], 0.1)
    pipeline.parent_child.expand_context.return_value = [health, help_doc]
    with patch("src.main.write_log"):
        result = pipeline.answer("What control measures should be deployed in the top 3 dengue hotspot wards?")
    assert result["capability"] == Capability.HYBRID_RAG_SQL.value
    assert pipeline.parent_child.expand_context.call_args.kwargs["corpus_domain"] == PUBLIC_HEALTH_DOMAIN
    assert pipeline.prompt_builder.build_hybrid.call_args.args[2] == [health]


def test_ingestion_assigns_explicit_health_domain_without_changing_provenance():
    meta = infer_metadata("raw/docs/Mosquito_Guidance.txt", manifest={})
    assert meta["corpus_domain"] == PUBLIC_HEALTH_DOMAIN
    assert meta["source"].endswith("Mosquito_Guidance.txt")
