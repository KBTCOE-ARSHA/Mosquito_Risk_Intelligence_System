"""F07: Hindi/Marathi operators must yield the same structured SQL as English."""
import pytest

from src.main import map_sql_intent
from src.multilingual import detect_language, translate_query_to_english

# (english, hindi, marathi)
CASES = [
    ("which ward has the highest dengue cases",
     "किस वार्ड में सबसे ज्यादा डेंगू केसेस हैं",
     "कोणत्या वॉर्डमध्ये सर्वात जास्त डेंग्यू रुग्ण आहेत"),
    ("which ward has the lowest dengue cases",
     "किस वार्ड में सबसे कम डेंगू केसेस हैं",
     "कोणत्या वॉर्डमध्ये सर्वात कमी डेंग्यू रुग्ण आहेत"),
    ("most malaria cases ward",
     "सबसे अधिक मलेरिया केसेस वार्ड",
     "सर्वाधिक मलेरिया रुग्ण वॉर्ड"),
    ("least malaria cases ward",
     "सबसे कम मलेरिया केसेस वार्ड",
     "सर्वात कमी मलेरिया रुग्ण वॉर्ड"),
    ("top 3 wards by dengue cases",
     "डेंगू केसेस के अनुसार शीर्ष 3 वार्ड",
     "डेंग्यू रुग्णांनुसार शीर्ष ३ वॉर्ड"),
    ("total dengue cases in 2024",
     "2024 में कुल डेंगू केसेस",
     "२०२४ मध्ये एकूण डेंग्यू रुग्ण"),
    ("compare dengue cases in ward 1 and ward 2",
     "वार्ड 1 और वार्ड 2 में डेंगू केसेस की तुलना करें",
     "वॉर्ड १ आणि वॉर्ड २ मधील डेंग्यू रुग्णांची तुलना करा"),
    ("total dengue cases in March 2024",
     "मार्च 2024 में कुल डेंगू केसेस",
     "मार्च २०२४ मध्ये एकूण डेंग्यू रुग्ण"),
]


def sql(q, lang):
    return map_sql_intent(translate_query_to_english(q, lang))


@pytest.mark.parametrize("en,hi,mr", CASES)
def test_equivalent_structured_queries(en, hi, mr):
    expected = map_sql_intent(en)
    assert detect_language(hi) == "hi"
    assert detect_language(mr) == "mr"
    assert sql(hi, "hi") == expected
    assert sql(mr, "mr") == expected
