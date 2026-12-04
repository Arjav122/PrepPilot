"""Load the knowledge base into Postgres and build the Qdrant index from it.

    python -m scripts.ingest             read the files, then index if anything changed
    python -m scripts.ingest --rebuild   ignore the files and recreate Qdrant from Postgres

Running it twice does no harm: unchanged text is not embedded again.
"""

import argparse
import asyncio
import hashlib
import json
import sys
from collections.abc import Collection
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal, Self
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import SessionLocal, engine
from app.models import KnowledgeChunk, Question, QuizItem
from app.services import llm, vectorstore
from app.services.evaluator import PROBLEMS
from app.services.retriever import question_text
from app.services.vectorstore import KINDS, Kind, Point

KNOWLEDGE = Path(__file__).parent.parent / "knowledge"
MAX_SECTION_WORDS = 400  # about 500 tokens; longer passages make vague vectors
INGEST_LOCK = 20_261_204  # any fixed number: two ingests must not run at the same time


class Approach(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    idea: str
    time: str
    space: str


class ProblemMeta(BaseModel):
    """What the interviewer knows about a coding problem."""

    model_config = ConfigDict(extra="forbid")

    approaches: list[Approach] = Field(min_length=2)  # from the simplest to the best
    edge_cases: list[str] = Field(min_length=2)
    hint: str
    optimisation: str  # asked if the candidate stops before the best approach


class QuestionEntry(BaseModel):
    """One entry of questions.json. The key is permanent, because the id is derived from it."""

    model_config = ConfigDict(extra="forbid")

    key: str
    topic: str
    difficulty: Literal["easy", "medium", "hard"]
    role_tags: list[str]
    importance: Literal["high", "medium", "low"]
    text: str
    key_points: list[str]
    model_answer: str
    meta: dict[str, Any] = {}

    @model_validator(mode="after")
    def _meta_fits(self) -> Self:
        if self.topic == PROBLEMS:
            ProblemMeta.model_validate(self.meta)
        return self


class QuizEntry(BaseModel):
    """One entry of quizzes.json. The first option is the correct one; every quiz shuffles them."""

    model_config = ConfigDict(extra="forbid")

    key: str
    topic: str
    difficulty: Literal["easy", "medium", "hard"]
    question: str
    options: list[str] = Field(min_length=4, max_length=4)
    explanation: str
    sources: list[str] = Field(min_length=1)  # "dbms.md#Indexes"


@dataclass(frozen=True)
class Report:
    version: int
    chunks: int
    questions: int
    quiz_questions: int  # usable ones, not part of the search index
    embedded: int  # texts sent to the embedding model
    rebuilt: bool  # False if the index was already up to date


# --- Files ---


def chunk_id(source: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"preppilot:chunk:{source}")


def question_id(key: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"preppilot:question:{key}")


def read_notes(folder: Path) -> list[dict[str, Any]]:
    """One chunk per `##` section. The title goes in too, so each chunk makes sense alone."""
    chunks = []
    for file in sorted(folder.glob("*.md")):
        title, *sections = file.read_text(encoding="utf-8").split("\n## ")
        title = title.strip().removeprefix("# ")
        for section in sections:
            heading, _, body = section.partition("\n")
            source = f"{file.name}#{heading.strip()}"
            if len(body.split()) > MAX_SECTION_WORDS:
                raise ValueError(f"{source} is too long, split it into two sections")
            content = f"{title} - {heading.strip()}\n\n{body.strip()}"
            chunks.append(
                {
                    "id": chunk_id(source),
                    "topic": file.stem,
                    "source": source,
                    "content": content,
                    "content_hash": _hash(content),
                }
            )
    return chunks


def read_questions(file: Path) -> list[dict[str, Any]]:
    entries = TypeAdapter(list[QuestionEntry]).validate_json(file.read_bytes())
    rows = []
    for entry in entries:
        values = entry.model_dump(exclude={"key"})
        content_hash = _hash(json.dumps(values, sort_keys=True))
        rows.append({"id": question_id(entry.key), **values, "content_hash": content_hash})
    return rows


def read_quizzes(file: Path, sources: Collection[str]) -> list[dict[str, Any]]:
    rows = []
    for entry in TypeAdapter(list[QuizEntry]).validate_json(file.read_bytes()):
        if len(set(entry.options)) != 4 or not set(entry.sources) <= set(sources):
            raise ValueError(f"{entry.key} has equal options or an unknown source")
        rows.append(
            {
                "id": uuid5(NAMESPACE_URL, f"preppilot:quiz:{entry.key}"),
                "topic": entry.topic,
                "difficulty": entry.difficulty,
                "stem": entry.question,
                "options": entry.options,
                "correct_index": 0,
                "explanation": entry.explanation,
                "source_ids": [chunk_id(source) for source in entry.sources],
            }
        )
    return rows


def _hash(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()


# --- Ingest ---


async def ingest(db: AsyncSession, *, folder: Path = KNOWLEDGE, rebuild: bool = False) -> Report:
    """Postgres and Qdrant change together: if building the index fails, Postgres rolls back."""
    await db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": INGEST_LOCK})
    old_version = await db.scalar(select(func.max(KnowledgeChunk.kb_version))) or 0
    if not rebuild:
        chunks = read_notes(folder / "notes")
        changed = await _sync(
            db, KnowledgeChunk, [{**c, "kb_version": old_version} for c in chunks]
        )
        await _sync(db, Question, read_questions(folder / "questions.json"))
        quizzes = read_quizzes(folder / "quizzes.json", [chunk["source"] for chunk in chunks])
        await _sync_quizzes(db, quizzes, old_version)
        await db.execute(
            update(QuizItem)
            .where(QuizItem.origin == "generated", QuizItem.review_status == "approved")
            .where(QuizItem.source_ids.overlap(list(changed)))
            .values(review_status="pending")  # the note it was checked against is different now
        )

    documents = await _documents(db)
    live = {kind: {} if rebuild else await vectorstore.live_points(kind) for kind in KINDS}
    usable = select(func.count()).where(QuizItem.review_status == "approved")
    report = Report(
        version=old_version,
        chunks=len(documents["kb_chunks"]),
        questions=len(documents["kb_questions"]),
        quiz_questions=await db.scalar(usable) or 0,
        embedded=0,
        rebuilt=False,
    )
    if not rebuild and all(_fingerprints(documents[k]) == _fingerprints(live[k]) for k in KINDS):
        await db.commit()
        return report

    version = max(old_version, await vectorstore.newest_version()) + 1
    embedded = 0
    for kind in KINDS:
        known = _fingerprints(live[kind])
        wanted = _fingerprints(documents[kind])
        new = [id_ for id_ in wanted if known.get(id_) != wanted[id_]]
        vectors = {id_: vectorstore.dense_vector(record) for id_, record in live[kind].items()}
        fresh = await llm.embed([documents[kind][id_].text for id_ in new], feature="ingest")
        vectors |= dict(zip(new, fresh, strict=True))
        embedded += len(new)
        points = [
            Point(id_, document.text, vectors[id_], {**document.payload, "kb_version": version})
            for id_, document in documents[kind].items()
        ]
        await vectorstore.build(kind, version, points)

    await vectorstore.switch(version)
    await db.execute(update(KnowledgeChunk).values(kb_version=version))
    await db.commit()
    await vectorstore.delete_other_versions(version)
    return replace(report, version=version, embedded=embedded, rebuilt=True)


async def _sync[T: (KnowledgeChunk, Question)](
    db: AsyncSession, model: type[T], rows: list[dict[str, Any]]
) -> set[UUID]:
    """Make the table equal to the files. Returns the rows that were changed or deleted."""
    changed = set()
    existing = {row.id: row for row in await db.scalars(select(model))}
    for values in rows:
        row = existing.pop(values["id"], None)
        if row is None:
            db.add(model(**values))
        elif row.content_hash != values["content_hash"]:
            for name, value in values.items():
                setattr(row, name, value)
            changed.add(row.id)
    for row in existing.values():
        await db.delete(row)
    await db.flush()
    return changed | set(existing)


async def _sync_quizzes(db: AsyncSession, rows: list[dict[str, Any]], version: int) -> None:
    """Like `_sync`, but nothing is deleted, because finished quizzes still show old questions."""
    query = select(QuizItem).where(QuizItem.origin == "curated")
    existing = {item.id: item for item in await db.scalars(query)}
    for values in rows:
        item = existing.pop(values["id"], None)
        if item is None:
            item = QuizItem(origin="curated", review_status="approved", kb_version=version)
            db.add(item)
        for name, value in values.items():
            setattr(item, name, value)
        item.review_status = "approved"
    for item in existing.values():
        item.review_status = "rejected"
    await db.flush()


@dataclass(frozen=True)
class Document:
    text: str
    payload: dict[str, Any]


async def _documents(db: AsyncSession) -> dict[Kind, dict[UUID, Document]]:
    """What the index should contain, according to Postgres."""
    model = llm.embed_model()
    chunks = {
        chunk.id: Document(
            chunk.content,
            {
                "topic": chunk.topic,
                "source": chunk.source,
                "content_hash": chunk.content_hash,
                "embed_model": model,
            },
        )
        for chunk in await db.scalars(select(KnowledgeChunk).order_by(KnowledgeChunk.source))
    }
    questions = {
        question.id: Document(
            question_text(question),
            {
                "topic": question.topic,
                "difficulty": question.difficulty,
                "role_tags": question.role_tags,
                "importance": question.importance,
                "content_hash": question.content_hash,
                "embed_model": model,
            },
        )
        for question in await db.scalars(select(Question).order_by(Question.id))
    }
    return {"kb_chunks": chunks, "kb_questions": questions}


def _fingerprints(items: Any) -> dict[UUID, tuple[str, str]]:
    """Same id, text and embedding model = nothing to do for this item."""
    return {
        id_: (item.payload["content_hash"], item.payload["embed_model"])
        for id_, item in items.items()
    }


async def main(rebuild: bool) -> None:
    async with SessionLocal() as db:
        report = await ingest(db, rebuild=rebuild)
    await engine.dispose()
    print(f"Knowledge base version {report.version}: {report.chunks} chunks, ", end="")
    print(f"{report.questions} questions, {report.quiz_questions} quiz questions.")
    print(
        f"Embedded {report.embedded} texts."
        if report.rebuilt
        else "The search index was up to date."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true", help="recreate Qdrant from Postgres")
    options = parser.parse_args()
    # psycopg's async mode does not support the default Windows event loop.
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(main(options.rebuild), loop_factory=loop_factory)
