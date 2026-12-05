"""For admins: who may use the AI, what its calls cost, the knowledge base, new quiz questions."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select

from app.deps import Db, Pagination, paginate, require_admin
from app.models import DEMO_DOMAIN, QuizItem, User
from app.schemas import (
    AccessUpdate,
    AccountOut,
    IngestResult,
    PageOut,
    ReviewItem,
    ReviewUpdate,
    Usage,
)
from app.services import quizzes, reports
from scripts.ingest import ingest

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/users")
async def list_accounts(
    db: Db, page: Pagination, status: Literal["waiting", "approved"] = "waiting"
) -> PageOut[AccountOut]:
    """Accounts waiting for access, newest first, or those that have it. Demo accounts never do."""
    query = (
        select(User)
        .where(
            User.role == "user",
            User.is_approved == (status == "approved"),
            User.email.not_like(f"%@{DEMO_DOMAIN}"),
        )
        .order_by(User.created_at.desc(), User.id)
    )
    return PageOut[AccountOut].model_validate(await paginate(db, query, page))


@router.patch("/users/{user_id}")
async def set_access(user_id: UUID, body: AccessUpdate, db: Db) -> AccountOut:
    """Allow or stop the AI features for one account. Takes effect with its next request."""
    user = await db.get(User, user_id)
    if user is None or user.is_demo:
        raise HTTPException(404, "Not found")
    user.is_approved = body.is_approved
    await db.commit()
    return AccountOut.model_validate(user)


@router.get("/usage")
async def read_usage(db: Db, days: Annotated[int, Query(ge=1, le=90)] = 14) -> Usage:
    """Calls, tokens, cost and cache hits. No user content."""
    return await reports.usage(db, days)


@router.post("/reingest")
async def reingest(db: Db) -> IngestResult:
    """Read the notes and questions again. A change gets a new version, which empties the cache."""
    return IngestResult.model_validate(await ingest(db))


@router.get("/quiz-items")
async def list_quiz_items(
    db: Db, page: Pagination, review_status: Literal["pending", "approved", "rejected"] = "pending"
) -> PageOut[ReviewItem]:
    """Questions written by the AI, with their answers and sources."""
    query = (
        select(QuizItem)
        .where(QuizItem.review_status == review_status, QuizItem.origin == "generated")
        .order_by(QuizItem.topic, QuizItem.id)
    )
    found = await paginate(db, query, page)
    found["items"] = await quizzes.for_review(db, found["items"])
    return PageOut[ReviewItem].model_validate(found)


@router.patch("/quiz-items/{item_id}")
async def review_quiz_item(item_id: UUID, body: ReviewUpdate, db: Db) -> ReviewItem:
    """Approved questions are also used in timed quizzes, rejected ones never again."""
    item = await db.get(QuizItem, item_id)
    if item is None or item.origin != "generated":  # the others come from quizzes.json
        raise HTTPException(404, "Not found")
    item.review_status = body.review_status
    await db.commit()
    return (await quizzes.for_review(db, [item]))[0]
