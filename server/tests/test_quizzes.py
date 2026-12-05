"""Quizzes: answers stay on the server, scoring, retry, and the checks on questions by the AI."""

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx2
import pytest
from httpx2 import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import QuizAttempt, QuizItem, TopicMastery, UsageLog
from app.services import quizzes
from app.services.quizzes import Draft, problem
from tests.conftest import Account, Install, KnowledgeFiles, make_account
from tests.test_llm import reply

URL = "/api/v1/quizzes"
Quiz = dict[str, Any]


async def start(client: AsyncClient, account: Account, **body: Any) -> Quiz:
    values = {"topic": "dbms", "mode": "practice"} | body
    response = await client.post(URL, json=values, headers=account.headers)
    assert response.status_code == 201, response.text
    quiz: Quiz = response.json()
    return quiz


def right(question: dict[str, Any]) -> int:
    """Position of the correct option. It starts with "Right" in the test questions."""
    position: int = next(i for i, o in enumerate(question["options"]) if o.startswith("Right"))
    return position


async def answer(
    client: AsyncClient, account: Account, quiz: Quiz, number: int, choice: int | None
) -> httpx2.Response:
    body = {"question_id": quiz["questions"][number]["id"], "choice": choice}
    return await client.post(f"{URL}/{quiz['id']}/answer", json=body, headers=account.headers)


async def play(client: AsyncClient, account: Account, quiz: Quiz, correct: int) -> Quiz:
    """Answer everything, the first `correct` questions correctly."""
    result = quiz
    for number, question in enumerate(quiz["questions"]):
        choice = right(question) if number < correct else (right(question) + 1) % 4
        response = await answer(client, account, quiz, number, choice)
        assert response.status_code == 200, response.text
        result = response.json()
    return result


async def test_practice_mode(
    client: AsyncClient, account: Account, db: AsyncSession, kb: KnowledgeFiles
) -> None:
    quiz = await start(client, account)
    assert [q["difficulty"] for q in quiz["questions"]] == ["easy", "easy", "medium", "hard"]
    assert all(q["result"] is None and q["seconds"] is None for q in quiz["questions"])
    assert "correct" not in json.dumps(quiz)
    assert "Because" not in json.dumps(quiz)  # every explanation of the test questions has it

    wrong = (right(quiz["questions"][0]) + 1) % 4
    quiz = (await answer(client, account, quiz, 0, wrong)).json()
    first, second = quiz["questions"][:2]
    assert (first["answered"], first["choice"]) == (True, wrong)
    assert first["result"]["correct_choice"] == right(first)
    assert first["result"]["explanation"].startswith("Because")
    assert first["result"]["sources"][0]["source"] == "dbms.md#Indexes"
    assert second["result"] is None

    assert (await answer(client, account, quiz, 0, right(first))).status_code == 409  # final
    assert quiz["score"] is None

    for number in (1, 2, 3):
        choice = right(quiz["questions"][number])
        quiz = (await answer(client, account, quiz, number, choice)).json()
    assert quiz["score"] == 3
    assert quiz["finished_at"]
    assert quiz["time_taken_s"] is not None
    same = await client.get(f"{URL}/{quiz['id']}", headers=account.headers)
    assert same.json() == quiz

    row = (await db.scalars(select(TopicMastery))).one()
    assert (row.topic, row.attempts, row.score) == ("dbms", 1, 75)


async def test_timed_mode_shows_results_only_at_the_end(
    client: AsyncClient, account: Account, kb: KnowledgeFiles
) -> None:
    quiz = await start(client, account, mode="timed")
    assert [q["seconds"] for q in quiz["questions"]] == [30, 30, 40, 45]

    last = len(quiz["questions"]) - 1
    for number in range(last):
        quiz = (
            await answer(client, account, quiz, number, right(quiz["questions"][number]))
        ).json()
        assert all(q["result"] is None for q in quiz["questions"])
        assert quiz["score"] is None
        assert "Because" not in json.dumps(quiz)
    quiz = (await answer(client, account, quiz, last, None)).json()  # the time ran out

    assert quiz["score"] == last
    assert all(q["result"] for q in quiz["questions"])
    assert (quiz["questions"][last]["answered"], quiz["questions"][last]["choice"]) == (True, None)


async def test_two_answers_at_once(
    client: AsyncClient, account: Account, kb: KnowledgeFiles
) -> None:
    quiz = await start(client, account)
    responses = await asyncio.gather(*(answer(client, account, quiz, 0, n) for n in (0, 1)))
    assert sorted(response.status_code for response in responses) == [200, 409]


async def test_a_question_of_another_quiz(
    client: AsyncClient, account: Account, kb: KnowledgeFiles
) -> None:
    quiz = await start(client, account)
    other = await start(client, account, topic="os")
    body = {"question_id": other["questions"][0]["id"], "choice": 0}
    response = await client.post(f"{URL}/{quiz['id']}/answer", json=body, headers=account.headers)
    assert response.status_code == 409


async def test_invalid_input(client: AsyncClient, account: Account, kb: KnowledgeFiles) -> None:
    bad: list[dict[str, Any]] = [
        {"topic": "project"},
        {"topic": "dbms", "count": 4},
        {"topic": "dbms", "count": 31},
        {"topic": "dbms", "mode": "exam"},
    ]
    for body in bad:
        assert (await client.post(URL, json=body, headers=account.headers)).status_code == 422
    quiz = await start(client, account)
    assert (await answer(client, account, quiz, 0, 4)).status_code == 422

    no_questions = await client.post(URL, json={"topic": "hr"}, headers=account.headers)
    assert no_questions.status_code == 409
    assert "no quiz questions" in no_questions.json()["detail"]


async def test_options_are_shuffled_differently_in_each_quiz() -> None:
    item = UUID(int=1)
    orders = {tuple(quizzes.option_order(UUID(int=n), item)) for n in range(50)}
    assert len(orders) > 10
    assert all(sorted(order) == [0, 1, 2, 3] for order in orders)
    first = quizzes.option_order(UUID(int=7), item)
    assert first == quizzes.option_order(UUID(int=7), item)


async def test_the_chosen_difficulty_comes_before_the_others(
    client: AsyncClient, account: Account, kb: KnowledgeFiles, db: AsyncSession
) -> None:
    await copy_items(db, "easy", 4)
    quiz = await start(client, account, difficulty="easy")
    assert [q["difficulty"] for q in quiz["questions"]] == ["easy"] * 5


async def copy_items(db: AsyncSession, difficulty: str, count: int, **changes: Any) -> None:
    values = {
        "topic": "dbms",
        "difficulty": difficulty,
        "options": ["Right", "a", "b", "c"],
        "correct_index": 0,
        "explanation": "Because.",
        "source_ids": [],
        "origin": "generated",
        "review_status": "approved",
        "kb_version": 1,
    } | changes
    db.add_all(QuizItem(stem=f"{difficulty} {n}", **values) for n in range(count))
    await db.commit()


async def test_questions_of_the_last_days_come_last(
    client: AsyncClient, account: Account, kb: KnowledgeFiles, db: AsyncSession
) -> None:
    first = await start(client, account)  # all four there are
    await copy_items(db, "easy", 5)
    second = await start(client, account)
    seen = {q["id"] for q in first["questions"]}
    assert not seen & {q["id"] for q in second["questions"]}


async def test_unreviewed_questions_are_only_for_practice(
    client: AsyncClient, account: Account, kb: KnowledgeFiles, db: AsyncSession
) -> None:
    await copy_items(db, "easy", 1, topic="cn", review_status="pending")
    await copy_items(db, "easy", 1, topic="hr", review_status="rejected")

    quiz = await start(client, account, topic="cn")
    assert [q["generated"] for q in quiz["questions"]] == [True]
    for body in ({"topic": "cn", "mode": "timed"}, {"topic": "hr"}):
        response = await client.post(URL, json=body, headers=account.headers)
        assert response.status_code == 409


async def test_repeating_what_went_wrong(
    client: AsyncClient, account: Account, kb: KnowledgeFiles
) -> None:
    quiz = await start(client, account, mode="timed")
    retry = f"{URL}/{quiz['id']}/retry"
    assert (await client.post(retry, headers=account.headers)).status_code == 409  # not finished
    await play(client, account, quiz, correct=2)

    response = await client.post(retry, headers=account.headers)
    assert response.status_code == 201
    again = response.json()
    assert again["mode"] == "practice"
    assert [q["id"] for q in again["questions"]] == [q["id"] for q in quiz["questions"][2:]]

    await play(client, account, again, correct=2)
    nothing = await client.post(f"{URL}/{again['id']}/retry", headers=account.headers)
    assert nothing.status_code == 409


@pytest.mark.parametrize(("correct", "due"), [(1, True), (2, True), (3, False)])
async def test_a_weak_quiz_makes_the_topic_due(
    client: AsyncClient,
    account: Account,
    kb: KnowledgeFiles,
    db: AsyncSession,
    correct: int,
    due: bool,
) -> None:
    later = datetime.now(UTC) + timedelta(days=9)
    db.add(TopicMastery(user_id=account.user.id, topic="dbms", score=90, attempts=1, due_at=later))
    await db.commit()
    await play(client, account, await start(client, account), correct)

    db.expire_all()
    row = (await db.scalars(select(TopicMastery))).one()
    assert (row.due_at <= datetime.now(UTC)) is due


async def test_history(client: AsyncClient, account: Account, kb: KnowledgeFiles) -> None:
    other = await make_account(client, "other@example.com")
    await start(client, other)
    await play(client, account, await start(client, account), correct=4)
    newest = await start(client, account, topic="os")

    page = (await client.get(URL, headers=account.headers)).json()
    assert page["total"] == 2
    assert [(q["topic"], q["score"], q["questions"]) for q in page["items"]] == [
        ("os", None, 1),
        ("dbms", 4, 4),
    ]
    assert page["items"][0]["id"] == newest["id"]


async def test_starting_is_limited(
    client: AsyncClient, account: Account, kb: KnowledgeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "rate_limit_quiz", "1/hour")
    quiz = await start(client, account)
    assert (
        await client.post(URL, json={"topic": "os"}, headers=account.headers)
    ).status_code == 429
    retry = await client.post(f"{URL}/{quiz['id']}/retry", headers=account.headers)
    assert retry.status_code == 429


# --- Questions by the AI ---


def draft(**changes: Any) -> Draft:
    values = {
        "question": "What slows down writes?",
        "options": ["An index", "A backup", "A view", "A comment"],
        "correct": 1,
        "explanation": "Each write must maintain it.",
        "sources": [1],
    }
    return Draft.model_validate(values | changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"options": ["A", "B", "C"]},
        {"options": ["An index", "an index.", "B", "C"]},
        {"options": ["A", "B", "C", " "]},
        {"options": ["A", "B", "C", "All of the above"]},
        {"options": ["A", "B", "C", "None of these."]},
        {"options": ["A", "B", "C", "Both of them"]},
        {"correct": 0},
        {"correct": 5},
        {"sources": []},
        {"sources": [3]},
        {"question": " "},
        {"explanation": ""},
        {"question": "What is an  INDEX?"},  # there is one already
    ],
)
def test_bad_questions_are_refused(changes: dict[str, Any]) -> None:
    assert problem(draft(**changes), source_count=2, known={"what is an index"})


def test_good_questions_are_accepted() -> None:
    assert problem(draft(), source_count=2, known=set()) is None
    assert problem(draft(options=["C", "C++", "C#", "Java"]), 2, set()) is None


def provider(drafts: list[Draft], verdicts: dict[int, list[int]]) -> Callable[..., httpx2.Response]:
    """First call: the new questions. Second call: which options the check finds correct."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        name = json.loads(request.content)["text"]["format"]["name"]
        body: dict[str, Any] = (
            {"questions": [item.model_dump() for item in drafts]}
            if name == "Drafts"
            else {"verdicts": [{"question": n, "correct": c} for n, c in verdicts.items()]}
        )
        return httpx2.Response(200, json=reply(json.dumps(body)))

    return handler


async def test_new_questions_are_checked_and_wait_for_review(
    client: AsyncClient, account: Account, kb: KnowledgeFiles, db: AsyncSession, openai: Install
) -> None:
    good = draft()
    two_answers = draft(question="Which one is a database object?")
    broken = draft(question="Which ones?", correct=7)
    requests = openai(provider([broken, good, two_answers], {1: [1], 2: [1, 3]}))

    quiz = await start(client, account)

    # Four questions exist and five are wanted. The check never learns which option is marked.
    assert [q["generated"] for q in quiz["questions"]].count(True) == 1
    assert len(requests) == 2
    assert b'"correct": 1' not in requests[1].content

    item = (await db.scalars(select(QuizItem).where(QuizItem.origin == "generated"))).one()
    assert (item.stem, item.correct_index, item.review_status) == (good.question, 0, "pending")
    assert len(item.source_ids) == 1
    features = set(await db.scalars(select(UsageLog.feature)))
    assert {"quiz_write", "quiz_check"} <= features


async def test_enough_questions_need_no_model(
    client: AsyncClient, account: Account, kb: KnowledgeFiles, db: AsyncSession, openai: Install
) -> None:
    requests = openai(provider([], {}))
    await start(client, account, mode="timed")  # four of five, but never unreviewed ones
    await copy_items(db, "easy", 1)
    await start(client, account)
    assert requests == []


async def test_a_failing_model_gives_a_shorter_quiz(
    client: AsyncClient, account: Account, kb: KnowledgeFiles, openai: Install
) -> None:
    openai(lambda _: httpx2.Response(400, json={"error": {"message": "no"}}))
    assert len((await start(client, account))["questions"]) == 4


async def test_the_daily_limit_for_writing(
    client: AsyncClient,
    account: Account,
    kb: KnowledgeFiles,
    openai: Install,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "max_quiz_generations_per_day", 1)
    requests = openai(provider([], {}))
    await start(client, account)
    await start(client, account)
    assert len(requests) == 1


async def test_review_by_an_admin(
    client: AsyncClient, account: Account, kb: KnowledgeFiles, db: AsyncSession
) -> None:
    await copy_items(db, "easy", 2, topic="hr", review_status="pending")
    admin = await make_account(client, "admin@example.com", role="admin")
    url = "/api/v1/admin/quiz-items"

    page = (await client.get(url, headers=admin.headers)).json()
    assert page["total"] == 2
    first, second = page["items"]
    assert (first["options"][0], first["correct_index"]) == ("Right", 0)

    for item, status in ((first, "approved"), (second, "rejected")):
        body = {"review_status": status}
        response = await client.patch(f"{url}/{item['id']}", json=body, headers=admin.headers)
        assert (response.status_code, response.json()["review_status"]) == (200, status)
    assert (await client.get(url, headers=admin.headers)).json()["total"] == 0

    quiz = await start(client, account, topic="hr", mode="timed")
    assert [q["id"] for q in quiz["questions"]] == [first["id"]]

    curated = await db.scalar(select(QuizItem.id).where(QuizItem.origin == "curated"))
    body = {"review_status": "rejected"}
    response = await client.patch(f"{url}/{curated}", json=body, headers=admin.headers)
    assert response.status_code == 404  # those are changed in quizzes.json


async def test_old_quizzes_stay_readable(
    client: AsyncClient, account: Account, kb: KnowledgeFiles, db: AsyncSession
) -> None:
    quiz = await play(client, account, await start(client, account), correct=0)
    for item in await db.scalars(select(QuizItem)):
        item.review_status = "rejected"
    await db.commit()

    response = await client.get(f"{URL}/{quiz['id']}", headers=account.headers)
    assert response.json() == quiz
    retry = await client.post(f"{URL}/{quiz['id']}/retry", headers=account.headers)
    assert retry.status_code == 409
    assert len((await db.scalars(select(QuizAttempt))).all()) == 1
