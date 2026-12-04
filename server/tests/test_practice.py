"""The daily questions: which ones, when a topic comes back, and the routes."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from httpx2 import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import Bookmark, InterviewSession, PracticeAnswer, Question, TopicMastery
from app.services import cache, practice, reports
from tests.conftest import Account, KnowledgeFiles, make_account

TODAY = "/api/v1/practice/today"
NOW = datetime.now(UTC)


def question(topic: str, difficulty: str = "easy", **values: Any) -> Question:
    defaults = {"id": uuid4(), "role_tags": ["all"], "importance": "high"}
    return Question(topic=topic, difficulty=difficulty, **(defaults | values))


def mastery(topic: str, score: float, due_in_days: int = 0) -> TopicMastery:
    return TopicMastery(topic=topic, score=score, due_at=NOW + timedelta(days=due_in_days))


def pick(questions: list[Question], known: list[TopicMastery], **values: Any) -> list[Question]:
    arguments: dict[str, Any] = {"role": "sde", "seen": set(), "count": 5, "seed": "x"} | values
    return practice.pick(questions, {row.topic: row for row in known}, **arguments)


# --- When a topic comes back ---


def test_good_answers_make_the_time_grow() -> None:
    ease, interval, days = 2.5, 0, []
    for _ in range(6):
        ease, interval = practice.next_review(ease, interval, 8)
        days.append(interval)
    assert days == [1, 3, 8, 20, 50, 60]


def test_a_bad_answer_brings_the_topic_back_tomorrow() -> None:
    ease, interval = practice.next_review(2.5, 20, 4)
    assert (interval, ease) == (1, 2.18)
    for _ in range(10):
        ease, _ = practice.next_review(ease, 1, 0)
    assert ease == practice.MIN_EASE


# --- Which questions ---


def test_due_topics_come_first_then_new_ones() -> None:
    known = {
        row.topic: row
        for row in (mastery("dbms", 40), mastery("os", 20), mastery("cn", 10, due_in_days=2))
    }
    order = practice.topic_order(known, "sde", NOW)
    assert order == ["os", "dbms", "dsa", "oop", "system_design", "hr", "cn"]


def test_three_topics_take_turns() -> None:
    bank = [question(topic) for topic in ("os", "dbms", "dsa", "oop") for _ in range(4)]
    chosen = pick(bank, [mastery("os", 20), mastery("dbms", 40)])
    assert [q.topic for q in chosen] == ["os", "dbms", "dsa", "os", "dbms"]
    assert len({q.id for q in chosen}) == 5
    assert chosen == pick(bank, [mastery("os", 20), mastery("dbms", 40)])  # the same all day


def test_a_small_bank_gives_what_it_has() -> None:
    bank = [question("os"), question("oop"), question("cn"), question("hr")]
    assert {q.topic for q in pick(bank, [])} == {"os", "oop", "cn", "hr"}


def test_the_best_question_of_a_topic() -> None:
    seen = question("os")
    other_role = question("os", role_tags=["frontend"])
    hard = question("os", "hard")
    rare = question("os", importance="low")
    best = question("os")
    bank = [seen, other_role, hard, rare, best]
    assert pick(bank, [mastery("os", 20)], seen={seen.id}) == [best, rare, hard, other_role, seen]
    assert pick(bank, [mastery("os", 90)], seen={seen.id})[0] == hard  # ready for more


# --- Over HTTP ---


async def get_today(client: AsyncClient, account: Account) -> list[dict[str, Any]]:
    response = await client.get(TODAY, headers=account.headers)
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()
    return items


async def send(client: AsyncClient, account: Account, id_: object, text: str) -> dict[str, Any]:
    url = f"/api/v1/practice/{id_}/answer"
    response = await client.post(url, json={"text": text}, headers=account.headers)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def test_practising(
    client: AsyncClient, account: Account, db: AsyncSession, kb: KnowledgeFiles
) -> None:
    questions = await get_today(client, account)
    assert len(questions) == 4  # all the small test bank has
    assert all(item["result"] is None for item in questions)

    first = questions[0]
    result = await send(client, account, first["id"], "The point about it. " * 30)
    assert result["scores"]["overall"] > 5
    assert result["feedback"]
    assert result["sources"][0]["number"] == 1

    # Also without the cache, for example after a restart, the set and the answer stay.
    cache.clear_memory()
    again = await get_today(client, account)
    assert again[0]["id"] == first["id"]
    assert again[0]["result"] == result
    assert {item["id"] for item in again} == {item["id"] for item in questions}

    row = (await db.scalars(select(TopicMastery))).one()
    assert (row.topic, row.attempts, row.interval_days) == (first["topic"], 1, 1)
    assert row.due_at == reports.day_start(days=1)

    # The topic is not due any more, so more practice today does not push it further away.
    await send(client, account, first["id"], "The point about it. " * 30)
    await db.refresh(row)
    assert (row.attempts, row.interval_days) == (2, 1)

    other = await make_account(client, "other@example.com")
    assert all(item["result"] is None for item in await get_today(client, other))


async def test_the_revision_list_comes_first(
    client: AsyncClient, account: Account, db: AsyncSession, kb: KnowledgeFiles
) -> None:
    questions = {q.text: q.id for q in await db.scalars(select(Question))}
    marked = {
        "What is a window function?": "to_revise",  # for another role, so usually the last one
        "What is a database index?": "done",
    }
    db.add_all(
        Bookmark(user_id=account.user.id, question_id=questions[text], status=status)
        for text, status in marked.items()
    )
    await db.commit()

    chosen = await get_today(client, account)
    assert chosen[0]["text"] == "What is a window function?"
    assert len({item["id"] for item in chosen}) == 4


async def test_a_finished_interview_changes_the_set(
    client: AsyncClient, account: Account, db: AsyncSession, kb: KnowledgeFiles
) -> None:
    await get_today(client, account)
    session = InterviewSession(
        user_id=account.user.id, type="hr", role="sde", difficulty="easy", num_questions=3
    )
    session.status = "finished"
    os_is_weak = TopicMastery(user_id=account.user.id, topic="os", score=5, due_at=NOW)
    db.add_all([session, os_is_weak])
    await db.commit()
    assert (await get_today(client, account))[0]["topic"] == "os"


async def test_questions_deleted_by_a_re_ingest_are_replaced(
    client: AsyncClient, account: Account, db: AsyncSession, kb: KnowledgeFiles
) -> None:
    first, *rest = await get_today(client, account)
    await db.delete(await db.get_one(Question, first["id"]))
    await db.commit()
    assert {q["id"] for q in await get_today(client, account)} == {q["id"] for q in rest}


async def test_yesterday_is_over(
    client: AsyncClient, account: Account, db: AsyncSession, kb: KnowledgeFiles
) -> None:
    first = (await get_today(client, account))[0]
    await send(client, account, first["id"], "Short.")
    yesterday = reports.day_start() - timedelta(hours=1)
    await db.execute(update(PracticeAnswer).values(created_at=yesterday))
    await db.commit()
    cache.clear_memory()
    questions = await get_today(client, account)
    assert all(item["result"] is None for item in questions)
    assert questions[-1]["id"] == first["id"]  # seen this week, so it comes last


async def test_limits_and_unknown_questions(
    client: AsyncClient, account: Account, kb: KnowledgeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"/api/v1/practice/{uuid4()}/answer"
    response = await client.post(url, json={"text": "x"}, headers=account.headers)
    assert response.status_code == 404

    monkeypatch.setattr(get_settings(), "rate_limit_practice", "1/day")
    first = (await get_today(client, account))[0]
    await send(client, account, first["id"], "One.")
    url = f"/api/v1/practice/{first['id']}/answer"
    response = await client.post(url, json={"text": "Two."}, headers=account.headers)
    assert response.status_code == 429
