"""
Multilingual & Localization Layer (Phase 3.3)
Mosquito RAG Nashik

Provides language detection, deterministic entity mapping, English query translation
for dual-path routing, and localized prompt/response templates for English, Marathi (मराठी), and Hindi (हिन्दी).
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

# Supported languages
SUPPORTED_LANGUAGES = {"en", "mr", "hi", "auto"}

LANGUAGE_NAMES = {
    "en": "English",
    "mr": "Marathi (मराठी)",
    "hi": "Hindi (हिन्दी)",
}

# Standard Refusal text by language
REFUSAL_ANSWERS = {
    "en": "I don't have enough information in the provided documents.",
    "mr": "याबद्दल पुरेशी माहिती उपलब्ध नाही.",
    "hi": "इसके बारे में पर्याप्त जानकारी उपलब्ध नहीं है।",
}

# Error templates by language
ERROR_TEMPLATES_MULTILINGUAL = {
    "en": {
        "llm_unavailable": "The language model is temporarily unavailable. Please try again shortly.",
        "retrieval_failed": "I was unable to retrieve relevant information for your query. Please rephrase or try again.",
        "db_error": "There was a problem querying the surveillance database. Please try again or contact administrator.",
        "general": "An unexpected error occurred while processing your request. Please try again.",
        "unsupported_capability": "I cannot perform that action or access that capability from this interface.",
        "workflow_mutation_not_executable": "I cannot change records in chat. Authorized staff must use the separate review workflow.",
    },
    "mr": {
        "llm_unavailable": "सध्या सेवा उपलब्ध नाही. कृपया थोड्या वेळाने पुन्हा प्रयत्न करा.",
        "retrieval_failed": "तुमच्या प्रश्नाची माहिती सापडली नाही. कृपया वेगळ्या शब्दांत विचारा.",
        "db_error": "Database मध्ये काहीतरी अडचण आली. कृपया पुन्हा प्रयत्न करा.",
        "general": "काहीतरी चूक झाली. कृपया पुन्हा प्रयत्न करा.",
        "unsupported_capability": "या चॅटमधून ती कृती करता येत नाही किंवा ती माहिती पाहता येत नाही.",
        "workflow_mutation_not_executable": "चॅटमधून नोंदी बदलता येत नाहीत. त्यासाठी अधिकृत कर्मचाऱ्यांनी स्वतंत्र तपासणी प्रक्रिया वापरावी.",
    },
    "hi": {
        "llm_unavailable": "अभी सेवा उपलब्ध नहीं है। कृपया थोड़ी देर बाद फिर से कोशिश करें।",
        "retrieval_failed": "आपके सवाल से जुड़ी जानकारी नहीं मिली। कृपया दूसरे शब्दों में पूछें।",
        "db_error": "Database में कुछ दिक्कत आई है। कृपया फिर से कोशिश करें।",
        "general": "कुछ गड़बड़ हो गई। कृपया फिर से कोशिश करें।",
        "unsupported_capability": "इस चैट से वह काम नहीं किया जा सकता या वह जानकारी नहीं देखी जा सकती।",
        "workflow_mutation_not_executable": "चैट से रिकॉर्ड नहीं बदले जा सकते। इसके लिए अधिकृत कर्मचारियों को अलग समीक्षा प्रक्रिया इस्तेमाल करनी होगी।",
    },
}

# Devanagari digit mapping
DEVANAGARI_DIGITS = {
    "०": "0", "१": "1", "२": "2", "३": "3", "४": "4",
    "५": "5", "६": "6", "७": "7", "८": "8", "९": "9",
}

# Deterministic domain-entity mappings (Devanagari -> English)
# Preserves Ward numbers, dates, indices, diseases, and breeding sites without hallucination
DEVANAGARI_DOMAIN_MAP: Dict[str, str] = {
    # Wards & Zones
    "नाशिक ईस्ट": "Nashik East",
    "नाशिक पूर्व": "Nashik East",
    "नासिक ईस्ट": "Nashik East",
    "नाशिक वेस्ट": "Nashik West",
    "नाशिक पश्चिम": "Nashik West",
    "नासिक वेस्ट": "Nashik West",
    "पंचवटीतील": "Panchavati",
    "पंचवटीत": "Panchavati",
    "पंचवटी": "Panchavati",
    "सिडकोतील": "Cidco",
    "सिडकोत": "Cidco",
    "सिडको": "Cidco",
    "सातपूरमधील": "Satpur",
    "सातपूरात": "Satpur",
    "सातपुरत": "Satpur",
    "सातपूर": "Satpur",
    "सातपुर": "Satpur",
    "नाशिक रोड": "Nashik Road",
    "नासिक रोड": "Nashik Road",
    "वॉर्डातील": "ward",
    "वॉर्डात": "ward",
    "वार्डात": "ward",
    "प्रभागातील": "ward",
    "प्रभागात": "ward",
    "वॉर्ड": "ward",
    "वार्ड": "ward",
    "प्रभाग": "ward",
    "झोनमधील": "zone",
    "झोनत": "zone",
    "झोन": "zone",
    # Months
    "जानेवारी": "January",
    "जनवरी": "January",
    "फेब्रुवारी": "February",
    "फरवरी": "February",
    "मार्च": "March",
    "एप्रिल": "April",
    "अप्रैल": "April",
    "मे": "May",
    "मई": "May",
    "जून": "June",
    "जुलै": "July",
    "जुलाई": "July",
    "ऑगस्ट": "August",
    "अगस्त": "August",
    "सप्टेंबर": "September",
    "सितंबर": "September",
    "ऑक्टोबर": "October",
    "अक्टूबर": "October",
    "नोव्हेंबर": "November",
    "नवंबर": "November",
    "डिसेंबर": "December",
    "दिसंबर": "December",
    # Query operators (ranking / aggregation / comparison). Deterministic routing keys on
    # these English words, so each Hindi/Marathi spelling must map to the same one.
    "सबसे ज्यादा": "highest",
    "सबसे ज़्यादा": "highest",
    "सबसे अधिक": "highest",
    "सर्वात जास्त": "highest",
    "सर्वाधिक": "highest",
    "सर्वात अधिक": "highest",
    "सबसे कम": "lowest",
    "सर्वात कमी": "lowest",
    "सबसे निम्न": "lowest",
    "शीर्ष": "top",
    "कुल": "total",
    "एकूण": "total",
    "औसत": "average",
    "सरासरी": "average",
    "तुलना करें": "compare",
    "तुलना करा": "compare",
    "तुलना": "compare",
    "कोणत्या": "which",
    "कोणता": "which",
    "कोणती": "which",
    "कोणते": "which",
    "कौनसा": "which",
    "कौनसी": "which",
    "किस": "which",
    "वॉर्डमध्ये": "ward",
    "वार्डमध्ये": "ward",
    "रुग्णांनुसार": "cases by",
    "के अनुसार": "by",
    # Metrics & Indices
    "अळ्यांचे निर्देशांक": "larval index",
    "अळी निर्देशांक": "larval index",
    "लार्वा सूचकांक": "larval index",
    "लार्वा इंडेक्स": "larval index",
    "हाउस इंडेक्स": "house index",
    "गृह निर्देशांक": "house index",
    "गृह सूचकांक": "house index",
    "ब्रेटाऊ इंडेक्स": "breteau index",
    "ब्रेतॉव सूचकांक": "breteau index",
    "ब्रेटो इंडेक्स": "breteau index",
    "कंटेनर इंडेक्स": "container index",
    "पात्र निर्देशांक": "container index",
    "प्युपल इंडेक्स": "pupal index",
    "प्यूपा सूचकांक": "pupal index",
    # Diseases & Cases (with inflection suffixes)
    "डेंग्यूचे": "dengue",
    "डेंग्यूच्या": "dengue",
    "डेंग्यूचा": "dengue",
    "डेंग्यूची": "dengue",
    "डेंग्युचे": "dengue",
    "डेंग्यू": "dengue",
    "डेंग्यु": "dengue",
    "डेंगू": "dengue",
    "मलेरियाचे": "malaria",
    "मलेरियाच्या": "malaria",
    "मलेरियाचा": "malaria",
    "मलेरिया": "malaria",
    "मलेरीया": "malaria",
    "चिकुनगुनिया": "chikungunya",
    "चिकनगुनिया": "chikungunya",
    "रुग्णांची संख्या": "cases",
    "रुग्णसंख्या": "cases",
    "रुग्णांची": "cases",
    "रुग्ण": "cases",
    "केसेस": "cases",
    "मामले": "cases",
    "मामलों": "cases",
    "किती आहेत": "how many",
    "किती": "how many",
    "हॉटस्पॉट": "hotspots",
    "हॉटस्पॉट्स": "hotspots",
    "हॉट स्पॉट": "hotspots",
    # Vectors & Biology
    "एडिस": "Aedes",
    "एडीज": "Aedes",
    "ॲनोफिलीस": "Anopheles",
    "एनोफलीज": "Anopheles",
    "क्युलेक्स": "Culex",
    "क्यूलेक्स": "Culex",
    "डासांची": "mosquito",
    "पैदास": "breeding",
    "थांबवायची": "prevent",
    "बचें": "prevent",
    "नाशिकमध्ये": "Nashik",
    "डास": "mosquito",
    "डासांचे": "mosquito",
    "मच्छर": "mosquito",
    "मच्छरों": "mosquitoes",
    "प्रजननाचे": "breeding sites",
    "प्रजननाच्या": "breeding sites",
    "प्रजनन": "breeding sites",
    "उत्पत्ती स्थान": "breeding sites",
    "प्रजनन स्थल": "breeding sites",
    "अंडी": "eggs",
    "फवारणी": "spray schedule",
    "छिड़काव": "spray schedule",
    "मार्गदर्शक": "guidelines",
    "दिशा-निर्देश": "guidelines",
    "दिशानिर्देश": "guidelines",
    "नियंत्रण": "control measures",
    "रोकथाम": "prevention",
    # Question topics. Without these the untranslated words (e.g. लक्षण) matched the
    # Marathi NMC page lexically and outranked the English WHO/CDC/NCVBDC sources.
    "लक्षणे": "symptoms",
    "लक्षणं": "symptoms",
    "लक्षण": "symptoms",
    "फैलता": "spread",
    "फैलती": "spread",
    "फैलते": "spread",
    "पसरतो": "spread",
    "पसरतात": "spread",
    "प्रसार": "transmission",
    "उपचार": "treatment",
    "इलाज": "treatment",
    "बचाव": "prevention",
    "प्रतिबंध": "prevention",
    "ताप": "fever",
    "बुखार": "fever",
    "मच्छरदानी": "mosquito net",
    # Region (the state-wise NCVBDC tables are English)
    "महाराष्ट्रातील": "Maharashtra",
    "महाराष्ट्रात": "Maharashtra",
    "महाराष्ट्र": "Maharashtra",
}


def detect_language(text: str) -> str:
    """
    Detect whether text is English ('en'), Marathi ('mr'), or Hindi ('hi').

    Devanagari script presence activates Marathi/Hindi detection.
    Default fallback for Devanagari text in Nashik context is Marathi ('mr').
    """
    if not text or not isinstance(text, str):
        return "en"

    # Check for Devanagari script characters (\u0900-\u097F)
    devanagari_chars = re.findall(r"[\u0900-\u097F]", text)
    if not devanagari_chars:
        return "en"

    lowered = text.lower()

    # Distinctive Marathi vocabulary indicators
    marathi_markers = [
        "आहे", "आहेत", "काय", "मधील", "कोणते", "कोणता", "कोणती",
        "संख्या", "महिना", "सर्वात", "कमी", "जास्त", "इथे", "बद्दल",
        "सांगा", "ठिकाण", "प्रमाण", "रुग्ण", "झाले", "प्रजाती", "फवारणी",
        "वॉर्ड", "मार्गदर्शक", "माहिती", "म्हणजे", "कसे", "कशी", "मध्ये", "थांबवायची", "शकतोस", "करायची",
        "आजचे", "अधिकृत", "दाखवा", "वाचायचे", "डेंग्यूपासून",
        "माझे", "तुम्ही", "साठवते", "करू", "शकता",
    ]

    # Distinctive Hindi vocabulary indicators
    hindi_markers = [
        "है", "हैं", "क्या", "में", "कौनसा", "कौनसी", "संख्या",
        "महीना", "सबसे", "कम", "ज्यादा", "बताएं", "जानकारी",
        "स्थान", "प्रजाति", "छिड़काव", "वार्ड", "दिशा-निर्देश", "सूचना",
        "कैसी", "कैसे", "किस", "के", "का", "की", "को", "से", "दिखाइए", "दिखाओ",
        "आधिकारिक", "कहाँ", "रोकें", "बचें"
    ]

    # Whole tokens prevent Hindi "कम" inside Marathi "नाशिकमध्ये".
    def marker_count(markers):
        return sum(
            bool(re.search(rf"(?<![\u0900-\u097F]){re.escape(marker)}(?![\u0900-\u097F])", lowered))
            for marker in markers
        )

    marathi_score = marker_count(marathi_markers)
    hindi_score = marker_count(hindi_markers)

    if hindi_score > marathi_score:
        return "hi"

    return "mr"


def _build_english_to_devanagari_forms() -> Dict[str, tuple]:
    """Invert DEVANAGARI_DOMAIN_MAP so one canonical term keeps all its spellings."""
    reverse: Dict[str, list] = {}
    for devanagari, english in DEVANAGARI_DOMAIN_MAP.items():
        reverse.setdefault(english.lower(), []).append(devanagari)
    return {english: tuple(forms) for english, forms in reverse.items()}


# Canonical English term -> every Devanagari spelling that maps to it. Derived from
# DEVANAGARI_DOMAIN_MAP so the vocabulary keeps exactly one source of truth.
ENGLISH_TO_DEVANAGARI_FORMS: Dict[str, tuple] = _build_english_to_devanagari_forms()


def localized_entity_forms(english_entity: str) -> tuple:
    """Return the localized spellings of a canonical English entity, or ()."""
    if not isinstance(english_entity, str):
        return ()
    return ENGLISH_TO_DEVANAGARI_FORMS.get(english_entity.strip().lower(), ())


def convert_devanagari_digits(text: str) -> str:
    """Convert Devanagari digits (०-९) to ASCII digits (0-9)."""
    for dev_digit, ascii_digit in DEVANAGARI_DIGITS.items():
        text = text.replace(dev_digit, ascii_digit)
    return text


# Devanagari letters, vowel signs and combining marks — excluding the danda ।॥ (U+0964-5)
# and the digits (U+0966-F), which convert_devanagari_digits() has already stripped.
_DEVANAGARI_WORD = "\u0900-\u0963\u0966-\u097F"


def _compile_domain_patterns() -> tuple:
    """Longest-phrase-first patterns that only fire on a whole Devanagari token.

    Plain str.replace() matched inside larger words, so the postposition में was
    rewritten as "Mayं" via the month मे and silently added month=May to the query.
    The lookarounds require that no further Devanagari letter or mark sits on either
    side, so only standalone terms and the inflections listed above are translated.
    """
    return tuple(
        (
            re.compile(
                f"(?<![{_DEVANAGARI_WORD}]){re.escape(dev)}(?![{_DEVANAGARI_WORD}])"
            ),
            eng,
        )
        for dev, eng in sorted(
            DEVANAGARI_DOMAIN_MAP.items(), key=lambda x: len(x[0]), reverse=True
        )
    )


DOMAIN_PATTERNS: tuple = _compile_domain_patterns()


def translate_query_to_english(
    query: str,
    source_lang: str,
    llm: Optional[Any] = None,
) -> str:
    """
    Translate a Marathi or Hindi query into clean English for routing and retrieval,
    preserving exact numbers, ward names, dates, and metrics.
    """
    if not query or source_lang == "en":
        return query

    # Recognize help before model translation; translation cannot redefine intent.
    from src.system_intent import is_system_intent
    if is_system_intent(query):
        return "what can you do"

    # 1. Convert Devanagari digits to ASCII digits first (e.g. १२ -> 12)
    normalized_query = convert_devanagari_digits(query)

    # 2. Apply deterministic domain entity replacements (longest phrases first)
    translated_text = normalized_query
    has_domain_match = False
    for pattern, eng_phrase in DOMAIN_PATTERNS:
        replaced, count = pattern.subn(eng_phrase, translated_text)
        if count:
            translated_text = replaced
            has_domain_match = True

    # Mixed-script questions already containing canonical domain terms need no
    # model translation. Preserve the original question for deterministic routing.
    from src.query_router import NEUTRAL_VOCAB
    if any(re.search(rf"\b{re.escape(term)}\b", translated_text.lower()) for term in NEUTRAL_VOCAB):
        has_domain_match = True

    # 3. Optional LLM refinement if available and no deterministic domain entities were matched
    devanagari_remains = bool(re.findall(r"[\u0900-\u097F]", translated_text))
    if not has_domain_match and devanagari_remains and llm and hasattr(llm, "is_available") and llm.is_available():
        try:
            lang_name = LANGUAGE_NAMES.get(source_lang, "Marathi/Hindi")
            prompt = (
                f"Translate the following public health question from {lang_name} to simple English for database search. "
                f"Keep Ward numbers, dates, and metric names exact. Respond ONLY with the translated English text.\n\n"
                f"Question: \"{query}\"\nEnglish:"
            )
            from src.request_timing import span as timing_span
            with timing_span("translation_generation"):
                res = llm.generate(prompt)
            if res.get("success") and res.get("response"):
                llm_translated = res["response"].strip().strip('"')
                if llm_translated:
                    # Enforce ASCII digits on LLM output too
                    return convert_devanagari_digits(llm_translated)
        except Exception:
            pass

    return translated_text


# Hindi/Marathi grammatical words left over after domain translation. They carry no
# topic, but in the English-only embedding and BM25 they pulled mixed-script queries
# toward the one Devanagari page in the corpus. Used for retrieval text only; routing
# and the fallback gates still see the full translated question.
_DEVANAGARI_FUNCTION_WORDS = (
    "क्या", "है", "हैं", "था", "थे", "थी", "कैसे", "कैसी", "कैसा", "के", "की", "का", "को",
    "में", "से", "पर", "और", "या", "कौन", "कौनसा", "कौनसी", "किस", "कितने", "कितनी",
    "होता", "होती", "होते", "जाता", "जाती", "करें", "करना", "लिए", "बताएं", "बताइए",
    "काय", "आहे", "आहेत", "कोणती", "कोणते", "कोणता", "कसे", "कशी", "कसा", "मध्ये",
    "होता", "होती", "सांगा", "बद्दल", "साठी", "आणि", "किंवा", "करते", "करतात",
)
_FUNCTION_WORD_PATTERN = re.compile(
    f"(?<![{_DEVANAGARI_WORD}])(?:{'|'.join(map(re.escape, sorted(set(_DEVANAGARI_FUNCTION_WORDS), key=len, reverse=True)))})"
    f"(?![{_DEVANAGARI_WORD}])"
)


def retrieval_query(text: str) -> str:
    """Drop Devanagari function words from a translated question for search only."""
    if not isinstance(text, str) or not text:
        return text
    if not _FUNCTION_WORD_PATTERN.search(text):
        return text
    stripped = re.sub(r"\s+", " ", _FUNCTION_WORD_PATTERN.sub(" ", text)).strip(" ?।")
    return stripped or text


def get_refusal_answer(lang: str = "en") -> str:
    """Get standard refusal answer for the given language."""
    return REFUSAL_ANSWERS.get(lang, REFUSAL_ANSWERS["en"])


def get_error_answer(error_type: str = "general", lang: str = "en") -> str:
    """Get standardized error answer for the given language."""
    templates = ERROR_TEMPLATES_MULTILINGUAL.get(lang, ERROR_TEMPLATES_MULTILINGUAL["en"])
    return templates.get(error_type, templates["general"])
