from src.cost_tracker import CostTracker
from src.request_timing import RequestTiming


def test_hosted_prices_require_explicit_rates_and_complete_usage(monkeypatch):
    tracker = CostTracker()
    monkeypatch.delenv("LLM_INPUT_USD_PER_MILLION", raising=False)
    assert tracker.calculate_cost("llama3.2", 10, 10, provider="compatible") is None
    monkeypatch.setenv("LLM_INPUT_USD_PER_MILLION", "1")
    monkeypatch.setenv("LLM_OUTPUT_USD_PER_MILLION", "2")
    assert tracker.calculate_cost("demo", 1000, 500, provider="compatible") == 0.002
    assert tracker.calculate_cost("demo", None, 500, provider="compatible") is None


def test_untrusted_usage_is_sanitized():
    trace = RequestTiming(None)
    trace.generation(dict(provider="compatible", model="private-model", prompt_tokens="private",
                          completion_tokens=5, latency_ms=2, success=True))
    row = trace.finish()
    assert row["model_calls"][0]["provider"] == "compatible"
    assert row["model_calls"][0]["prompt_tokens"] is None
    assert "private" not in str(row)
    assert "first_compatible_generation" in row["stages_ms"]


def test_totals_count_only_sent_requests_and_keep_unknown_usage(monkeypatch):
    monkeypatch.setenv("LLM_INPUT_USD_PER_MILLION", "1")
    monkeypatch.setenv("LLM_OUTPUT_USD_PER_MILLION", "2")
    trace = RequestTiming(None)
    for i in range(2):
        trace.generation(dict(provider="compatible", model="demo", prompt_tokens=1000,
                              completion_tokens=500, success=True))
    trace.generation(dict(provider="compatible", attempted=False, error_type="rate_limit"))
    row = trace.finish()
    assert row["model_call_count"] == 2
    assert row["usage"] == {"prompt_tokens": 2000, "completion_tokens": 1000, "cost_usd": 0.004}
    trace.generation(dict(provider="compatible", model="demo", error_type="timeout"))
    assert trace.finish()["usage"]["cost_usd"] is None
    assert trace.finish()["usage"]["prompt_tokens"] is None
