"""
Ollama LLM Client for Grounded RAG Pipeline (Phase 2.1)
Mosquito RAG Nashik

Thin wrapper around Ollama's HTTP REST API for text generation.
Uses raw requests (no LangChain) for direct control over prompt format,
logging, and error handling.

Environment Variables:
    OLLAMA_MODEL     — Model name (default: llama3.2:3b)
    OLLAMA_BASE_URL  — Ollama server URL (default local only when unset/blank:
                       http://localhost:11434). Set this to a reachable remote
                       Ollama endpoint in production (Render does not host Ollama).
    OLLAMA_TIMEOUT   — Request timeout in seconds (default: 120)
"""

import os
import time
from typing import Dict, Any, Optional

import requests
from dotenv import load_dotenv

load_dotenv()

_DEFAULT_LOCAL_OLLAMA_URL = "http://localhost:11434"


def _resolve_ollama_base_url() -> str:
    """
    Resolve OLLAMA_BASE_URL from the environment.

    Empty/whitespace values are treated as unset so production blueprints can
    leave the key present without forcing a broken empty URL. Local default is
    only applied when the variable is absent or blank.
    """
    raw = os.getenv("OLLAMA_BASE_URL")
    if raw is None or not raw.strip():
        return _DEFAULT_LOCAL_OLLAMA_URL
    return raw.strip().rstrip("/")


OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
OLLAMA_BASE_URL = _resolve_ollama_base_url()
OLLAMA_TIMEOUT = int(os.getenv("OLLAMA_TIMEOUT", "120"))


class OllamaLLM:
    """Lightweight Ollama HTTP client for single-turn generation."""

    def __init__(
        self,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: Optional[int] = None,
    ):
        self.model = model or OLLAMA_MODEL
        resolved = (base_url if base_url is not None else OLLAMA_BASE_URL) or ""
        self.base_url = resolved.strip().rstrip("/")
        self.timeout = timeout or OLLAMA_TIMEOUT
        self.generate_url = f"{self.base_url}/api/generate" if self.base_url else ""

    def is_available(self) -> bool:
        """Check if Ollama server is reachable and model is loaded."""
        if not self.base_url:
            return False
        try:
            resp = requests.get(
                f"{self.base_url}/api/tags",
                timeout=10,
            )
            if resp.status_code != 200:
                return False
            models = resp.json().get("models", [])
            model_names = [m.get("name", "") for m in models]
            # Check if our model (or a prefix match) is available
            return any(
                self.model in name or name.startswith(self.model.split(":")[0])
                for name in model_names
            )
        except requests.ConnectionError:
            return False
        except Exception:
            return False

    def generate(self, prompt: str) -> Dict[str, Any]:
        """
        Send a prompt to Ollama and return the response.

        Args:
            prompt: The full assembled prompt string.

        Returns:
            {
                "response": str,      # Generated text
                "latency_ms": float,  # Round-trip time in milliseconds
                "model": str,         # Model name used
                "success": bool,      # Whether generation succeeded
                "error": str | None,  # Error message if failed
            }
        """
        result = {
            "response": "",
            "latency_ms": 0.0,
            "model": self.model,
            "success": False,
            "error": None,
            "prompt_tokens": None,
            "completion_tokens": None,
        }

        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.1,       # Low temperature for factual grounding
                "top_p": 0.9,
                "num_predict": 1024,       # Max tokens to generate
                "repeat_penalty": 1.1,
            },
        }

        if not self.base_url or not self.generate_url:
            result["error"] = (
                "OLLAMA_BASE_URL is not configured. "
                "Set it to a reachable Ollama HTTP endpoint."
            )
            return result

        try:
            start_time = time.time()
            resp = requests.post(
                self.generate_url,
                json=payload,
                timeout=self.timeout,
            )
            latency_ms = (time.time() - start_time) * 1000

            result["latency_ms"] = latency_ms

            if resp.status_code != 200:
                result["error"] = (
                    f"Ollama returned HTTP {resp.status_code}: {resp.text[:500]}"
                )
                return result

            data = resp.json()
            result["response"] = data.get("response", "").strip()
            result["prompt_tokens"] = data.get("prompt_eval_count")
            result["completion_tokens"] = data.get("eval_count")
            result["success"] = True

        except requests.ConnectionError:
            result["error"] = (
                f"Cannot connect to Ollama at {self.base_url}. "
                "Set OLLAMA_BASE_URL to a reachable Ollama service."
            )
        except requests.Timeout:
            result["error"] = (
                f"Ollama request timed out after {self.timeout}s. "
                "The model may be loading or the prompt may be too long."
            )
        except Exception as e:
            result["error"] = f"Unexpected error during generation: {str(e)}"

        return result
