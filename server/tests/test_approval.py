"""New accounts wait for an admin before they can use the AI, which costs money per call."""

import pytest
from httpx2 import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import User
from tests.conftest import PASSWORD, Account, KnowledgeFiles, make_account
from tests.documents import JOB

API = "/api/v1"
WAITING = "Your account is waiting for approval"


async def sign_up(client: AsyncClient, email: str) -> dict[str, str]:
    body = {"email": email, "password": PASSWORD, "full_name": "New Person"}
    response = await client.post(f"{API}/auth/register", json=body)
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def test_a_new_account_waits_until_an_admin_approves_it(
    client: AsyncClient, db: AsyncSession, kb: KnowledgeFiles
) -> None:
    headers = await sign_up(client, "new@example.com")
    me = (await client.get(f"{API}/users/me", headers=headers)).json()
    assert me["can_use_ai"] is False

    # Looking around works, the AI does not.
    assert (await client.get(f"{API}/questions", headers=headers)).status_code == 200
    assert (await client.get(f"{API}/dashboard", headers=headers)).status_code == 200
    response = await client.post(f"{API}/jobs", json={"raw_text": JOB}, headers=headers)
    assert response.status_code == 403
    assert response.json()["detail"].startswith(WAITING)
    interview = {"type": "hr", "role": "sde", "difficulty": "easy", "num_questions": 3}
    assert (
        await client.post(f"{API}/interviews", json=interview, headers=headers)
    ).status_code == 403

    admin = await make_account(client, "admin@example.com", role="admin")
    waiting = (await client.get(f"{API}/admin/users", headers=admin.headers)).json()
    assert [item["email"] for item in waiting["items"]] == ["new@example.com"]
    user_id = waiting["items"][0]["id"]
    body = {"is_approved": True}
    approved = await client.patch(f"{API}/admin/users/{user_id}", json=body, headers=admin.headers)
    assert approved.json()["is_approved"] is True

    # It takes effect with the next request, without logging in again.
    assert (await client.get(f"{API}/users/me", headers=headers)).json()["can_use_ai"] is True
    assert (
        await client.post(f"{API}/jobs", json={"raw_text": JOB}, headers=headers)
    ).status_code == 201
    listed = (await client.get(f"{API}/admin/users?status=approved", headers=admin.headers)).json()
    assert "new@example.com" in [item["email"] for item in listed["items"]]

    # And it can be taken away again.
    body = {"is_approved": False}
    await client.patch(f"{API}/admin/users/{user_id}", json=body, headers=admin.headers)
    assert (
        await client.post(f"{API}/jobs", json={"raw_text": JOB}, headers=headers)
    ).status_code == 403


async def test_admins_need_no_approval(client: AsyncClient, db: AsyncSession) -> None:
    await sign_up(client, "boss@example.com")
    user = (await db.scalars(select(User).where(User.email == "boss@example.com"))).one()
    user.role = "admin"
    await db.commit()
    assert user.can_use_ai


async def test_a_demo_cannot_use_the_ai_or_be_approved(
    client: AsyncClient, account: Account
) -> None:
    demo = (await client.post(f"{API}/auth/demo")).json()
    headers = {"Authorization": f"Bearer {demo['access_token']}"}
    me = (await client.get(f"{API}/users/me", headers=headers)).json()
    assert (me["is_demo"], me["can_use_ai"]) == (True, False)
    response = await client.post(f"{API}/jobs", json={"raw_text": JOB}, headers=headers)
    assert response.status_code == 403
    assert "demo" in response.json()["detail"]

    admin = await make_account(client, "admin@example.com", role="admin")
    waiting = (await client.get(f"{API}/admin/users", headers=admin.headers)).json()
    assert me["email"] not in [item["email"] for item in waiting["items"]]
    url = f"{API}/admin/users/{me['id']}"
    body = {"is_approved": True}
    assert (await client.patch(url, json=body, headers=admin.headers)).status_code == 404


async def test_approval_can_be_switched_off(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """For local development and the browser tests in CI."""
    monkeypatch.setattr(get_settings(), "new_users_need_approval", False)
    headers = await sign_up(client, "free@example.com")
    assert (await client.get(f"{API}/users/me", headers=headers)).json()["can_use_ai"] is True


async def test_a_waiting_account_gets_no_new_quiz_questions_written(
    client: AsyncClient, kb: KnowledgeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import quizzes

    called = []

    async def write_items(*args: object) -> list[object]:
        called.append(args)
        return []

    monkeypatch.setattr(quizzes, "write_items", write_items)
    headers = await sign_up(client, "quiz@example.com")
    body = {"topic": "os", "difficulty": "hard", "count": 15, "mode": "practice"}
    await client.post(f"{API}/quizzes", json=body, headers=headers)
    assert called == []
