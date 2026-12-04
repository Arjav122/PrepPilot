"""The dashboard and the admin's usage figures."""

from datetime import date, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from httpx2 import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Bookmark,
    InterviewSession,
    PracticeAnswer,
    Question,
    QuizAttempt,
    TopicMastery,
    UsageLog,
    User,
)
from app.services import reports
from tests.conftest import Account, KnowledgeFiles, make_account


def finished(user: User, at: datetime, score: float = 50) -> InterviewSession:
    values = {"type": "hr", "role": "sde", "difficulty": "easy", "num_questions": 3}
    return InterviewSession(
        user_id=user.id,
        status="finished",
        overall_score=score,
        created_at=at,
        finished_at=at,
        **values,
    )


async def read(client: AsyncClient, account: Account) -> dict[str, Any]:
    response = await client.get("/api/v1/dashboard", headers=account.headers)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def test_streak() -> None:
    today = date(2026, 12, 4)
    days = {today - timedelta(days=n) for n in (1, 2, 3, 5)}
    assert reports.streak(days, today) == 3  # today can still be added
    assert reports.streak({*days, today}, today) == 4
    assert reports.streak({today - timedelta(days=2)}, today) == 0
    assert reports.streak(set(), today) == 0


async def test_a_new_user_sees_zeros(client: AsyncClient, account: Account) -> None:
    assert await read(client, account) == {
        "trend": [],
        "mastery": [],
        "interviews_this_week": 0,
        "streak_days": 0,
        "practised_today": 0,
        "recent": [],
        "recent_quizzes": [],
        "to_revise": 0,
    }


async def test_dashboard(
    client: AsyncClient, account: Account, db: AsyncSession, kb: KnowledgeFiles
) -> None:
    other = await make_account(client, "other@example.com")
    user, today = account.user, reports.day_start()
    noon = today + timedelta(hours=12)
    db.add_all(finished(user, today - timedelta(days=30 + n), score=n) for n in range(21))
    db.add_all([finished(user, today, 90), finished(other.user, today)])
    active = InterviewSession(
        user_id=user.id, type="hr", role="sde", difficulty="easy", num_questions=3
    )
    db.add(active)
    later = noon + timedelta(days=3)
    db.add_all(
        [
            TopicMastery(user_id=user.id, topic="os", score=71.6, attempts=3, due_at=later),
            TopicMastery(user_id=user.id, topic="dbms", score=40, attempts=1, due_at=today),
            TopicMastery(user_id=user.id, topic="project", score=30, attempts=1, due_at=today),
            TopicMastery(user_id=user.id, topic="hr", score=80, attempts=1, due_at=today),
            TopicMastery(user_id=user.id, topic="oop", score=90, due_at=today, interval_days=6),
        ]
    )
    questions = (await db.scalars(select(Question).limit(2))).all()
    texts = {"answer_text": "a", "feedback": "", "ideal_answer": "", "source_ids": []}
    db.add_all(
        PracticeAnswer(user_id=user.id, question_id=question.id, scores={}, created_at=at, **texts)
        for question, at in [
            (questions[0], today),
            (questions[0], today),  # twice the same question
            (questions[1], today),
            (questions[1], today - timedelta(minutes=1)),  # yesterday, also in India
        ]
    )
    await db.commit()

    body = await read(client, account)
    assert len(body["trend"]) == 20
    assert [point["overall_score"] for point in body["trend"]][-3:] == [1, 0, 90]
    assert [(m["topic"], m["score"], m["due"]) for m in body["mastery"]] == [
        ("project", 30, False),  # has no practice questions
        ("dbms", 40, True),
        ("os", 72, False),
        ("hr", 80, False),  # good in an interview, so nothing to repeat yet
        ("oop", 90, True),  # practised before, time for a review
    ]
    assert body["mastery"][1]["name"] == "Databases"
    assert (body["interviews_this_week"], body["streak_days"]) == (1, 2)
    assert body["practised_today"] == 2
    assert len(body["recent"]) == 5
    assert body["recent"][0]["id"] in {str(active.id), body["trend"][-1]["id"]}


async def test_quizzes_and_the_revision_list(
    client: AsyncClient, account: Account, db: AsyncSession, kb: KnowledgeFiles
) -> None:
    other = await make_account(client, "other@example.com")
    user, today = account.user, reports.day_start()

    def quiz(owner: User, days_ago: int, finished: bool = True) -> QuizAttempt:
        at = today - timedelta(days=days_ago)
        return QuizAttempt(
            user_id=owner.id,
            topic="os",
            difficulty="easy",
            mode="timed",
            item_ids=[uuid4(), uuid4()],
            answers=[0, 1],
            score=1 if finished else None,
            created_at=at,
            finished_at=at if finished else None,
        )

    db.add_all([quiz(user, n) for n in (1, 2, 4, 5)])
    db.add_all([quiz(user, 0, finished=False), quiz(other.user, 0)])
    questions = (await db.scalars(select(Question).limit(3))).all()
    db.add_all(
        Bookmark(user_id=owner.id, question_id=question.id, status=status)
        for owner, question, status in [
            (user, questions[0], "to_revise"),
            (user, questions[1], "to_revise"),
            (user, questions[2], "done"),
            (other.user, questions[2], "to_revise"),
        ]
    )
    await db.commit()

    body = await read(client, account)
    assert [(q["score"], q["questions"]) for q in body["recent_quizzes"]] == [
        (None, 2),
        (1, 2),
        (1, 2),
    ]
    assert body["streak_days"] == 2  # yesterday and the day before
    assert body["to_revise"] == 2


async def test_usage(client: AsyncClient, db: AsyncSession) -> None:
    admin = await make_account(client, "admin@example.com", role="admin")
    today = reports.day_start()

    def log(feature: str, at: datetime = today, **values: Any) -> UsageLog:
        return UsageLog(feature=feature, model="m", created_at=at, **values)

    db.add_all(
        [
            log("evaluate", cost_usd=0.5, prompt_tokens=100, completion_tokens=10, latency_ms=300),
            log("evaluate", cost_usd=0.25, prompt_tokens=50, completion_tokens=5, latency_ms=100),
            log("retrieval", today - timedelta(minutes=1), cost_usd=0.1, latency_ms=40),
            log("retrieval", cache_hit=True),
            log("ask", today - timedelta(days=20), cost_usd=9),  # too old
            finished(admin.user, today),
        ]
    )
    await db.commit()
    url = "/api/v1/admin/usage"
    response = await client.get(url, params={"days": 7}, headers=admin.headers)
    body = response.json()

    assert [day["calls"] for day in body["days"]] == [0, 0, 0, 0, 0, 1, 3]
    assert body["days"][-1] == {
        "day": f"{today:%Y-%m-%d}",
        "calls": 3,
        "cost_usd": 0.75,
        "cache_hits": 1,
        "cache_lookups": 1,
    }
    first, second = body["features"]
    assert first == {
        "feature": "evaluate",
        "model": "m",
        "calls": 2,
        "prompt_tokens": 150,
        "completion_tokens": 15,
        "cost_usd": 0.75,
        "avg_latency_ms": 200,
    }
    assert (second["calls"], second["avg_latency_ms"]) == (2, 40)
    assert (body["users"], body["interviews"]) == (1, 1)


@pytest.mark.parametrize("days", [0, 91])
async def test_usage_range(client: AsyncClient, days: int) -> None:
    admin = await make_account(client, "admin@example.com", role="admin")
    url = f"/api/v1/admin/usage?days={days}"
    assert (await client.get(url, headers=admin.headers)).status_code == 422


async def test_reingest(client: AsyncClient, kb: KnowledgeFiles) -> None:
    """The first call replaces the small test knowledge base with the real one."""
    admin = await make_account(client, "admin@example.com", role="admin")
    first = (await client.post("/api/v1/admin/reingest", headers=admin.headers)).json()
    assert (first["version"], first["rebuilt"]) == (2, True)
    assert first["questions"] >= 80
    assert first["quiz_questions"] >= 100
    again = (await client.post("/api/v1/admin/reingest", headers=admin.headers)).json()
    assert again == first | {"embedded": 0, "rebuilt": False}
