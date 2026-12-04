"""For admins: what the AI calls cost, the knowledge base, and new quiz questions."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select

from app.deps import Db, Pagination, paginate, require_admin
from app.models import QuizItem
from app.schemas import IngestResult, PageOut, ReviewItem, ReviewUpdate, Usage
from app.services import quizzes, reports
from scripts.ingest import ingest

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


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
