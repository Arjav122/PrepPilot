"""Resumes, job descriptions and matches over HTTP."""

import asyncio
from typing import Any
from uuid import uuid4

import pytest
from httpx2 import AsyncClient, Response
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import SessionLocal
from app.models import JobDescription, Match, Resume, UsageLog
from app.routes.resumes import clean_file_name
from app.services import llm, matcher
from app.services.llm import LLMError
from tests.conftest import Account, make_account
from tests.documents import JOB, RESUME, pdf, word

API = "/api/v1"


async def upload(
    client: AsyncClient, account: Account, data: bytes, name: str = "cv.pdf"
) -> Response:
    files = {"file": (name, data, "application/octet-stream")}
    return await client.post(f"{API}/resumes", files=files, headers=account.headers)


async def add_job(client: AsyncClient, account: Account, **extra: Any) -> Response:
    body = {"raw_text": JOB, **extra}
    return await client.post(f"{API}/jobs", json=body, headers=account.headers)


async def ids(client: AsyncClient, account: Account) -> dict[str, str]:
    """The body for POST /matches, with a new resume and job."""
    resume = await upload(client, account, pdf(RESUME))
    job = await add_job(client, account)
    return {"resume_id": resume.json()["id"], "jd_id": job.json()["id"]}


async def test_resume_lifecycle(client: AsyncClient, account: Account) -> None:
    created = await upload(client, account, word(RESUME), "C:\\Users\\asha\\My CV.docx")
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["file_name"] == "My CV.docx"
    assert "python" in body["parsed"]["skills"]
    assert body["raw_text"].startswith("Asha Rao")

    url = f"{API}/resumes/{body['id']}"
    assert (await client.get(url, headers=account.headers)).json() == body
    assert (await client.delete(url, headers=account.headers)).status_code == 204
    assert (await client.get(url, headers=account.headers)).status_code == 404


async def test_job_lifecycle(client: AsyncClient, account: Account) -> None:
    created = await add_job(client, account, company=" Acme ")
    assert created.status_code == 201, created.text
    body = created.json()
    assert (body["title"], body["company"]) == ("Backend Engineer", "Acme")
    assert "kubernetes" in body["parsed"]["required_skills"]
    assert (await add_job(client, account, title="My title")).json()["title"] == "My title"

    url = f"{API}/jobs/{body['id']}"
    assert (await client.get(url, headers=account.headers)).json() == body
    assert (await client.delete(url, headers=account.headers)).status_code == 204
    assert (await client.get(url, headers=account.headers)).status_code == 404


async def test_match_lifecycle(client: AsyncClient, account: Account, db: AsyncSession) -> None:
    body = await ids(client, account)
    first = await client.post(f"{API}/matches", json=body, headers=account.headers)
    assert first.status_code == 201, first.text
    match = first.json()
    assert match["matched_skills"] == ["python", "sql", "rest api", "docker", "machine learning"]
    assert match["missing_skills"] == ["kubernetes", "kafka"]
    assert 50 < match["score"] < 90
    assert len(match["summary"].splitlines()) == 3

    calls = await db.scalar(select(func.count()).select_from(UsageLog))
    again = await client.post(f"{API}/matches", json=body, headers=account.headers)
    assert (again.status_code, again.json()) == (200, match)
    assert (
        await db.scalar(select(func.count()).select_from(UsageLog)) == calls
    )  # nothing paid twice
    url = f"{API}/matches/{match['id']}"
    assert (await client.get(url, headers=account.headers)).json() == match

    await client.delete(f"{API}/resumes/{body['resume_id']}", headers=account.headers)
    assert (await client.get(url, headers=account.headers)).status_code == 404


async def test_lists_are_paginated_newest_first(client: AsyncClient, account: Account) -> None:
    other = await make_account(client, "other@example.com")
    await add_job(client, other, title="Not mine")
    for title in ("one", "two", "three"):
        await add_job(client, account, title=title)
        await upload(client, account, pdf(RESUME), f"{title}.pdf")

    for path, field in (("jobs", "title"), ("resumes", "file_name")):
        url = f"{API}/{path}?limit=2&offset=1"
        page = (await client.get(url, headers=account.headers)).json()
        assert [item[field].removesuffix(".pdf") for item in page["items"]] == ["two", "one"]
        assert (page["total"], page["limit"], page["offset"]) == (3, 2, 1)
        assert "raw_text" not in page["items"][0]
        too_many = await client.get(f"{API}/{path}?limit=101", headers=account.headers)
        assert too_many.status_code == 422


async def test_bad_uploads(client: AsyncClient, account: Account) -> None:
    wrong_type = await upload(client, account, b"MZ not a pdf", "cv.pdf")
    assert (wrong_type.status_code, wrong_type.json()["detail"]) == (
        422,
        "Please upload a PDF or DOCX file",
    )
    too_large = await upload(client, account, b"%PDF-" + b"0" * 5 * 1024 * 1024)
    assert too_large.status_code == 413
    missing = await client.post(f"{API}/resumes", headers=account.headers)
    assert missing.status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        {"raw_text": "too short"},
        {"raw_text": "x" * 15_001},
        {"raw_text": JOB + "\x00"},
        {"raw_text": JOB, "titel": "typo"},
        {"raw_text": JOB, "title": " "},
        {"raw_text": "We offer a nice office, free fruit and a friendly team in the city centre."},
    ],
)
async def test_bad_jobs(client: AsyncClient, account: Account, body: dict[str, str]) -> None:
    response = await client.post(f"{API}/jobs", json=body, headers=account.headers)
    assert response.status_code == 422


async def test_match_needs_two_own_documents(client: AsyncClient, account: Account) -> None:
    mine = await ids(client, account)
    theirs = await ids(client, await make_account(client, "other@example.com"))
    for body in (
        {**mine, "resume_id": theirs["resume_id"]},
        {**mine, "jd_id": theirs["jd_id"]},
        {**mine, "jd_id": str(uuid4())},
    ):
        response = await client.post(f"{API}/matches", json=body, headers=account.headers)
        assert response.status_code == 404


async def test_simultaneous_matches_give_one_result(client: AsyncClient, account: Account) -> None:
    body = await ids(client, account)
    requests = [client.post(f"{API}/matches", json=body, headers=account.headers) for _ in range(4)]
    responses = await asyncio.gather(*requests)
    assert {response.status_code for response in responses} <= {200, 201}
    assert len({response.json()["id"] for response in responses}) == 1


async def test_resume_deleted_while_matching(
    client: AsyncClient, account: Account, monkeypatch: pytest.MonkeyPatch, db: AsyncSession
) -> None:
    async def delete_meanwhile(*args: object) -> str:
        async with SessionLocal() as other:
            await other.execute(delete(Resume))
            await other.commit()
        return "summary"

    body = await ids(client, account)
    monkeypatch.setattr(matcher, "focus_summary", delete_meanwhile)
    response = await client.post(f"{API}/matches", json=body, headers=account.headers)
    assert response.status_code == 404
    assert await db.scalar(select(func.count()).select_from(Match)) == 0


async def test_nothing_is_stored_when_the_model_is_down(
    client: AsyncClient, account: Account, monkeypatch: pytest.MonkeyPatch, db: AsyncSession
) -> None:
    async def down(*args: object, **kwargs: object) -> None:
        raise LLMError("The AI service is unavailable right now, please try again")

    monkeypatch.setattr(llm, "chat_structured", down)
    assert (await upload(client, account, pdf(RESUME))).status_code == 503
    assert (await add_job(client, account)).status_code == 503
    assert await db.scalar(select(func.count()).select_from(Resume)) == 0
    assert await db.scalar(select(func.count()).select_from(JobDescription)) == 0


async def test_paid_work_is_limited_per_user(
    client: AsyncClient, account: Account, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "rate_limit_analysis", "1/hour")
    body = await ids(client, account)

    assert (await upload(client, account, pdf(RESUME))).status_code == 429
    assert (await add_job(client, account)).status_code == 429
    for expected in (201, 200, 200):  # reading a finished match is free
        response = await client.post(f"{API}/matches", json=body, headers=account.headers)
        assert response.status_code == expected
    other = await make_account(client, "other@example.com")
    assert (await add_job(client, other)).status_code == 201


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("cv.pdf", "cv.pdf"),
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\a\\cv.docx", "cv.docx"),
        ("cv\x00\n.pdf", "cv.pdf"),
        ("", "resume"),
        (None, "resume"),
        ("x" * 300 + ".pdf", "x" * 251 + ".pdf"),
    ],
)
def test_clean_file_name(given: str | None, expected: str) -> None:
    assert clean_file_name(given) == expected


async def test_bullets_are_written_once_and_kept(
    client: AsyncClient, account: Account, db: AsyncSession
) -> None:
    body = await ids(client, account)
    match = (await client.post(f"{API}/matches", json=body, headers=account.headers)).json()
    assert match["bullet_suggestions"] is None
    url = f"{API}/matches/{match['id']}/improve-bullets"

    first = await client.post(url, headers=account.headers)
    assert first.status_code == 200, first.text
    (project,) = first.json()["bullet_suggestions"]
    assert project["project"].startswith("Campus Cart")
    assert project["bullets"][0]["original"] in RESUME
    assert "[N users]" in project["bullets"][0]["improved"]

    calls = await db.scalar(select(func.count()).select_from(UsageLog))
    assert (await client.post(url, headers=account.headers)).json() == first.json()
    assert await db.scalar(select(func.count()).select_from(UsageLog)) == calls
    await client.post(url, params={"again": "true"}, headers=account.headers)
    assert await db.scalar(select(func.count()).select_from(UsageLog)) == (calls or 0) + 1
    read = await client.get(f"{API}/matches/{match['id']}", headers=account.headers)
    assert read.json()["bullet_suggestions"] == first.json()["bullet_suggestions"]


async def test_bullets_need_a_project(client: AsyncClient, account: Account) -> None:
    no_projects = RESUME.split("Projects")[0] + "Education" + RESUME.split("Education")[1]
    resume = await upload(client, account, pdf(no_projects))
    job = await add_job(client, account)
    body = {"resume_id": resume.json()["id"], "jd_id": job.json()["id"]}
    match = (await client.post(f"{API}/matches", json=body, headers=account.headers)).json()
    response = await client.post(
        f"{API}/matches/{match['id']}/improve-bullets", headers=account.headers
    )
    assert response.status_code == 422
    assert "no projects" in response.json()["detail"]
