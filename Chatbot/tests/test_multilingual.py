"""
Multilingual & Localization Regression Tests (Phase 3.3)
Mosquito RAG Nashik
"""

import pytest
from src.multilingual import (
    detect_language,
    convert_devanagari_digits,
    translate_query_to_english,
    get_refusal_answer,
    get_error_answer,
    localized_entity_forms,
)
from src.query_normalizer import normalize_query
from src.query_router import route_query
# Imported at module scope on purpose: tests/test_ui_smoke.py swaps sys.modules["src.main"]
# for a MagicMock at import time, so a function-local import would pick up the mock.
from src.main import extract_structured_intent


class MockLLMOffline:
    def is_available(self):
        return False


def test_detect_language_english():
    assert detect_language("What are the primary breeding sites for Aedes mosquitoes?") == "en"
    assert detect_language("What are the larval indices in Nashik East in July?") == "en"
    assert detect_language("") == "en"
    assert detect_language(None) == "en"


def test_detect_language_marathi():
    assert detect_language("नाशिक ईस्ट मधील जुलै मधील अळ्यांचे निर्देशांक काय आहेत?") == "mr"
    assert detect_language("एडिस डासांचे मुख्य प्रजननाचे ठिकाण कोणते आहे?") == "mr"
    assert detect_language("डेंग्यूच्या केसेस सांगा") == "mr"


def test_detect_language_hindi():
    assert detect_language("नासिक ईस्ट में जुलाई के लार्वा सूचकांक क्या हैं?") == "hi"
    assert detect_language("एडीज मच्छरों के मुख्य प्रजनन स्थल कौन से हैं?") == "hi"
    assert detect_language("डेंगू के मामलों की जानकारी दें") == "hi"


def test_convert_devanagari_digits():
    assert convert_devanagari_digits("वॉर्ड १२") == "वॉर्ड 12"
    assert convert_devanagari_digits("२०२५") == "2025"
    assert convert_devanagari_digits("जुलै २०२४") == "जुलै 2024"


def test_scope_preservation_marathi_structured():
    marathi_query = "नाशिक ईस्ट मधील जुलै मधील अळ्यांचे निर्देशांक काय आहेत?"
    translated = translate_query_to_english(marathi_query, "mr", llm=MockLLMOffline())

    # Scope verification: Ward name, Month, and Metric MUST be mapped accurately
    assert "Nashik East" in translated
    assert "July" in translated
    assert "larval index" in translated

    norm = normalize_query(translated)
    route = route_query(norm)
    assert route == "structured"


def test_scope_preservation_hindi_structured():
    hindi_query = "नासिक ईस्ट में जुलाई के लार्वा सूचकांक क्या हैं?"
    translated = translate_query_to_english(hindi_query, "hi", llm=MockLLMOffline())

    # Scope verification
    assert "Nashik East" in translated
    assert "July" in translated
    assert "larval index" in translated

    norm = normalize_query(translated)
    route = route_query(norm)
    assert route == "structured"


def test_marathi_rag_question_routing():
    marathi_rag = "एडिस डासांचे मुख्य प्रजननाचे ठिकाण कोणते आहे?"
    translated = translate_query_to_english(marathi_rag, "mr", llm=MockLLMOffline())
    
    assert "Aedes" in translated
    assert "breeding sites" in translated

    norm = normalize_query(translated)
    route = route_query(norm)
    assert route == "rag"


def test_hindi_rag_question_routing():
    hindi_rag = "एडीज मच्छरों के मुख्य प्रजनन स्थल कौन से हैं?"
    translated = translate_query_to_english(hindi_rag, "hi", llm=MockLLMOffline())

    assert "Aedes" in translated
    assert "breeding sites" in translated

    norm = normalize_query(translated)
    route = route_query(norm)
    assert route == "rag"


def test_explicit_language_selection_and_refusals():
    assert get_refusal_answer("en") == "I don't have enough information in the provided documents."
    assert "पुरेशी माहिती उपलब्ध नाही" in get_refusal_answer("mr")
    assert "पर्याप्त जानकारी उपलब्ध नहीं है" in get_refusal_answer("hi")


def test_localized_error_templates():
    assert "temporarily unavailable" in get_error_answer("llm_unavailable", "en")
    assert "उपलब्ध नाही" in get_error_answer("llm_unavailable", "mr")
    assert "उपलब्ध नहीं" in get_error_answer("llm_unavailable", "hi")


def test_english_regression_untouched():
    en_query = "What are the primary breeding sites for Aedes mosquitoes?"
    translated = translate_query_to_english(en_query, "en")
    assert translated == en_query

    norm = normalize_query(en_query)
    assert route_query(norm) == "rag"


def test_refusal_conversational_tone():
    """Refusal strings should be conversational, not bureaucratic."""
    mr_refusal = get_refusal_answer("mr")
    hi_refusal = get_refusal_answer("hi")
    # Should still contain the key semantic phrases
    assert "पुरेशी माहिती उपलब्ध नाही" in mr_refusal
    assert "पर्याप्त जानकारी उपलब्ध नहीं है" in hi_refusal
    # Should NOT contain overly formal/bureaucratic terms
    assert "दस्तऐवज" not in mr_refusal  # "documents" — too formal
    assert "दस्तावेजों" not in hi_refusal  # "documents" — too formal


def test_error_templates_conversational_tone():
    """Error templates should use simple, natural language."""
    mr_err = get_error_answer("llm_unavailable", "mr")
    hi_err = get_error_answer("llm_unavailable", "hi")
    # Marathi should use simpler words
    assert "उपलब्ध नाही" in mr_err
    # Hindi should use simpler words
    assert "उपलब्ध नहीं" in hi_err


def test_english_behavior_unchanged():
    """English refusals and errors must remain unchanged."""
    assert get_refusal_answer("en") == "I don't have enough information in the provided documents."
    assert "temporarily unavailable" in get_error_answer("llm_unavailable", "en")
    assert "unable to retrieve" in get_error_answer("retrieval_failed", "en")


# ── Localized entity forms (Phase 5.3.2) ──

def test_every_canonical_zone_has_localized_forms():
    """Each zone the structured intent can produce must be recognisable in Devanagari."""
    for zone in ("Panchavati", "Cidco", "Satpur", "Nashik East", "Nashik West", "Nashik Road"):
        forms = localized_entity_forms(zone)
        assert forms, f"{zone} has no localized spelling in the domain map"
        for form in forms:
            assert form != zone, "localized forms must not repeat the English spelling"


def test_localized_entity_forms_is_case_insensitive_and_fails_safe():
    assert localized_entity_forms("panchavati") == localized_entity_forms("Panchavati")
    assert "\u092a\u0902\u091a\u0935\u091f\u0940" in localized_entity_forms("Panchavati")
    assert localized_entity_forms("Atlantis") == ()
    assert localized_entity_forms(None) == ()


# ── Hindi postposition / month collision (Phase 5.3.x) ──

HINDI_POSTPOSITION_QUERY = "सिडको में डेंगू के मामले कितने हैं?"


def test_hindi_postposition_does_not_become_a_month():
    """में (in) contains मे (May) but must never be translated as a month."""
    translated = translate_query_to_english(HINDI_POSTPOSITION_QUERY, "hi", llm=MockLLMOffline())

    assert "Cidco" in translated
    assert "dengue" in translated
    assert "cases" in translated
    # The month must not leak in, and the postposition must survive intact.
    assert "May" not in translated
    assert "में" in translated


def test_hindi_postposition_query_acquires_no_month_filter():
    """The end-to-end structured intent must carry no month for a query with no month."""
    translated = translate_query_to_english(HINDI_POSTPOSITION_QUERY, "hi", llm=MockLLMOffline())
    norm = normalize_query(translated)
    assert route_query(norm) == "structured"

    intent = extract_structured_intent(norm)
    assert intent.month is None
    assert intent.zones == ("Cidco",)
    assert intent.disease_columns == ("dengue_cases",)


def test_standalone_hindi_and_marathi_months_still_map():
    """Real month tokens keep working — मे/मई (May) plus another existing mapping."""
    assert "May" in translate_query_to_english(
        "पंचवटी मधील मे महिन्याचे डेंग्यूचे रुग्ण", "mr", llm=MockLLMOffline()
    )
    assert "May" in translate_query_to_english(
        "सिडको मई के डेंगू मामले", "hi", llm=MockLLMOffline()
    )
    assert "July" in translate_query_to_english(
        "सिडको में जुलाई के डेंगू मामले", "hi", llm=MockLLMOffline()
    )


def test_domain_terms_are_not_replaced_inside_larger_devanagari_words():
    """Whole-token matching, not substring matching — the general form of the में bug."""
    # Unlisted inflections must stay intact; explicitly listed forms still map.
    assert "mosquito" not in translate_query_to_english("डासांमुळे त्रास", "mr", llm=MockLLMOffline())
    assert "mosquito" in translate_query_to_english("एडिस डासांचे", "mr", llm=MockLLMOffline())


# ── Hindi prevention/guidelines vocabulary (Phase 5.5.2) ──

class TestHindiPreventionGuidelinesReachEnglish:
    """The reranker is an English-only cross-encoder, so the query it sees must be English.

    GOLD-M03 previously reached it as "mosquito रोकथाम दिशानिर्देश क्या हैं?" — only मच्छर
    was mapped, so ms-marco-MiniLM scored a mostly-Devanagari string and could not
    discriminate (top-two gap 0.03, expected document at final rank 5).
    """

    M03 = "मच्छर रोकथाम दिशानिर्देश क्या हैं?"

    def test_a_domain_terms_reach_english(self):
        translated = translate_query_to_english(self.M03, "hi", llm=MockLLMOffline())
        assert "mosquito" in translated
        assert "prevention" in translated
        assert "guidelines" in translated

    def test_b_no_domain_devanagari_survives_to_the_reranker(self):
        """Only grammar words may remain; no content term may stay in Devanagari."""
        translated = translate_query_to_english(self.M03, "hi", llm=MockLLMOffline())
        for content_term in ("मच्छर", "रोकथाम", "दिशानिर्देश"):
            assert content_term not in translated
        # Phase 5.3.1 deliberately preserves grammar words rather than guessing at them.
        assert "क्या" in translated and "हैं" in translated

    def test_unhyphenated_and_hyphenated_guidelines_both_map(self):
        """The map already had दिशा-निर्देश; the unhyphenated spelling is a distinct string."""
        assert "guidelines" in translate_query_to_english("दिशा-निर्देश", "hi", llm=MockLLMOffline())
        assert "guidelines" in translate_query_to_english("दिशानिर्देश", "hi", llm=MockLLMOffline())

    def test_prevention_is_distinct_from_control_measures(self):
        """रोकथाम (prevention) and नियंत्रण (control measures) must not be conflated."""
        assert "prevention" in translate_query_to_english("रोकथाम", "hi", llm=MockLLMOffline())
        assert "control measures" in translate_query_to_english("नियंत्रण", "hi", llm=MockLLMOffline())

    def test_c_existing_multilingual_translations_are_unaffected(self):
        """The other seven Devanagari golden queries keep their established output."""
        unchanged = {
            "नाशिक ईस्ट मधील जुलै मधील अळ्यांचे निर्देशांक काय आहेत?": ("Nashik East", "July", "larval index"),
            "पंचवटीतील डेंग्यूचे रुग्ण किती आहेत?": ("Panchavati", "dengue", "cases"),
            "नासिक ईस्ट में जुलाई के लार्वा सूचकांक क्या हैं?": ("Nashik East", "July", "larval index"),
            "सिडको में डेंगू के मामले कितने हैं?": ("Cidco", "dengue", "cases"),
        }
        for query, expected_terms in unchanged.items():
            translated = translate_query_to_english(query, detect_language(query), llm=MockLLMOffline())
            for term in expected_terms:
                assert term in translated, (query, term)
            assert "May" not in translated

    def test_d_english_queries_remain_byte_identical(self):
        for query in (
            "What are the primary breeding sites for Aedes mosquitoes?",
            "Which ward has the highest Breteau Index and what larvicide should be applied?",
        ):
            assert translate_query_to_english(query, "en", llm=MockLLMOffline()) == query


def test_topic_words_translate_so_english_sources_are_retrieved():
    """Untranslated लक्षण/फैलता matched the Marathi NMC page and produced Marathi
    answers to Hindi questions; topic words and the state name are now mapped."""
    from src.multilingual import translate_query_to_english

    assert translate_query_to_english("डेंगू के लक्षण क्या हैं?", "hi") == "dengue के symptoms क्या हैं?"
    assert "spread" in translate_query_to_english("मलेरिया कैसे फैलता है?", "hi")
    assert translate_query_to_english("महाराष्ट्रात 2024 मध्ये डेंग्यूचे किती रुग्ण होते?", "mr").startswith("Maharashtra 2024")
    # Whole-token matching: तापमान (temperature) is not ताप (fever).
    assert "fever" not in translate_query_to_english("तापमान किती आहे", "mr")
