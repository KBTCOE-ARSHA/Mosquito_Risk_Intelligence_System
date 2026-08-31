"""
P1 + P2 Regression Tests
Focused end-to-end tests for typo resilience and language quality.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.query_normalizer import normalize_query
from src.query_router import route_query
from src.multilingual import detect_language, translate_query_to_english


# ── P1: Typo resilience — noisy queries should still route correctly ──

class TestTypoResilience:
    """Noisy/typo-heavy queries should normalize and route correctly."""

    def test_nashik_typo_routes_structured(self):
        """Heavy Nashik typo still routes to structured."""
        assert route_query("nashick dengue hotspots") == "structured"

    def test_locality_typo_routes_structured(self):
        """Locality typo still routes to structured."""
        assert route_query("panchvati dengue cases") == "structured"
        assert route_query("cidko hotspot data") == "structured"

    def test_disease_typo_routes_correctly(self):
        """Disease typos should not break routing."""
        assert route_query("dangue cases in ward 12") == "structured"
        assert route_query("malariya hotspots july") == "structured"

    def test_metric_typo_routes_correctly(self):
        """Metric typos should route to structured."""
        assert route_query("bretau index in ward 5") == "structured"
        assert route_query("larvel index panchavati") == "structured"

    def test_vector_typo_routes_to_rag(self):
        """Vector biology typos should route to rag."""
        assert route_query("mosqito breeding sites") == "rag"
        assert route_query("aedis life cycle") == "rag"

    def test_speech_noise_routes_correctly(self):
        """Speech-to-text noisy queries should still route."""
        assert route_query("machar breeding nashik") == "rag"

    def test_combined_typos_route_correctly(self):
        """Multiple typos in one query should still route correctly."""
        assert route_query("dengoo hostpots nashick") == "structured"
        assert route_query("hotspat data panchvati") == "structured"

    def test_phonetic_dedup_routes_correctly(self):
        """Doubled consonants in domain terms should normalize and route."""
        assert route_query("denngue cases ward 12") == "structured"
        assert route_query("nasshhik hotspots") == "structured"

    def test_valid_query_unaffected(self):
        """Correctly spelled queries must still route correctly."""
        assert route_query("dengue cases in ward 12") == "structured"
        assert route_query("What is the Breteau Index?") == "rag"
        assert route_query("malaria hotspots in Nashik") == "structured"


# ── P1: Entity preservation ──

class TestEntityPreservation:
    """Numbers, ward IDs, dates must never be altered."""

    def test_numbers_preserved(self):
        norm = normalize_query("ward 12 dengoo cases 2025")
        assert "ward 12" in norm.normalized
        assert "2025" in norm.normalized
        assert "dengue" in norm.normalized

    def test_dates_preserved(self):
        norm = normalize_query("July 2024 hotspat data")
        assert "july 2024" in norm.normalized
        assert "hotspot" in norm.normalized

    def test_ward_id_not_altered(self):
        norm = normalize_query("ward 3 and ward 5 malariya comparison")
        assert "ward 3" in norm.normalized
        assert "ward 5" in norm.normalized
        assert "malaria" in norm.normalized


# ── P2: Language quality ──

class TestLanguageQuality:
    """Language detection and multilingual handling."""

    def test_english_detection_unchanged(self):
        assert detect_language("dengue hotspots in Nashik") == "en"

    def test_marathi_detection_unchanged(self):
        assert detect_language("नाशिक मधील डेंग्यूचे हॉटस्पॉट कोणते आहेत?") == "mr"

    def test_hindi_detection_unchanged(self):
        assert detect_language("नासिक में डेंगू के हॉटस्पॉट कौनसे हैं?") == "hi"

    def test_code_mixed_english_hindi(self):
        """Code-mixed queries should still be detectable."""
        # Code-mixed with Devanagari resolves to a language
        lang = detect_language("Ward 12 में dengue cases कितने हैं?")
        assert lang in ("hi", "mr")  # Should detect Devanagari

    def test_marathi_structured_query_translates(self):
        """Marathi structured query translates and routes correctly."""
        q = "पंचवटीतील डेंग्यूचे रुग्ण किती आहेत?"
        translated = translate_query_to_english(q, "mr")
        assert "Panchavati" in translated
        assert "dengue" in translated
        assert "cases" in translated or "how many" in translated
        route = route_query(normalize_query(translated))
        assert route == "structured"

    def test_hindi_structured_query_translates(self):
        """Hindi structured query translates and routes correctly."""
        q = "नासिक ईस्ट में जुलाई के डेंगू के मामले कितने हैं?"
        translated = translate_query_to_english(q, "hi")
        assert "Nashik East" in translated
        assert "July" in translated
        assert "dengue" in translated

    def test_marathi_rag_query_translates(self):
        """Marathi RAG query translates and routes correctly."""
        q = "एडिस डासांचे प्रजनन ठिकाण कोणते आहे?"
        translated = translate_query_to_english(q, "mr")
        assert "Aedes" in translated
        assert "breeding sites" in translated
        route = route_query(normalize_query(translated))
        assert route == "rag"
