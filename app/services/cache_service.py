"""Thin async Redis cache wrapper used for read-through caching."""
import asyncio
import json
from typing import Any, Optional

from redis.asyncio import Redis, from_url

from app.core.config import settings

_redis_client: Optional[Redis] = None
_redis_client_loop: Optional[asyncio.AbstractEventLoop] = None


def get_redis() -> Redis:
    """Returns a process-wide Redis client, recreated if the event loop changed.

    Redis connections are bound to the asyncio event loop they were created
    on. A single long-lived client is reused within a loop (e.g. the
    uvicorn server's loop) for connection-pool efficiency, but test runners
    that spin up a fresh loop per test would otherwise reuse a client bound
    to an already-closed loop, so we detect and recreate in that case.
    """
    global _redis_client, _redis_client_loop
    current_loop = asyncio.get_event_loop()
    if _redis_client is None or _redis_client_loop is not current_loop:
        _redis_client = from_url(settings.REDIS_URL, encoding="utf-8", decode_responses=True)
        _redis_client_loop = current_loop
    return _redis_client


class CacheService:
    """Read-through JSON cache with a configurable default TTL."""

    def __init__(self, redis: Optional[Redis] = None, default_ttl: Optional[int] = None):
        self.redis = redis or get_redis()
        self.default_ttl = default_ttl or settings.CACHE_TTL_SECONDS

    async def get(self, key: str) -> Optional[Any]:
        raw = await self.redis.get(key)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            return None

    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        await self.redis.set(key, json.dumps(value, default=str), ex=ttl or self.default_ttl)

    async def delete(self, *keys: str) -> None:
        if keys:
            await self.redis.delete(*keys)

    async def delete_by_prefix(self, prefix: str) -> None:
        async for key in self.redis.scan_iter(match=f"{prefix}*"):
            await self.redis.delete(key)
