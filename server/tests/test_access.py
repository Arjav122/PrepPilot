"""Who may call which route. A new route fails these tests until it is listed here."""

import re
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import create_app
from app.models import InterviewSession, JobDescription, Match, QuizAttempt, QuizItem, Resume
from app.services.reports import finish_session
from tests.conftest import Account, KnowledgeFiles, make_account

API = "/api/v1"
PUBLIC = {
    ("GET", "/health"),
    ("GET", "/ready"),
    ("POST", f"{API}/auth/register"),
    ("POST", f"{API}/auth/login"),
    ("POST", f"{API}/auth/demo"),
    ("POST", f"{API}/auth/refresh"),
    ("POST", f"{API}/auth/logout"),
    ("POST", f"{API}/auth/forgot-password"),
    ("POST", f"{API}/auth/reset-password"),
}
# The path holds no id, so these can only work on the caller's own account.
USER = {
    ("GET", f"{API}/users/me"),
    ("PATCH", f"{API}/users/me"),
    ("DELETE", f"{API}/users/me"),
    ("POST", f"{API}/users/me/password"),
    ("GET", f"{API}/users/me/export"),
    # These list or create. Their own tests check that only the caller's rows are used.
    ("POST", f"{API}/resumes"),
    ("GET", f"{API}/resumes"),
    ("POST", f"{API}/jobs"),
    ("GET", f"{API}/jobs"),
    ("POST", f"{API}/matches"),
    ("POST", f"{API}/interviews"),
    ("GET", f"{API}/interviews"),
    ("GET", f"{API}/interviews/presets"),
    ("GET", f"{API}/dashboard"),
    ("GET", f"{API}/practice/today"),
    ("GET", f"{API}/quizzes"),
    ("POST", f"{API}/quizzes"),
    # The questions belong to nobody, only what is stored about them belongs to the caller.
    ("POST", f"{API}/practice/{{question_id}}/answer"),
    ("GET", f"{API}/questions"),
    ("GET", f"{API}/questions/{{question_id}}"),
    ("PUT", f"{API}/questions/{{question_id}}/bookmark"),
    ("DELETE", f"{API}/questions/{{question_id}}/bookmark"),
}
ADMIN = {
    ("GET", f"{API}/admin/usage"),
    ("POST", f"{API}/admin/reingest"),
    ("GET", f"{API}/admin/quiz-items"),
    ("PATCH", f"{API}/admin/quiz-items/{{item_id}}"),
    ("GET", f"{API}/admin/users"),
    ("PATCH", f"{API}/admin/users/{{user_id}}"),
}
# Each works only on rows of the caller. `test_other_peoples_rows_look_missing` proves it.
OWNED = {
    ("GET", f"{API}/resumes/{{resume_id}}"),
    ("DELETE", f"{API}/resumes/{{resume_id}}"),
    ("GET", f"{API}/jobs/{{jd_id}}"),
    ("DELETE", f"{API}/jobs/{{jd_id}}"),
    ("GET", f"{API}/matches/{{match_id}}"),
    ("POST", f"{API}/matches/{{match_id}}/improve-bullets"),
    ("GET", f"{API}/interviews/{{interview_id}}"),
    ("GET", f"{API}/interviews/{{interview_id}}/stream"),
    ("POST", f"{API}/interviews/{{interview_id}}/answer"),
    ("POST", f"{API}/interviews/{{interview_id}}/answer-audio"),
    ("POST", f"{API}/interviews/{{interview_id}}/skip"),
    ("POST", f"{API}/interviews/{{interview_id}}/hint"),
    ("POST", f"{API}/interviews/{{interview_id}}/finish"),
    ("GET", f"{API}/interviews/{{interview_id}}/report"),
    ("GET", f"{API}/quizzes/{{quiz_id}}"),
    ("POST", f"{API}/quizzes/{{quiz_id}}/answer"),
    ("POST", f"{API}/quizzes/{{quiz_id}}/retry"),
}


def all_routes() -> set[tuple[str, str]]:
    paths = create_app().openapi()["paths"]
    return {(method.upper(), path) for path, methods in paths.items() for method in methods}


def test_every_route_is_listed() -> None:
    assert all_routes() == PUBLIC | USER | OWNED | ADMIN


@pytest.mark.parametrize(("method", "path"), sorted(all_routes() - PUBLIC))
async def test_anonymous_callers_get_401(client: AsyncClient, method: str, path: str) -> None:
    response = await client.request(method, re.sub(r"{\w+}", str(uuid4()), path))
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_changes_touch_only_the_callers_account(
    client: AsyncClient, account: Account
) -> None:
    other = await make_account(client, "other@example.com")

    await client.patch(f"{API}/users/me", json={"full_name": "New"}, headers=other.headers)
    await client.delete(f"{API}/users/me", headers=other.headers)

    mine = await client.get(f"{API}/users/me", headers=account.headers)
    assert (mine.status_code, mine.json()["full_name"]) == (200, "Test Person")
    assert (await client.get(f"{API}/users/me", headers=other.headers)).status_code == 401


async def rows_of(account: Account, db: AsyncSession) -> dict[str, UUID]:
    """One row of everything that has an id in a path, by the name of the path parameter."""
    owner = account.user.id
    parsed: dict[str, object] = {"skills": [], "projects": [], "experience": [], "education": []}
    resume = Resume(user_id=owner, file_name="cv.pdf", raw_text="text", parsed=parsed)
    skills = {"title": "SDE", "required_skills": ["sql"], "nice_to_have_skills": []}
    job = JobDescription(user_id=owner, title="SDE", raw_text="text", parsed=skills)
    db.add_all([resume, job])
    await db.flush()
    match = Match(
        user_id=owner,
        resume_id=resume.id,
        jd_id=job.id,
        score=1,
        matched_skills=[],
        missing_skills=[],
        summary="",
    )
    interview = InterviewSession(
        user_id=owner, type="hr", role="sde", difficulty="easy", num_questions=3
    )
    item = QuizItem(
        topic="os",
        difficulty="easy",
        stem="?",
        options=["a", "b", "c", "d"],
        correct_index=0,
        explanation="",
        source_ids=[],
        origin="generated",
        review_status="approved",
        kb_version=1,
    )
    db.add_all([match, interview, item])
    await db.flush()
    quiz = QuizAttempt(
        user_id=owner,
        topic="os",
        difficulty="easy",
        mode="practice",
        item_ids=[item.id],
        answers=[-1],
        score=0,
        finished_at=datetime.now(UTC),
    )
    db.add(quiz)
    await db.commit()
    await finish_session(db, interview.id)
    return {
        "resume_id": resume.id,
        "jd_id": job.id,
        "match_id": match.id,
        "interview_id": interview.id,
        "quiz_id": quiz.id,
        "item_id": item.id,
        "user_id": owner,
    }


@pytest.mark.parametrize(("method", "path"), sorted(OWNED))
async def test_other_peoples_rows_look_missing(
    client: AsyncClient, account: Account, db: AsyncSession, method: str, path: str
) -> None:
    url = path.format(**await rows_of(account, db))
    stranger = await make_account(client, "other@example.com")
    admin = await make_account(client, "admin@example.com", role="admin")
    for caller in (stranger, admin):  # not even an admin reads someone's resume
        response = await client.request(method, url, headers=caller.headers)
        assert (response.status_code, response.json()) == (404, {"detail": "Not found"})
    response = await client.request(method, url, headers=account.headers)
    # 422: the owner got past the check, and then the request body was missing.
    assert response.status_code in {200, 201, 204, 422}


@pytest.mark.parametrize(("method", "path"), sorted(ADMIN))
async def test_admin_routes_need_the_admin_role(
    client: AsyncClient,
    account: Account,
    db: AsyncSession,
    kb: KnowledgeFiles,
    method: str,
    path: str,
) -> None:
    url = path.format(**await rows_of(account, db))
    bodies = {"quiz-items": {"review_status": "approved"}, "users": {"is_approved": True}}
    body = next((b for name, b in bodies.items() if f"/{name}/" in path), None)
    response = await client.request(method, url, json=body, headers=account.headers)
    assert response.status_code == 403
    admin = await make_account(client, "admin@example.com", role="admin")
    response = await client.request(method, url, json=body, headers=admin.headers)
    assert response.status_code == 200
