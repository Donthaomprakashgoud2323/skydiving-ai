import time
from collections import defaultdict, deque
from typing import Deque, Dict
from fastapi import HTTPException, status
from starlette.requests import HTTPConnection
from app.config.settings import get_settings

settings = get_settings()


class InMemoryRateLimiter:
    def __init__(self, max_requests: int = 120, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._hits[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please wait briefly before retrying.",
            )
        bucket.append(now)

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = InMemoryRateLimiter(max_requests=settings.RATE_LIMIT_PER_MINUTE, window_seconds=60)


async def enforce_rate_limit(connection: HTTPConnection) -> None:
    if connection.url.path in ("/api/health", "/health", "/docs", "/openapi.json"):
        return
    if connection.scope.get("type") == "websocket":
        return
    client_host = connection.client.host if connection.client else "unknown"
    rate_limiter.check(client_host)
