"""
System Responses Generator (Phase 2.3.5)
Mosquito RAG Nashik — Grounded Orchestration Pipeline

Generates pre-configured, dynamic system capability responses for SYSTEM_INFO queries.
Returns formatted text and structured metadata directly WITHOUT calling vector database,
retriever, reranker, or LLM.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List

from src.response_schema import UnifiedResponse, ResponseMetadata

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Metadata configurations for dynamic generation
SYSTEM_METADATA = {
    "version": "v0.5.0",
    "name": "Mosquito RAG Nashik — Grounded Orchestration Pipeline",
    "llm_model": os.getenv("OLLAMA_MODEL", "llama3.2:3b"),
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

    def get_capabilities_response(self) -> str:
        """Constructs full dynamic capability summary text."""
        lines = [
            f"============================================================",
            f"  {self.meta['name']}",
            f"  System Version: {self.meta['version']} | LLM: {self.meta['llm_model']}",
            f"============================================================",
            "",
            "I am an intelligent, grounded vector control assistant for Nashik Municipal Corporation.",
            "I can answer domain knowledge questions, analyze ward-level surveillance statistics,",
            "provide integrated vector management guidance, and answer unrelated general-knowledge questions",
            "with the local language model. Official Nashik facts still come only from approved sources.",
            "",
            "📚 KNOWLEDGE SOURCES:",
            *[f"  • {source}" for source in self.meta["knowledge_sources"]],
            "",
            "🦟 SUPPORTED MOSQUITO SPECIES:",
            *[f"  • {species}" for species in self.meta["supported_species"]],
            "",
            "🔬 SUPPORTED DOMAIN TOPICS:",
            *[f"  • {topic}" for topic in self.meta["supported_topics"]],
            "",
            "📊 SUPPORTED WARD STATISTICS & SURVEILLANCE DATA:",
            *[f"  • {stat}" for stat in self.meta["supported_statistics"]],
            "",
            "💡 EXAMPLE QUESTIONS YOU CAN ASK:",
            *[f'  • "{eq}"' for eq in self.meta["example_questions"]],
            "",
            "Type your query below to get started!"
        ]
        return "\n".join(lines)

    def get_formatted_response(self, question: str, elapsed_ms: float = 0.0) -> Dict[str, Any]:
        """
        Formats the system intent response in standard pipeline dictionary format.
        Uses UnifiedResponse.create_system() for schema consistency (Phase 2.4.1).
        """
        answer_text = self.get_capabilities_response()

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
