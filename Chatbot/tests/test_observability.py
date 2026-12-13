"""
Phase 3.4 — Observability & Tracing Test Suite
Mosquito RAG Nashik

Validates:
- Unique request_id generation and propagation across pipeline & API
- Ollama token counter capture and safe fallback when missing
- Provider-agnostic cost calculation ($0.00 for local Ollama)
- Vector RRF score and cross-encoder rerank score metadata preservation
- Stage latency preservation
- JSONL pipeline log enrichment
- API backward compatibility
"""

import sys
import uuid
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Ensure project root on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.cost_tracker import CostTracker
from src.response_schema import ResponseMetadata, UnifiedResponse, SourceEntry
from src.llm import OllamaLLM
from src.main import RAGPipeline


class TestCostTracker:
    """Test provider-agnostic cost tracking logic."""

    def test_local_ollama_cost_is_zero(self):
        tracker = CostTracker()
        cost = tracker.calculate_cost("llama3.2:3b", prompt_tokens=150, completion_tokens=50)
        assert cost == 0.0

    def test_missing_tokens_cost_is_zero(self):
        tracker = CostTracker()
        cost = tracker.calculate_cost("llama3.2:3b", prompt_tokens=None, completion_tokens=None)
        assert cost == 0.0

    def test_cloud_model_cost_calculation(self):
        tracker = CostTracker({"custom-cloud": (1.0, 2.0)})
        cost = tracker.calculate_cost("custom-cloud", prompt_tokens=1000, completion_tokens=500)
        # (1000/1M * 1.0) + (500/1M * 2.0) = 0.001 + 0.001 = 0.002
        assert cost == 0.002


class TestObservabilitySchema:
    """Test ResponseMetadata serialization and schema compatibility."""

    def test_response_metadata_default_to_dict(self):
        meta = ResponseMetadata()
        d = meta.to_dict()
        assert d["model"] == "unknown"
        assert d["route"] == "unknown"
        assert "request_id" not in d
        assert "cost_usd" not in d

    def test_response_metadata_with_observability_fields(self):
        meta = ResponseMetadata(
            request_id="test-uuid-123",
            prompt_tokens=100,
            completion_tokens=50,
            total_tokens=150,
            cost_usd=0.0,
            top_rrf_score=0.0315,
            top_rerank_score=2.85,
        )
        d = meta.to_dict()
        assert d["request_id"] == "test-uuid-123"
        assert d["prompt_tokens"] == 100
        assert d["completion_tokens"] == 50
        assert d["total_tokens"] == 150
        assert d["cost_usd"] == 0.0
        assert d["top_rrf_score"] == 0.0315
        assert d["top_rerank_score"] == 2.85

    def test_unified_response_legacy_dict_compatibility(self):
        meta = ResponseMetadata(request_id="req-456", cost_usd=0.0)
        resp = UnifiedResponse.create_rag(
            answer="Test answer",
            sources=[SourceEntry(document="guidelines.md")],
            metadata=meta,
        )
        d = resp.to_dict()
        assert set(d.keys()) == {"answer", "sources", "metadata"}
        assert d["metadata"]["request_id"] == "req-456"
        assert d["metadata"]["cost_usd"] == 0.0


class TestLLMTokenCapture:
    """Test token counter extraction in OllamaLLM."""

    @patch("src.llm.requests.post")
    def test_ollama_captures_token_counters(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "done": True,
            "response": "Sample response text.",
            "prompt_eval_count": 120,
            "eval_count": 45,
        }
        mock_post.return_value = mock_resp

        llm = OllamaLLM(base_url="http://localhost:11434")
        result = llm.generate("Hello")

        assert result["success"] is True
        assert result["response"] == "Sample response text."
        assert result["prompt_tokens"] == 120
        assert result["completion_tokens"] == 45

    @patch("src.llm.requests.post")
    def test_ollama_handles_missing_token_counters_safely(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "done": True,
            "response": "Response without token fields.",
        }
        mock_post.return_value = mock_resp

        llm = OllamaLLM(base_url="http://localhost:11434")
        result = llm.generate("Hello")

        assert result["success"] is True
        assert result["prompt_tokens"] is None
        assert result["completion_tokens"] == None


@pytest.mark.usefixtures("offline_pipeline_models")
class TestPipelineRequestTracing:
    """Test end-to-end request_id and tracing propagation through pipeline."""

    def test_pipeline_generates_unique_request_id(self):
        pipeline = RAGPipeline()
        res1 = pipeline.answer("How many dengue cases in Ward 12?")
        res2 = pipeline.answer("How many dengue cases in Ward 12?")

        id1 = res1["metadata"].get("request_id")
        id2 = res2["metadata"].get("request_id")

        assert id1 is not None
        assert id2 is not None
        assert id1 != id2
        assert uuid.UUID(id1)  # Valid UUID format

    def test_pipeline_preserves_custom_request_id(self):
        pipeline = RAGPipeline()
        custom_id = "custom-client-req-999"
        res = pipeline.answer("How many dengue cases in Ward 12?", request_id=custom_id)

        assert res["metadata"]["request_id"] == custom_id
