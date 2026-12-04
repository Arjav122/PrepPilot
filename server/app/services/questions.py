"""The bank of common interview questions: browse, search, bookmarks."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Select, and_, any_, case, func, literal, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Bookmark, Question, TopicMastery
from app.schemas import BookmarkOut, QuestionDetail, QuestionSummary
from app.services import interviewer, reports, retriever
from app.services.retriever import Stages

SEARCH_RESULTS = 10
# A search box should answer fast, and the best fits belong on top even if they are alike.
SEARCH_STAGES = Stages(rerank=False, mmr=False)


@dataclass(frozen=True)
class Filters:
    topic: str | None = None
    role: str | None = None
    difficulty: str | None = None
    importance: str | None = None
    status: str | None = None  # of the user's bookmark


async def browse(
    db: AsyncSession, user_id: UUID, filters: Filters, limit: int, offset: int
) -> tuple[list[QuestionSummary], int]:
    """One page and the total. Important questions first, then those of the weakest topics."""
    query = _matching(user_id, filters)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    rank = case({"high": 0, "medium": 1}, value=Question.importance, else_=2)
    page = (
        query.outerjoin(
            TopicMastery,
            and_(TopicMastery.topic == Question.topic, TopicMastery.user_id == user_id),
        )
        .order_by(rank, TopicMastery.score.asc().nulls_last(), Question.topic, Question.id)
        .limit(limit)
        .offset(offset)
    )
    return [_summary(*row) for row in await db.execute(page)], total or 0


async def search(
    db: AsyncSession, user_id: UUID, text: str, filters: Filters
) -> list[QuestionSummary]:
    """The best fits by meaning and by words, best first."""
    found = await retriever.search_questions(
        db,
        text,
        topic=filters.topic,
        difficulty=filters.difficulty,
        role=filters.role,
        k=retriever.CANDIDATES,
        user_id=user_id,
        stages=SEARCH_STAGES,
    )
    # The index knows nothing about bookmarks, so the rest is filtered here.
    ids = [question.id for question in found]
    rows = await db.execute(_matching(user_id, filters).where(Question.id.in_(ids)))
    by_id = {question.id: _summary(question, bookmark) for question, bookmark in rows}
    return [by_id[id_] for id_ in ids if id_ in by_id][:SEARCH_RESULTS]


def _matching(user_id: UUID, filters: Filters) -> Select[Question, Bookmark]:
    """Questions with the caller's bookmark, if there is one."""
    mine = and_(Bookmark.question_id == Question.id, Bookmark.user_id == user_id)
    query = select(Question, Bookmark).outerjoin(Bookmark, mine)
    if filters.topic:
        query = query.where(Question.topic == filters.topic)
    if filters.difficulty:
        query = query.where(Question.difficulty == filters.difficulty)
    if filters.importance:
        query = query.where(Question.importance == filters.importance)
    if filters.status:
        query = query.where(Bookmark.status == filters.status)
    if filters.role:
        tags = Question.role_tags
        query = query.where(or_(literal(filters.role) == any_(tags), literal("all") == any_(tags)))
    return query


def _summary(question: Question, bookmark: Bookmark | None) -> QuestionSummary:
    return QuestionSummary(
        id=question.id,
        topic=question.topic,
        difficulty=question.difficulty,
        importance=question.importance,
        text=question.text,
        bookmark=BookmarkOut.model_validate(bookmark) if bookmark else None,
    )


async def reveal(db: AsyncSession, user_id: UUID, question: Question) -> QuestionDetail:
    """The answer, with the notes behind it."""
    bookmark = await db.get(Bookmark, (user_id, question.id))
    notes = await retriever.search_chunks(
        db, question.text, k=interviewer.SOURCES_PER_QUESTION, user_id=user_id
    )
    ids = [note.id for note in notes]
    return QuestionDetail(
        **_summary(question, bookmark).model_dump(),
        key_points=question.key_points,
        model_answer=question.model_answer,
        sources=reports.numbered(ids, {note.id: note for note in notes}),
    )


async def save_bookmark(
    db: AsyncSession, user_id: UUID, question_id: UUID, status: str, note: str | None
) -> Bookmark:
    """Create or replace. The caller commits."""
    values = {"status": status, "note": note}
    new = insert(Bookmark).values(user_id=user_id, question_id=question_id, **values)
    await db.execute(
        new.on_conflict_do_update(index_elements=["user_id", "question_id"], set_=values)
    )
    return await db.get_one(Bookmark, (user_id, question_id), populate_existing=True)
