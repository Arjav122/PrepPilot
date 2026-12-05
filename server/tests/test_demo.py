"""Demo accounts: complete, separate from each other and gone after a day."""

from datetime import UTC, datetime, timedelta

import pytest
from httpx2 import AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import InterviewSession, KnowledgeChunk, User
from scripts.ingest import ingest
from tests.conftest import Account, KnowledgeFiles

API = "/api/v1"


async def start(client: AsyncClient) -> dict[str, str]:
    response = await client.post(f"{API}/auth/demo")
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def test_sample_data(client: AsyncClient, db: AsyncSession, files: KnowledgeFiles) -> None:
    await ingest(db)  # the real notes, because the samples name them
    headers = await start(client)
    assert (await client.get(f"{API}/users/me", headers=headers)).json()["is_demo"] is True

    dashboard = (await client.get(f"{API}/dashboard", headers=headers)).json()
    scores = [point["overall_score"] for point in dashboard["trend"]]
    assert len(scores) == 3
    assert scores == sorted(scores)  # the trend goes up
    assert len(dashboard["mastery"]) == 7

    for point in dashboard["trend"]:
        url = f"{API}/interviews/{point['id']}/report"
        report = (await client.get(url, headers=headers)).json()
        assert report["report"]["answered_questions"] == 3
        for turn in report["turns"]:
            assert turn["sources"], turn["question"]  # no misspelled note
    assert report["report"]["speaking"]["words_per_minute"] > 100  # the newest one was spoken

    practice = (await client.get(f"{API}/practice/today", headers=headers)).json()
    assert len(practice) == 5


async def test_visitors_do_not_share_an_account(client: AsyncClient) -> None:
    first, second = await start(client), await start(client)
    resumes = (await client.get(f"{API}/resumes", headers=first)).json()["items"]
    assert len(resumes) == 1
    url = f"{API}/resumes/{resumes[0]['id']}"
    assert (await client.get(url, headers=second)).status_code == 404


async def test_old_demo_accounts_are_deleted(
    client: AsyncClient, account: Account, db: AsyncSession
) -> None:
    headers = await start(client)
    long_ago = datetime.now(UTC) - timedelta(days=2)
    await db.execute(update(User).values(created_at=long_ago))  # also the real account
    await db.commit()
    await start(client)
    assert (await client.get(f"{API}/users/me", headers=headers)).status_code == 401
    assert (await client.get(f"{API}/users/me", headers=account.headers)).status_code == 200
    assert await db.scalar(select(func.count()).select_from(InterviewSession)) == 3


async def test_nobody_can_sign_up_as_a_demo(client: AsyncClient) -> None:
    body = {"email": "me@demo.invalid", "password": "long-enough", "full_name": "Me"}
    assert (await client.post(f"{API}/auth/register", json=body)).status_code == 422


async def test_limits(
    client: AsyncClient, kb: KnowledgeFiles, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "rate_limit_demo", "1/hour")
    monkeypatch.setattr(get_settings(), "demo_max_sessions_per_day", 0)
    headers = await start(client)
    assert (await client.post(f"{API}/auth/demo")).status_code == 429
    assert await db.scalar(select(func.count()).select_from(KnowledgeChunk))
    body = {"type": "technical"}
    response = await client.post(f"{API}/interviews", json=body, headers=headers)
    assert response.status_code == 429
    assert "limit" in response.json()["detail"]
