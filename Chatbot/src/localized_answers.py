"""Bounded localization of authorized facts and deterministic server messages.

These templates introduce no knowledge: every educational sentence needs its
positive supporting phrase in already-authorized evidence. No model translates
structured values, names or provenance.
"""
import re
from src.multilingual import get_error_answer, get_refusal_answer
from src.provenance import SYNTHETIC_DEMO_ANSWER_NOTICE


def language_instruction(language, *, health_terms=True):
    if language not in ('mr', 'hi'):
        return ''
    name = 'Marathi (मराठी)' if language == 'mr' else 'Hindi (हिन्दी)'
    glossary = 'mosquito = डास; dengue = डेंग्यू; water = पाणी' if language == 'mr' else 'mosquito = मच्छर; dengue = डेंगू; water = पानी'
    return (
        f'FINAL LANGUAGE RULE: Answer entirely in {name}, in 2 or 3 short sentences. '
        'Only proper names, organization names, source titles, citations and technical metric names may stay in English. '
        'Preserve numbers, dates and ward/zone names exactly. Grounding rules still take precedence. '
        + (f'Terminology: {glossary}. Never use दंगे for dengue. '
           'Do not add medicines, spraying, plants or unrelated treatment to a household prevention answer.'
           if health_terms else 'Answer the question on its own topic; do not introduce unrelated topics.')
    )


# Exact complete sentences, not keyword matches, from the governed help corpus.
# The caller supplies only post-authorization evidence; every clause below must
# be present in that evidence before this bounded translation is available.
_HELP_FACTS = {
    'reporting': [
        ('To submit a breeding-site report in the current interface, open the separate citizen report feature and select Submit citizen report.',
         'स्वतंत्र नागरिक अहवाल सुविधा उघडा आणि Submit citizen report निवडा.',
         'अलग नागरिक रिपोर्ट सुविधा खोलें और Submit citizen report चुनें।'),
        ('Ordinary chat Send/Enter asks ARSHA a question; it does not create a citizen report.',
         'चॅटमधील Send/Enter अहवाल तयार करत नाही.',
         'चैट में Send/Enter से नागरिक रिपोर्ट नहीं बनती।'),
        ('A photo and GPS are optional if notes are supplied.',
         'नोंदी दिल्या असल्यास फोटो आणि GPS देणे ऐच्छिक आहे.',
         'नोट्स दिए हों तो फोटो और GPS देना वैकल्पिक है।'),
    ],
    'location_privacy': [
        ('It does not store precise chat GPS, report records, answers or document chunks in that conversation store.',
         'संभाषणाच्या संदर्भ साठ्यात चॅटचे अचूक GPS, अहवालाच्या नोंदी, उत्तरे किंवा दस्तऐवजांचे उतारे साठवले जात नाहीत.',
         'बातचीत के संदर्भ भंडार में चैट का सटीक GPS, रिपोर्ट रिकॉर्ड, उत्तर या दस्तावेज़ों के अंश नहीं रखे जाते।'),
        ('A citizen report is different: if coordinates are submitted with the report form, rounded coordinates are intentionally persisted with that report for the review workflow.',
         'नागरिक अहवाल वेगळा आहे: फॉर्मसोबत स्थानाचे निर्देशांक दिल्यास, ते मर्यादित अचूकतेने अहवालासोबत तपासणीसाठी साठवले जातात.',
         'नागरिक रिपोर्ट अलग है: फॉर्म के साथ स्थान के निर्देशांक दिए जाएँ तो उन्हें सीमित सटीकता के साथ समीक्षा के लिए रिपोर्ट में सहेजा जाता है।'),
    ],
    'review': [
        ('Authorized staff review reports through the staff workflow.',
         'अधिकृत कर्मचारी स्वतंत्र कर्मचारी कार्यप्रक्रियेत अहवाल तपासतात.',
         'अधिकृत कर्मचारी अलग कर्मचारी कार्यप्रक्रिया में रिपोर्ट की समीक्षा करते हैं।'),
        ('Human decisions can mark a report verified, rejected, needing inspection or duplicate, subject to current workflow rules.',
         'सध्याच्या नियमांनुसार माणसाच्या निर्णयाने अहवाल सत्यापित, नाकारलेला, तपासणी आवश्यक किंवा दुबार म्हणून नोंदवला जाऊ शकतो.',
         'मौजूदा नियमों के अनुसार मानवीय निर्णय से रिपोर्ट सत्यापित, अस्वीकृत, निरीक्षण आवश्यक या डुप्लिकेट चिह्नित हो सकती है।'),
    ],
}


def application_help_answer(question, documents, language):
    """Bounded help for reproduced procedural mistranslations/omissions."""
    from src.application_help import classify_application_help, document_domain
    if language not in ('en', 'hi', 'mr'):
        return None
    topic = classify_application_help(question)
    shapes = {
        'reporting': r'(?:कैसे|कसा|कशी).*?(?:जमा|सादर|करू|करूँ)',
        'location_privacy': r'(?:GPS|जीपीएस).*?(?:स्टोर|साठव)|\bstore\b.*?\bgps\b',
        'review': r'(?:सत्यापन|पडताळणी).*?(?:कैसे|कशी)',
    }
    if topic not in shapes or not re.search(shapes[topic], question, re.I):
        return None
    if language == 'en' and topic != 'location_privacy':
        return None
    # Do not replace a specific follow-up with these general help instructions.
    if re.search(r'बाद|नंतर|किती|कितने|आकार|size|delete|हट|काढ|नाव|नाम|कधी|कब|चुकी|गलत', question, re.I):
        return None
    supported = {}
    for index, doc in enumerate(documents, 1):
        if document_domain(getattr(doc, 'metadata', {}) or {}) != 'application_help':
            continue
        for paragraph in re.split(r'\n\s*\n|\n(?=#)|(?<=\n)(?=[^#\n])', doc.page_content):
            content = re.sub(r'\s+', ' ', paragraph).strip()
            for sentence in re.split(r'(?<=[.!?])\s+', content):
                supported.setdefault(sentence.casefold(), index)
    rendered = []
    for support, mr, hi in _HELP_FACTS[topic]:
        index = supported.get(support.casefold())
        if index is None:
            return None
        text = support if language == 'en' else mr if language == 'mr' else hi
        if language == 'en':
            text = text.replace('It does not store', 'ARSHA does not store').replace('that conversation store', 'the conversation context store')
        rendered.append(f"{text} [Chunk {index}]")
    return ' '.join(rendered)


def _documentary_localization(question, documents, language):
    """Translate complete source statements for reproduced HI/MR refusals."""
    from src.application_help import document_domain
    if language not in ('hi', 'mr'):
        return None
    if re.search(r'उपचार|इलाज|खुराक|dose|treat|आज|सध्या|current|today', question, re.I):
        return None
    dengue = bool(re.search(r'डेंग', question) and re.search(r'लक्षण', question))
    nmc = bool(re.search(r'\bnmc\b|नगर निगम|महानगरपालिका', question, re.I)
               and re.search(r'नियंत्रण', question))
    if dengue:
        required = [
            'For those who do, the most common symptoms are high fever, headache, body aches, nausea and rash.',
            'Some develop severe dengue and need care in a hospital.',
        ]
        text = ('डेंग्यूची सामान्य लक्षणे म्हणजे तीव्र ताप, डोकेदुखी, अंगदुखी, मळमळ आणि पुरळ. काही जणांना गंभीर डेंग्यू होतो आणि रुग्णालयात उपचारांची गरज पडते.'
                if language == 'mr' else 'डेंगू के आम लक्षण तेज बुखार, सिरदर्द, बदन दर्द, मतली और चकत्ते हैं। कुछ लोगों को गंभीर डेंगू होता है और अस्पताल में देखभाल की जरूरत पड़ती है।')
        source_suffix = 'WHO_Factsheet_Dengue.txt'
    elif nmc:
        required = ['डांस नियंत्रण कार्यांतर्गत दैनंदिन कंटेनर तपासणी, डांस अळीनाशक फ़वारणी, शहरातील नदी - नाले वाहते करणे त्यांमध्ये डांस उत्पत्ती स्थाने निर्माण होऊ नयेत याकरीता पाणीसाट्यांत गप्पीमासे सोडणे, पानवेली काढणे, तणनाशक कार्यवाही, किरकोळ अभियांत्रिकी कार्यावाही अंतर्गत तत्सम कामे समाविष्ट आहेत.']
        text = ('मिळालेल्या NMC दस्तऐवजात डास नियंत्रणासाठी पाण्याची भांडी तपासणे, अळीनाशक फवारणी, पाण्यात गप्पी मासे सोडणे आणि पानवेली काढणे ही कामे नमूद आहेत.'
                if language == 'mr' else 'मिले हुए NMC दस्तावेज़ में मच्छर नियंत्रण के लिए पानी के बर्तनों की जाँच, लार्वानाशक छिड़काव, पानी में गप्पी मछलियाँ छोड़ना और जलकुंभी हटाना बताया गया है।')
        source_suffix = 'NMC_Nashik_Health_Dept_Mosquito_Control.txt'
    else:
        return None
    for index, doc in enumerate(documents, 1):
        meta = getattr(doc, 'metadata', {}) or {}
        if document_domain(meta) != 'public_health' or not str(meta.get('source', '')).endswith(source_suffix):
            continue
        # Exact sentence equality prevents an incidental mention, a negated
        # instruction, or a different disease/source from enabling this answer.
        content = re.sub(r'(?m)^#+[^\n]*\n?', '', doc.page_content)
        sentences = {re.sub(r'\s+', ' ', s).strip().casefold()
                     for s in re.split(r'(?<=[.!?])\s+', content)}
        if all(s.casefold() in sentences for s in required):
            return f'{text} [Chunk {index}]'
    return None


def prevention_question(question):
    value = question.lower()
    return bool(re.search(r'prevent|reduce mosquito breeding|रोक|बच|थांब|वाच|प्रतिबंध|सल्ला|advice', value)) and bool(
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


def water_context_answer(question, documents, language):
    """Recover a narrow educational answer from authorized, affirmative evidence."""
    if language != 'en':
        return None
    query = question.casefold()
    if re.search(r'\b(?:stagnant|standing) water\b', query) and re.search(
            r'\b(?:dangerous|risk|unsafe|harmful|concern)\b', query):
        support = 'Adult female Culex mosquitoes lay eggs on the surface of fresh or stagnant water.'
        text = 'Stagnant water can be a mosquito breeding site. This alone does not establish a local outbreak.'
    elif re.search(r'\bhow do mosquitoes (?:breed|reproduce)\b', query):
        support = 'Larvae hatch from mosquito eggs and live in water.'
        text = 'Mosquitoes reproduce by laying eggs. The larvae hatch from the eggs and live in water.'
    else:
        return None
    for index, doc in enumerate(documents, 1):
        for line in doc.page_content.splitlines():
            if line.strip().removeprefix('- ').casefold() == support.casefold():
                return f'{text} [Chunk {index}]'
    return None


def bounded_rag_answer(question, documents, language):
    """Answer only narrow cases with directly matched authorized source phrases."""
    if language not in ('en', 'mr', 'hi'):
        return None
    documentary = _documentary_localization(question, documents, language)
    if documentary:
        return documentary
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
    if (language in ('mr', 'hi') and re.search(r'dengue|डेंग', lowered)
            and re.search(r'क्या है|काय आहे|what is', lowered)
            and not re.search(r'लक्षण|symptoms?', lowered)):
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
