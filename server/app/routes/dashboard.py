from fastapi import APIRouter

from app.deps import CurrentUser, Db
from app.schemas import Dashboard
from app.services import reports

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
async def read_dashboard(user: CurrentUser, db: Db) -> Dashboard:
    """Score trend, mastery by topic, this week and the last interviews."""
    return await reports.dashboard(db, user.id)
