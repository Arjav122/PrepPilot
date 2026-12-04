import os

import pytest
from fastapi import HTTPException
from httpx2 import AsyncClient
from limits.aio.storage import RedisStorage
from limits.aio.storage.redis.redispy import RedispyBridge
from limits.aio.strategies import FixedWindowRateLimiter

from app import deps
from app.config import get_settings
from tests.conftest import PASSWORD, Account

AUTH = "/api/v1/auth"
TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "")


async def test_login_is_limited_per_email(client: AsyncClient, account: Account) -> None:
    async def attempt(email: str, password: str) -> int:
        body = {"email": email, "password": password}
        return (await client.post(f"{AUTH}/login", json=body)).status_code

    assert [await attempt("asha@example.com", "wrong") for _ in range(5)] == [401] * 5
    assert await attempt("asha@example.com", PASSWORD) == 429  # even the right password waits
    assert await attempt("ASHA@example.com", PASSWORD) == 429  # upper case is the same account
    assert await attempt("other@example.com", PASSWORD) == 401  # other accounts are not affected


async def test_login_is_limited_per_ip(client: AsyncClient) -> None:
    codes = []
    for number in range(11):
        body = {"email": f"user{number}@example.com", "password": "wrong"}
        response = await client.post(f"{AUTH}/login", json=body)
        codes.append(response.status_code)
    assert codes == [401] * 10 + [429]
    assert 1 <= int(response.headers["Retry-After"]) <= 60
    assert isinstance(response.json()["detail"], str)


async def test_an_invented_address_does_not_reset_the_limit(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Behind a proxy, only the header that the proxy itself writes tells visitors apart."""
    monkeypatch.setattr(get_settings(), "client_ip_header", "CF-Connecting-IP")

    async def attempt(visitor: str, number: int) -> int:
        body = {"email": f"user{number}@example.com", "password": "wrong"}
        headers = {"CF-Connecting-IP": visitor, "X-Forwarded-For": f"203.0.113.{number}"}
        return (await client.post(f"{AUTH}/login", json=body, headers=headers)).status_code

    assert [await attempt("198.51.100.1", n) for n in range(11)] == [401] * 10 + [429]
    assert await attempt("198.51.100.2", 11) == 401  # another visitor is not affected


async def test_register_and_forgot_password_are_limited(client: AsyncClient) -> None:
    async def statuses(path: str, body: dict[str, str], count: int) -> list[int]:
        return [(await client.post(AUTH + path, json=body)).status_code for _ in range(count)]

    assert await statuses("/register", {}, 6) == [422] * 5 + [429]
    assert await statuses("/forgot-password", {"email": "a@example.com"}, 4) == [202] * 3 + [429]


async def test_password_change_is_limited(client: AsyncClient, account: Account) -> None:
    url = "/api/v1/users/me/password"
    body = {"current_password": "wrong", "new_password": "brand-new-pass"}
    responses = [await client.post(url, json=body, headers=account.headers) for _ in range(6)]
    assert [response.status_code for response in responses] == [400] * 5 + [429]


async def test_limits_still_work_when_redis_is_down(monkeypatch: pytest.MonkeyPatch) -> None:
    storage = RedisStorage("async+redis://127.0.0.1:1", implementation="redispy", socket_timeout=1)
    broken = FixedWindowRateLimiter(storage)
    monkeypatch.setattr(deps, "redis_limiter", lambda: broken)

    await deps.enforce_limit("1/minute", "test", "key")
    with pytest.raises(HTTPException) as error:
        await deps.enforce_limit("1/minute", "test", "key")
    assert error.value.status_code == 429


@pytest.mark.skipif(not TEST_REDIS_URL, reason="TEST_REDIS_URL is not set")
async def test_limits_are_counted_in_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "redis_url", TEST_REDIS_URL)
    deps.redis_limiter.cache_clear()
    limiter = deps.redis_limiter()
    assert limiter is not None
    assert isinstance(limiter.storage, RedisStorage)
    assert isinstance(limiter.storage.bridge, RedispyBridge)
    try:
        await limiter.storage.reset()
        await deps.enforce_limit("1/minute", "test", "key")
        await deps.memory_limiter().storage.reset()  # the count must not live in memory
        with pytest.raises(HTTPException):
            await deps.enforce_limit("1/minute", "test", "key")
    finally:
        await limiter.storage.bridge.storage.aclose()
        deps.redis_limiter.cache_clear()
