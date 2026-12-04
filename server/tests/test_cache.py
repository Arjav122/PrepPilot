import os

import pytest
from redis.asyncio import Redis

from app.services import cache

TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "")


async def test_hit_miss_and_overwrite() -> None:
    assert await cache.get("key") is None
    await cache.put("key", "one")
    await cache.put("key", "two")
    assert await cache.get("key") == "two"


async def test_values_expire(monkeypatch: pytest.MonkeyPatch) -> None:
    now = 1000.0
    monkeypatch.setattr(cache, "monotonic", lambda: now)
    await cache.put("key", "value", ttl_seconds=60)
    now = 1059.0
    assert await cache.get("key") == "value"
    now = 1060.0
    assert await cache.get("key") is None


async def test_least_recently_used_is_dropped_when_full(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cache, "MEMORY_MAX_ITEMS", 2)
    await cache.put("a", "1")
    await cache.put("b", "2")
    await cache.get("a")
    await cache.put("c", "3")
    assert [await cache.get(key) for key in "abc"] == ["1", None, "3"]


async def test_a_broken_redis_counts_as_a_miss(monkeypatch: pytest.MonkeyPatch) -> None:
    broken = Redis.from_url("redis://127.0.0.1:1", socket_connect_timeout=1)
    monkeypatch.setattr(cache, "redis_client", lambda: broken)
    await cache.put("key", "value")
    assert await cache.get("key") is None


@pytest.mark.skipif(not TEST_REDIS_URL, reason="TEST_REDIS_URL is not set")
async def test_redis_stores_text_with_expiry(monkeypatch: pytest.MonkeyPatch) -> None:
    redis = Redis.from_url(TEST_REDIS_URL, decode_responses=True)
    monkeypatch.setattr(cache, "redis_client", lambda: redis)
    await redis.delete("preppilot-test")
    assert await cache.get("preppilot-test") is None
    await cache.put("preppilot-test", "naïve", ttl_seconds=60)
    assert await cache.get("preppilot-test") == "naïve"
    assert 0 < await redis.ttl("preppilot-test") <= 60
    await redis.aclose()
