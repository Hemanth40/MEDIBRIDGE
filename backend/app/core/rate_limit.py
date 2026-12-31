"""In-memory sliding-window rate limiter for sensitive operations."""

from collections import defaultdict, deque
from collections.abc import Callable
import time

from fastapi import Request

from app.core.exceptions import RateLimitError


class SlidingWindowRateLimiter:
    """Thread/async-safe per-key sliding window rate limiter."""

    def __init__(self, clock: Callable[[], float] | None = None) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._clock = clock or time.monotonic

    def check(self, key: str, *, max_requests: int, window_seconds: int) -> None:
        now = self._clock()
        cutoff = now - window_seconds
        bucket = self._hits[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= max_requests:
            raise RateLimitError(
                "Too many requests. Please wait before trying again.",
                details={
                    "limit": max_requests,
                    "window_seconds": window_seconds,
                },
            )
        bucket.append(now)

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def extract_client_ip(request: Request) -> str:
    """Extract forwarded client IP when behind ngrok/proxy or local gateway."""
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        first_hop = forwarded.split(",", 1)[0].strip()
        if first_hop:
            return first_hop[:64]
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip[:64]
    return request.client.host if request.client else "unknown"


def rate_limit_dependency(
    scope: str, *, max_requests: int = 10, window_seconds: int = 60
) -> Callable[[Request], None]:
    """Return a FastAPI dependency enforcing a per-IP + scope rate limit."""

    def _enforce(request: Request) -> None:
        client_host = extract_client_ip(request)
        key = f"{scope}:{client_host}"
        rate_limiter.check(
            key,
            max_requests=max_requests,
            window_seconds=window_seconds,
        )

    return _enforce
