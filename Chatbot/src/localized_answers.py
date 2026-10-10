"""Bounded localization of authorized facts and deterministic server messages.

These templates introduce no knowledge: every educational sentence needs its
positive supporting phrase in already-authorized evidence. No model translates
structured values, names or provenance.
"""
import re
from src.multilingual import get_error_answer, get_refusal_answer
from src.provenance import SYNTHETIC_DEMO_ANSWER_NOTICE


def language_instruction(language):
    if language not in ('mr', 'hi'):
        return ''
    name = 'Marathi (मराठी)' if language == 'mr' else 'Hindi (हिन्दी)'
    glossary = 'mosquito = डास; dengue = डेंग्यू; water = पाणी' if language == 'mr' else 'mosquito = मच्छर; dengue = डेंगू; water = पानी'
    return (
        f'FINAL LANGUAGE RULE: Answer entirely in {name}, in 2 or 3 short sentences. '
        'Only proper names, organization names, source titles, citations and technical metric names may stay in English. '
        'Preserve numbers, dates and ward/zone names exactly. Grounding rules still take precedence. '
        f'Terminology: {glossary}. Never use दंगे for dengue. '
        'Do not add medicines, spraying, plants or unrelated treatment to a household prevention answer.'
    )


def prevention_question(question):
    value = question.lower()
    return bool(re.search(r'prevent|रोक|बच|थांब|वाच|प्रतिबंध|सल्ला|advice', value)) and bool(
        re.search(r'mosquito|dengue|breeding|डास|डेंग|मच्छर|प्रजनन', value)) and not bool(
        re.search(r'treat|dosage|dose|उपचार|इलाज|खुराक', value))


# Positive phrases from the governed WHO/CDC/NCVBDC/NMC corpus, with exact
# localized meanings. Deliberately not a machine translation vocabulary.
_FACTS = (
    ('empty', r'emptying and drying the water containers once in a week|emptying and cleaning containers that contain water on a weekly basis|cover, empty and clean domestic water storage containers on a weekly basis',
     'आठवड्यातून एकदा पाण्याची भांडी रिकामी करा आणि स्वच्छ ठेवा.',
     'हर सप्ताह पानी के बर्तन खाली करें और साफ रखें.'),
    ('cover', r'cover, empty and clean domestic water storage containers|proper covering of stored water|cover.*?water storage containers',
     'पाणी साठवण्याची भांडी झाकून ठेवा.', 'पानी रखने के बर्तन ढककर रखें.'),
    ('waste', r'dispose of solid waste properly and remove artificial habitats that can hold water',
     'पाणी साचू शकणाऱ्या टाकाऊ वस्तू काढा आणि कचऱ्याची योग्य विल्हेवाट लावा.',
     'पानी जमा होने वाली बेकार वस्तुएँ हटाएँ और कचरे का सही निपटान करें.'),
    ('repellent', r'use mosquito repellents on skin and clothing|mosquito repellents \(containing',
     'डासांपासून बचावासाठी रिपेलंट वापरा.', 'मच्छरों से बचाव के लिए रिपेलेंट इस्तेमाल करें.'),
    ('clothes', r'clothes that cover as much of your body as possible|wear long-sleeved shirts and long pants',
     'अंग झाकणारे कपडे घाला.', 'शरीर को ढकने वाले कपड़े पहनें.'),
    ('screens', r'window screens|stay in well-screened areas',
     'खिडक्यांना जाळ्या लावा.', 'खिड़कियों पर जाली लगाएँ.'),
)
_EN_FACTS = {
    'empty': 'Empty and clean domestic water containers weekly.',
    'cover': 'Keep stored water containers covered.',
    'waste': 'Remove waste items that can hold water and dispose of solid waste properly.',
    'repellent': 'Use mosquito repellent to avoid bites.',
    'clothes': 'Wear clothing that covers your body to avoid bites.',
    'screens': 'Use window screens to avoid bites.',
}


def prevention_facts(question, documents, language):
    if language not in ('en', 'mr', 'hi') or not prevention_question(question):
        return []
    nmc = bool(re.search(r'\bnmc\b|महानगरपालिका', question, re.I))
    facts = []
    for key, pattern, mr, hi in _FACTS:
        for i, doc in enumerate(documents, 1):
            meta = getattr(doc, 'metadata', {}) or {}
            source = str(meta.get('source', '') or meta.get('doc_name', ''))
            if nmc and 'NMC_' not in source:
                continue
            content = str(getattr(doc, 'page_content', '') or '')
            match = re.search(pattern, content, re.I)
            if match and not re.search(r'\b(?:not|never)\s*$', content[max(0, match.start()-12):match.start()], re.I):
                text = _EN_FACTS[key] if language == 'en' else mr if language == 'mr' else hi
                facts.append({'key': key, 'text': text, 'chunk': i, 'support': match.group(0)})
                break
    return facts


def render_prevention_facts(facts):
    return ' '.join(f"{fact['text']} [Chunk {fact['chunk']}]" for fact in facts[:3])


def bounded_rag_answer(question, documents, language):
    """Answer only narrow cases with directly matched authorized source phrases."""
    if language not in ('en', 'mr', 'hi'):
        return None
    facts = prevention_facts(question, documents, language)
    if facts:
        return render_prevention_facts(facts)
    lowered = question.casefold()
    if language in ('mr', 'hi') and re.search(r'\bnmc\b|महानगरपालिका', lowered) and re.search(r'सल्ला|advice|सलाह', lowered):
        for i, doc in enumerate(documents, 1):
            source = str((getattr(doc, 'metadata', {}) or {}).get('source', ''))
            content = str(getattr(doc, 'page_content', '') or '')
            if 'NMC_' in source and re.search(r'डासांची उत्पत्ती.*?साठवलेल्या घरघुती पाणी', content, re.S):
                sentence = ('NMCच्या या उताऱ्यानुसार घरात साठवलेल्या पाण्यात डासांची पैदास होऊ शकते. '
                            'नेमके प्रतिबंधक उपाय या मिळालेल्या उताऱ्यात दिलेले नाहीत.' if language == 'mr' else
                            'NMC के इस अंश के अनुसार घर में जमा पानी में मच्छर पनप सकते हैं। '
                            'मिले हुए अंश में बचाव के विशिष्ट उपाय नहीं दिए गए हैं।')
                return f'{sentence} [Chunk {i}]'
    if language in ('mr', 'hi') and re.search(r'dengue|डेंग', lowered) and re.search(r'क्या है|काय आहे|what is', lowered):
        for i, doc in enumerate(documents, 1):
            content = str(getattr(doc, 'page_content', '') or '')
            if re.search(r'Dengue is a viral infection caused by the dengue virus.*?transmitted to humans through the bite of infected mosquitoes', content, re.I | re.S):
                sentence = ('डेंग्यू हा डेंग्यू विषाणूमुळे होणारा संसर्ग आहे; संक्रमित डास चावल्याने तो माणसांमध्ये पसरतो.'
                            if language == 'mr' else
                            'डेंगू वायरस से होने वाला संक्रमण है; संक्रमित मच्छर के काटने से यह इंसानों में फैलता है।')
                return f'{sentence} [Chunk {i}]'
    return None


def language_problem(answer, language, question=''):
    if language not in ('mr', 'hi'):
        return None
    if re.search(r'दंगे|दंगों', answer) and re.search(r'dengue|डेंग', question, re.I):
        return 'domain_term_corruption'
    letters = re.findall(r'[A-Za-z\u0900-\u097F]', answer)
    devanagari = re.findall(r'[\u0900-\u097F]', answer)
    if not letters or len(devanagari) / len(letters) < 0.4:
        return 'wrong_language'
    foreign = ('चाहिए', 'करें', 'आपको', 'लिए', 'पानी', 'मच्छरों') if language == 'mr' else (
        'आहे', 'आहेत', 'काढा', 'ठेवा', 'आठवड्यातून', 'करण्यासाठी',
        'पावसाळा', 'कालावधीत', 'यांसारखे', 'होण्याची', 'शक्यता', 'असते',
    )
    if sum(bool(re.search(rf'(?<![\u0900-\u097F]){word}(?![\u0900-\u097F])', answer)) for word in foreign) >= 2:
        return 'wrong_language'
    return None


def prevention_problem(answer, facts):
    """Conservative form/content gate for the bounded prevention recovery only."""
    if not facts:
        return None
    if not re.search(r'\[Chunk\s+\d+\]', answer, re.I):
        return 'missing_evidence_citation'
    unsupported = (
        r'virtual|व्हर्चुअल|वर्चुअल|बगदूळ|kerosene|केरोसीन|फुले लाव|पौधे.*?लगा|'
        r'पाणी साठवून ठेवा|पाण्याचे संग्रहण करून|संग्रहणस्थाने खाली|'
        r'भांड्यांवर पाणी साचू शकणार्‍या वस्तूंची|वाष्पाइज़र'
    )
    if re.search(unsupported, answer, re.I):
        return 'unsupported_prevention_advice'
    if re.search(r'paracetamol|aspirin|दर्द निवारक|वेदनाशामक|दोन.?तीन दिवस|दो.?तीन दिन', answer, re.I):
        return 'unsupported_prevention_advice'
    # Output must contain an actual supported action, not a generic assurance.
    actions = {
        'empty': r'रिकाम|खाली|स्वच्छ|साफ|empty|clean', 'cover': r'झाक|ढक|cover',
        'waste': r'कचर|कचरे|टाकाऊ|बेकार|waste|dispose', 'repellent': r'रिपेल|repellent',
        'clothes': r'कपड|कपड़|clothes|clothing', 'screens': r'जाळ|जाली|screen',
    }
    if not any(re.search(actions[f['key']], answer, re.I) for f in facts):
        return 'irrelevant_prevention_answer'
    return None


_SYNTHETIC = {
    'mr': 'हे demo/synthetic डेटा आहे; हे सध्याचे किंवा अधिकृत NMC आकडे नाहीत. ARSHA कडे अधिकृत NMC हॉटस्पॉट, वॉर्डमधील रुग्णसंख्या किंवा अळ्यांच्या सर्वेक्षणाची माहिती नाही.',
    'hi': 'यह demo/synthetic डेटा है; ये वर्तमान या आधिकारिक NMC आँकड़े नहीं हैं। ARSHA के पास आधिकारिक NMC हॉटस्पॉट, वार्ड के मामलों या लार्वा सर्वेक्षण का डेटा नहीं है।',
}


def localize_structured_text(answer, language):
    """Translate fixed server grammar after fact verification; retain every value."""
    if language not in ('mr', 'hi'):
        return answer
    text = answer.replace(SYNTHETIC_DEMO_ANSWER_NOTICE, _SYNTHETIC[language])
    pairs = (
        ('matching survey records', 'जुळणाऱ्या सर्वेक्षण नोंदी', 'मिलते-जुलते सर्वेक्षण रिकॉर्ड'),
        ('matching survey record', 'जुळणारी सर्वेक्षण नोंद', 'मिलता-जुलता सर्वेक्षण रिकॉर्ड'),
        ('further records not listed', 'आणखी नोंदी येथे दाखवलेल्या नाहीत', 'और रिकॉर्ड यहाँ नहीं दिखाए गए हैं'),
        ('risk level =', 'धोक्याची पातळी =', 'जोखिम स्तर ='),
        ('dengue cases =', 'डेंग्यू रुग्ण =', 'डेंगू मामले ='),
        ('malaria cases =', 'मलेरिया रुग्ण =', 'मलेरिया मामले ='),
        ('chikungunya cases =', 'चिकुनगुनिया रुग्ण =', 'चिकुनगुनिया मामले ='),
    )
    for en, mr, hi in pairs:
        text = text.replace(en, mr if language == 'mr' else hi)
    text = re.sub(r'^Comparison:', 'तुलना:' if language == 'mr' else 'तुलना:', text, flags=re.M)
    text = re.sub(r'^Top (.*?) in (.*?):', (r'\2 मधील सर्वाधिक \1:' if language == 'mr' else r'\2 में सबसे अधिक \1:'), text, flags=re.M)
    text = re.sub(r'^Bottom (.*?) in (.*?):', (r'\2 मधील सर्वात कमी \1:' if language == 'mr' else r'\2 में सबसे कम \1:'), text, flags=re.M)
    text = re.sub(r'^In (.*?), the (total|average) (.*?) is (.*?)\.$', lambda m: (
        f"{m[1]}: {'एकूण' if m[2]=='total' else 'सरासरी'} {m[3]} = {m[4]}." if language=='mr' else
        f"{m[1]}: {'कुल' if m[2]=='total' else 'औसत'} {m[3]} = {m[4]}."), text, flags=re.M)
    # Do not risk a presentation transform changing even one numeric token.
    from src.answer_verification import _normalized_numbers
    if _normalized_numbers(text) != _normalized_numbers(answer):
        return (_SYNTHETIC[language] + '\n\n' + answer) if SYNTHETIC_DEMO_ANSWER_NOTICE in answer else answer
    return text


def localize_boundary_message(answer, metadata):
    language = metadata.get('language', 'en')
    if language not in ('mr', 'hi'):
        return answer
    from src.response_schema import ERROR_TEMPLATES, REFUSAL_ANSWER
    if answer.strip() == REFUSAL_ANSWER:
        return get_refusal_answer(language)
    for key, value in ERROR_TEMPLATES.items():
        if answer.strip() == value.strip():
            return get_error_answer(key, language)
    if answer.startswith('You are not authorized'):
        return 'ही माहिती पाहण्याची परवानगी नाही.' if language=='mr' else 'आपको यह जानकारी देखने की अनुमति नहीं है।'
    if answer.startswith('Capability ') or answer.startswith('Execution handler '):
        return get_error_answer('unsupported_capability', language)
    if metadata.get('route') in ('structured', 'hybrid'):
        return localize_structured_text(answer, language)
    return answer
