"""Stdlib bounded sliding-window rate limiter for auth and public endpoints."""

import logging
import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import Request

from app.core.config import Settings
from app.core.errors import TooManyRequestsError

security_logger = logging.getLogger("app.security")


class RateLimiter:
    """In-memory bounded sliding-window rate limiter.

    # shortcut: in-memory per-process rate limiter — move to Redis if running multiple workers (ponytail)
    """

    def __init__(self, max_keys: int = 10_000) -> None:
        self._max_keys = max_keys
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check(self, key: str, max_requests: int, window_seconds: int) -> int | None:
        """Record a hit and return retry_after seconds if limit exceeded, else None."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            if key not in self._buckets and len(self._buckets) >= self._max_keys:
                self._evict_stale(cutoff)
                if len(self._buckets) >= self._max_keys:
                    oldest_key = next(iter(self._buckets))
                    self._buckets.pop(oldest_key, None)

            dq = self._buckets.setdefault(key, deque())
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                retry_after = max(1, int(dq[0] + window_seconds - now) + 1)
                return retry_after
            dq.append(now)
            return None

    def _evict_stale(self, cutoff: float) -> None:
        stale = [k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff]
        for k in stale:
            del self._buckets[k]


def _client_ip(request: Request, settings: Settings) -> str:
    if settings.use_proxy_headers:
        xff = request.headers.get("X-Forwarded-For", "")
        if xff.strip():
            return xff.split(",")[-1].strip()
    return request.client.host if request.client else "local"


def rate_limit(bucket: str, max_requests: int, window_seconds: int) -> Callable[[Request], None]:
    """Create a FastAPI dependency enforcing a per-IP sliding-window rate limit."""

    def dependency(request: Request) -> None:
        settings: Settings = request.app.state.settings
        if not settings.rate_limit_enabled:
            return
        limiter: RateLimiter = request.app.state.rate_limiter
        ip = _client_ip(request, settings)
        key = f"{bucket}:{ip}"
        retry_after = limiter.check(key, max_requests, window_seconds)
        if retry_after is not None:
            security_logger.warning(
                "security.rate_limited bucket=%s ip=%s retry_after=%s",
                bucket,
                ip,
                retry_after,
            )
            raise TooManyRequestsError(retry_after=retry_after)

    return dependency
