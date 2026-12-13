"""Small in-process rate limiter for expensive public API entry points."""

from __future__ import annotations

import hmac
import math
import secrets
import os
import time
from collections import deque
from dataclasses import dataclass
from threading import Lock
from typing import Callable, Deque, Mapping


def _positive_int_from_env(name: str, default: int) -> int:
    """Read a positive integer setting, falling back safely for bad values."""
    try:
        value = int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


@dataclass(frozen=True)
class PublicRateLimitSettings:
    ask_requests: int = 30
    report_requests: int = 10
    window_seconds: int = 60
    max_keys: int = 10_000
    network_asks: int = 300
    network_reports: int = 100

    @classmethod
    def from_env(cls) -> "PublicRateLimitSettings":
        return cls(
            ask_requests=_positive_int_from_env("PUBLIC_ASK_RATE_LIMIT_REQUESTS", 30),
            report_requests=_positive_int_from_env("PUBLIC_REPORTS_RATE_LIMIT_REQUESTS", 10),
            window_seconds=_positive_int_from_env("PUBLIC_RATE_LIMIT_WINDOW_SECONDS", 60),
            network_asks=_positive_int_from_env("PUBLIC_NETWORK_ASK_REQUESTS", 300),
            network_reports=_positive_int_from_env("PUBLIC_NETWORK_REPORT_REQUESTS", 100),
            max_keys=_positive_int_from_env("PUBLIC_RATE_LIMIT_MAX_KEYS", 10_000),
        )


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: int = 0


class SlidingWindowRateLimiter:
    """Thread-safe, bounded sliding-window limiter stored in this process only."""

    def __init__(
        self,
        limits: Mapping[str, int],
        *,
        window_seconds: int,
        max_keys: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if window_seconds <= 0 or max_keys <= 0 or any(limit <= 0 for limit in limits.values()):
            raise ValueError("Rate-limit configuration values must be positive.")
        self._limits = dict(limits)
        self._window_seconds = window_seconds
        self._max_keys = max_keys
        self._clock = clock
        self._buckets: dict[tuple[str, str], Deque[float]] = {}
        self._lock = Lock()

    def check(self, scope: str, request_key: str, *, network: str | None = None) -> RateLimitDecision:
        """Debit both allowances atomically so denied requests do not drain either."""
        keys = [(scope, request_key)]
        if network is not None:
            keys.append(("network_" + scope, network))
        keys = [key for key in keys if key[0] in self._limits]
        with self._lock:
            now = self._clock()
            self._prune(now - self._window_seconds)
            missing = sum(key not in self._buckets for key in keys)
            if len(self._buckets) + missing > self._max_keys:
                return RateLimitDecision(False, self._window_seconds)
            retry = 0
            for key in keys:
                bucket = self._buckets.get(key)
                if bucket and len(bucket) >= self._limits[key[0]]:
                    retry = max(retry, 1, math.ceil(bucket[0] + self._window_seconds - now))
            if retry:
                return RateLimitDecision(False, retry)
            for key in keys:
                self._buckets.setdefault(key, deque()).append(now)
            return RateLimitDecision(True)

    def reset(self) -> None:
        """Clear state (used on process startup and by isolated tests)."""
        with self._lock:
            self._buckets.clear()

    def _prune(self, cutoff: float) -> None:
        expired_keys = []
        for bucket_key, bucket in self._buckets.items():
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if not bucket:
                expired_keys.append(bucket_key)
        for bucket_key in expired_keys:
            del self._buckets[bucket_key]


def build_public_rate_limiter(
    settings: PublicRateLimitSettings | None = None,
) -> SlidingWindowRateLimiter:
    settings = settings or PublicRateLimitSettings.from_env()
    return SlidingWindowRateLimiter(
        {"ask": settings.ask_requests, "reports": settings.report_requests,
         "network_ask": settings.network_asks, "network_reports": settings.network_reports},
        window_seconds=settings.window_seconds,
        max_keys=settings.max_keys,
    )

# Session-only quota labels, independent of staff identity and conversations.
QUOTA_COOKIE = "arsha_quota"
_cookie_key = secrets.token_bytes(32)


def new_quota_cookie() -> str:
    label = secrets.token_hex(16)
    return label + hmac.digest(_cookie_key, label.encode(), "sha256").hex()


def browser_label(value: str | None) -> str | None:
    if not value or len(value) != 96 or not value.isascii():
        return None
    label = value[:32]
    expected = hmac.digest(_cookie_key, label.encode(), "sha256").hex()
    return label if hmac.compare_digest(value[32:], expected) else None
