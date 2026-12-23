"""
Ollama LLM Client for Grounded RAG Pipeline (Phase 2.1)
Mosquito RAG Nashik

Thin wrapper around Ollama's HTTP REST API for text generation.
Uses raw requests (no LangChain) for direct control over prompt format,
logging, and error handling.

Environment Variables:
    OLLAMA_MODEL     — Model name (default: llama3.2:3b)
    OLLAMA_BASE_URL  — Ollama server URL (default local only when unset/blank:
                       http://127.0.0.1:11434). Set this to a reachable remote
                       Ollama endpoint in production (Render does not host Ollama).
    OLLAMA_TIMEOUT   — Request timeout in seconds (default: 50)
    OLLAMA_NUM_CTX   — Context window sent with every request (default: 8192)
"""

from typing import Protocol
from urllib.parse import urlsplit
import os
import time
from math import ceil
from threading import Lock
from time import monotonic
from dataclasses import dataclass, field
from typing import Dict, Any, Optional

import requests
from dotenv import load_dotenv

load_dotenv()

_DEFAULT_LOCAL_OLLAMA_URL = "http://127.0.0.1:11434"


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


def _env_int(name: str, default: int) -> int:
    """Read an integer environment variable, ignoring blank values."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return int(raw.strip())


def _env_float(name: str, default: float) -> float:
    """Read a floating-point environment variable, ignoring blank values."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return float(raw.strip())


OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
OLLAMA_BASE_URL = _resolve_ollama_base_url()
def inference_budget() -> float:
    seconds = _env_float("ASK_INFERENCE_BUDGET_SECONDS", 55.0)
    if not 0 < seconds <= 3600:
        raise ValueError("Invalid inference budget")
    return seconds


class TextGenerator(Protocol):
    model: str

    def generate(self, prompt: str) -> Dict[str, Any]: ...
    def is_available(self) -> bool: ...


@dataclass(frozen=True)
class TextModelProfile:
    """Runtime text-model settings; business routes depend only on generate()."""

    provider: str
    model: str
    base_url: str
    timeout: float
    keep_alive: str
    max_output_tokens: int
    context_tokens: int
    temperature: float
    ask_deadline_seconds: float
    allow_external: bool = False
    api_key: str = field(default="", repr=False)

    def __post_init__(self):
        url = urlsplit(self.base_url)
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username is not None
                or url.query or url.fragment or url.port == 0 or "\\" in self.base_url
                or any(c.isspace() for c in self.base_url)):
            raise ValueError("Invalid inference endpoint")
        if not 0 < self.timeout <= 3600 or not 0 <= self.temperature <= 2:
            raise ValueError("Invalid inference timeout or temperature")
        if not 0 < self.max_output_tokens < self.context_tokens <= 4194304:
            raise ValueError("Invalid output or context token limit")

    @classmethod
    def from_env(cls) -> "TextModelProfile":
        provider = os.getenv("LLM_PROVIDER", "ollama").strip().lower()
        if provider == "compatible":
            key = os.getenv("LLM_API_KEY", "").strip()
            model = os.getenv("LLM_MODEL", "").strip()
            base = os.getenv("LLM_BASE_URL", "").strip().rstrip("/")
            if (os.getenv("ALLOW_EXTERNAL_TEXT", "").strip().lower() != "true"
                    or not base.startswith("https://") or not model or not model.isprintable()
                    or not key or not key.isascii() or not key.isprintable() or " " in key):
                raise ValueError("Invalid compatible provider configuration or missing opt-in")
            return cls(provider=provider, model=model, base_url=base, api_key=key,
                       timeout=_env_float("LLM_TIMEOUT", 50), keep_alive="",
                       max_output_tokens=_env_int("LLM_MAX_OUTPUT_TOKENS", 512),
                       context_tokens=_env_int("LLM_CONTEXT_TOKENS", 8192),
                       temperature=_env_float("LLM_TEMPERATURE", 0.1),
                       ask_deadline_seconds=inference_budget(), allow_external=True)
        if provider != "ollama":
            raise ValueError("Unsupported text LLM provider")
        return cls(
            provider=provider,
            allow_external=os.getenv("ALLOW_EXTERNAL_TEXT", "").strip().lower() == "true",
            model=os.getenv("OLLAMA_MODEL", "").strip() or "llama3.2:3b",
            base_url=_resolve_ollama_base_url(),
            timeout=_env_float("OLLAMA_TIMEOUT", 50.0),
            keep_alive=os.getenv("OLLAMA_KEEP_ALIVE", "60m").strip() or "60m",
            # Logged answers peak at ~384 tokens; the cap only stops runaway generations.
            max_output_tokens=_env_int("OLLAMA_MAX_OUTPUT_TOKENS", 512),
            # Sent explicitly: Ollama's 4096 default silently drops the start of the
            # prompt (the grounding rules) and RAG prompts already reach ~3,700 tokens.
            context_tokens=_env_int("OLLAMA_NUM_CTX", 8192),
            temperature=_env_float("OLLAMA_TEMPERATURE", 0.1),
            ask_deadline_seconds=inference_budget(),
        )


def create_text_generator(profile: Optional[TextModelProfile] = None) -> TextGenerator:
    profile = profile or TextModelProfile.from_env()
    if profile.provider == "compatible":
        return CompatibleClient(profile)
    if profile.provider == "ollama":
        return OllamaLLM(profile=profile)
    raise ValueError("Unsupported text LLM provider")


def parse_generation(response) -> tuple[dict, Optional[str]]:
    """Keep diagnostics independent of remote response text."""
    if response.status_code != 200:
        return {}, f"generation returned HTTP {response.status_code}"
    try:
        data = response.json()
    except ValueError:
        return {}, "invalid generation JSON"
    if not isinstance(data, dict) or "error" in data:
        return {}, "invalid generation result or model error"
    if data.get("done") is not True:
        return {}, "generation did not complete"
    if not isinstance(data.get("response"), str) or not data["response"].strip():
        return {}, "no generated text"
    return data, None


def is_external(url: str) -> bool:
    return urlsplit(url).hostname not in {"127.0.0.1", "::1", "localhost"}


def generate_public(client, prompt, request, documents=()):
    """Only explicitly classified community prompts may cross the text boundary."""
    from src.auth import Role

    if not isinstance(client, PolicyClient) or not client.external:
        return client.generate(prompt)
    user = request.user_context
    public = (user is not None and user.role is Role.COMMUNITY and not user.authenticated
              and all(doc.metadata.get("classification") == "public" for doc in documents))
    return client.generate(prompt, public=public)


class PolicyClient:
    def generate(self, prompt: str, *, public=False) -> Dict[str, Any]:
        from src.request_timing import current

        if self.external and not (self.profile.allow_external and public
                                  and urlsplit(self.base_url).scheme == "https"):
            return dict(success=False, model=self.model, response="", latency_ms=0,
                        error="External inference blocked by policy", error_type="policy")
        result = self._generate(prompt)
        result["provider"] = self.profile.provider
        trace = current()
        if trace is not None:
            trace.generation(result)
        return result


class CompatibleClient(PolicyClient):
    """Single-attempt chat completions transport. Readiness is configuration only."""
    external = True

    def __init__(self, profile):
        self.profile = profile
        self.model = profile.model
        self.base_url = profile.base_url
        self._cooldown_lock = Lock()
        self._retry_at = 0.0

    def is_available(self):
        return bool(self.profile.api_key and self.profile.allow_external)

    def _generate(self, prompt):
        from src.request_timing import current

        started = time.perf_counter()
        trace = current()
        remaining = self.profile.ask_deadline_seconds
        if trace is not None:
            remaining -= started - trace.started
        result = dict(success=False, model=self.model, response="", provider="compatible",
                      prompt_tokens=None, completion_tokens=None, error=None)

        def fail(kind):
            result.update(error_type=kind, error="Text generation failed: " + kind)
            return result

        try:
            if remaining <= 0:
                result["attempted"] = False
                return fail("budget")
            with self._cooldown_lock:
                delay = self._retry_at - monotonic()
            if delay > 0:
                result.update(retry_after=ceil(delay), attempted=False)
                return fail("rate_limit")
            with requests.Session() as session:
                session.trust_env = False
                response = session.post(
                    self.base_url + "/chat/completions",
                    headers={"Authorization": "Bearer " + self.profile.api_key},
                    json={"model": self.model, "messages": [{"role": "user", "content": prompt}],
                          "max_tokens": self.profile.max_output_tokens,
                          "temperature": self.profile.temperature, "stream": False},
                    allow_redirects=False, timeout=min(remaining, self.profile.timeout))
            status = response.status_code
            if status == 429:
                try:
                    if response.json()["error"]["code"] == "insufficient_quota":
                        return fail("quota")
                except (KeyError, TypeError, ValueError):
                    pass
                raw_delay = response.headers.get("Retry-After")
                delay = (int(raw_delay) if isinstance(raw_delay, str) and len(raw_delay) <= 9
                         and raw_delay.isdecimal() else 5)
                with self._cooldown_lock:
                    now = monotonic()
                    self._retry_at = max(self._retry_at, now + min(300, max(1, delay)))
                    result["retry_after"] = ceil(self._retry_at - now)
                return fail("rate_limit")
            if status != 200:
                return fail({401: "credentials", 403: "credentials", 404: "model",
                             408: "timeout"}.get(status, "upstream"))
            data = response.json()
            choice = data["choices"][0]
            answer = choice["message"]["content"]
            if choice["finish_reason"] != "stop" or not isinstance(answer, str) or not answer.strip():
                return fail("malformed")
            usage = data.get("usage")
            if isinstance(usage, dict):
                for name in ("prompt_tokens", "completion_tokens"):
                    count = usage.get(name)
                    if type(count) is int and count >= 0:
                        result[name] = count
            result.update(success=True, response=answer.strip())
            return result
        except requests.ConnectTimeout:
            return fail("connect_timeout")
        except requests.ReadTimeout:
            return fail("read_timeout")
        except requests.Timeout:
            return fail("timeout")
        except requests.ConnectionError:
            return fail("connection")
        except (KeyError, TypeError, IndexError, ValueError):
            return fail("malformed")
        except requests.RequestException:
            return fail("transport")
        finally:
            result["latency_ms"] = (time.perf_counter() - started) * 1000


class OllamaLLM(PolicyClient):
    """Lightweight Ollama HTTP client for single-turn generation."""

    def __init__(
        self,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: Optional[int] = None,
        *, profile: Optional[TextModelProfile] = None,
    ):
        profile = profile or TextModelProfile.from_env()
        self.profile = profile
        if profile.provider != "ollama":
            raise ValueError("Ollama client requires an Ollama profile")
        self.model = model or profile.model
        resolved = (base_url if base_url is not None else profile.base_url) or ""
        self.base_url = resolved.strip().rstrip("/")
        self.timeout = timeout if timeout is not None else profile.timeout
        self.external = is_external(self.base_url)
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
            # Exact tag match only: llama3.2:1b must not satisfy llama3.2:3b.
            # Ollama treats an untagged name as ":latest".
            def canonical(name: str) -> str:
                name = name.strip()
                return name if ":" in name else f"{name}:latest"

            wanted = canonical(self.model)
            return any(canonical(m.get("name", "")) == wanted for m in models)
        except requests.ConnectionError:
            return False
        except Exception:
            return False

    def _generate(self, prompt: str) -> Dict[str, Any]:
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
            "load_duration_ms": None,
            "prompt_eval_duration_ms": None,
            "eval_duration_ms": None,
            "tokens_per_second": None,
        }

        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": self.profile.temperature,
                "top_p": 0.9,
                "num_predict": self.profile.max_output_tokens,
                "num_ctx": self.profile.context_tokens,
                "repeat_penalty": 1.1,
            },
            "keep_alive": self.profile.keep_alive,
        }

        if not self.base_url or not self.generate_url:
            result["attempted"] = False
            result["error"] = (
                "OLLAMA_BASE_URL is not configured. "
                "Set it to a reachable Ollama HTTP endpoint."
            )
            return result

        effective_timeout = self.timeout
        from src.request_timing import current as current_timing
        trace = current_timing()
        if trace is not None:
            remaining = self.profile.ask_deadline_seconds - (time.perf_counter() - trace.started)
            if remaining <= 0:
                result.update(attempted=False, error_type="budget")
                result["error"] = "Request inference time budget exhausted."
                return result
            effective_timeout = min(effective_timeout, remaining)

        start_time = time.perf_counter()
        try:
            resp = requests.post(
                self.generate_url,
                json=payload,
                allow_redirects=False,
                # A silent TCP endpoint previously occupied a slot for ~21 s.
                # Keep the longer read budget for actual model generation.
                timeout=(min(3.0, effective_timeout), effective_timeout),
            )
            latency_ms = (time.perf_counter() - start_time) * 1000

            result["latency_ms"] = latency_ms

            if resp.status_code != 200:
                result["error"] = (
                    f"Ollama returned HTTP {resp.status_code}"
                )
                return result

            data, error = parse_generation(resp)
            if error:
                result["error"] = error
                return result
            result["response"] = data.get("response", "").strip()
            for field, key in (("prompt_tokens", "prompt_eval_count"), ("completion_tokens", "eval_count")):
                value = data.get(key)
                if type(value) is int and 0 <= value <= 100_000_000:
                    result[field] = value
            for key in ("load_duration", "prompt_eval_duration", "eval_duration"):
                value = data.get(key)
                result[key + "_ms"] = round(value / 1_000_000, 2) if isinstance(value, (int, float)) else None
            if result["completion_tokens"] and data.get("eval_duration"):
                result["tokens_per_second"] = round(
                    result["completion_tokens"] * 1_000_000_000 / data["eval_duration"], 2
                )
            result["success"] = True

        except requests.ConnectTimeout:
            result["failure_category"] = "connect_timeout"
            result["error"] = "Ollama connection timed out."
        except requests.ConnectionError:
            result["failure_category"] = "connection"
            result["error"] = (
                "Cannot connect to Ollama. "
                "Set OLLAMA_BASE_URL to a reachable Ollama service."
            )
        except requests.Timeout:
            result["failure_category"] = "model_timeout"
            result["error"] = (
                f"Ollama request timed out after {effective_timeout:.1f}s. "
                "The model may be loading or the prompt may be too long."
            )
        except Exception as e:
            result["error"] = f"Unexpected error during generation ({type(e).__name__})"
        finally:
            if not result["latency_ms"]:
                result["latency_ms"] = (time.perf_counter() - start_time) * 1000

        return result
