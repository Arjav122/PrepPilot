"""Files -> Postgres -> Qdrant: only what changed is embedded, and a failure changes nothing."""

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import SessionLocal
from app.models import KnowledgeChunk, Question, QuizItem
from app.services import llm, vectorstore
from app.services.evaluator import PROBLEMS
from app.services.vectorstore import SearchError
from scripts.ingest import (
    KNOWLEDGE,
    chunk_id,
    ingest,
    question_id,
    read_notes,
    read_questions,
    read_quizzes,
)
from tests.conftest import NOTES, QUESTIONS, QUIZZES, KnowledgeFiles, _problem


async def collections() -> set[str]:
    found = (await vectorstore.client().get_collections()).collections
    return {item.name for item in found if item.name.startswith("test_")}


async def test_first_ingest_fills_both_stores(files: KnowledgeFiles, db: AsyncSession) -> None:
    report = await ingest(db, folder=files.folder)

    assert (report.version, report.chunks, report.questions, report.embedded) == (1, 3, 4, 7)
    chunk = await db.get_one(KnowledgeChunk, chunk_id("dbms.md#Indexes"))
    assert chunk.topic == "dbms"
    assert chunk.kb_version == 1
    assert chunk.content.startswith("Databases - Indexes\n\nA b-tree index")

    points = await vectorstore.live_points("kb_questions")
    assert set(points) == set(await db.scalars(select(Question.id)))
    payload = points[question_id("index-cost")].payload
    assert payload is not None
    assert payload["topic"] == "dbms"
    assert payload["role_tags"] == ["backend"]
    assert payload["kb_version"] == 1
    assert await collections() == {"test_kb_chunks_v1", "test_kb_questions_v1"}


async def test_second_ingest_does_nothing(kb: KnowledgeFiles, db: AsyncSession) -> None:
    report = await ingest(db, folder=kb.folder)

    assert (report.version, report.embedded, report.rebuilt) == (1, 0, False)


async def test_only_changed_text_is_embedded(
    kb: KnowledgeFiles, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    embedded: list[str] = []
    original = llm.embed

    async def spy(texts: list[str], **kwargs: Any) -> list[list[float]]:
        embedded.extend(texts)
        return await original(texts, **kwargs)

    monkeypatch.setattr(llm, "embed", spy)
    changed = NOTES["dbms.md"].replace("slows down writes", "costs disk space")
    kb.write({**NOTES, "dbms.md": changed}, QUESTIONS[:3])  # and one question is gone

    report = await ingest(db, folder=kb.folder)

    assert [text.splitlines()[0] for text in embedded] == ["Databases - Indexes"]
    assert (report.version, report.chunks, report.questions) == (2, 3, 3)
    async with SessionLocal() as fresh:
        assert await fresh.get(Question, question_id("deadlock")) is None
        versions = await fresh.scalars(select(KnowledgeChunk.kb_version))
        assert set(versions) == {2}
    assert len(await vectorstore.live_points("kb_questions")) == 3
    assert await collections() == {"test_kb_chunks_v2", "test_kb_questions_v2"}


async def test_changed_filter_value_reaches_the_index(kb: KnowledgeFiles, db: AsyncSession) -> None:
    kb.write(NOTES, [{**QUESTIONS[0], "difficulty": "hard"}, *QUESTIONS[1:]])
    await ingest(db, folder=kb.folder)

    payload = (await vectorstore.live_points("kb_questions"))[question_id("index")].payload
    assert payload is not None
    assert payload["difficulty"] == "hard"


async def test_failed_build_changes_nothing(
    kb: KnowledgeFiles, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(version: int) -> None:
        raise SearchError("Qdrant went away")

    kb.write({"os.md": NOTES["os.md"]}, QUESTIONS)
    with monkeypatch.context() as patch:
        patch.setattr(vectorstore, "switch", broken)
        with pytest.raises(SearchError):
            await ingest(db, folder=kb.folder)
    await db.rollback()

    assert len(list(await db.scalars(select(KnowledgeChunk)))) == 3
    assert len(await vectorstore.live_points("kb_chunks")) == 3
    await db.rollback()

    # The next run skips the number of the half-finished collections and removes them.
    report = await ingest(db, folder=kb.folder)
    assert (report.version, report.chunks) == (3, 1)
    assert await collections() == {"test_kb_chunks_v3", "test_kb_questions_v3"}


async def test_lost_index_is_repaired_by_a_normal_run(kb: KnowledgeFiles, db: AsyncSession) -> None:
    await vectorstore.delete_other_versions(keep=-1)

    report = await ingest(db, folder=kb.folder)

    # A new number, although Qdrant is empty: cached results of version 1 must not come back.
    assert (report.version, report.embedded) == (2, 7)
    assert len(await vectorstore.live_points("kb_chunks")) == 3


async def test_rebuild_uses_postgres_not_the_files(
    kb: KnowledgeFiles, db: AsyncSession, tmp_path: Path
) -> None:
    await vectorstore.delete_other_versions(keep=-1)

    report = await ingest(db, folder=tmp_path / "does-not-exist", rebuild=True)

    assert (report.version, report.chunks, report.questions) == (2, 3, 4)
    assert len(await vectorstore.live_points("kb_questions")) == 4


async def test_other_collections_are_left_alone(kb: KnowledgeFiles, db: AsyncSession) -> None:
    name = "test_kb_chunks_v1_backup"
    qdrant = vectorstore.client()
    await qdrant.create_collection(name, vectors_config={})
    try:
        await ingest(db, rebuild=True)
        assert name in await collections()
    finally:
        await qdrant.delete_collection(name)


async def test_quiz_questions_follow_the_file(kb: KnowledgeFiles, db: AsyncSession) -> None:
    items = {item.stem: item for item in await db.scalars(select(QuizItem))}
    assert len(items) == 5
    assert {item.review_status for item in items.values()} == {"approved"}
    assert items["Question five?"].source_ids == [chunk_id("os.md#Deadlocks")]

    # Nothing is deleted, because finished quizzes show old questions. No new index is needed.
    kb.write(NOTES, QUESTIONS, [{**QUIZZES[0], "explanation": "Better."}, *QUIZZES[2:]])
    report = await ingest(db, folder=kb.folder)
    assert not report.rebuilt
    async with SessionLocal() as fresh:
        items = {item.stem: item for item in await fresh.scalars(select(QuizItem))}
    assert items["Question one?"].explanation == "Better."
    assert items["Question two?"].review_status == "rejected"

    kb.write(NOTES, QUESTIONS)
    await ingest(db, folder=kb.folder)
    async with SessionLocal() as fresh:
        assert set(await fresh.scalars(select(QuizItem.review_status))) == {"approved"}


async def test_a_changed_note_sends_its_generated_questions_back_to_review(
    kb: KnowledgeFiles, db: AsyncSession
) -> None:
    def item(stem: str, source: str, status: str) -> QuizItem:
        return QuizItem(
            topic="os",
            difficulty="easy",
            stem=stem,
            options=["a", "b", "c", "d"],
            correct_index=0,
            explanation="",
            source_ids=[chunk_id(source)],
            origin="generated",
            review_status=status,
            kb_version=1,
        )

    db.add_all(
        [
            item("changed", "dbms.md#Indexes", "approved"),
            item("deleted", "os.md#Deadlocks", "approved"),
            item("same", "dbms.md#Transactions", "approved"),
            item("bad anyway", "dbms.md#Indexes", "rejected"),
        ]
    )
    await db.commit()
    kb.write({"dbms.md": NOTES["dbms.md"].replace("slows down writes", "needs space")}, QUESTIONS)
    await ingest(db, folder=kb.folder)

    async with SessionLocal() as fresh:
        generated = select(QuizItem).where(QuizItem.origin == "generated")
        found = {item.stem: item.review_status for item in await fresh.scalars(generated)}
    assert found == {
        "changed": "pending",
        "deleted": "pending",
        "same": "approved",
        "bad anyway": "rejected",
    }


@pytest.mark.parametrize(
    "change", [{"sources": ["dbms.md#Nothing"]}, {"options": ["a", "a", "b", "c"]}]
)
def test_broken_quiz_question_is_refused(tmp_path: Path, change: dict[str, Any]) -> None:
    file = tmp_path / "quizzes.json"
    file.write_text(json.dumps([{**QUIZZES[0], **change}]), encoding="utf-8")
    with pytest.raises(ValueError, match="one has equal options or an unknown source"):
        read_quizzes(file, ["dbms.md#Indexes"])


def test_long_section_is_refused(tmp_path: Path) -> None:
    (tmp_path / "os.md").write_text("# OS\n\n## Everything\n\n" + "word " * 401, encoding="utf-8")
    with pytest.raises(ValueError, match="Everything is too long"):
        read_notes(tmp_path)


def test_unknown_question_field_is_refused(tmp_path: Path) -> None:
    file = tmp_path / "questions.json"
    file.write_text(json.dumps([{**QUESTIONS[0], "dificulty": "easy"}]), encoding="utf-8")
    with pytest.raises(ValidationError):
        read_questions(file)


@pytest.mark.parametrize(
    "change",
    [
        {},  # no meta at all
        {"edge_cases": ["only one"]},
        {"approaches": _problem("pair", "easy")["meta"]["approaches"][:1]},
        {"time": "O(n)"},  # unknown field
    ],
)
def test_coding_problem_without_its_details_is_refused(
    tmp_path: Path, change: dict[str, Any]
) -> None:
    problem = _problem("pair", "easy")
    meta = {**problem["meta"], **change} if change else {}
    file = tmp_path / "questions.json"
    file.write_text(json.dumps([{**problem, "meta": meta}]), encoding="utf-8")
    with pytest.raises(ValidationError):
        read_questions(file)
    file.write_text(json.dumps([problem]), encoding="utf-8")
    assert read_questions(file)[0]["meta"]["hint"] == "A hint for pair"


def test_real_content_is_consistent() -> None:
    """The files in knowledge/ load, ids are unique, and questions and presets use known topics."""
    chunks = read_notes(KNOWLEDGE / "notes")
    questions = read_questions(KNOWLEDGE / "questions.json")
    quizzes = read_quizzes(KNOWLEDGE / "quizzes.json", [chunk["source"] for chunk in chunks])
    presets = json.loads((KNOWLEDGE / "presets.json").read_text(encoding="utf-8"))

    topics = {chunk["topic"] for chunk in chunks}
    roles = {"all", "sde", "backend", "frontend", "data_analyst", "ml_engineer"}
    assert len({chunk["id"] for chunk in chunks}) == len(chunks)
    assert len({question["id"] for question in questions}) == len(questions)
    assert {question["topic"] for question in questions} <= topics | {PROBLEMS}
    problems = [question for question in questions if question["topic"] == PROBLEMS]
    assert Counter(question["difficulty"] for question in problems) == {
        "easy": 6,
        "medium": 10,
        "hard": 4,
    }
    assert len({quiz["id"] for quiz in quizzes}) == len({quiz["stem"] for quiz in quizzes}) == 100
    assert Counter(quiz["topic"] for quiz in quizzes) == dict.fromkeys(topics, 10)
    assert {role for question in questions for role in question["role_tags"]} <= roles
    for preset in presets:
        assert len(preset["topics"]) == len(preset["difficulties"]) == preset["num_questions"]
        assert set(preset["topics"]) <= topics | {"project", PROBLEMS}
        assert preset["role"] in roles
