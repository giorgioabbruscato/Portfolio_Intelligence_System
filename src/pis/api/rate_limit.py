"""In-memory rate limiting for write/advise HTTP methods (§30).

``GET /health`` is never limited. When ``rate_limit_requests`` is 0 (default),
the middleware is a no-op / not mounted. Exceeding the sliding window returns
HTTP 429 with ``Retry-After``.

Bucket ids hash ``X-API-Key`` with SHA-256 (never plaintext); missing header
falls back to client IP.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from pis.models.user import hash_api_key

# Methods that cover write/advise/confirm/import (Auth=yes routes in docs/api.md).
_RATE_LIMITED_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class SlidingWindowCounter:
    """Per-key sliding window of request timestamps (process-local, thread-safe)."""

    def __init__(self, *, max_requests: int, window_seconds: float) -> None:
        if max_requests < 1:
            raise ValueError("max_requests must be >= 1")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be > 0")
        self.max_requests = max_requests
        self.window_seconds = float(window_seconds)
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str, *, now: float | None = None) -> bool:
        """Record a hit if under the limit; return False when the caller should 429."""
        ts = time.monotonic() if now is None else now
        cutoff = ts - self.window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                return False
            bucket.append(ts)
            return True

    def retry_after_seconds(self, key: str, *, now: float | None = None) -> int:
        """Seconds until the oldest hit exits the window (at least 1)."""
        ts = time.monotonic() if now is None else now
        with self._lock:
            bucket = self._hits.get(key)
            if not bucket:
                return 1
            oldest = bucket[0]
        remaining = int(self.window_seconds - (ts - oldest)) + 1
        return max(1, remaining)


def client_rate_limit_key(request: Request) -> str:
    """Bucket key: SHA-256 digest of the API key header, else client host.

    Plaintext ``X-API-Key`` values are never stored as in-memory counter keys.
    """
    api_key = (request.headers.get("x-api-key") or "").strip()
    if api_key:
        return f"key:{hash_api_key(api_key)}"
    client = request.client
    host = client.host if client is not None else "unknown"
    return f"ip:{host}"


def _is_health_path(path: str) -> bool:
    return path.rstrip("/") == "/health" or path == "/health"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Limit write/advise methods; never touch ``/health``."""

    def __init__(self, app: ASGIApp, *, counter: SlidingWindowCounter) -> None:
        super().__init__(app)
        self.counter = counter

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if _is_health_path(request.url.path):
            return await call_next(request)
        if request.method not in _RATE_LIMITED_METHODS:
            return await call_next(request)

        key = client_rate_limit_key(request)
        if self.counter.allow(key):
            return await call_next(request)

        retry_after = str(self.counter.retry_after_seconds(key))
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded"},
            headers={"Retry-After": retry_after},
        )
