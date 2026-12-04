"""For admins: what the AI calls cost, and the knowledge base."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.deps import Db, require_admin
from app.schemas import IngestResult, Usage
from app.services import reports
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
