"""Small key-value cache: Redis when REDIS_URL is set, otherwise memory.

A broken cache must never break a request, so errors count as a miss and are only logged.
"""

import logging
from collections import OrderedDict
from functools import lru_cache
from time import monotonic

from redis.asyncio import Redis

from app.config import get_settings

logger = logging.getLogger(__name__)

MEMORY_MAX_ITEMS = 2000
_memory: OrderedDict[str, tuple[str, float | None]] = OrderedDict()  # key -> value, expiry


@lru_cache
def redis_client() -> Redis | None:
    url = get_settings().redis_url
    return Redis.from_url(url, decode_responses=True, socket_timeout=2) if url else None


async def get(key: str) -> str | None:
    redis = redis_client()
    if redis is None:
        return _memory_get(key)
    try:
        value = await redis.get(key)
        return value.decode() if isinstance(value, bytes) else value
    except Exception:
        logger.warning("cache read failed", exc_info=True)
        return None


async def put(key: str, value: str, ttl_seconds: int | None = None) -> None:
    redis = redis_client()
    if redis is None:
        _memory_put(key, value, ttl_seconds)
        return
    try:
        await redis.set(key, value, ex=ttl_seconds)
    except Exception:
        logger.warning("cache write failed", exc_info=True)


def _memory_get(key: str) -> str | None:
    if key not in _memory:
        return None
    value, expires_at = _memory[key]
    if expires_at is not None and expires_at <= monotonic():
        del _memory[key]
        return None
    _memory.move_to_end(key)  # recently used items are evicted last
    return value


def _memory_put(key: str, value: str, ttl_seconds: int | None) -> None:
    expires_at = None if ttl_seconds is None else monotonic() + ttl_seconds
    _memory[key] = (value, expires_at)
    _memory.move_to_end(key)
    if len(_memory) > MEMORY_MAX_ITEMS:
        _memory.popitem(last=False)


def clear_memory() -> None:
    _memory.clear()
