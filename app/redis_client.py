"""Optional async Redis client.

Redis is used for token revocation and can host Celery. The API must remain
functional without it in local mode, so every helper degrades gracefully.
"""

from __future__ import annotations

import redis.asyncio as redis

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

_client: redis.Redis | None = None


def get_redis() -> redis.Redis | None:
    global _client
    if not settings.redis_enabled:
        return None
    if _client is None:
        _client = redis.from_url(settings.redis_url, decode_responses=True)
    return _client


async def close_redis() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


async def redis_ping() -> bool:
    client = get_redis()
    if client is None:
        return False
    try:
        return bool(await client.ping())
    except Exception as exc:  # pragma: no cover - depends on external service
        logger.warning("redis_ping_failed", error=str(exc))
        return False


async def revoke_token(jti: str, ttl_seconds: int) -> None:
    """Best-effort denylist entry for a JWT id. No-op without Redis."""

    client = get_redis()
    if client is None or ttl_seconds <= 0:
        return
    try:
        await client.setex(f"revoked:jti:{jti}", ttl_seconds, "1")
    except Exception as exc:  # pragma: no cover - depends on external service
        logger.warning("token_revocation_failed", error=str(exc))


async def redis_rate_limit_hit(
    key: str, limit: int, window_seconds: int
) -> bool | None:
    """Fixed-window counter shared across API workers.

    Returns True when the request is allowed, False when the limit is reached,
    and None when Redis is not available so the caller can use a local fallback.
    """
    client = get_redis()
    if client is None:
        return None
    try:
        redis_key = f"ratelimit:{key}"
        count = int(await client.incr(redis_key))
        if count == 1:
            await client.expire(redis_key, window_seconds)
        return count <= limit
    except Exception as exc:  # pragma: no cover - depends on external service
        logger.warning("rate_limit_redis_failed", error=str(exc))
        return None


async def is_token_revoked(jti: str) -> bool:
    client = get_redis()
    if client is None:
        return False
    try:
        return bool(await client.exists(f"revoked:jti:{jti}"))
    except Exception as exc:  # pragma: no cover - depends on external service
        logger.warning("token_revocation_check_failed", error=str(exc))
        return False
