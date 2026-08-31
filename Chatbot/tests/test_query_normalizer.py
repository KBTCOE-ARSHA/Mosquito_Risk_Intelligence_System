"""
Unit tests for Query Normalizer (src/query_normalizer.py) — Phase 2.3.x.
"""

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.query_normalizer import normalize_query
from src.query_router import route_query


def test_normalize_query_basics():
    res = normalize_query("  Tell me about hotspots in Nashik!  ")
    assert res.raw == "  Tell me about hotspots in Nashik!  "
    assert res.normalized == "tell me about hotspots in nashik"


def test_normalize_query_typos():
    assert normalize_query("Tell me about hostpots in nashik").normalized == "tell me about hotspots in nashik"
    assert normalize_query("Denge cases in nashik").normalized == "dengue cases in nashik"
    assert normalize_query("Maleria reported in July").normalized == "malaria reported in july"
    assert normalize_query("Breto index in ward 5").normalized == "breteau index in ward 5"


def test_normalize_query_hyphens_and_risk():
    assert normalize_query("Show me the high-risk mosquito hotspots").normalized == "show me the high risk mosquito hotspots"
    assert normalize_query("Low-risk wards in Satpur").normalized == "low risk wards in satpur"
    assert normalize_query("Nashik-East zone stats").normalized == "nashik east zone stats"
    assert normalize_query("Breteau-index values").normalized == "breteau index values"
    assert normalize_query("Show hot-spot data").normalized == "show hotspot data"
    assert normalize_query("Show hot-spots data").normalized == "show hotspots data"


def test_normalize_query_ward_canonicalization():
    assert normalize_query("Cases in ward-12").normalized == "cases in ward 12"
    assert normalize_query("Cases in ward no. 12").normalized == "cases in ward 12"
    assert normalize_query("Cases in ward no 12").normalized == "cases in ward 12"
    assert normalize_query("Cases in ward #12").normalized == "cases in ward 12"
    assert normalize_query("How many dengue cases in w12?").normalized == "how many dengue cases in ward 12"


def test_contractions_remain_definition_questions():
    assert normalize_query("What's the Breteau Index?").normalized == "what's the breteau index"
    assert normalize_query("What’s the House Index?").normalized == "what's the house index"
    assert normalize_query("Aedes/Culex comparison").normalized == "aedes/culex comparison"
    assert route_query("What's the Breteau Index?") == "rag"
    assert route_query("What’s the House Index?") == "rag"


def test_hotspot_typos_and_hyphenated_forms_route_as_structured():
    assert route_query("Show hot-spot data in Nashik") == "structured"
    assert route_query("Show hot-spots in Nashik") == "structured"
    assert route_query("Show hostpots in Nashik") == "structured"


def test_normalize_query_edge_cases():
    assert normalize_query("").normalized == ""
    assert normalize_query("   ").normalized == ""
    assert normalize_query(None).normalized == ""
    assert normalize_query(123).normalized == ""


def test_heavy_nashik_typos():
    """Heavier Nashik misspellings beyond 'nashi'."""
    assert normalize_query("nashick dengue report").normalized == "nashik dengue report"
    assert normalize_query("nasheek hotspots").normalized == "nashik hotspots"
    assert normalize_query("naashik malaria cases").normalized == "nashik malaria cases"
    assert normalize_query("nasik dengue").normalized == "nashik dengue"
    assert normalize_query("nashk ward 5").normalized == "nashik ward 5"


def test_locality_typos():
    """Zone/locality typo corrections."""
    assert normalize_query("panchvati dengue cases").normalized == "panchavati dengue cases"
    assert normalize_query("cidko hotspots").normalized == "cidco hotspots"
    assert normalize_query("satpoor zone data").normalized == "satpur zone data"
    assert normalize_query("sidco malaria").normalized == "cidco malaria"
    assert normalize_query("panchawati ward 3").normalized == "panchavati ward 3"


def test_disease_typos():
    """Disease name typo corrections."""
    assert normalize_query("dengoo cases in nashik").normalized == "dengue cases in nashik"
    assert normalize_query("dangue hotspots").normalized == "dengue hotspots"
    assert normalize_query("malariya in panchavati").normalized == "malaria in panchavati"
    assert normalize_query("chickungunya ward 12").normalized == "chikungunya ward 12"
    assert normalize_query("chickengunia report").normalized == "chikungunya report"


def test_metric_typos():
    """Surveillance metric and hotspot typo corrections."""
    assert normalize_query("bretau index ward 5").normalized == "breteau index ward 5"
    assert normalize_query("hotspat data in nashik").normalized == "hotspot data in nashik"
    assert normalize_query("larvel index report").normalized == "larval index report"
    assert normalize_query("containr index").normalized == "container index"
    assert normalize_query("hotsopt in panchavati").normalized == "hotspot in panchavati"


def test_vector_biology_typos():
    """Vector and biology term typo corrections."""
    assert normalize_query("mosqito breeding sites").normalized == "mosquito breeding sites"
    assert normalize_query("aedis mosquito").normalized == "aedes mosquito"
    assert normalize_query("anophles species").normalized == "anopheles species"
    assert normalize_query("temphos dosage").normalized == "temephos dosage"
    assert normalize_query("masquito control").normalized == "mosquito control"


def test_speech_like_noisy_queries():
    """Speech-to-text style distortions and transliterated terms."""
    assert normalize_query("machar breeding nashik").normalized == "mosquito breeding nashik"
    assert normalize_query("machhar control").normalized == "mosquito control"
    assert normalize_query("bukhar dengue ward 12").normalized == "fever dengue ward 12"


def test_phonetic_dedup():
    """Repeated consonant deduplication for domain stems."""
    assert normalize_query("denngue cases").normalized == "dengue cases"
    assert normalize_query("nasshhik hotspots").normalized == "nashik hotspots"
    assert normalize_query("mallaria in ward 5").normalized == "malaria in ward 5"


def test_valid_terms_unchanged():
    """Valid domain terms must NOT be altered by the normalizer."""
    assert normalize_query("dengue cases in nashik").normalized == "dengue cases in nashik"
    assert normalize_query("malaria hotspots panchavati").normalized == "malaria hotspots panchavati"
    assert normalize_query("breteau index ward 12").normalized == "breteau index ward 12"
    assert normalize_query("aedes mosquito breeding").normalized == "aedes mosquito breeding"
    assert normalize_query("chikungunya surveillance").normalized == "chikungunya surveillance"
    assert normalize_query("temephos dosage").normalized == "temephos dosage"
    assert normalize_query("cidco zone stats").normalized == "cidco zone stats"
    assert normalize_query("satpur larval index").normalized == "satpur larval index"


def test_ambiguous_input_unchanged():
    """Ambiguous inputs should remain unchanged — never invent corrections."""
    # These look similar to domain terms but should NOT be corrected
    assert normalize_query("general health query").normalized == "general health query"
    assert normalize_query("water quality report").normalized == "water quality report"
    assert normalize_query("population data").normalized == "population data"
    # Numbers, dates, ward IDs must never be altered
    assert normalize_query("ward 12 cases 2025").normalized == "ward 12 cases 2025"
    assert normalize_query("July 2024 data").normalized == "july 2024 data"


def run_all():
    tests = [
        test_normalize_query_basics,
        test_normalize_query_typos,
        test_normalize_query_hyphens_and_risk,
        test_normalize_query_ward_canonicalization,
        test_normalize_query_edge_cases,
        test_heavy_nashik_typos,
        test_locality_typos,
        test_disease_typos,
        test_metric_typos,
        test_vector_biology_typos,
        test_speech_like_noisy_queries,
        test_phonetic_dedup,
        test_valid_terms_unchanged,
        test_ambiguous_input_unchanged,
    ]
    passed = 0
    for t in tests:
        t()
        print(f"  PASS  {t.__name__}")
        passed += 1
    print(f"\n{passed}/{len(tests)} normalizer tests passed cleanly.")


if __name__ == "__main__":
    run_all()


# ═══════════════════════════════════════════════════════════════════════
# Unicode combining marks (Phase 5.3.1)
#
# Python's \w matches Unicode letters and digits but not marks (Mn/Mc/Me),
# so the punctuation cleanup used to delete Devanagari vowel signs and
# anusvara: "पंचवटी" -> "पंचवट". Devanagari is caseless, so the contract for
# these tokens is `normalized == raw.lower()`.
# ═══════════════════════════════════════════════════════════════════════

MARK_BEARING_TOKENS = [
    "पंचवटी",       # zone name: trailing Mc vowel sign was dropped
    "डेंग्यूचे",     # dengue (oblique): Mn run after the first letter was dropped
    "रुग्णांची",     # patients' (genitive): Mn/Mc run was dropped
    "निर्देशांक",    # indices: anusvara was dropped, splitting the token
]


@pytest.mark.parametrize("token", MARK_BEARING_TOKENS)
def test_devanagari_tokens_keep_their_combining_marks(token):
    """Devanagari is caseless, so normalization must be a no-op for these tokens."""
    assert normalize_query(token).normalized == token.lower()


def test_marathi_sentence_with_multiple_mark_bearing_words_survives():
    question = "पंचवटी मध्ये डेंग्यूचे रुग्णांची संख्या किती आहे"
    assert normalize_query(question).normalized == question


def test_hindi_devanagari_text_survives():
    question = "पंचवटी में डेंगू के मामले कितने हैं"
    assert normalize_query(question).normalized == question


def test_combining_marks_are_preserved_outside_devanagari_too():
    """The fix is general Unicode mark handling, not a Devanagari special case."""
    decomposed_latin = "cafe" + "\u0301"          # 'e' + COMBINING ACUTE ACCENT (Mn)
    assert normalize_query(decomposed_latin).normalized == decomposed_latin

    tamil = "கொசு"                                 # Tamil 'mosquito', carries Mn/Mc marks
    assert normalize_query(tamil).normalized == tamil


def test_punctuation_is_still_stripped_around_devanagari():
    """Preserving marks must not stop real punctuation from being removed."""
    assert normalize_query("पंचवटी।").normalized == "पंचवटी"
    assert normalize_query('"पंचवटी"!!!').normalized == "पंचवटी"
    assert normalize_query("पंचवटी मध्ये रुग्ण किती आहेत?").normalized == "पंचवटी मध्ये रुग्ण किती आहेत"


def test_whitespace_and_ward_canonicalization_still_apply_to_mixed_script():
    assert normalize_query("   पंचवटी    मधील   रुग्ण  ").normalized == "पंचवटी मधील रुग्ण"
    assert normalize_query("ward-12 मधील निर्देशांक").normalized == "ward 12 मधील निर्देशांक"


def test_naive_word_class_regex_would_still_corrupt_devanagari():
    """
    Mutation guard: the pre-fix cleanup deleted marks, and the current code must not.

    If the production helper is ever reverted to the naive substitution, the second
    assertion fails for every token in the corpus.
    """
    naive = re.compile(r"(?<!\w)[^\w\s']+|[^\w\s']+(?!\w)")
    corrupted_by_naive = [t for t in MARK_BEARING_TOKENS if naive.sub(" ", t).strip() != t]
    assert corrupted_by_naive == MARK_BEARING_TOKENS, "the naive regex must corrupt every sample"

    for token in MARK_BEARING_TOKENS:
        assert normalize_query(token).normalized == token, f"{token} lost its marks"
