"""The bank of common interview questions. Practising one of them is in routes/practice.py."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import delete

from app.config import get_settings
from app.deps import CurrentUser, Db, Pagination, enforce_limit
from app.models import Bookmark, Question
from app.schemas import (
    BankTopic,
    BookmarkOut,
    BookmarkStatus,
    BookmarkUpdate,
    Difficulty,
    PageOut,
    QuestionDetail,
    QuestionSummary,
    Role,
)
from app.services import questions
from app.services.questions import Filters

router = APIRouter(prefix="/questions", tags=["questions"])


@router.get("")
async def list_questions(
    user: CurrentUser,
    db: Db,
    page: Pagination,
    topic: BankTopic | None = None,
    role: Role | None = None,
    difficulty: Difficulty | None = None,
    importance: Literal["high", "medium", "low"] | None = None,
    status: BookmarkStatus | None = None,
    q: Annotated[str, Query(max_length=200)] = "",
) -> PageOut[QuestionSummary]:
    """Important ones first. With `q` a search, which returns only its best results."""
    filters = Filters(topic, role, difficulty, importance, status)
    if text := q.replace("\x00", "").strip():
        await enforce_limit(get_settings().rate_limit_search, "search", str(user.id))
        items = await questions.search(db, user.id, text, filters)
        total = len(items)
        items = items[page.offset : page.offset + page.limit]
    else:
        items, total = await questions.browse(db, user.id, filters, page.limit, page.offset)
    return PageOut(items=items, total=total, limit=page.limit, offset=page.offset)


async def _get(db: Db, question_id: UUID) -> Question:
    question = await db.get(Question, question_id)
    if question is None:
        raise HTTPException(404, "Not found")
    return question


@router.get("/{question_id}")
async def read_question(question_id: UUID, user: CurrentUser, db: Db) -> QuestionDetail:
    """With the model answer, so ask for it when the user wants to see it."""
    question = await _get(db, question_id)
    await enforce_limit(get_settings().rate_limit_search, "search", str(user.id))
    return await questions.reveal(db, user.id, question)


@router.put("/{question_id}/bookmark")
async def save_bookmark(
    question_id: UUID, body: BookmarkUpdate, user: CurrentUser, db: Db
) -> BookmarkOut:
    await _get(db, question_id)
    row = await questions.save_bookmark(db, user.id, question_id, body.status, body.note)
    await db.commit()
    return BookmarkOut.model_validate(row)


@router.delete("/{question_id}/bookmark", status_code=204)
async def delete_bookmark(question_id: UUID, user: CurrentUser, db: Db) -> None:
    await db.execute(
        delete(Bookmark).where(Bookmark.user_id == user.id, Bookmark.question_id == question_id)
    )
    await db.commit()
