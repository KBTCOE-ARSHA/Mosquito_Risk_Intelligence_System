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
from uuid import UUID, uuid4
from threading import Lock
import asyncio

from fastapi.exceptions import ResponseValidationError
from starlette.responses import JSONResponse


def safe_request_id(value):
    """Only UUIDs belong in logs; custom client IDs may contain private text."""
    try:
        return str(UUID(value)) if isinstance(value, str) and len(value) <= 36 else None
    except ValueError:
        return None

_logger = logging.getLogger(__name__)
_WRITE_LOCK = Lock()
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
    status: int | None = None
    failure: str | None = None
    response_complete: bool = False
    ended: float | None = None
    verifier_rejections: int = 0

    def add(self, name: str, elapsed_ms: float) -> None:
        self.stages_ms[name] = round(self.stages_ms.get(name, 0.0) + elapsed_ms, 2)

    def generation(self, result: dict) -> None:
        import hashlib
        from src.cost_tracker import CostTracker

        provider = "compatible" if result.get("provider") == "compatible" else "ollama"
        model = str(result.get("model") or "unknown")
        def count(key):
            value = result.get(key)
            return value if type(value) is int and 0 <= value <= 100_000_000 else None

        prompt, completion = count("prompt_tokens"), count("completion_tokens")
        attempt = "retry" if self.model_calls else "first"
        self.add(f"{attempt}_{provider}_generation",
                 float(result.get("latency_ms") or 0))
        category = result.get("failure_category") or result.get("error_type")
        self.model_calls.append({
            "failure": category if category in (
                "connect_timeout", "connection", "model_timeout", "timeout", "read_timeout", "rate_limit",
                "quota", "credentials", "model", "malformed", "budget", "upstream", "transport",
            ) else None,
            "duration_ms": round(float(result.get("latency_ms") or 0), 2),
            "success": bool(result.get("success")),
            "provider": provider,
            "retry_after": count("retry_after"),
            "attempted": result.get("attempted") is not False,
            "model_id": hashlib.sha256(model.encode()).hexdigest()[:12],
            "cost_usd": CostTracker().calculate_cost(model, prompt, completion, provider=provider),
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "load_ms": result.get("load_duration_ms"),
            "prompt_eval_ms": result.get("prompt_eval_duration_ms"),
            "eval_ms": result.get("eval_duration_ms"),
            "tokens_per_second": result.get("tokens_per_second"),
        })

    def finish(self) -> dict:
        attempts = [call for call in self.model_calls if call.get("attempted", True)]
        usage = {}
        for metric in ("prompt_tokens", "completion_tokens", "cost_usd"):
            values = [call.get(metric) for call in attempts]
            usage[metric] = sum(values) if None not in values else None
        return {
            "path": "/ask",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": safe_request_id(self.request_id),
            "route": self.route,
            "status": self.status,
            "failure": self.failure,
            "response_complete": self.response_complete,
            "stages_ms": self.stages_ms,
            "model_calls": self.model_calls,
            "model_call_count": len(attempts),
            "usage": usage,
            "verifier_rejections": self.verifier_rejections,
            "total_ms": round(((self.ended or perf_counter()) - self.started) * 1000, 2),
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
        with _WRITE_LOCK, _LOG.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(trace.finish(), ensure_ascii=False) + "\n")
    except (OSError, TypeError, ValueError) as exc:
        _logger.warning("Skipping timing log write (%s)", type(exc).__name__)


class AskTimingMiddleware:
    """Observe one POST /ask across admission, validation and response delivery."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (scope["type"] != "http" or scope["method"] != "POST"
                or scope["path"] != "/ask"):
            return await self.app(scope, receive, send)

        trace = RequestTiming(str(uuid4()))
        scope.setdefault("state", {})["ask_trace"] = trace

        async def observe(message):
            if message["type"] == "http.response.start":
                trace.status = message["status"]
                trace.add("response_start", (perf_counter() - trace.started) * 1000)
                message["headers"] = [
                    (k, v) for k, v in message.get("headers", []) if k.lower() != b"x-request-id"
                ] + [(b"x-request-id", trace.request_id.encode("ascii"))]
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body"):
                trace.response_complete = True
                trace.ended = perf_counter()

        try:
            await self.app(scope, receive, observe)
        except ResponseValidationError:
            # A rejected result may contain arbitrary data in the route field.
            trace.route = None
            trace.failure = "response_validation"
            _logger.error("/ask response validation failed (request_id=%s)", trace.request_id)
            if trace.status is not None:
                raise
            await JSONResponse({"detail": "Unable to prepare the chat response."},
                               status_code=500)(scope, receive, observe)
        except asyncio.CancelledError:
            trace.failure = "cancelled"
            raise
        except Exception:
            if trace.status is None:
                # Starlette's outer ServerErrorMiddleware emits the fallback 500.
                trace.status = 500
                trace.failure = "unhandled_error"
            else:
                trace.failure = "response_interrupted"
            raise
        finally:
            trace.ended = trace.ended or perf_counter()
            if not trace.failure:
                if not trace.response_complete:
                    trace.failure = "response_incomplete"
                elif trace.status and trace.status >= 400:
                    trace.failure = {
                        400: "bad_request", 401: "unauthorized", 403: "forbidden",
                        413: "body_too_large", 422: "request_validation", 429: "rate_limited",
                    }.get(trace.status, "http_error")
            try:
                await asyncio.to_thread(write, trace)
            except Exception as exc:
                _logger.warning("Skipping request timing (%s)", type(exc).__name__)
