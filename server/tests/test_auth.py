import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from httpx2 import AsyncClient, Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.config import get_settings
from app.models import PasswordReset, RefreshToken, User
from tests.conftest import PASSWORD, Account, make_account

AUTH = "/api/v1/auth"
Mail = list[tuple[str, str, str]]


async def login(client: AsyncClient, email: str, password: str = PASSWORD) -> Response:
    return await client.post(f"{AUTH}/login", json={"email": email, "password": password})


async def refresh(client: AsyncClient, token: str) -> Response:
    return await client.post(f"{AUTH}/refresh", json={"refresh_token": token})


async def test_register_then_login(client: AsyncClient) -> None:
    await make_account(client, "asha@example.com")

    response = await login(client, "ASHA@Example.com")  # emails ignore case

    assert response.status_code == 200
    token = response.json()["access_token"]
    me = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["email"] == "asha@example.com"


async def test_password_is_stored_as_argon2id(account: Account) -> None:
    assert account.user.password_hash.startswith("$argon2id$")


async def test_register_twice_is_a_conflict(client: AsyncClient, account: Account) -> None:
    body = {"email": "Asha@example.com", "password": PASSWORD, "full_name": "Again"}
    response = await client.post(f"{AUTH}/register", json=body)
    assert response.status_code == 409


@pytest.mark.parametrize(
    "change",
    [
        {"email": "nope"},
        {"password": "short"},
        {"full_name": "  "},
        {"full_name": "a\x00b"},
        {"role": "admin"},
    ],
)
async def test_register_rejects_bad_input(client: AsyncClient, change: dict[str, str]) -> None:
    body = {"email": "a@example.com", "password": PASSWORD, "full_name": "A"} | change
    response = await client.post(f"{AUTH}/register", json=body)
    assert response.status_code == 422


async def test_every_login_failure_looks_the_same(
    client: AsyncClient, db: AsyncSession, account: Account
) -> None:
    await make_account(client, "inactive@example.com")
    await db.execute(
        update(User).where(User.email == "inactive@example.com").values(is_active=False)
    )
    await db.commit()

    failures = [
        await login(client, "asha@example.com", "wrong-password"),
        await login(client, "nobody@example.com"),
        await login(client, "inactive@example.com"),
    ]

    assert {response.status_code for response in failures} == {401}
    assert len({response.text for response in failures}) == 1


async def test_unknown_email_still_checks_a_password(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    checked: list[str] = []

    async def spy(password_hash: str, password: str) -> bool:
        checked.append(password_hash)
        return True  # even a matching dummy password must not log anyone in

    monkeypatch.setattr(security, "verify_password", spy)

    assert (await login(client, "nobody@example.com")).status_code == 401
    assert checked == [security.dummy_hash()]


async def test_refresh_gives_new_tokens(client: AsyncClient, account: Account) -> None:
    response = await refresh(client, account.refresh)

    assert response.status_code == 200
    assert response.json()["refresh_token"] != account.refresh
    assert (await refresh(client, response.json()["refresh_token"])).status_code == 200


async def test_reusing_a_refresh_token_ends_every_session(
    client: AsyncClient, account: Account
) -> None:
    other_device = (await login(client, "asha@example.com")).json()["refresh_token"]
    newest = (await refresh(client, account.refresh)).json()["refresh_token"]

    assert (await refresh(client, account.refresh)).status_code == 401  # the stolen copy

    assert (await refresh(client, newest)).status_code == 401
    assert (await refresh(client, other_device)).status_code == 401


async def test_two_refreshes_at_once_cannot_both_win(
    client: AsyncClient, db: AsyncSession, account: Account
) -> None:
    for _ in range(20):  # one round does not always hit the race
        _, token = await security.issue_tokens(db, account.user.id)
        await db.commit()
        responses = await asyncio.gather(refresh(client, token), refresh(client, token))
        assert sorted(response.status_code for response in responses) == [200, 401]


async def test_logout_revokes_the_refresh_token(client: AsyncClient, account: Account) -> None:
    body = {"refresh_token": account.refresh}
    assert (await client.post(f"{AUTH}/logout", json=body)).status_code == 204
    assert (await refresh(client, account.refresh)).status_code == 401
    # Logging out again, or with nonsense, is not an error.
    response = await client.post(f"{AUTH}/logout", json={"refresh_token": "nonsense"})
    assert response.status_code == 204


async def test_token_types_are_not_interchangeable(client: AsyncClient, account: Account) -> None:
    assert (await refresh(client, account.access)).status_code == 401
    headers = {"Authorization": f"Bearer {account.refresh}"}
    assert (await client.get("/api/v1/users/me", headers=headers)).status_code == 401


def forged(account: Account, **options: str) -> str:
    claims = {
        "sub": str(account.user.id),
        "type": "access",
        "jti": str(uuid4()),
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    if options.get("drop"):
        del claims[options["drop"]]
    if options.get("expired"):
        claims["exp"] = datetime.now(UTC) - timedelta(seconds=1)
    secret = get_settings().jwt_secret.get_secret_value()
    key = {"none": "", "HS256": options.get("key", secret), "HS512": secret * 2}
    algorithm = options.get("algorithm", "HS256")
    return jwt.encode(claims, key[algorithm], algorithm=algorithm)


@pytest.mark.parametrize(
    "options",
    [
        {"algorithm": "none"},
        {"algorithm": "HS512"},
        {"key": "another-secret-another-secret-another"},
        {"expired": "yes"},
        {"drop": "exp"},
        {"drop": "jti"},
        {"drop": "type"},
    ],
)
async def test_bad_tokens_are_rejected(
    client: AsyncClient, account: Account, options: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {forged(account, **options)}"}
    assert (await client.get("/api/v1/users/me", headers=headers)).status_code == 401


async def test_the_forging_helper_makes_valid_tokens(client: AsyncClient, account: Account) -> None:
    """Without this, the test above could pass because the helper is broken."""
    headers = {"Authorization": f"Bearer {forged(account)}"}
    assert (await client.get("/api/v1/users/me", headers=headers)).status_code == 200


async def test_deactivation_works_at_once(
    client: AsyncClient, db: AsyncSession, account: Account
) -> None:
    await db.execute(update(User).values(is_active=False))
    await db.commit()
    assert (await client.get("/api/v1/users/me", headers=account.headers)).status_code == 401
    assert (await refresh(client, account.refresh)).status_code == 401


# --- Forgotten password ---


async def request_link(client: AsyncClient, email: str) -> Response:
    return await client.post(f"{AUTH}/forgot-password", json={"email": email})


async def use_link(client: AsyncClient, token: str, password: str = "brand-new-pass") -> Response:
    body = {"token": token, "new_password": password}
    return await client.post(f"{AUTH}/reset-password", json=body)


def token_in(message: tuple[str, str, str]) -> str:
    return message[2].split("/reset#token=")[1].split()[0]


async def test_reset_password_flow(client: AsyncClient, account: Account, sent_mail: Mail) -> None:
    await request_link(client, "asha@example.com")
    await request_link(client, "asha@example.com")
    first, second = (token_in(message) for message in sent_mail)

    assert (await use_link(client, second)).status_code == 204

    assert (await login(client, "asha@example.com", "brand-new-pass")).status_code == 200
    assert (await login(client, "asha@example.com", PASSWORD)).status_code == 401
    assert (await refresh(client, account.refresh)).status_code == 401  # old sessions are over
    assert (await use_link(client, second)).status_code == 400  # works once
    assert (await use_link(client, first)).status_code == 400  # older links are cancelled


async def test_forgot_password_does_not_reveal_accounts(
    client: AsyncClient, account: Account, sent_mail: Mail
) -> None:
    known = await request_link(client, "asha@example.com")
    unknown = await request_link(client, "nobody@example.com")

    assert (known.status_code, known.text) == (unknown.status_code, unknown.text)
    assert known.status_code == 202
    assert [message[0] for message in sent_mail] == ["asha@example.com"]


async def test_reset_token_is_stored_hashed(
    client: AsyncClient, db: AsyncSession, account: Account, sent_mail: Mail
) -> None:
    await request_link(client, "asha@example.com")
    stored = (await db.scalars(select(PasswordReset))).one()
    assert len(stored.token_hash) == 64
    assert stored.token_hash not in sent_mail[0][2]


async def test_a_failing_mail_server_does_not_change_the_answer(
    client: AsyncClient, account: Account, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*message: str) -> None:
        raise ConnectionRefusedError

    monkeypatch.setattr("app.services.mail._send", broken)
    assert (await request_link(client, "asha@example.com")).status_code == 202


async def test_refresh_tokens_are_single_rows_per_session(
    db: AsyncSession, client: AsyncClient, account: Account
) -> None:
    await refresh(client, account.refresh)
    rows = (await db.scalars(select(RefreshToken))).all()
    assert sorted(row.revoked_at is None for row in rows) == [False, True]
