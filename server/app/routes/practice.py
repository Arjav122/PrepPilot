"""Daily practice."""

from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.config import get_settings
from app.deps import AI, CurrentUser, Db, enforce_limit
from app.models import Question
from app.schemas import PracticeAnswerRequest, PracticeQuestion, PracticeResult
from app.services import practice

router = APIRouter(prefix="/practice", tags=["practice"])


@router.get("/today")
async def read_today(user: CurrentUser, db: Db) -> list[PracticeQuestion]:
    """Five questions, the same until midnight in India. Empty without a knowledge base."""
    return await practice.today(db, user.id)


@router.post("/{question_id}/answer", dependencies=AI)
async def answer(
    question_id: UUID, body: PracticeAnswerRequest, user: CurrentUser, db: Db
) -> PracticeResult:
    """Scores the answer and decides when the topic comes back."""
    question = await db.get(Question, question_id)
    if question is None:
        raise HTTPException(404, "Not found")
    await enforce_limit(get_settings().rate_limit_practice, "practice", str(user.id))
    return await practice.answer(db, user.id, question, body.text)
