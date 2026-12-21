"""
System Responses Generator (Phase 2.3.5)
ARSHA — Nashik Vector Control Assistant

Generates pre-configured, dynamic system capability responses for SYSTEM_INFO queries.
Returns formatted text and structured metadata directly WITHOUT calling vector database,
retriever, reranker, or LLM.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List

from src.response_schema import UnifiedResponse, ResponseMetadata
from src.llm import OLLAMA_MODEL
from src.system_intent import system_info_topic

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Metadata configurations for dynamic generation
SYSTEM_METADATA = {
    "version": "v0.5.0",
    "name": "ARSHA",
    "llm_model": os.getenv("OLLAMA_MODEL", OLLAMA_MODEL),
    "embedding_model": os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"),
    "knowledge_sources": [
        "WHO Technical Guidelines & Guidelines for Malaria Vector Control",
        "NCVBDC (National Center for Vector Borne Diseases Control) Protocols",
        "ICMR (Indian Council of Medical Research) Vector Borne Guidelines",
        "CDC Dengue & Vector Control Operations Manuals",
        "Peer-reviewed Research Papers on Insecticide Resistance & Ecology"
    ],
    "supported_topics": [
        "Mosquito Biology & Life Cycles",
        "Dengue, Malaria, Chikungunya & Zika Disease Information",
        "Integrated Vector Management (IVM) Protocols",
        "Chemical & Biological Larviciding (Temephos, Bti)",
        "Larval & Pupal Surveillance Methods",
        "Container Index, House Index & Breteau Index Calculations",
        "Breeding Habitat Identification & Source Reduction",
        "Indoor Residual Spraying (IRS) & Thermal Fogging Guidelines",
        "Insecticide Resistance Monitoring & Management"
    ],
    "supported_species": [
        "Aedes aegypti (Primary Dengue & Chikungunya vector)",
        "Aedes albopictus (Secondary Dengue vector)",
        "Anopheles stephensi (Urban Malaria vector)",
        "Culex quinquefasciatus (Lymphatic Filariasis vector)"
    ],
    "supported_statistics": [
        "Dengue, Malaria, and Chikungunya Cases by Ward / Zone",
        "Ward-level Entomological Indices (Breteau, House, Container, Pupal Index)",
        "High-Risk Hotspot Identification & Ranking",
        "Monthly & Annual Case Trends (2024 - 2026)",
        "Surveillance Survey Inspections & Positivity Rates",
        "Zone-wise Comparison & Distribution Analysis"
    ],
    "example_questions": [
        "What are the WHO recommendations for Temephos application in domestic containers?",
        "Explain the difference between House Index and Breteau Index.",
        "Total dengue cases in Ward 5?",
        "Which wards in Panchavati zone have the highest Breteau Index?",
        "What statistics can you provide for malaria in Cidco?",
        "How to prevent Aedes albopictus breeding during monsoon?"
    ]
}


class SystemResponseGenerator:
    """
    Generates dynamic capability responses and metadata for system intent requests.
    """

    def __init__(self, metadata: Dict[str, Any] = SYSTEM_METADATA):
        self.meta = metadata

    def get_capabilities_response(self, language: str = "en") -> str:
        """Truthful capability contract; never claims official/live demo values."""
        answers = {
            "en": (
                "I am ARSHA, your mosquito and vector-control assistant. "
                "I can explain mosquito breeding and prevention, dengue, malaria and chikungunya; "
                "answer questions from authorized guidance; and explain Nashik/NMC information when evidence exists. "
                "I can show clearly labelled synthetic demo hotspot and risk data, which are not official NMC surveillance. "
                "Current or official Nashik facts require verified evidence; unavailable data will not be guessed. "
                "You can ask in English, Hindi or Marathi. To report a breeding site, open the separate citizen report feature "
                "and click Submit citizen report. Reports remain pending human verification. Ordinary chat never submits a report."
            ),
            "mr": (
                "मी ARSHA, डास आणि रोगप्रतिबंधाबद्दल मदत करणारा सहाय्यक आहे. "
                "डासांची पैदास आणि प्रतिबंध, डेंग्यू, मलेरिया व चिकुनगुनिया याबद्दल माहिती देऊ शकतो. "
                "अधिकृत पुरावे उपलब्ध असल्यास नाशिक/NMC माहिती आणि परवानगी असलेल्या मार्गदर्शकांवर आधारित उत्तरे देतो. "
                "Demo hotspot आणि risk माहिती कृत्रिम उदाहरणे आहेत; ती अधिकृत NMC सर्वेक्षण माहिती नाही. "
                "आजची अधिकृत माहिती उपलब्ध नसेल तर मी अंदाज देत नाही. English, हिन्दी किंवा मराठीत विचारा. "
                "पैदास स्थळाची तक्रार करण्यासाठी स्वतंत्र citizen report सुविधा उघडा आणि Submit citizen report दाबा. "
                "अहवाल मानवी पडताळणीच्या प्रतीक्षेत राहतो. सामान्य चॅटमधून तक्रार पाठवली जात नाही."
            ),
            "hi": (
                "मैं ARSHA, मच्छरों और रोगों की रोकथाम में मदद करने वाला सहायक हूँ. "
                "मच्छरों का प्रजनन और रोकथाम, डेंगू, मलेरिया और चिकुनगुनिया समझा सकता हूँ. "
                "प्रमाण उपलब्ध होने पर Nashik/NMC की जानकारी और अधिकृत दिशानिर्देशों के आधार पर उत्तर देता हूँ. "
                "Demo hotspot और risk डेटा कृत्रिम उदाहरण हैं, आधिकारिक NMC निगरानी डेटा नहीं. "
                "आज की आधिकारिक जानकारी उपलब्ध न हो तो अनुमान नहीं लगाता. English, हिन्दी या मराठी में पूछें. "
                "प्रजनन स्थल की शिकायत के लिए अलग citizen report सुविधा खोलें और Submit citizen report दबाएं. "
                "रिपोर्ट मानवीय सत्यापन की प्रतीक्षा में रहती है. सामान्य चैट से रिपोर्ट जमा नहीं होती."
            ),
        }
        return answers.get(language, answers["en"])

    def get_formatted_response(self, question: str, elapsed_ms: float = 0.0, language: str = "en") -> Dict[str, Any]:
        """
        Formats the system intent response in standard pipeline dictionary format.
        Uses UnifiedResponse.create_system() for schema consistency (Phase 2.4.1).
        """
        topic = system_info_topic(question)
        if topic == "model":
            model = self.meta["llm_model"]
            answers = {
                "en": f"I am ARSHA. My configured text model is {model}, served through Ollama. "
                      "Some replies come directly from application rules or database queries rather than the model. "
                      "The Ready indicator checks model and retrieval availability; it does not guarantee answer quality.",
                "hi": f"मैं ARSHA हूँ। मेरा कॉन्फ़िगर किया गया टेक्स्ट मॉडल {model} है, जो Ollama के माध्यम से चलता है। "
                      "कुछ उत्तर मॉडल के बजाय एप्लिकेशन नियमों या डेटाबेस से आते हैं। Ready स्थिति उपलब्धता बताती है, उत्तर की गुणवत्ता की गारंटी नहीं।",
                "mr": f"मी ARSHA आहे. माझे कॉन्फिगर केलेले टेक्स्ट मॉडेल {model} आहे आणि ते Ollama द्वारे चालते. "
                      "काही उत्तरे मॉडेलऐवजी अनुप्रयोगाच्या नियमांतून किंवा डेटाबेसमधून येतात. Ready स्थिती उपलब्धता दर्शवते; उत्तराच्या गुणवत्तेची हमी देत नाही.",
            }
            answer_text = answers.get(language, answers["en"])
        elif topic == "sources":
            answers = {
                "en": "By documents, I mean the reference texts indexed for ARSHA: public guidance from WHO, CDC, "
                      "NCVBDC and ICMR-NIMR, published NMC material, and separately labelled ARSHA project notes. "
                      "This describes the reference collection, not the documents used for a particular reply. "
                      "Document-grounded replies list their sources in the evidence panel. "
                      "An insufficient-information reply means I could not produce a supported answer; it does not mean the collection is empty. "
                      "Ward-level surveillance figures in the demo database are synthetic, not official NMC records.",
                "hi": "दस्तावेज़ों से मेरा मतलब ARSHA के लिए अनुक्रमित संदर्भ सामग्री है: WHO, CDC, NCVBDC और ICMR-NIMR के सार्वजनिक दिशानिर्देश, "
                      "प्रकाशित NMC सामग्री और अलग से चिह्नित ARSHA परियोजना नोट्स। यह संग्रह का परिचय है, किसी विशेष उत्तर के स्रोतों की सूची नहीं। "
                      "दस्तावेज़-आधारित उत्तरों के स्रोत evidence panel में दिखते हैं। अपर्याप्त जानकारी का अर्थ है कि समर्थित उत्तर नहीं बन सका, संग्रह खाली होना नहीं। "
                      "डेमो डेटाबेस के वार्ड-स्तरीय आँकड़े कृत्रिम हैं, आधिकारिक NMC रिकॉर्ड नहीं।",
                "mr": "दस्तऐवज म्हणजे ARSHA साठी अनुक्रमित संदर्भ मजकूर: WHO, CDC, NCVBDC आणि ICMR-NIMR चे सार्वजनिक मार्गदर्शक, "
                      "प्रकाशित NMC साहित्य आणि स्वतंत्रपणे चिन्हांकित ARSHA प्रकल्प टिपा. हे संग्रहाचे वर्णन आहे, एखाद्या विशिष्ट उत्तरासाठी वापरलेल्या स्रोतांची यादी नाही. "
                      "दस्तऐवजांवर आधारित उत्तरांचे स्रोत evidence panel मध्ये दिसतात. अपुऱ्या माहितीचा अर्थ समर्थित उत्तर देता आले नाही; संग्रह रिकामा आहे असा नाही. "
                      "डेमो डेटाबेसमधील प्रभागस्तरीय आकडे कृत्रिम आहेत, अधिकृत NMC नोंदी नाहीत.",
            }
            answer_text = answers.get(language, answers["en"])
        else:
            answer_text = self.get_capabilities_response(language)

        response = UnifiedResponse.create_system(
            answer=answer_text,
            metadata=ResponseMetadata(
                model="system_intent_layer",
                route="system",
                latency_ms=round(elapsed_ms, 2),
                total_ms=round(elapsed_ms, 2),
                version=self.meta["version"],
                retrieval_performed=False,
            ),
            query=question,
        )

        return response.to_dict()
