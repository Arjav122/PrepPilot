from typing import Any

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import delete, select

from app import security
from app.config import get_settings
from app.db import Base
from app.deps import CurrentUser, Db, enforce_limit
from app.models import (
    Bookmark,
    InterviewSession,
    JobDescription,
    Match,
    PracticeAnswer,
    QuizAttempt,
    Resume,
    TopicMastery,
    Turn,
    UsageLog,
    User,
)
from app.routes.auth import token_pair
from app.schemas import PasswordChange, TokenPair, UserOut, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])

# Login and reset tokens are left out on purpose. A test fails if any other table with a
# user_id is missing here.
EXPORTED_TABLES: tuple[type[Base], ...] = (
    Resume,
    JobDescription,
    Match,
    Bookmark,
    QuizAttempt,
    InterviewSession,
    PracticeAnswer,
    TopicMastery,
    UsageLog,
)


@router.get("/me")
async def read_me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me")
async def update_me(body: UserUpdate, user: CurrentUser, db: Db) -> UserOut:
    user.full_name = body.full_name
    await db.commit()
    return UserOut.model_validate(user)


@router.post("/me/password")
async def change_password(body: PasswordChange, user: CurrentUser, db: Db) -> TokenPair:
    """Ends every session, then returns new tokens for this one."""
    rate = get_settings().rate_limit_login_email
    await enforce_limit(rate, "change-password", str(user.id))
    if not await security.verify_password(user.password_hash, body.current_password):
        raise HTTPException(400, "Your current password is incorrect")
    user.password_hash = await security.hash_password(body.new_password)
    await security.revoke_all_sessions(db, user.id)
    tokens = await security.issue_tokens(db, user.id)
    await db.commit()
    return token_pair(tokens)


def as_dict(row: Base) -> dict[str, Any]:
    return {column.key: getattr(row, column.key) for column in row.__table__.columns}


@router.get("/me/export")
async def export_me(user: CurrentUser, db: Db, response: Response) -> dict[str, Any]:
    """Everything stored about the user, as one JSON file."""
    data: dict[str, Any] = {"user": UserOut.model_validate(user)}
    for model in EXPORTED_TABLES:
        owner = model.__table__.c.user_id
        rows = await db.scalars(select(model).where(owner == user.id))
        data[model.__tablename__] = [as_dict(row) for row in rows]
    turns = await db.scalars(
        select(Turn)
        .join(InterviewSession, Turn.session_id == InterviewSession.id)
        .where(InterviewSession.user_id == user.id)
        .order_by(Turn.session_id, Turn.index)
    )
    data["turns"] = [as_dict(turn) for turn in turns]
    response.headers["Content-Disposition"] = 'attachment; filename="preppilot-export.json"'
    return data


@router.delete("/me", status_code=204)
async def delete_me(user: CurrentUser, db: Db) -> None:
    """Delete the account. The database removes everything the user owns."""
    await db.execute(delete(User).where(User.id == user.id))
    await db.commit()
