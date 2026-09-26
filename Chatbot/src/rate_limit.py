"""Small in-process rate limiter for expensive public API entry points."""

from __future__ import annotations

import math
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

    @classmethod
    def from_env(cls) -> "PublicRateLimitSettings":
        return cls(
            ask_requests=_positive_int_from_env("PUBLIC_ASK_RATE_LIMIT_REQUESTS", 30),
            report_requests=_positive_int_from_env("PUBLIC_REPORTS_RATE_LIMIT_REQUESTS", 10),
            window_seconds=_positive_int_from_env("PUBLIC_RATE_LIMIT_WINDOW_SECONDS", 60),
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

    def check(self, scope: str, request_key: str) -> RateLimitDecision:
        """Consume one request allowance, or return the time until one expires."""
        limit = self._limits.get(scope)
        if limit is None:
            return RateLimitDecision(allowed=True)

        now = self._clock()
        cutoff = now - self._window_seconds
        bucket_key = (scope, request_key)

        with self._lock:
            self._prune(cutoff)
            bucket = self._buckets.get(bucket_key)
            if bucket is None:
                # Fail closed instead of allowing attacker-controlled client keys to
                # grow process memory without a bound.
                if len(self._buckets) >= self._max_keys:
                    return RateLimitDecision(
                        allowed=False, retry_after_seconds=self._window_seconds
                    )
                bucket = self._buckets[bucket_key] = deque()

            if len(bucket) >= limit:
                retry_after = max(1, math.ceil(bucket[0] + self._window_seconds - now))
                return RateLimitDecision(
                    allowed=False, retry_after_seconds=retry_after
                )

            bucket.append(now)
            return RateLimitDecision(allowed=True)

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
        {"ask": settings.ask_requests, "reports": settings.report_requests},
        window_seconds=settings.window_seconds,
        max_keys=settings.max_keys,
    )
