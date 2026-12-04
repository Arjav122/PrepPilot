"""The question bank: filters, order, search, revealing an answer, bookmarks."""

from datetime import UTC, datetime
from typing import Any

import pytest
from httpx2 import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import Bookmark, TopicMastery
from scripts.ingest import ingest, question_id
from tests.conftest import NOTES, QUESTIONS, Account, KnowledgeFiles, make_account

URL = "/api/v1/questions"


async def texts(client: AsyncClient, account: Account, **filters: Any) -> list[str]:
    response = await client.get(URL, params=filters, headers=account.headers)
    assert response.status_code == 200, response.text
    return [item["text"] for item in response.json()["items"]]


async def mark(client: AsyncClient, account: Account, key: str, **body: Any) -> None:
    url = f"{URL}/{question_id(key)}/bookmark"
    response = await client.put(url, json=body, headers=account.headers)
    assert response.status_code == 200, response.text


async def test_filters(client: AsyncClient, account: Account, kb: KnowledgeFiles) -> None:
    assert len(await texts(client, account)) == 4
    assert await texts(client, account, topic="os") == ["What is a deadlock?"]
    assert await texts(client, account, difficulty="easy") == ["What is a database index?"]
    assert await texts(client, account, importance="low") == []
    assert set(await texts(client, account, role="backend")) == {
        "What is a database index?",  # for all roles
        "What does a database index cost?",
        "What is a deadlock?",
    }
    response = await client.get(URL, params={"topic": "project"}, headers=account.headers)
    assert response.status_code == 422


async def test_important_and_weak_topics_come_first(
    client: AsyncClient, account: Account, files: KnowledgeFiles, db: AsyncSession
) -> None:
    files.write(NOTES, [{**QUESTIONS[0], "importance": "low"}, *QUESTIONS[1:]])
    await ingest(db, folder=files.folder)
    db.add_all(
        TopicMastery(user_id=account.user.id, topic=topic, score=score, due_at=datetime.now(UTC))
        for topic, score in (("dbms", 80), ("os", 20))
    )
    await db.commit()

    found = await texts(client, account)
    assert found[0] == "What is a deadlock?"
    assert found[-1] == "What is a database index?"


async def test_pages(client: AsyncClient, account: Account, kb: KnowledgeFiles) -> None:
    pages = [await texts(client, account, limit=3, offset=offset) for offset in (0, 3)]
    assert [len(page) for page in pages] == [3, 1]
    assert len({*pages[0], *pages[1]}) == 4


async def test_search(client: AsyncClient, account: Account, kb: KnowledgeFiles) -> None:
    assert (await texts(client, account, q="deadlock"))[0] == "What is a deadlock?"
    assert "What is a deadlock?" not in await texts(client, account, q="deadlock", topic="dbms")
    assert await texts(client, account, q="deadlock", status="done") == []
    await mark(client, account, "deadlock", status="done")
    assert await texts(client, account, q="deadlock", status="done") == ["What is a deadlock?"]
    assert len(await texts(client, account, q="  ")) == 4  # only spaces is no search


async def test_search_is_limited(
    client: AsyncClient, account: Account, kb: KnowledgeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "rate_limit_search", "1/minute")
    await texts(client, account, q="index")
    response = await client.get(URL, params={"q": "index"}, headers=account.headers)
    assert response.status_code == 429
    assert len(await texts(client, account)) == 4  # browsing costs nothing


async def test_the_answer_is_shown_on_request(
    client: AsyncClient, account: Account, kb: KnowledgeFiles
) -> None:
    listed = (await client.get(URL, headers=account.headers)).json()["items"]
    assert all("model_answer" not in item for item in listed)

    await mark(client, account, "index", status="to_revise", note="  B+ tree  ")
    response = await client.get(f"{URL}/{question_id('index')}", headers=account.headers)
    body = response.json()
    assert body["model_answer"] == "An answer."
    assert body["key_points"] == ["point about index"]
    assert body["sources"][0]["number"] == 1
    assert body["bookmark"] == {"status": "to_revise", "note": "B+ tree"}

    unknown = await client.get(f"{URL}/{question_id('nothing')}", headers=account.headers)
    assert unknown.status_code == 404


async def test_bookmarks(
    client: AsyncClient, account: Account, kb: KnowledgeFiles, db: AsyncSession
) -> None:
    other = await make_account(client, "other@example.com")
    await mark(client, account, "index", status="to_revise", note="look at B+ trees")
    await mark(client, account, "index", status="done")  # replaces status and note
    await mark(client, account, "deadlock", status="to_revise")
    await mark(client, other, "window", status="to_revise")

    assert await texts(client, account, status="to_revise") == ["What is a deadlock?"]
    assert await texts(client, account, status="done") == ["What is a database index?"]
    assert await texts(client, other, status="to_revise") == ["What is a window function?"]
    assert await db.scalar(select(func.count()).select_from(Bookmark)) == 3

    url = f"{URL}/{question_id('index')}/bookmark"
    for _ in range(2):  # removing it twice does no harm
        assert (await client.delete(url, headers=account.headers)).status_code == 204
    assert await texts(client, account, status="done") == []

    bad = await client.put(url, json={"status": "later"}, headers=account.headers)
    assert bad.status_code == 422
    unknown = await client.put(
        f"{URL}/{question_id('nothing')}/bookmark",
        json={"status": "done"},
        headers=account.headers,
    )
    assert unknown.status_code == 404
