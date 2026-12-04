import asyncio
import json
import logging
from collections.abc import AsyncIterator

import pytest
from fastapi.sse import EventSourceResponse, ServerSentEvent
from httpx2 import ASGITransport, AsyncClient
from starlette.types import Message, Scope

from app.config import get_settings
from app.main import create_app
from app.middleware import JsonFormatter

LOGIN = "/api/v1/auth/login"


async def test_security_headers_on_every_response(client: AsyncClient) -> None:
    for path in ("/health", "/no-such-page", "/api/v1/users/me"):
        headers = (await client.get(path)).headers
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["X-Frame-Options"] == "DENY"
        assert headers["Referrer-Policy"] == "no-referrer"
        assert headers["Content-Security-Policy"].startswith("default-src 'none'")
        assert "Strict-Transport-Security" not in headers
        assert len(headers["X-Request-ID"]) == 32


async def test_hsts_only_in_production(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "app_env", "production")
    assert "Strict-Transport-Security" in (await client.get("/health")).headers


async def test_request_id_is_kept_only_if_sane(client: AsyncClient) -> None:
    async def sent(value: str) -> str:
        response = await client.get("/health", headers={"X-Request-ID": value})
        return response.headers["X-Request-ID"]

    assert await sent("trace-12345") == "trace-12345"
    for bad in ("short", "x" * 65, 'a"b{injected}', "spaces are bad"):
        assert await sent(bad) != bad


async def test_large_bodies_are_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "max_request_bytes", 100)

    async def chunks() -> AsyncIterator[bytes]:
        for _ in range(5):
            yield b"x" * 50

    transport = ASGITransport(app=create_app())
    headers = {"Content-Type": "application/json"}
    async with AsyncClient(transport=transport, base_url="http://test", headers=headers) as http:
        announced = await http.post(LOGIN, content=b"x" * 101)
        chunked = await http.post(LOGIN, content=chunks())
        small = await http.post(LOGIN, content=b"{}")

    assert "content-length" not in chunked.request.headers
    assert (announced.status_code, chunked.status_code, small.status_code) == (413, 413, 422)


async def test_crash_becomes_a_plain_500(caplog: pytest.LogCaptureFixture) -> None:
    app = create_app()

    @app.get("/crash")
    async def crash() -> None:
        raise RuntimeError("secret detail")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        response = await http.get("/crash", headers={"Origin": "http://web.test"})

    assert response.status_code == 500
    assert "secret detail" not in response.text
    assert response.headers["Access-Control-Allow-Origin"] == "http://web.test"
    assert response.headers["X-Request-ID"]
    assert "secret detail" in caplog.text  # the reason is in the log


async def test_cors_allows_only_our_client(client: AsyncClient) -> None:
    async def allowed(origin: str) -> str | None:
        response = await client.get("/health", headers={"Origin": origin})
        return response.headers.get("Access-Control-Allow-Origin")

    assert await allowed("http://web.test") == "http://web.test"
    assert await allowed("http://evil.test") is None


async def test_validation_errors_do_not_echo_the_input(client: AsyncClient) -> None:
    body = {"email": "not-an-email", "password": "my-real-password", "extra": "my-real-password"}
    response = await client.post(LOGIN, json=body)
    assert response.status_code == 422
    assert "my-real-password" not in response.text


async def test_access_log_has_no_personal_data(
    client: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="app.access")
    await client.post(f"{LOGIN}?q=private", json={"email": "asha@example.com", "password": "pw"})

    record = next(record for record in caplog.records if record.name == "app.access")
    line = json.loads(JsonFormatter().format(record))
    assert (line["method"], line["path"], line["status"]) == ("POST", LOGIN, 401)
    assert line["duration_ms"] > 0
    assert "private" not in json.dumps(line)
    assert "asha" not in json.dumps(line)


async def test_a_browser_that_leaves_a_stream_is_no_error() -> None:
    app = create_app()

    @app.get("/words", response_class=EventSourceResponse)
    async def words() -> AsyncIterator[ServerSentEvent]:
        while True:
            yield ServerSentEvent(data="word")
            await asyncio.sleep(0)

    left = asyncio.Event()

    async def receive() -> Message:
        await left.wait()
        await asyncio.sleep(0.05)  # meanwhile more words wait to be sent
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        if message["type"] == "http.response.body":
            left.set()
            await asyncio.sleep(10)  # a slow connection

    scope: Scope = {"type": "http", "method": "GET", "path": "/words"}
    scope.update(headers=[], query_string=b"")
    async with asyncio.timeout(5):
        await app(scope, receive, send)
