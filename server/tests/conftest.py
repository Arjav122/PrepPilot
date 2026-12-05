"""Test setup: real Postgres and Qdrant, the fake AI provider, an empty database per test."""

import asyncio
import json
import os
import sys
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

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
    QDRANT_PREFIX="test_",
    RERANKER="none",
    HF_HUB_DISABLE_SYMLINKS_WARNING="1",  # only about disk space, on Windows
    REDIS_URL="",
    JWT_SECRET="test-secret-test-secret-test-secret",
    LLM_PROVIDER="fake",
    OPENAI_API_KEY="",
    CORS_ORIGINS="http://web.test",
    PUBLIC_APP_URL="http://web.test",
)

import httpx2
import psycopg
import pytest
from alembic import command
from alembic.config import Config
from httpx2 import ASGITransport, AsyncClient
from openai import AsyncOpenAI
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from app import deps
from app.config import get_settings
from app.db import Base, SessionLocal, engine
from app.main import create_app
from app.models import User
from app.services import cache, interviewer, llm, vectorstore
from scripts.ingest import ingest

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


@pytest.fixture(scope="session", autouse=True)
async def checkpoints(database: None) -> AsyncIterator[None]:
    yield
    await interviewer.checkpoint_pool().close()


@pytest.fixture(autouse=True)
async def clean_state(database: None) -> AsyncIterator[None]:
    """Real commits, then empty tables: this also lets tests use several connections at once."""
    saved = ("checkpoints", "checkpoint_blobs", "checkpoint_writes")  # LangGraph's own tables
    tables = ", ".join(f'"{name}"' for name in [*Base.metadata.tables, *saved])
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
        user.is_approved = True  # test_approval.py checks accounts that wait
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


Handler = Callable[[httpx2.Request], httpx2.Response]
Install = Callable[[Handler], list[httpx2.Request]]


@pytest.fixture
def openai(monkeypatch: pytest.MonkeyPatch) -> Install:
    """Switch to the OpenAI provider, answered by `handler`. Returns the requests it gets."""

    def install(handler: Handler) -> list[httpx2.Request]:
        requests: list[httpx2.Request] = []

        def record(request: httpx2.Request) -> httpx2.Response:
            requests.append(request)
            return handler(request)

        http = httpx2.AsyncClient(transport=httpx2.MockTransport(record))
        sdk = AsyncOpenAI(api_key="test", max_retries=3, http_client=http)
        monkeypatch.setattr(llm, "openai_client", lambda: sdk)
        monkeypatch.setattr(get_settings(), "llm_provider", "openai")
        return requests

    return install


# --- A small knowledge base with known answers ---

NOTES = {
    "dbms.md": """# Databases

## Indexes

A b-tree index finds rows without reading the whole table, but slows down writes.

## Transactions

A transaction is atomic: all changes happen or none of them.
""",
    "os.md": """# Operating systems

## Deadlocks

Threads wait for each other forever. Lock ordering prevents a deadlock.
""",
}


def _question(key: str, topic: str, difficulty: str, roles: list[str], text: str) -> dict[str, Any]:
    return {
        "key": key,
        "topic": topic,
        "difficulty": difficulty,
        "role_tags": roles,
        "importance": "high",
        "text": text,
        "key_points": [f"point about {key}"],
        "model_answer": "An answer.",
    }


def _problem(key: str, difficulty: str) -> dict[str, Any]:
    """A coding problem, which needs `meta`."""
    meta = {
        "approaches": [
            {"name": "All pairs", "idea": "Try each pair.", "time": "O(n²)", "space": "O(1)"},
            {
                "name": "Hash set",
                "idea": "Remember what was seen.",
                "time": "O(n)",
                "space": "O(n)",
            },
        ],
        "edge_cases": ["an empty list", "a single number"],
        "hint": f"A hint for {key}",
        "optimisation": f"Can you solve {key} in one pass?",
    }
    return {**_question(key, "dsa_problems", difficulty, ["all"], f"Solve {key}."), "meta": meta}


QUESTIONS = [
    _question("index", "dbms", "easy", ["all"], "What is a database index?"),
    _question("index-cost", "dbms", "medium", ["backend"], "What does a database index cost?"),
    _question("window", "dbms", "medium", ["data_analyst"], "What is a window function?"),
    _question("deadlock", "os", "medium", ["all"], "What is a deadlock?"),
]


def _quiz(key: str, topic: str, difficulty: str, source: str) -> dict[str, Any]:
    return {
        "key": key,
        "topic": topic,
        "difficulty": difficulty,
        "question": f"Question {key}?",
        "options": [f"Right {key}", "Wrong a", "Wrong b", "Wrong c"],
        "explanation": f"Because of {key}.",
        "sources": [source],
    }


QUIZZES = [
    _quiz("one", "dbms", "easy", "dbms.md#Indexes"),
    _quiz("two", "dbms", "easy", "dbms.md#Indexes"),
    _quiz("three", "dbms", "medium", "dbms.md#Indexes"),
    _quiz("four", "dbms", "hard", "dbms.md#Indexes"),
    _quiz("five", "os", "medium", "os.md#Deadlocks"),
]


@dataclass
class KnowledgeFiles:
    folder: Path

    def write(
        self,
        notes: dict[str, str],
        questions: list[dict[str, Any]],
        quizzes: list[dict[str, Any]] | None = None,
    ) -> None:
        """Without `quizzes`: those of QUIZZES that fit the notes."""
        (self.folder / "notes").mkdir(exist_ok=True)
        for old in (self.folder / "notes").iterdir():
            old.unlink()
        for name, content in notes.items():
            (self.folder / "notes" / name).write_text(content, encoding="utf-8")
        if quizzes is None:
            quizzes = [quiz for quiz in QUIZZES if f"{quiz['topic']}.md" in notes]
        for name, entries in (("questions", questions), ("quizzes", quizzes)):
            (self.folder / f"{name}.json").write_text(json.dumps(entries), encoding="utf-8")


@pytest.fixture
async def files(tmp_path: Path) -> AsyncIterator[KnowledgeFiles]:
    """The small knowledge base on disk, and an empty Qdrant (only collections named test_...)."""
    await vectorstore.delete_other_versions(keep=-1)
    knowledge = KnowledgeFiles(tmp_path)
    knowledge.write(NOTES, QUESTIONS)
    yield knowledge
    await vectorstore.delete_other_versions(keep=-1)


@pytest.fixture
async def kb(files: KnowledgeFiles, db: AsyncSession) -> KnowledgeFiles:
    """The small knowledge base, already ingested."""
    await ingest(db, folder=files.folder)
    return files
