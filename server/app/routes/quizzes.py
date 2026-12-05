"""Multiple-choice quizzes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.config import get_settings
from app.deps import CurrentUser, Db, Pagination, enforce_limit, get_owned, paginate
from app.models import QuizAttempt
from app.schemas import PageOut, QuizAnswer, QuizCreate, QuizOut, QuizSummary
from app.services import quizzes

router = APIRouter(prefix="/quizzes", tags=["quizzes"])


async def own_quiz(quiz_id: UUID, user: CurrentUser, db: Db) -> QuizAttempt:
    return await get_owned(db, QuizAttempt, quiz_id, user)


OwnQuiz = Annotated[QuizAttempt, Depends(own_quiz)]


@router.post("", status_code=201)
async def create_quiz(body: QuizCreate, user: CurrentUser, db: Db) -> QuizOut:
    """Can have fewer questions than asked for. New ones are written only in practice mode, and only
    for accounts that may use the AI."""
    await enforce_limit(get_settings().rate_limit_quiz, "quiz", str(user.id))
    attempt = await quizzes.create(
        db, user.id, body.topic, body.difficulty, body.count, body.mode, may_write=user.can_use_ai
    )
    return await quizzes.describe(db, attempt)


@router.get("")
async def list_quizzes(user: CurrentUser, db: Db, page: Pagination) -> PageOut[QuizSummary]:
    query = select(QuizAttempt).where(QuizAttempt.user_id == user.id)
    newest = query.order_by(QuizAttempt.created_at.desc())
    return PageOut[QuizSummary].model_validate(await paginate(db, newest, page))


@router.get("/{quiz_id}")
async def read_quiz(attempt: OwnQuiz, db: Db) -> QuizOut:
    """Correct answers are included once the user may see them."""
    return await quizzes.describe(db, attempt)


@router.post("/{quiz_id}/answer")
async def answer_question(attempt: OwnQuiz, body: QuizAnswer, db: Db) -> QuizOut:
    """Final. In practice mode the result comes at once, otherwise after the last answer."""
    attempt = await quizzes.answer(db, attempt, body.question_id, body.choice)
    return await quizzes.describe(db, attempt)


@router.post("/{quiz_id}/retry", status_code=201)
async def retry_wrong_answers(attempt: OwnQuiz, user: CurrentUser, db: Db) -> QuizOut:
    """A new quiz in practice mode with the questions that were answered wrongly."""
    await enforce_limit(get_settings().rate_limit_quiz, "quiz", str(user.id))
    return await quizzes.describe(db, await quizzes.retry(db, attempt))
