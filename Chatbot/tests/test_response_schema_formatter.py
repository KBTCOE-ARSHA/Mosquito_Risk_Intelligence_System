"""
Tests for Unified Response Schema and Response Formatter (Phase 2.4.1)
Mosquito RAG Nashik

Minimal test suite verifying:
    - UnifiedResponse factory methods produce valid schema
    - to_dict() backward compatibility with existing dict shape
    - ResponseFormatter sanitization and CLI display
    - Error and refusal response templates
"""

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ── Stub heavy third-party modules BEFORE src imports ──

class _Document:
    def __init__(self, page_content="", metadata=None):
        self.page_content = page_content
        self.metadata = metadata or {}

lc_docs = types.ModuleType("langchain_core.documents")
lc_docs.Document = _Document
lc_docs.__all__ = ["Document"]
sys.modules["langchain_core.documents"] = lc_docs

lc_core = types.ModuleType("langchain_core")
lc_core.documents = lc_docs
sys.modules["langchain_core"] = lc_core

for m_name in [
    "sentence_transformers", "torch", "rank_bm25",
    "langchain_community", "langchain_community.embeddings",
    "langchain_community.vectorstores", "langchain_community.lls",
    "psutil", "requests",
]:
    if m_name not in sys.modules:
        sys.modules[m_name] = types.ModuleType(m_name)

sys.modules["langchain_community.vectorstores"].Chroma = type("Chroma", (), {"__init__": lambda *a, **kw: None})
sys.modules["langchain_community.embeddings"].HuggingFaceEmbeddings = type("HFEmb", (), {"__init__": lambda *a, **kw: None})
sys.modules["rank_bm25"].BM25Okapi = type("BM25", (), {"__init__": lambda *a, **kw: None})
sys.modules["sentence_transformers"].CrossEncoder = type(
    "CE", (), {"__init__": lambda *a, **kw: None, "predict": lambda self, pairs: [1.0] * len(pairs)}
)

from src.response_schema import (
    UnifiedResponse, SourceEntry, ResponseMetadata,
    REFUSAL_ANSWER, ERROR_TEMPLATES, RESPONSE_TYPES,
    PROVENANCE_SYNTHETIC_DEMO, PROVENANCE_REFERENCE_CORPUS,
    PROVENANCE_SYSTEM_METADATA,
)
from src.response_formatter import ResponseFormatter


# ═══════════════════════════════════════════════════════════════════════
# Schema Tests
# ═══════════════════════════════════════════════════════════════════════

def test_unified_response_creation():
    """Each factory method produces a valid UnifiedResponse with correct type."""
    rag = UnifiedResponse.create_rag(
        answer="Test answer",
        sources=[SourceEntry(document="test.pdf", chunk_id=1, page="5")],
        metadata=ResponseMetadata(model="test-model", route="rag"),
        query="test question",
    )
    assert rag.response_type == "rag"
    assert rag.answer == "Test answer"
    assert len(rag.sources) == 1
    assert rag.sources[0].document == "test.pdf"

    structured = UnifiedResponse.create_structured(
        answer="42 cases",
        metadata=ResponseMetadata(model="test-model", route="structured"),
        query="how many cases?",
    )
    assert structured.response_type == "structured"
    assert len(structured.sources) == 1
    assert structured.sources[0].document == "hotspots.db (SQLite)"

    hybrid = UnifiedResponse.create_hybrid(
        answer="Combined answer",
        sources=[SourceEntry(document="doc.pdf"), SourceEntry(document="hotspots.db (SQLite)")],
        metadata=ResponseMetadata(route="hybrid"),
        query="combined query",
    )
    assert hybrid.response_type == "hybrid"
    assert len(hybrid.sources) == 2

    system = UnifiedResponse.create_system(
        answer="I am a system",
        metadata=ResponseMetadata(model="system_intent_layer", route="system"),
        query="help",
    )
    assert system.response_type == "system"
    assert system.sources[0].document == "System Metadata / Capabilities Registry"

    error = UnifiedResponse.create_error(error_type="llm_unavailable", query="test")
    assert error.response_type == "error"
    assert "temporarily unavailable" in error.answer

    refusal = UnifiedResponse.create_refusal(query="off topic")
    assert refusal.response_type == "refusal"
    assert refusal.answer == REFUSAL_ANSWER


def test_to_dict_roundtrip():
    """to_dict() produces the exact legacy dict shape with required keys."""
    response = UnifiedResponse.create_rag(
        answer="Aedes aegypti breeds in stagnant water.",
        sources=[
            SourceEntry(document="who_guidelines.pdf", chunk_id=1, page="12"),
            SourceEntry(document="nvbdcp_manual.pdf", chunk_id=3, page=None),
        ],
        metadata=ResponseMetadata(
            model="llama3.2:3b",
            route="rag",
            latency_ms=150.5,
            retrieval_ms=20.0,
            rerank_ms=10.0,
            llm_ms=120.0,
            total_ms=155.0,
            num_chunks_used=5,
        ),
        query="What are breeding sites?",
    )

    d = response.to_dict()

    # Top-level keys
    assert set(d.keys()) == {"answer", "sources", "metadata"}
    assert d["answer"] == "Aedes aegypti breeds in stagnant water."

    # Sources shape
    assert len(d["sources"]) == 2
    src0 = d["sources"][0]
    assert set(src0.keys()) == {"document", "chunk_id", "page"}
    assert src0["document"] == "who_guidelines.pdf"
    assert src0["chunk_id"] == 1
    assert src0["page"] == "12"

    # Metadata required keys
    meta_required = {"model", "route", "latency_ms", "retrieval_ms", "rerank_ms",
                     "db_ms", "llm_ms", "total_ms", "num_chunks_used"}
    assert meta_required.issubset(set(d["metadata"].keys()))
    assert d["metadata"]["route"] == "rag"
    assert d["metadata"]["num_chunks_used"] == 5


def test_backward_compat_dict_shape():
    """Dict from to_dict() matches the exact metadata keys existing tests expect."""
    schema_keys = {"route", "latency_ms", "retrieval_ms", "rerank_ms", "db_ms",
                   "llm_ms", "total_ms", "num_chunks_used", "model"}

    # RAG route
    rag = UnifiedResponse.create_rag(
        answer="test", sources=[], metadata=ResponseMetadata(route="rag"),
    ).to_dict()
    missing = schema_keys - set(rag["metadata"].keys())
    assert not missing, f"RAG missing: {missing}"

    # Structured route
    structured = UnifiedResponse.create_structured(
        answer="test", metadata=ResponseMetadata(route="structured"),
    ).to_dict()
    missing = schema_keys - set(structured["metadata"].keys())
    assert not missing, f"Structured missing: {missing}"

    # System route
    system = UnifiedResponse.create_system(
        answer="test", metadata=ResponseMetadata(route="system"),
    ).to_dict()
    missing = schema_keys - set(system["metadata"].keys())
    assert not missing, f"System missing: {missing}"


# ═══════════════════════════════════════════════════════════════════════
# Data Provenance Tests (Phase 5.2)
# ═══════════════════════════════════════════════════════════════════════

def test_structured_and_hybrid_declare_synthetic_demo_provenance():
    """Ward figures must name hotspots.db as synthetic demo data, not NMC surveillance."""
    structured = UnifiedResponse.create_structured(
        answer="Ward 3 house index is 12.0.", metadata=ResponseMetadata(route="structured"),
    )
    hybrid = UnifiedResponse.create_hybrid(
        answer="Ward 3 house index is 12.0. WHO advises source reduction.",
        sources=[SourceEntry(document="who_guidelines.pdf")],
        metadata=ResponseMetadata(route="hybrid"),
    )
    assert structured.metadata.data_provenance == PROVENANCE_SYNTHETIC_DEMO
    assert hybrid.metadata.data_provenance == PROVENANCE_SYNTHETIC_DEMO
    # Identical to the /hotspots endpoint literal — both surfaces name one source.
    assert PROVENANCE_SYNTHETIC_DEMO == "synthetic_demo_surveillance_database"


def test_rag_declares_reference_corpus_provenance():
    """RAG answers come from the guideline corpus and must never claim surveillance."""
    rag = UnifiedResponse.create_rag(
        answer="Aedes breeds in clean stagnant water.",
        sources=[SourceEntry(document="who_guidelines.pdf")],
        metadata=ResponseMetadata(route="rag"),
    )
    assert rag.metadata.data_provenance == PROVENANCE_REFERENCE_CORPUS
    assert rag.metadata.data_provenance != PROVENANCE_SYNTHETIC_DEMO


def test_system_provenance_claims_no_surveillance_data():
    """Help/capabilities answers describe the service, not any surveillance record."""
    system = UnifiedResponse.create_system(
        answer="I answer vector-control questions.", metadata=ResponseMetadata(route="system"),
    )
    provenance = system.metadata.data_provenance
    assert provenance == PROVENANCE_SYSTEM_METADATA
    assert provenance != PROVENANCE_SYNTHETIC_DEMO
    for claim in ("surveillance", "nmc", "official"):
        assert claim not in provenance.lower(), f"system provenance must not claim {claim!r}"


def test_data_provenance_is_serialized_for_api_consumers():
    """The field has to survive to_dict() — that is the only shape /ask returns."""
    for response, expected in (
        (UnifiedResponse.create_structured(
            answer="x", metadata=ResponseMetadata(route="structured")), PROVENANCE_SYNTHETIC_DEMO),
        (UnifiedResponse.create_hybrid(
            answer="x", sources=[], metadata=ResponseMetadata(route="hybrid")), PROVENANCE_SYNTHETIC_DEMO),
        (UnifiedResponse.create_rag(
            answer="x", sources=[], metadata=ResponseMetadata(route="rag")), PROVENANCE_REFERENCE_CORPUS),
        (UnifiedResponse.create_system(
            answer="x", metadata=ResponseMetadata(route="system")), PROVENANCE_SYSTEM_METADATA),
    ):
        payload = response.to_dict()
        assert payload["metadata"]["data_provenance"] == expected
        # Additive change: the pre-existing keys must still be there.
        assert {"answer", "sources", "metadata"} == set(payload)
        assert payload["metadata"]["route"] == response.response_type


def test_structured_and_hybrid_responses_cannot_omit_provenance():
    """
    Regression guard for the actual response objects, not the schema definition.

    Constructing a structured/hybrid response directly — bypassing the factories,
    with metadata that never mentions provenance — must still emit the label.
    """
    for response_type in ("structured", "hybrid"):
        direct = UnifiedResponse(
            answer="Ward 7 breteau index is 21.0.",
            response_type=response_type,
            metadata=ResponseMetadata(route=response_type),
        )
        assert direct.metadata.data_provenance == PROVENANCE_SYNTHETIC_DEMO,             f"{response_type} response omitted data_provenance"
        assert direct.to_dict()["metadata"]["data_provenance"] == PROVENANCE_SYNTHETIC_DEMO

    # A default-constructed metadata object on its own carries nothing to claim.
    assert ResponseMetadata().data_provenance is None
    assert "data_provenance" not in ResponseMetadata().to_dict()


# ═══════════════════════════════════════════════════════════════════════
# Formatter Tests
# ═══════════════════════════════════════════════════════════════════════

def test_formatter_strips_json():
    """Raw JSON arrays in answer text are sanitized."""
    formatter = ResponseFormatter()
    raw = '[{"ward_name": "Ward 5", "dengue_cases": 42}]'
    response = UnifiedResponse.create_structured(
        answer=raw,
        metadata=ResponseMetadata(route="structured"),
    )
    output = formatter.format_cli(response)
    # The raw JSON should not appear verbatim in the formatted output
    assert '{"ward_name"' not in output


def test_formatter_strips_chunk_headers():
    """Leaked chunk metadata headers are stripped from the answer."""
    formatter = ResponseFormatter()
    answer_with_leak = (
        "[Chunk 1] | Source: who_guidelines.pdf | Chunk ID: 5\n"
        "Aedes aegypti breeds in stagnant water containers."
    )
    response = UnifiedResponse.create_rag(
        answer=answer_with_leak,
        sources=[SourceEntry(document="who_guidelines.pdf", chunk_id=5)],
        metadata=ResponseMetadata(route="rag"),
    )
    output = formatter.format_cli(response)
    assert "[Chunk 1] | Source:" not in output
    assert "Aedes aegypti breeds in stagnant water" in output


def test_formatter_refusal():
    """Refusal template renders correctly in CLI format."""
    formatter = ResponseFormatter()
    response = UnifiedResponse.create_refusal(query="What is the capital of France?")
    output = formatter.format_cli(response)
    assert REFUSAL_ANSWER in output
    assert "ANSWER" in output


def test_formatter_error():
    """Error template renders correctly in CLI format."""
    formatter = ResponseFormatter()
    response = UnifiedResponse.create_error(error_type="llm_unavailable")
    output = formatter.format_cli(response)
    assert "temporarily unavailable" in output


def test_formatter_rag_display():
    """RAG response renders with answer, sources section, and metadata."""
    formatter = ResponseFormatter()
    response = UnifiedResponse.create_rag(
        answer="Temephos is applied at 1 ppm in domestic water containers [Chunk 1].",
        sources=[
            SourceEntry(document="who_guidelines.pdf", chunk_id=1, page="45"),
            SourceEntry(document="nvbdcp_protocol.pdf", chunk_id=3, page="12"),
        ],
        metadata=ResponseMetadata(
            model="llama3.2:3b", route="rag", llm_ms=250.0, num_chunks_used=3,
        ),
    )
    output = formatter.format_cli(response)
    assert "Temephos" in output
    assert "SOURCES" in output
    assert "who_guidelines.pdf" in output
    assert "nvbdcp_protocol.pdf" in output
    assert "llama3.2:3b" in output


def test_formatter_structured_display():
    """Structured response renders with source and metadata."""
    formatter = ResponseFormatter()
    response = UnifiedResponse.create_structured(
        answer="Ward 5 reported 42 dengue cases in July 2024.",
        metadata=ResponseMetadata(
            model="llama3.2:3b", route="structured",
            llm_ms=100.0, db_ms=5.0,
            sql_query="SELECT SUM(dengue_cases) FROM hotspots WHERE ward_id=5",
        ),
    )
    output = formatter.format_cli(response)
    assert "Ward 5" in output
    assert "hotspots.db" in output
    assert "ANSWER" in output


def test_formatter_legacy_dict_support():
    """ResponseFormatter.format_cli() also accepts legacy dicts."""
    formatter = ResponseFormatter()
    legacy = {
        "answer": "Legacy response text.",
        "sources": [{"document": "test.pdf", "chunk_id": 1, "page": "5"}],
        "metadata": {"model": "test", "num_chunks_used": 1, "latency_ms": 50.0},
    }
    output = formatter.format_cli(legacy)
    assert "Legacy response text" in output
    assert "test.pdf" in output


def test_formatter_conversational():
    """Conversational format appends citation footnotes."""
    formatter = ResponseFormatter()
    response = UnifiedResponse.create_rag(
        answer="Temephos dosage is 1 ppm.",
        sources=[
            SourceEntry(document="who_guidelines.pdf", chunk_id=1, page="45"),
        ],
        metadata=ResponseMetadata(route="rag"),
    )
    output = formatter.format_conversational(response)
    assert "Temephos dosage is 1 ppm." in output
    assert "Sources:" in output
    assert "[1] who_guidelines.pdf, p. 45" in output


# ═══════════════════════════════════════════════════════════════════════
# Runner
# ═══════════════════════════════════════════════════════════════════════

def run_all():
    tests = [
        test_unified_response_creation,
        test_to_dict_roundtrip,
        test_backward_compat_dict_shape,
        test_formatter_strips_json,
        test_formatter_strips_chunk_headers,
        test_formatter_refusal,
        test_formatter_error,
        test_formatter_rag_display,
        test_formatter_structured_display,
        test_formatter_legacy_dict_support,
        test_formatter_conversational,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS  {t.__name__}")
            passed += 1
        except Exception as e:
            print(f"  FAIL  {t.__name__}: {e}")
            failed += 1
    print(f"\n{passed}/{len(tests)} passed, {failed} failed")
    return failed == 0


if __name__ == "__main__":
    ok = run_all()
    sys.exit(0 if ok else 1)
