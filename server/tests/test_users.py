import json
from datetime import UTC, datetime
from uuid import uuid4

from httpx2 import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import Base
from app.models import (
    Bookmark,
    InterviewSession,
    JobDescription,
    Match,
    PasswordReset,
    PracticeAnswer,
    Question,
    QuizAttempt,
    RefreshToken,
    Resume,
    TopicMastery,
    Turn,
    UsageLog,
    User,
)
from app.routes.users import EXPORTED_TABLES
from tests.conftest import PASSWORD, Account, make_account

ME = "/api/v1/users/me"
REFRESH = "/api/v1/auth/refresh"


async def add_one_row_everywhere(db: AsyncSession, user: User) -> None:
    """One row in every table a user owns."""
    now = datetime.now(UTC)
    question = Question(
        id=uuid4(),
        topic="dbms",
        difficulty="easy",
        role_tags=[],
        text="What is an index?",
        key_points=[],
        model_answer="...",
        importance="high",
        content_hash="x",
    )
    resume = Resume(id=uuid4(), user_id=user.id, file_name="cv.pdf", raw_text="cv", parsed={})
    job = JobDescription(id=uuid4(), user_id=user.id, title="SDE", raw_text="jd", parsed={})
    db.add_all([question, resume, job])
    await db.flush()
    session = InterviewSession(
        id=uuid4(),
        user_id=user.id,
        resume_id=resume.id,
        jd_id=job.id,
        type="technical",
        role="SDE",
        difficulty="easy",
        num_questions=1,
    )
    db.add(session)
    await db.flush()
    turn = Turn(
        id=uuid4(),
        session_id=session.id,
        index=0,
        topic="os",
        question="Q?",
        answer_text="my answer",
    )
    db.add(turn)
    await db.flush()
    session.current_turn_id = turn.id
    match = Match(
        user_id=user.id,
        resume_id=resume.id,
        jd_id=job.id,
        score=70,
        matched_skills=["python"],
        missing_skills=[],
        summary="ok",
    )
    db.add_all(
        [
            match,
            Bookmark(user_id=user.id, question_id=question.id, status="to_revise"),
            PracticeAnswer(
                user_id=user.id,
                question_id=question.id,
                answer_text="sorted",
                scores={},
                feedback="",
                ideal_answer="",
                source_ids=[],
            ),
            QuizAttempt(
                user_id=user.id,
                topic="dbms",
                difficulty="easy",
                mode="practice",
                item_ids=[uuid4()],
                answers=[None],
            ),
            TopicMastery(user_id=user.id, topic="dbms", score=5, due_at=now),
            PasswordReset(user_id=user.id, token_hash=uuid4().hex, expires_at=now),
            UsageLog(user_id=user.id, feature="test", model="fake", cost_usd=0.5),
        ]
    )
    await db.commit()


async def test_update_profile(client: AsyncClient, account: Account) -> None:
    body = {"full_name": "  Asha Rao "}
    response = await client.patch(ME, json=body, headers=account.headers)
    assert response.json()["full_name"] == "Asha Rao"

    # The role cannot be changed this way.
    response = await client.patch(ME, json=body | {"role": "admin"}, headers=account.headers)
    assert response.status_code == 422


async def test_change_password_keeps_only_this_session(
    client: AsyncClient, account: Account
) -> None:
    login = {"email": "asha@example.com", "password": PASSWORD}
    other_device = (await client.post("/api/v1/auth/login", json=login)).json()

    body = {"current_password": PASSWORD, "new_password": "brand-new-pass"}
    response = await client.post(f"{ME}/password", json=body, headers=account.headers)

    assert response.status_code == 200
    mine = {"refresh_token": response.json()["refresh_token"]}
    assert (await client.post(REFRESH, json=mine)).status_code == 200
    theirs = {"refresh_token": other_device["refresh_token"]}
    assert (await client.post(REFRESH, json=theirs)).status_code == 401


async def test_change_password_needs_the_current_one(client: AsyncClient, account: Account) -> None:
    body = {"current_password": "wrong", "new_password": "brand-new-pass"}
    response = await client.post(f"{ME}/password", json=body, headers=account.headers)
    assert response.status_code == 400


async def test_export_holds_my_data_and_no_secrets(
    client: AsyncClient, db: AsyncSession, account: Account
) -> None:
    other = await make_account(client, "other@example.com")
    await add_one_row_everywhere(db, account.user)
    await add_one_row_everywhere(db, other.user)

    response = await client.get(f"{ME}/export", headers=account.headers)

    assert "attachment" in response.headers["Content-Disposition"]
    data = response.json()
    assert data["user"]["email"] == "asha@example.com"
    for table in [*(model.__tablename__ for model in EXPORTED_TABLES), "turns"]:
        assert len(data[table]) == 1, table
    assert data["turns"][0]["answer_text"] == "my answer"
    text = json.dumps(data)
    assert str(other.user.id) not in text
    assert "argon2" not in text
    assert "token_hash" not in text


def test_every_user_owned_table_is_exported() -> None:
    with_owner = {name for name, table in Base.metadata.tables.items() if "user_id" in table.c}
    login_secrets = {RefreshToken.__tablename__, PasswordReset.__tablename__}
    assert with_owner - login_secrets == {model.__tablename__ for model in EXPORTED_TABLES}


async def test_deleting_the_account_deletes_everything(
    client: AsyncClient, db: AsyncSession, account: Account
) -> None:
    other = await make_account(client, "other@example.com")
    await add_one_row_everywhere(db, account.user)
    await add_one_row_everywhere(db, other.user)

    assert (await client.delete(ME, headers=account.headers)).status_code == 204

    for name, table in Base.metadata.tables.items():
        if "user_id" in table.c and name != "usage_logs":
            owners = set(await db.scalars(select(table.c.user_id)))
            assert owners == {other.user.id}, name
    assert await db.scalar(select(func.count()).select_from(Turn)) == 1
    # Cost totals survive, without saying whose they were.
    assert await db.scalar(select(func.sum(UsageLog.cost_usd))) == 1.0
    assert set(await db.scalars(select(UsageLog.user_id))) == {None, other.user.id}
    assert (await client.get(ME, headers=account.headers)).status_code == 401
