"""Hybrid search on the small knowledge base in conftest, where the right answers are known."""

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import InterviewSession, Turn, UsageLog
from app.services import llm, retriever, vectorstore
from app.services.retriever import (
    Stages,
    mmr,
    recent_source_ids,
    search_chunks,
    search_questions,
)
from app.services.vectorstore import Hit, SearchError
from scripts.ingest import KNOWLEDGE, ingest, question_id, read_notes, read_questions
from tests.conftest import NOTES, QUESTIONS, Account, KnowledgeFiles


async def names(db: AsyncSession, query: str, **options: object) -> list[str]:
    return [q.text for q in await search_questions(db, query, **options)]  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "stages", [Stages(bm25=False), Stages(dense=False), Stages(mmr=False), Stages()]
)
async def test_best_match_comes_first(kb: KnowledgeFiles, db: AsyncSession, stages: Stages) -> None:
    chunks = await search_chunks(db, "how to prevent a deadlock with lock ordering", stages=stages)
    assert chunks[0].source == "os.md#Deadlocks"


async def test_filters(kb: KnowledgeFiles, db: AsyncSession) -> None:
    query = "what is a database index"
    chunks = await search_chunks(db, query, topic="os")
    assert [chunk.source for chunk in chunks] == ["os.md#Deadlocks"]
    assert await names(db, query, difficulty="easy") == ["What is a database index?"]
    # A role also gets the questions for everyone, but not those of other roles.
    assert set(await names(db, query, role="backend", topic="dbms")) == {
        "What is a database index?",
        "What does a database index cost?",
    }


async def test_excluded_questions_do_not_come_back(kb: KnowledgeFiles, db: AsyncSession) -> None:
    query = "what is a database index"
    assert (await names(db, query))[0] == "What is a database index?"
    after = await names(db, query, exclude={question_id("index")})
    assert after[0] == "What does a database index cost?"
    assert "What is a database index?" not in after


async def test_k_limits_the_result(kb: KnowledgeFiles, db: AsyncSession) -> None:
    assert len(await search_questions(db, "database", k=2)) == 2


async def test_reranker_decides_the_order(
    kb: KnowledgeFiles, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    def prefer_deadlock(query: str, documents: list[str]) -> list[float]:
        return [9.0 if "deadlock" in document else -9.0 for document in documents]

    monkeypatch.setattr(get_settings(), "reranker", "local")
    monkeypatch.setattr(retriever, "_rerank", prefer_deadlock)

    chunks = await search_chunks(db, "b-tree index on a table")
    assert chunks[0].source == "os.md#Deadlocks"
    assert (await names(db, "database index"))[0] == "What is a deadlock?"


async def test_repeated_search_is_cached(
    kb: KnowledgeFiles, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = await search_chunks(db, "deadlock")

    async def unreachable(*args: object, **kwargs: object) -> list[Hit]:
        raise AssertionError("the search should have come from the cache")

    monkeypatch.setattr(vectorstore, "search", unreachable)
    assert [c.id for c in await search_chunks(db, "deadlock")] == [c.id for c in first]
    with pytest.raises(AssertionError):
        await search_chunks(db, "deadlock", topic="os")  # other filters, other key


async def test_new_kb_version_makes_the_cache_useless(kb: KnowledgeFiles, db: AsyncSession) -> None:
    assert (await search_chunks(db, "deadlock"))[0].source == "os.md#Deadlocks"
    note = "# Networks\n\n## Deadlock deadlock\n\nDeadlock.\n"
    kb.write({**NOTES, "cn.md": note}, QUESTIONS)
    await ingest(db, folder=kb.folder)

    found = await search_chunks(db, "deadlock")
    assert "cn.md#Deadlock deadlock" in [chunk.source for chunk in found]


async def test_empty_knowledge_base(files: KnowledgeFiles, db: AsyncSession) -> None:
    with pytest.raises(SearchError, match="empty"):
        await search_chunks(db, "deadlock")


async def test_missing_index_is_reported(kb: KnowledgeFiles, db: AsyncSession) -> None:
    await vectorstore.delete_other_versions(keep=-1)
    with pytest.raises(SearchError, match="unavailable"):
        await search_chunks(db, "deadlock")


async def test_changed_embedding_model_is_noticed(
    kb: KnowledgeFiles, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Otherwise switching LLM_PROVIDER would silently compare vectors of two models."""
    monkeypatch.setattr(llm, "embed_model", lambda: "another-model")
    with pytest.raises(SearchError, match=r"ingest\.py"):
        await search_chunks(db, "deadlock")

    report = await ingest(db, folder=kb.folder)
    assert report.embedded == 7
    assert (await search_chunks(db, "deadlock"))[0].source == "os.md#Deadlocks"


async def test_search_is_logged_for_the_user(
    kb: KnowledgeFiles, db: AsyncSession, account: Account
) -> None:
    await search_chunks(db, "deadlock", user_id=account.user.id)
    log = (await db.scalars(select(UsageLog).where(UsageLog.feature == "retrieval"))).one()
    assert log.user_id == account.user.id


async def test_recent_source_ids(db: AsyncSession, account: Account) -> None:
    new, old = uuid4(), uuid4()
    for source, age in ((new, 1), (old, 8)):
        session = InterviewSession(
            user_id=account.user.id,
            type="technical",
            role="sde",
            difficulty="easy",
            num_questions=1,
            created_at=datetime.now(UTC) - timedelta(days=age),
        )
        db.add(session)
        await db.flush()
        db.add(Turn(session_id=session.id, index=0, topic="os", question="?", source_ids=[source]))
    await db.commit()

    assert await recent_source_ids(db, account.user.id) == {new}
    assert await recent_source_ids(db, uuid4()) == set()


# --- MMR ---


def _hit(number: int, dense: list[float]) -> Hit:
    return Hit(UUID(int=number), 0, dense, "fake")


def test_mmr_prefers_variety_over_a_near_copy() -> None:
    # 2 is as good as a copy of 1. For the second place, 3 scores 0.7 * 0.6 - 0 = 0.42 and
    # 2 only 0.7 * 0.9 - 0.3 * 1 = 0.33.
    vectors = [[1.0, 0.0], [1.0, 0.0], [0.0, 1.0], [0.6, 0.8]]
    scores = [1.0, 0.9, 0.6, 0.0]
    ranked = [(_hit(i + 1, vectors[i]), scores[i]) for i in range(4)]
    assert [id_.int for id_ in mmr(ranked, 2)] == [1, 3]
    assert [id_.int for id_ in mmr(ranked, 3)] == [1, 3, 2]
    assert [id_.int for id_ in mmr(ranked, 2, weight=1)] == [1, 2]  # only relevance


def test_mmr_does_not_depend_on_the_score_range() -> None:
    """Cross-encoder scores can be negative and large, RRF scores are tiny."""
    vectors = [[1.0, 0.0], [1.0, 0.0], [0.0, 1.0], [0.6, 0.8]]
    scores = [1.0, 0.9, 0.6, 0.0]
    small = [(_hit(i, v), s / 100) for i, (v, s) in enumerate(zip(vectors, scores, strict=True))]
    large = [
        (_hit(i, v), s * 20 - 11) for i, (v, s) in enumerate(zip(vectors, scores, strict=True))
    ]
    assert mmr(small, 4) == mmr(large, 4)


def test_mmr_with_nothing_or_equal_scores() -> None:
    assert mmr([], 5) == []
    equal = [(_hit(1, [1, 0]), 0.5), (_hit(2, [0, 1]), 0.5)]
    assert len(mmr(equal, 5)) == 2


def test_evaluation_set_matches_the_content() -> None:
    """A renamed heading or key would otherwise count as a wrong search result."""
    file = KNOWLEDGE.parent.parent / "eval" / "retrieval_set.json"
    entries = json.loads(file.read_text(encoding="utf-8"))
    sources = {chunk["source"] for chunk in read_notes(KNOWLEDGE / "notes")}
    questions = {question["id"] for question in read_questions(KNOWLEDGE / "questions.json")}

    assert len({entry["query"] for entry in entries}) == 50
    for entry in entries:
        assert entry["chunks"]
        assert set(entry["chunks"]) <= sources
        assert {question_id(key) for key in entry["questions"]} <= questions
