"""Redis-backed fixed-window rate limiting middleware."""
import time

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import settings
from app.services.cache_service import get_redis

# Paths that should never be rate limited (infra/health checks).
_EXEMPT_PATHS = {"/health", "/", "/docs", "/openapi.json", "/redoc"}


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Limits each client (by API key/user or IP) to N requests per window.

    Uses a simple fixed-window counter in Redis via INCR + EXPIRE, which is
    sufficiently accurate for API abuse protection while remaining O(1) per
    request.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path in _EXEMPT_PATHS:
            return await call_next(request)

        client_key = self._resolve_client_key(request)
        window = int(time.time()) // settings.RATE_LIMIT_WINDOW_SECONDS
        redis_key = f"ratelimit:{client_key}:{window}"

        redis = get_redis()
        current = await redis.incr(redis_key)
        if current == 1:
            await redis.expire(redis_key, settings.RATE_LIMIT_WINDOW_SECONDS)

        if current > settings.RATE_LIMIT_REQUESTS:
            return JSONResponse(
                status_code=429,
                content={
                    "success": False,
                    "error": {
                        "code": "rate_limit_exceeded",
                        "message": "Too many requests. Please try again later.",
                        "details": {},
                    },
                },
                headers={"Retry-After": str(settings.RATE_LIMIT_WINDOW_SECONDS)},
            )

        response = await call_next(request)
        remaining = max(settings.RATE_LIMIT_REQUESTS - current, 0)
        response.headers["X-RateLimit-Limit"] = str(settings.RATE_LIMIT_REQUESTS)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response

    @staticmethod
    def _resolve_client_key(request: Request) -> str:
        auth_header = request.headers.get("Authorization")
        if auth_header:
            return f"auth:{hash(auth_header) & 0xFFFFFFFF}"
        client_host = request.client.host if request.client else "unknown"
        return f"ip:{client_host}"
