"""Test setup: real Postgres and Qdrant, the fake AI provider, an empty database per test."""

import asyncio
import os
import sys
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass

# Set before the app is imported, because settings are read once. Real environment variables win
# over .env, so a developer's OpenAI key is never used by the tests.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://preppilot:preppilot@127.0.0.1:5432/preppilot_test"
)
os.environ.update(
    APP_ENV="test",
    DATABASE_URL=TEST_DATABASE_URL,
    QDRANT_URL=os.environ.get("TEST_QDRANT_URL", "http://127.0.0.1:6333"),
    QDRANT_API_KEY="",
    REDIS_URL="",
    JWT_SECRET="test-secret-test-secret-test-secret",
    LLM_PROVIDER="fake",
    OPENAI_API_KEY="",
    CORS_ORIGINS="http://web.test",
    PUBLIC_APP_URL="http://web.test",
)

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from app import deps
from app.db import Base, SessionLocal, engine
from app.main import create_app
from app.models import User
from app.services import cache, vectorstore

if sys.platform == "win32":
    # psycopg's async mode does not support the default Windows event loop.
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

PASSWORD = "correct-horse-1"


@pytest.fixture(scope="session", autouse=True)
def database() -> None:
    """Create the test database and build its tables with the real migrations."""
    url = make_url(TEST_DATABASE_URL)
    assert url.database and url.database.endswith("_test"), "refusing to empty a non-test database"
    admin_url = url.set(drivername="postgresql", database="postgres")
    with psycopg.connect(admin_url.render_as_string(hide_password=False), autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'.encode())
        conn.execute(f'CREATE DATABASE "{url.database}"'.encode())
    command.upgrade(Config("alembic.ini"), "head")
    vectorstore.client()  # the app does this at startup


@pytest.fixture(autouse=True)
async def clean_state(database: None) -> AsyncIterator[None]:
    """Real commits, then empty tables: this also lets tests use several connections at once."""
    tables = ", ".join(f'"{name}"' for name in Base.metadata.tables)
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {tables} CASCADE"))
    await deps.memory_limiter().storage.reset()
    cache.clear_memory()
    yield


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """HTTP client that calls the app in-process, without a network port."""
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest.fixture
async def db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


@dataclass
class Account:
    user: User
    access: str
    refresh: str

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.access}"}


async def make_account(client: AsyncClient, email: str, role: str = "user") -> Account:
    body = {"email": email, "password": PASSWORD, "full_name": "Test Person"}
    response = await client.post("/api/v1/auth/register", json=body)
    assert response.status_code == 201, response.text
    tokens = response.json()
    async with SessionLocal() as session:
        user = (await session.scalars(select(User).where(User.email == email))).one()
        user.role = role
        await session.commit()
    return Account(user, tokens["access_token"], tokens["refresh_token"])


@pytest.fixture
async def account(client: AsyncClient) -> Account:
    return await make_account(client, "asha@example.com")


@pytest.fixture
def sent_mail(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[tuple[str, str, str]]]:
    """Collects emails (to, subject, body) instead of sending them."""
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr("app.services.mail._send", lambda *message: sent.append(message))
    yield sent
