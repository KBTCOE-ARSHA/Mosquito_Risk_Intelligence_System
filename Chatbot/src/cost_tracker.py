"""
Provider-agnostic cost tracking module for Mosquito RAG Nashik (Phase 3.4).

Calculates monetary cost (USD) for LLM generation based on input/output token counts.
Defaults:
- Local Ollama models (e.g. llama3.2:3b) = $0.00 / 1M tokens.
- Cloud models (e.g. gpt-4o-mini, gpt-4o, claude-3-haiku) can be configured via rates.
"""

import math
import os
from typing import Dict, Tuple, Optional

# Default rates per 1,000,000 tokens: (input_rate_per_1M, output_rate_per_1M)
DEFAULT_MODEL_RATES: Dict[str, Tuple[float, float]] = {
    # Local models (Ollama) — zero monetary cost
    "llama3.2:3b": (0.0, 0.0),
    "llama3.2": (0.0, 0.0),
    "ollama": (0.0, 0.0),
    
    # Reference cloud models (for future provider-agnostic expansion)
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "claude-3-5-haiku": (0.80, 4.00),
    "claude-3-5-sonnet": (3.00, 15.00),
}


class CostTracker:
    """Calculates query execution cost based on model and token counts."""

    def __init__(self, custom_rates: Optional[Dict[str, Tuple[float, float]]] = None):
        self.rates = DEFAULT_MODEL_RATES.copy()
        if custom_rates:
            self.rates.update(custom_rates)

    def calculate_cost(
        self,
        model: str,
        prompt_tokens: Optional[int],
        completion_tokens: Optional[int],
        *, provider: Optional[str] = None,
    ) -> Optional[float]:
        """
        Calculate total cost in USD for a query generation.

        Returns 0.0 if tokens are missing/untracked or model is local (Ollama).
        """
        if provider == "compatible":
            if not all(type(n) is int and 0 <= n <= 100_000_000
                       for n in (prompt_tokens, completion_tokens)):
                return None
            try:
                rates = [float(os.environ[f"LLM_{kind}_USD_PER_MILLION"])
                         for kind in ("INPUT", "OUTPUT")]
            except (KeyError, ValueError):
                return None
            if not all(math.isfinite(rate) and 0 <= rate <= 1e9 for rate in rates):
                return None
            return round((prompt_tokens * rates[0] + completion_tokens * rates[1]) / 1e6, 9)
        if provider == "ollama":
            return 0.0
        if not prompt_tokens and not completion_tokens:
            return 0.0

        p_tokens = prompt_tokens or 0
        c_tokens = completion_tokens or 0

        model_key = (model or "").lower().strip()
        
        # Check exact or prefix match
        matched_rate = (0.0, 0.0)
        for key, rate in self.rates.items():
            if key in model_key or model_key.startswith(key.split(":")[0]):
                matched_rate = rate
                break

        input_rate_per_1m, output_rate_per_1m = matched_rate
        
        cost_input = (p_tokens / 1_000_000.0) * input_rate_per_1m
        cost_output = (c_tokens / 1_000_000.0) * output_rate_per_1m

        return round(cost_input + cost_output, 6)
