"""Whole interviews over HTTP, with streaming, limits and several requests at once."""

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx2 import AsyncClient, Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import InterviewSession, Turn
from app.services import evaluator, interviewer, llm
from scripts.ingest import ingest
from tests.conftest import (
    NOTES,
    QUESTIONS,
    Account,
    KnowledgeFiles,
    _problem,
    _question,
    make_account,
)
from tests.documents import JOB, RESUME, pdf
from tests.test_speech import recording

API = "/api/v1/interviews"
STRONG = (
    "The point about index is that a sorted structure finds rows without reading the table, "
    "an answer I can explain in detail: reads become fast because the tree is shallow, writes "
    "become slower because every change must update the tree as well, and memory is needed. "
    "So I look at the queries first, add an index for the important ones, measure with the query "
    "plan, and remove indexes nobody uses."
)


@pytest.fixture(autouse=True)
async def bank(
    files: KnowledgeFiles, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> KnowledgeFiles:
    """A knowledge base with two technical topics, one HR question and a role that uses them."""
    hr = [_question(f"hr-{i}", "hr", "easy", ["all"], f"Tell me about day {i}.") for i in range(3)]
    files.write(NOTES, [*QUESTIONS, *hr])
    await ingest(db, folder=files.folder)
    monkeypatch.setitem(interviewer.ROLE_TOPICS, "backend", ["dbms", "os"])
    return files


async def create(client: AsyncClient, account: Account, **body: Any) -> Any:
    values = {"type": "technical", "role": "backend", "difficulty": "easy", "num_questions": 3}
    response = await client.post(API, json=values | body, headers=account.headers)
    assert response.status_code == 201, response.text
    return response.json()


def events(response: Response) -> list[tuple[str, Any]]:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    found = []
    for block in response.text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if line[0] != ":")
        found.append((fields["event"], json.loads(fields["data"])))
    return found


async def stream(client: AsyncClient, account: Account, id_: str) -> list[tuple[str, Any]]:
    return events(await client.get(f"{API}/{id_}/stream", headers=account.headers))


async def post(client: AsyncClient, account: Account, path: str, **body: Any) -> Response:
    return await client.post(f"{API}/{path}", json=body, headers=account.headers)


async def test_whole_interview(client: AsyncClient, account: Account) -> None:
    """Resume and job description, questions, follow-ups, a hint, a skip and the report."""
    files = {"file": ("cv.pdf", pdf(RESUME), "application/pdf")}
    resume = await client.post("/api/v1/resumes", files=files, headers=account.headers)
    job = await client.post("/api/v1/jobs", json={"raw_text": JOB}, headers=account.headers)
    ids = {"resume_id": resume.json()["id"], "jd_id": job.json()["id"]}
    interview = await create(client, account, **ids)
    assert (interview["status"], interview["turns"]) == ("active", [])
    id_ = interview["id"]

    # The first question is streamed, and the notes stay hidden until it is answered.
    received = await stream(client, account, id_)
    *tokens, (kind, turn) = received
    assert kind == "question"
    assert {name for name, _ in tokens} == {"token"}
    assert "".join(piece for _, piece in tokens).strip() == turn["question"]
    assert (turn["number"], turn["is_followup"], turn["sources"]) == (1, False, [])

    # Opening the stream again, for example after a reload, sends the same question at once.
    assert await stream(client, account, id_) == [("question", turn)]

    hinted = (await post(client, account, f"{id_}/hint", turn_id=turn["id"])).json()
    assert hinted["hint"] == "Think about this: point about index"

    # One sentence that has the right words is correct, but shallow: a follow-up.
    short = "The point about index is an answer."
    result = (await post(client, account, f"{id_}/answer", turn_id=turn["id"], text=short)).json()
    assert result["finished"] is False
    assert result["turn"]["scores"]["ratings"]["correctness"] >= 3
    assert result["turn"]["feedback"]
    assert result["turn"]["sources"][0]["number"] == 1
    assert "[1]" in result["turn"]["ideal_answer"]

    _, follow_up = (await stream(client, account, id_))[-1]
    assert (follow_up["number"], follow_up["is_followup"]) == (1, True)
    spoken = {"turn_id": follow_up["id"], "text": STRONG, "mode": "voice"}
    result = await post(client, account, f"{id_}/answer", **spoken)
    assert result.json()["turn"]["scores"]["overall"] > 5
    assert result.json()["turn"]["answer_mode"] == "voice"

    _, second = (await stream(client, account, id_))[-1]
    assert (second["number"], second["is_followup"], second["topic"]) == (2, False, "os")
    await post(client, account, f"{id_}/skip", turn_id=second["id"])

    _, third = (await stream(client, account, id_))[-1]
    assert "Campus Cart" in third["question"]
    assert (await client.get(f"{API}/{id_}/report", headers=account.headers)).status_code == 409
    result = await post(client, account, f"{id_}/skip", turn_id=third["id"])
    assert result.json()["finished"] is True
    assert await stream(client, account, id_) == [("done", {})]

    report = (await client.get(f"{API}/{id_}/report", headers=account.headers)).json()
    assert report["interview"]["status"] == "finished"
    assert report["interview"]["overall_score"] == report["report"]["overall_score"] > 0
    assert (report["report"]["answered_questions"], report["report"]["skipped"]) == (3, 2)
    assert [turn["answer_mode"] for turn in report["turns"]] == ["text", "voice", None, None]
    assert report["report"]["next_steps"]

    again = (await post(client, account, f"{id_}/finish")).json()
    assert again == report
    listed = (await client.get(API, headers=account.headers)).json()
    assert (listed["total"], listed["items"][0]["id"]) == (1, id_)


async def test_preset(client: AsyncClient, account: Account) -> None:
    presets = (await client.get(f"{API}/presets", headers=account.headers)).json()
    assert {preset["key"] for preset in presets} > {"hr-round", "sde1-product"}

    created = await client.post(API, json={"preset": "hr-round"}, headers=account.headers)
    assert (created.json()["type"], created.json()["num_questions"]) == ("hr", 6)
    _, turn = (await stream(client, account, created.json()["id"]))[-1]
    assert turn["topic"] == "hr"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"preset": "hr-round", "type": "hr"},
        {"preset": "unknown"},
        {"type": "hr", "num_questions": 0},
        {"type": "hr", "num_questions": 50},
        {"type": "hr", "role": "astronaut"},
        {"type": "project_deep_dive"},  # without a resume
    ],
)
async def test_invalid_interviews(
    client: AsyncClient, account: Account, body: dict[str, Any]
) -> None:
    response = await client.post(API, json=body, headers=account.headers)
    assert response.status_code == 422


async def test_someone_elses_resume_cannot_be_used(client: AsyncClient, account: Account) -> None:
    files = {"file": ("cv.pdf", pdf(RESUME), "application/pdf")}
    resume = await client.post("/api/v1/resumes", files=files, headers=account.headers)
    stranger = await make_account(client, "other@example.com")
    body = {"type": "project_deep_dive", "resume_id": resume.json()["id"]}
    assert (await client.post(API, json=body, headers=stranger.headers)).status_code == 404


async def test_daily_limit(
    client: AsyncClient, account: Account, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "max_sessions_per_day", 2)
    body = {"type": "hr", "num_questions": 3}
    # Three at the same time, and still only two get through.
    responses = await asyncio.gather(
        *(client.post(API, json=body, headers=account.headers) for _ in range(3))
    )
    assert sorted(response.status_code for response in responses) == [201, 201, 429]
    refused = next(response for response in responses if response.status_code == 429)
    assert 0 < int(refused.headers["Retry-After"]) <= 24 * 3600 + 1

    yesterday = datetime.now(UTC) - timedelta(days=1)
    await db.execute(update(InterviewSession).values(created_at=yesterday))
    await db.commit()
    assert (await client.post(API, json=body, headers=account.headers)).status_code == 201


# --- Several requests at once ---


async def test_double_answer(client: AsyncClient, account: Account, db: AsyncSession) -> None:
    id_ = (await create(client, account))["id"]
    _, turn = (await stream(client, account, id_))[-1]
    send = [
        post(client, account, f"{id_}/answer", turn_id=turn["id"], text=text)
        for text in ("first", "second")
    ]
    statuses = sorted(response.status_code for response in await asyncio.gather(*send))
    assert statuses == [200, 409]
    late = await post(client, account, f"{id_}/answer", turn_id=turn["id"], text="third")
    assert (late.status_code, late.json()["detail"]) == (409, "This question is not open any more")
    assert len((await db.scalars(select(Turn))).all()) == 1


async def test_finish_while_an_answer_is_scored(
    client: AsyncClient, account: Account, monkeypatch: pytest.MonkeyPatch
) -> None:
    real, started, go_on = evaluator.evaluate, asyncio.Event(), asyncio.Event()

    async def paused(*args: Any) -> evaluator.Evaluation:
        started.set()
        await go_on.wait()
        return await real(*args)

    monkeypatch.setattr(evaluator, "evaluate", paused)
    id_ = (await create(client, account))["id"]
    _, turn = (await stream(client, account, id_))[-1]
    answer = asyncio.create_task(
        post(client, account, f"{id_}/answer", turn_id=turn["id"], text=STRONG)
    )
    await started.wait()
    assert (await post(client, account, f"{id_}/finish")).status_code == 409
    go_on.set()
    assert (await answer).status_code == 200
    report = await post(client, account, f"{id_}/finish")
    assert report.json()["report"]["answered_questions"] == 1


async def test_an_old_claim_runs_out(
    client: AsyncClient, account: Account, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The server stopped while it worked and could not release the interview."""
    monkeypatch.setattr(interviewer, "STREAM_PATIENCE", 0)
    id_ = (await create(client, account))["id"]
    for minutes, expected in ((1, "error"), (-1, "question")):
        until = datetime.now(UTC) + timedelta(minutes=minutes)
        await db.execute(update(InterviewSession).values(busy_until=until))
        await db.commit()
        kind, _ = (await stream(client, account, id_))[-1]
        assert kind == expected


# --- When something is down ---


async def test_stream_reports_a_failed_model(
    client: AsyncClient, account: Account, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*_: Any, **__: Any) -> AsyncIterator[str]:
        yield "What"
        raise llm.LLMError("The AI service is unavailable right now, please try again")

    id_ = (await create(client, account))["id"]
    with monkeypatch.context() as patch:
        patch.setattr(llm, "chat_stream", broken)
        received = await stream(client, account, id_)
    assert received == [
        ("token", "What"),
        ("error", {"detail": "The AI service is unavailable right now, please try again"}),
    ]
    assert (await stream(client, account, id_))[-1][0] == "question"


async def test_an_interview_without_a_plan_can_be_closed(
    client: AsyncClient, account: Account, db: AsyncSession
) -> None:
    session = InterviewSession(
        user_id=account.user.id, type="hr", role="sde", difficulty="easy", num_questions=3
    )
    db.add(session)
    await db.commit()
    kind, data = (await stream(client, account, str(session.id)))[-1]
    assert (kind, "start a new one" in data["detail"]) == ("error", True)
    closed = (await post(client, account, f"{session.id}/finish")).json()
    assert closed["interview"]["status"] == "abandoned"
    assert closed["report"]["overall_score"] is None


async def test_answers_are_rate_limited(
    client: AsyncClient, account: Account, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "rate_limit_answer", "2/minute")
    id_ = (await create(client, account))["id"]
    for expected in (200, 200, 429):
        response = await client.get(f"{API}/{id_}/stream", headers=account.headers)
        assert response.status_code == expected
    assert "Retry-After" in response.headers


async def test_coding_problem_round(
    client: AsyncClient, account: Account, files: KnowledgeFiles, db: AsyncSession
) -> None:
    """Steps of a problem, a recording replaced by typing, a spoken answer and the report.

    The offline evaluator looks for cost words ("O(n²)") and edge words ("empty").
    """
    files.write(NOTES, [*QUESTIONS, _problem("pair", "easy"), _problem("triple", "medium")])
    await ingest(db, folder=files.folder)
    created = await client.post(API, json={"preset": "dsa-approach"}, headers=account.headers)
    assert created.status_code == 201, created.text
    id_ = created.json()["id"]
    audio = {"file": ("answer.wav", recording(), "audio/wav")}

    _, turn = (await stream(client, account, id_))[-1]
    assert (turn["topic"], turn["question"]) == ("dsa_problems", "Solve pair.")
    hinted = (await post(client, account, f"{id_}/hint", turn_id=turn["id"])).json()
    assert hinted["hint"] == "A hint for pair"
    await client.post(f"{API}/{id_}/answer-audio", files=audio, headers=account.headers)
    idea = "The point about pair: I try every pair with two loops."  # no cost, no edge cases
    result = (await post(client, account, f"{id_}/answer", turn_id=turn["id"], text=idea)).json()
    assert set(result["turn"]["scores"]["ratings"]) == set(evaluator.PROBLEM_WEIGHTS)
    assert result["turn"]["delivery"] is None  # typed after all

    _, step = (await stream(client, account, id_))[-1]
    assert step["is_followup"]
    assert "What does your approach cost" in step["question"]
    await client.post(f"{API}/{id_}/answer-audio", files=audio, headers=account.headers)
    rest = "It takes O(n²) time. An empty list or a single number has no pair."
    body = {"turn_id": step["id"], "text": rest, "mode": "voice"}
    result = (await post(client, account, f"{id_}/answer", **body)).json()
    scores = result["turn"]["scores"]
    weighted = sum(
        evaluator.PROBLEM_WEIGHTS[name] * value for name, value in scores["ratings"].items()
    )
    assert scores["overall"] == round(weighted - 1, 1)  # the hint of the first answer counts
    assert result["turn"]["delivery"]["duration_s"] == 1.0

    # It works, but is not the best way, so the last step asks for a better one.
    _, better = (await stream(client, account, id_))[-1]
    assert "Can you solve pair in one pass?" in better["question"]
    await post(client, account, f"{id_}/skip", turn_id=better["id"])

    _, second = (await stream(client, account, id_))[-1]
    assert (second["question"], second["is_followup"]) == ("Solve triple.", False)
    assert (await post(client, account, f"{id_}/skip", turn_id=second["id"])).json()["finished"]

    report = (await client.get(f"{API}/{id_}/report", headers=account.headers)).json()["report"]
    assert report["overall_score"] == round(scores["overall"] * 10 / 2)
    assert set(report["ratings"]) == set(evaluator.PROBLEM_WEIGHTS)
    assert report["topics"][0]["name"] == "Coding problems"
    assert report["speaking"]["duration_s"] == 1.0  # only the spoken answer
