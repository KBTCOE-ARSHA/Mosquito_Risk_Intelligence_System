"""Content-free, request-scoped /ask timing trace for local diagnostics."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
from time import perf_counter
from uuid import UUID


def safe_request_id(value):
    """Only UUIDs belong in logs; custom client IDs may contain private text."""
    try:
        return str(UUID(value)) if isinstance(value, str) and len(value) <= 36 else None
    except ValueError:
        return None

_logger = logging.getLogger(__name__)
_PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _resolve_log_dir() -> Path:
    raw = os.getenv("ARSHA_LOG_DIR")
    if raw and raw.strip():
        candidate = Path(raw.strip())
        return candidate if candidate.is_absolute() else (_PROJECT_ROOT / candidate)
    return _PROJECT_ROOT / "logs"


_CURRENT: ContextVar["RequestTiming | None"] = ContextVar("ask_timing", default=None)
_LOG = _resolve_log_dir() / "ask_timing.jsonl"


@dataclass
class RequestTiming:
    request_id: str | None
    started: float = field(default_factory=perf_counter)
    stages_ms: dict[str, float] = field(default_factory=dict)
    model_calls: list[dict] = field(default_factory=list)
    route: str | None = None
    status: int = 200
    verifier_rejections: int = 0

    def add(self, name: str, elapsed_ms: float) -> None:
        self.stages_ms[name] = round(self.stages_ms.get(name, 0.0) + elapsed_ms, 2)

    def generation(self, result: dict) -> None:
        self.add("first_ollama_generation" if not self.model_calls else "retry_ollama_generation",
                 float(result.get("latency_ms") or 0))
        self.model_calls.append({
            "duration_ms": round(float(result.get("latency_ms") or 0), 2),
            "success": bool(result.get("success")),
            "prompt_tokens": result.get("prompt_tokens"),
            "completion_tokens": result.get("completion_tokens"),
            "load_ms": result.get("load_duration_ms"),
            "prompt_eval_ms": result.get("prompt_eval_duration_ms"),
            "eval_ms": result.get("eval_duration_ms"),
            "tokens_per_second": result.get("tokens_per_second"),
        })

    def finish(self) -> dict:
        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": safe_request_id(self.request_id),
            "route": self.route,
            "status": self.status,
            "stages_ms": self.stages_ms,
            "model_calls": self.model_calls,
            "model_call_count": len(self.model_calls),
            "verifier_rejections": self.verifier_rejections,
            "total_ms": round((perf_counter() - self.started) * 1000, 2),
        }


def current() -> RequestTiming | None:
    return _CURRENT.get()


def activate(trace: RequestTiming):
    return _CURRENT.set(trace)


def reset(token) -> None:
    _CURRENT.reset(token)


@contextmanager
def span(name: str):
    start = perf_counter()
    try:
        yield
    finally:
        trace = current()
        if trace is not None:
            trace.add(name, (perf_counter() - start) * 1000)


def write(trace: RequestTiming) -> None:
    """The timing log intentionally contains no question, prompt, answer or identity."""
    try:
        _LOG.parent.mkdir(parents=True, exist_ok=True)
        with _LOG.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(trace.finish(), ensure_ascii=False) + "\n")
    except OSError as exc:
        _logger.warning("Skipping timing log write (%s)", type(exc).__name__)
