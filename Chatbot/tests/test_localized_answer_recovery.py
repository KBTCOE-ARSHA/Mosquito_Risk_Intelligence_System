"""Regressions from the live Marathi/Hindi Ollama trace."""

from langchain_core.documents import Document

from src.answer_verification import _normalized_numbers, verify_grounded_answer
from src.localized_answers import (
    language_problem, localize_boundary_message, localize_structured_text,
    prevention_facts, render_prevention_facts,
)
from src.provenance import SYNTHETIC_DEMO_ANSWER_NOTICE
from src.provenance import structured_query_provenance
from src.response_schema import ERROR_TEMPLATES, REFUSAL_ANSWER
from src.multilingual import detect_language
from tests.test_pipeline_routes import build_fake_pipeline


def test_translated_place_and_digits_need_the_same_authorized_fact():
    docs = [Document(page_content="Nashik had 12 survey records in 2024.")]
    assert verify_grounded_answer("नाशिकमध्ये १२ सर्वेक्षण नोंदी आहेत.", docs)
    assert not verify_grounded_answer("पुण्यात १२ सर्वेक्षण नोंदी आहेत.", docs)
    assert not verify_grounded_answer("नाशिक रोडमध्ये १२ सर्वेक्षण नोंदी आहेत.", docs)
    assert not verify_grounded_answer("नाशिकमध्ये १३ सर्वेक्षण नोंदी आहेत.", docs)
    assert not verify_grounded_answer("नाशिकमध्ये सध्या अधिकृत १२ हॉटस्पॉट आहेत.", docs)


def test_hindi_official_question_is_not_misread_as_marathi():
    assert detect_language("आज के आधिकारिक नाशिक हॉटस्पॉट दिखाइए") == "hi"
    assert detect_language("नाशिकचे आजचे अधिकृत हॉटस्पॉट दाखवा") == "mr"


def test_prevention_recovery_uses_only_positive_authorized_phrases():
    supported = Document(
        page_content="Cover, empty and clean domestic water storage containers on a weekly basis. "
                     "Dispose of solid waste properly and remove artificial habitats that can hold water.",
        metadata={"source": "raw/docs/WHO_Factsheet_Dengue.txt"},
    )
    irrelevant = Document(
        page_content="This page merely mentions mosquitoes and Nashik.",
        metadata={"source": "raw/docs/ARSHA_Nashik_Public_Data_Availability.txt"},
    )
    question = "नाशिकमध्ये डासांची पैदास कशी थांबवायची?"
    facts = prevention_facts(question, [irrelevant, supported], "mr")
    answer = render_prevention_facts(facts)
    assert "पाणी" in answer and "[Chunk 2]" in answer
    assert all(fact["chunk"] == 2 for fact in facts)
    assert prevention_facts(question, [irrelevant], "mr") == []
    # An NMC-specific request cannot borrow WHO advice and label it NMC advice.
    assert prevention_facts("NMC महानगरपालिका डास प्रतिबंध सल्ला", [supported], "mr") == []


def test_bad_hindi_term_is_detected_without_rewriting_model_prose():
    question = "मच्छरों से dengue prevention कैसे करें?"
    assert language_problem("मच्छरों से दंगे की रोकथाम करें।", "hi", question) == "domain_term_corruption"
    assert language_problem("पानी जमा न होने दें।", "hi", question) is None
    assert language_problem(
        "पानी के बर्तन ढकें, और पावसाळा कालावधीत डेंग्यू यांसारखे आजार होण्याची शक्यता असते।",
        "hi", "मच्छरों का प्रजनन कैसे रोकें?",
    ) == "wrong_language"


def test_unsubstantiated_marathi_model_claim_recovers_from_authorized_evidence():
    pipeline = build_fake_pipeline()
    doc = Document(
        page_content="Nashik guidance: cover, empty and clean domestic water storage containers on a weekly basis.",
        metadata={"source": "raw/docs/WHO_Factsheet_Dengue.txt", "classification": "public",
                  "allowed_roles": ["community"], "document_id": "public-prevention", "version_id": "1",
                  "lifecycle_status": "active", "indexing_status": "indexed", "source_type": "reference_document"},
    )
    pipeline.hybrid_retriever.search.return_value = [(doc, 0.9, 0.1)]
    pipeline.reranker.rerank.return_value = ([(doc, 0.9)], 1.0)
    pipeline.parent_child.expand_context.return_value = [doc]
    pipeline.llm.generate.return_value = {
        "success": True, "response": "नाशिकमध्ये आज ९९ अधिकृत हॉटस्पॉट आहेत.", "model": "llama3.2:3b"
    }
    result = pipeline.answer("नाशिकमध्ये डासांची पैदास कशी थांबवायची?", language="mr")
    assert result["capability"] == "RAG"
    assert "९९" not in result["answer"] and "अधिकृत हॉटस्पॉट" not in result["answer"]
    assert "भांडी रिकामी" in result["answer"] and result["sources"]
    assert result["metadata"]["localized_recovery"] == "authorized_bounded_facts"
    assert result["evidence"]
    assert pipeline.llm.generate.call_count == 1


def test_uncited_marathi_prevention_uses_source_wording_without_extra_generation():
    pipeline = build_fake_pipeline()
    doc = Document(
        page_content="Cover, empty and clean domestic water storage containers on a weekly basis.",
        metadata={"source": "raw/docs/WHO_Factsheet_Dengue.txt", "classification": "public",
                  "allowed_roles": ["community"], "document_id": "public-prevention", "version_id": "1",
                  "lifecycle_status": "active", "indexing_status": "indexed", "source_type": "reference_document"},
    )
    pipeline.hybrid_retriever.search.return_value = [(doc, 0.9, 0.1)]
    pipeline.reranker.rerank.return_value = ([(doc, 0.9)], 1.0)
    pipeline.parent_child.expand_context.return_value = [doc]
    pipeline.llm.generate.return_value = {
        "success": True,
        "response": "डासांची पैदास थांबवण्यासाठी पाण्याची भांडी रिकामी करा आणि स्वच्छ ठेवा.",
        "model": "llama3.2:3b",
    }
    result = pipeline.answer("नाशिकमध्ये डासांची पैदास कशी थांबवायची?", language="mr")
    assert "आठवड्यातून" in result["answer"]
    assert result["metadata"]["localized_recovery"] == "authorized_bounded_facts"
    assert pipeline.llm.generate.call_count == 1


def test_nmc_excerpt_answer_states_its_actual_limit():
    from src.localized_answers import bounded_rag_answer
    doc = Document(
        page_content="डासांची उत्पत्ती सात दिवसांपेक्षा जास्त काळ साठवलेल्या घरघुती पाणी साठे, सिमेंटच्या टाक्या इ. ठिकाणी होते.",
        metadata={"source": "raw/docs/NMC_Nashik_Health_Dept_Mosquito_Control.txt"},
    )
    answer = bounded_rag_answer("NMC नाशिकमध्ये डेंग्यूबद्दल काय सल्ला देते?", [doc], "mr")
    assert "साठवलेल्या पाण्यात" in answer
    assert "नेमके प्रतिबंधक उपाय" in answer
    assert "[Chunk 1]" in answer


def test_nmc_question_does_not_promote_unsourced_advice():
    pipeline = build_fake_pipeline()
    doc = Document(
        page_content="डासांची उत्पत्ती सात दिवसांपेक्षा जास्त काळ साठवलेल्या घरघुती पाणी साठे, सिमेंटच्या टाक्या इ. ठिकाणी होते.",
        metadata={"source": "raw/docs/NMC_Nashik_Health_Dept_Mosquito_Control.txt",
                  "classification": "public", "allowed_roles": ["community"],
                  "document_id": "nmc-public", "version_id": "1", "lifecycle_status": "active",
                  "indexing_status": "indexed", "source_type": "reference_document"},
    )
    pipeline.hybrid_retriever.search.return_value = [(doc, 0.9, 0.1)]
    pipeline.reranker.rerank.return_value = ([(doc, 0.9)], 1.0)
    pipeline.parent_child.expand_context.return_value = [doc]
    pipeline.llm.generate.return_value = {
        "success": True, "response": "NMC हळद पाण्यात टाकण्याचा सल्ला देते. [Chunk 1]", "model": "llama3.2:3b"
    }
    result = pipeline.answer("NMC नाशिकमध्ये डेंग्यूबद्दल काय सल्ला देते?", language="mr")
    assert result["capability"] == "RAG"
    assert "हळद" not in result["answer"]
    assert "नेमके प्रतिबंधक उपाय" in result["answer"]
    assert result["metadata"]["localized_recovery"] == "authorized_excerpt_limit"
    assert pipeline.llm.generate.call_count == 1


def test_corrupt_hindi_dengue_word_gets_one_retry_then_source_answer():
    pipeline = build_fake_pipeline()
    doc = Document(
        page_content="Cover, empty and clean domestic water storage containers on a weekly basis.",
        metadata={"source": "raw/docs/WHO_Factsheet_Dengue.txt", "classification": "public",
                  "allowed_roles": ["community"], "document_id": "public-prevention", "version_id": "1",
                  "lifecycle_status": "active", "indexing_status": "indexed", "source_type": "reference_document"},
    )
    pipeline.hybrid_retriever.search.return_value = [(doc, 0.9, 0.1)]
    pipeline.reranker.rerank.return_value = ([(doc, 0.9)], 1.0)
    pipeline.parent_child.expand_context.return_value = [doc]
    broken = {"success": True, "response": "दंगे से बचने के लिए पानी साफ करें। [Chunk 1]", "model": "llama3.2:3b"}
    pipeline.llm.generate.side_effect = [broken, broken]
    result = pipeline.answer("डेंगू से कैसे बचें?", language="hi")
    assert "दंगे" not in result["answer"]
    assert "बर्तन" in result["answer"] and result["sources"]
    assert result["metadata"]["generation_attempts"] == 2
    assert result["metadata"]["localized_recovery"] == "authorized_bounded_facts"
    assert pipeline.llm.generate.call_count == 2


def test_bounded_recovery_cannot_use_restricted_prevention_chunk():
    pipeline = build_fake_pipeline()
    public = Document(
        page_content="Dengue is transmitted by mosquitoes.",
        metadata={"source": "public.txt", "classification": "public", "allowed_roles": ["community"],
                  "document_id": "public", "version_id": "1", "lifecycle_status": "active",
                  "indexing_status": "indexed", "source_type": "reference_document"},
    )
    restricted = Document(
        page_content="Cover, empty and clean domestic water storage containers on a weekly basis.",
        metadata={"source": "restricted.txt", "classification": "sensitive", "allowed_roles": ["admin"],
                  "document_id": "restricted", "version_id": "1", "lifecycle_status": "active",
                  "indexing_status": "indexed", "source_type": "reference_document"},
    )
    pipeline.hybrid_retriever.search.return_value = [(public, 0.9, 0.1), (restricted, 0.8, 0.2)]
    pipeline.reranker.rerank.return_value = ([(public, 0.9), (restricted, 0.8)], 1.0)
    pipeline.parent_child.expand_context.return_value = [public, restricted]
    pipeline.llm.generate.side_effect = [
        {"success": True, "response": "दंगे से बचने के लिए पानी साफ करें।", "model": "llama3.2:3b"},
        {"success": True, "response": "दंगे से बचने के लिए पानी साफ करें।", "model": "llama3.2:3b"},
    ]
    result = pipeline.answer("डेंगू से कैसे बचें?", language="hi")
    assert result["metadata"]["answer_mode"] == "grounded_insufficient"
    assert "हर सप्ताह" not in result["answer"]
    assert not any("restricted" in str(item) for item in result["evidence"])


def test_localized_sql_fallback_keeps_all_values_and_synthetic_disclosure():
    canonical = (SYNTHETIC_DEMO_ANSWER_NOTICE + "\n\nNashik: 992 matching survey records.\n"
                 "- Ward 13 (Mahatma Nagar), 2024-01-02: risk level = Low, House Index = 0.78, "
                 "dengue cases = 1")
    for lang, marker in (("hi", "मिलते-जुलते"), ("mr", "जुळणाऱ्या")):
        answer = localize_structured_text(canonical, lang)
        assert marker in answer and "demo/synthetic" in answer
        assert "Nashik" in answer and "Mahatma Nagar" in answer
        for token in ("992", "13", "2024-01-02", "0.78", "1"):
            assert token in answer
        assert _normalized_numbers(answer) == _normalized_numbers(canonical)
        assert "matching survey records" not in answer


def test_boundary_errors_are_localized_without_changing_english():
    for lang, marker in (("hi", "उपलब्ध नहीं"), ("mr", "उपलब्ध नाही")):
        result = localize_boundary_message(ERROR_TEMPLATES["llm_unavailable"], {"language": lang})
        assert marker in result
    assert localize_boundary_message(ERROR_TEMPLATES["llm_unavailable"], {"language": "en"}) == ERROR_TEMPLATES["llm_unavailable"]
    for lang, marker in (("hi", "इस चैट"), ("mr", "या चॅटमधून")):
        assert marker in localize_boundary_message(ERROR_TEMPLATES["unsupported_capability"], {"language": lang})
    assert "पर्याप्त जानकारी" in localize_boundary_message(REFUSAL_ANSWER, {"language": "hi"})
    assert "पुरेशी माहिती" in localize_boundary_message(REFUSAL_ANSWER, {"language": "mr"})


def test_rag_wrong_language_retry_is_bounded_to_one_generation():
    pipeline = build_fake_pipeline()
    pipeline.llm.generate.side_effect = [
        {"success": True, "response": "Aedes mosquitoes breed in stagnant water containers [Chunk 1].", "model": "llama3.2:3b"},
        {"success": True, "response": "डास साचलेल्या पाण्याच्या भांड्यांत वाढतात. [Chunk 1]", "model": "llama3.2:3b"},
    ]
    result = pipeline.answer("डास कुठे वाढतात?", language="mr")
    assert result["capability"] == "RAG"
    assert result["metadata"]["generation_attempts"] == 2
    assert result["metadata"]["retry_reason"] == "wrong_language"
    assert "पाण्याच्या" in result["answer"]
    assert pipeline.llm.generate.call_count == 2
    first_prompt = pipeline.llm.generate.call_args_list[0].args[0]
    second_prompt = pipeline.llm.generate.call_args_list[1].args[0]
    assert second_prompt.startswith(first_prompt)


def test_hindi_hybrid_outage_retains_authoritative_sql_values_in_hindi():
    pipeline = build_fake_pipeline()
    pipeline.structured_engine.execute_structured_query.return_value = {
        "status": "success",
        "data": [{"ward_id": 5, "ward_name": "Ward 5", "zone": "Satpur", "total_dengue": 42}],
        "provenance": structured_query_provenance(),
    }
    pipeline.llm.generate.return_value = {"success": False, "response": "", "model": "llama3.2:3b"}
    result = pipeline.answer(
        "Which ward has the highest dengue cases and what prevention measures are recommended?",
        language="hi",
    )
    assert result["capability"] == "HYBRID_RAG_SQL"
    assert "42" in result["answer"] and "Satpur" in result["answer"]
    assert "demo/synthetic" in result["answer"]
    assert "Retrieved Technical Guidance" not in result["answer"]
    assert "आधिकारिक" in result["answer"]
    assert pipeline.llm.generate.call_count == 1


def test_water_recovery_uses_authorized_evidence_for_rejected_and_off_topic_answers():
    for question, evidence, reply in [
        ("How do mosquitoes breed?", "Larvae hatch from mosquito eggs and live in water.",
         "The official count in Pune is 999."),
        ("Is stagnant water dangerous?",
         "Adult female Culex mosquitoes lay eggs on the surface of fresh or stagnant water.",
         "Use a window screen."),
    ]:
        pipeline = build_fake_pipeline()
        pipeline.parent_child.expand_context.return_value[0].page_content = "- " + evidence
        pipeline.llm.generate.return_value.update(response=reply, success=True)
        result = pipeline.answer(question, language="en")
        assert result["metadata"]["localized_recovery"] == "authorized_bounded_facts"
        assert "water" in result["answer"] and reply not in result["answer"]
        assert result["sources"] and result["evidence"]


def test_water_recovery_requires_matching_positive_evidence():
    from src.localized_answers import water_context_answer

    question = "How do mosquitoes breed?"
    evidence = Document(page_content="Larvae hatch from mosquito eggs and live in water.")
    unrelated = Document(page_content="Water quality report.")
    assert water_context_answer(question, [], "en") is None
    assert water_context_answer(question, [unrelated], "en") is None
    assert water_context_answer(question, [evidence], "mr") is None
    assert water_context_answer(question, [unrelated, evidence], "en").endswith("[Chunk 2]")
