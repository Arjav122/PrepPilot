"""The OpenAI code runs here against a fake HTTP server: no network and no cost."""

import json
from collections.abc import Callable
from typing import Any, Literal

import httpx2
import pytest
from openai import AsyncOpenAI
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import UsageLog
from app.services import llm
from app.services.llm import ChatMessage, LLMError

MESSAGES: list[ChatMessage] = [{"role": "user", "content": "my private resume"}]


class Skill(BaseModel):
    name: str
    level: Literal["basic", "expert"]


class Parsed(BaseModel):
    title: str
    skills: list[Skill] = Field(min_length=2)
    score: int = Field(ge=3, le=10)
    note: str | None


GOOD = json.dumps(
    {
        "title": "SDE",
        "skills": [{"name": "sql", "level": "basic"}, {"name": "go", "level": "expert"}],
        "score": 7,
        "note": None,
    }
)


def reply(text: str) -> dict[str, Any]:
    """The parts of a Responses API answer that the SDK needs."""
    content = {"type": "output_text", "text": text, "annotations": []}
    message = {
        "type": "message",
        "id": "msg_1",
        "role": "assistant",
        "status": "completed",
        "content": [content],
    }
    return {
        "id": "resp_1",
        "object": "response",
        "created_at": 0,
        "status": "completed",
        "model": "test",
        "output": [message],
        "parallel_tool_calls": False,
        "tool_choice": "auto",
        "tools": [],
        "usage": {
            "input_tokens": 1000,
            "input_tokens_details": {"cached_tokens": 0},
            "output_tokens": 200,
            "output_tokens_details": {"reasoning_tokens": 0},
            "total_tokens": 1200,
        },
    }


Handler = Callable[[httpx2.Request], httpx2.Response]
Install = Callable[[Handler], list[httpx2.Request]]


@pytest.fixture
def openai(monkeypatch: pytest.MonkeyPatch) -> Install:
    """Switch to the OpenAI provider, answered by `handler`. Returns the requests it gets."""

    def install(handler: Handler) -> list[httpx2.Request]:
        requests: list[httpx2.Request] = []

        def record(request: httpx2.Request) -> httpx2.Response:
            requests.append(request)
            return handler(request)

        http = httpx2.AsyncClient(transport=httpx2.MockTransport(record))
        sdk = AsyncOpenAI(api_key="test", max_retries=3, http_client=http)
        monkeypatch.setattr(llm, "openai_client", lambda: sdk)
        monkeypatch.setattr(get_settings(), "llm_provider", "openai")
        return requests

    return install


async def usage(db: AsyncSession) -> list[UsageLog]:
    return list(await db.scalars(select(UsageLog).order_by(UsageLog.created_at)))


def overloaded() -> httpx2.Response:
    return httpx2.Response(429, json={"error": {}}, headers={"retry-after-ms": "1"})


# --- Fake provider ---


async def test_fake_fills_any_schema_the_same_way(db: AsyncSession) -> None:
    first = await llm.chat_structured(Parsed, MESSAGES, feature="test")
    second = await llm.chat_structured(Parsed, MESSAGES, feature="test")
    assert first == second
    assert (len(first.skills), first.score) == (2, 3)
    assert [row.model for row in await usage(db)] == ["fake", "fake"]


async def test_fake_stream_is_deterministic() -> None:
    parts = [part async for part in llm.chat_stream(MESSAGES, feature="test")]
    assert "".join(parts).strip() == llm.FAKE_QUESTION


async def test_fake_vectors_are_similar_for_similar_texts() -> None:
    texts = ["python and sql", "sql and python basics", "cooking rice"]
    a, b, c = await llm.embed(texts, feature="test")

    def similarity(x: list[float], y: list[float]) -> float:
        return sum(i * j for i, j in zip(x, y, strict=True))

    assert len(a) == llm.EMBED_DIM
    assert similarity(a, a) == pytest.approx(1)
    assert similarity(a, b) > 0.8
    assert similarity(a, c) < 0.1


async def test_embeddings_are_cached(db: AsyncSession) -> None:
    first = await llm.embed(["one", "two", "one"], feature="test")
    second = await llm.embed(["two", "one"], feature="test")
    assert first[0] == first[2]
    assert second[0] == pytest.approx(first[1])
    assert [row.cache_hit for row in await usage(db)] == [False, True]


# --- OpenAI provider ---


async def test_structured_output_is_parsed_and_costed(openai: Install, db: AsyncSession) -> None:
    requests = openai(lambda _: httpx2.Response(200, json=reply(GOOD)))

    result = await llm.chat_structured(Parsed, MESSAGES, feature="parse", kind="eval")

    assert result.title == "SDE"
    body = json.loads(requests[0].content)
    assert body["model"] == get_settings().openai_eval_model
    assert body["store"] is False
    assert body["text"]["format"]["type"] == "json_schema"
    row = (await usage(db))[0]
    assert (row.prompt_tokens, row.completion_tokens) == (1000, 200)
    assert row.cost_usd == pytest.approx(0.001 + 0.2 * 0.005)


async def test_temporary_errors_are_retried(openai: Install) -> None:
    answers = [overloaded(), overloaded(), httpx2.Response(200, json=reply(GOOD))]
    requests = openai(lambda _: answers.pop(0))
    assert (await llm.chat_structured(Parsed, MESSAGES, feature="test")).score == 7
    assert len(requests) == 3


async def test_giving_up_is_a_clear_error_without_personal_data(
    openai: Install, caplog: pytest.LogCaptureFixture
) -> None:
    requests = openai(lambda _: overloaded())
    with pytest.raises(LLMError, match="unavailable"):
        await llm.chat_structured(Parsed, MESSAGES, feature="test")
    assert len(requests) == 4  # one try and three retries
    assert "my private resume" not in caplog.text


async def test_invalid_output_is_retried_once(openai: Install) -> None:
    answers = ['{"title": "only"}', GOOD]
    requests = openai(lambda _: httpx2.Response(200, json=reply(answers.pop(0))))
    assert (await llm.chat_structured(Parsed, MESSAGES, feature="test")).title == "SDE"
    assert len(requests) == 2


async def test_invalid_output_twice_is_an_error(openai: Install) -> None:
    requests = openai(lambda _: httpx2.Response(200, json=reply('{"title": "only"}')))
    with pytest.raises(LLMError, match="could not use"):
        await llm.chat_structured(Parsed, MESSAGES, feature="test")
    assert len(requests) == 2


def event_stream(*events: dict[str, Any]) -> httpx2.Response:
    text = "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events)
    return httpx2.Response(200, text=text, headers={"Content-Type": "text/event-stream"})


def delta(text: str) -> dict[str, Any]:
    return {
        "type": "response.output_text.delta",
        "delta": text,
        "item_id": "msg_1",
        "output_index": 0,
        "content_index": 0,
        "sequence_number": 1,
        "logprobs": [],
    }


async def test_stream_yields_pieces_and_logs_usage(openai: Install, db: AsyncSession) -> None:
    done = {"type": "response.completed", "response": reply("Hi there"), "sequence_number": 3}
    openai(lambda _: event_stream(delta("Hi "), delta("there"), done))
    assert [part async for part in llm.chat_stream(MESSAGES, feature="ask")] == ["Hi ", "there"]
    assert (await usage(db))[0].completion_tokens == 200


async def test_a_failed_stream_raises(openai: Install) -> None:
    failed = {"type": "response.failed", "response": reply(""), "sequence_number": 2}
    openai(lambda _: event_stream(delta("Hi "), failed))
    with pytest.raises(LLMError):
        _ = [part async for part in llm.chat_stream(MESSAGES, feature="ask")]


async def test_openai_embeddings_pay_once_per_text(openai: Install, db: AsyncSession) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        texts = json.loads(request.content)["input"]
        data = [
            {"object": "embedding", "index": index, "embedding": [0.5, float(len(text))]}
            for index, text in enumerate(texts)
        ]
        tokens = {"prompt_tokens": 1000, "total_tokens": 1000}
        body = {"object": "list", "model": "m", "data": data, "usage": tokens}
        return httpx2.Response(200, json=body)

    requests = openai(handler)
    assert await llm.embed(["a", "bb"], feature="test") == [[0.5, 1.0], [0.5, 2.0]]
    assert await llm.embed(["bb", "ccc"], feature="test") == [[0.5, 2.0], [0.5, 3.0]]
    assert [json.loads(request.content)["input"] for request in requests] == [["a", "bb"], ["ccc"]]
    assert (await usage(db))[0].cost_usd == pytest.approx(0.00002)
