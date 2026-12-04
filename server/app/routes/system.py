import asyncio
import logging
from collections.abc import Awaitable

from fastapi import APIRouter, Response
from sqlalchemy import text

from app.db import engine
from app.schemas import Health, Readiness
from app.services import cache, vectorstore

logger = logging.getLogger(__name__)
router = APIRouter(tags=["system"])


async def ping_database() -> None:
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))


async def works(name: str, check: Awaitable[object]) -> bool:
    try:
        await asyncio.wait_for(check, timeout=3)
        return True
    except Exception as error:
        logger.warning("%s is not ready: %s", name, type(error).__name__)
        return False


@router.get("/health")
async def health() -> Health:
    """Liveness: the process is up. Does not touch any other service."""
    return Health()


@router.get("/ready", responses={503: {"model": Readiness}})
async def ready(response: Response) -> Readiness:
    """Readiness: every service we depend on answers."""
    checks: dict[str, Awaitable[object]] = {
        "postgres": ping_database(),
        "qdrant": vectorstore.ping(),
    }
    if (redis := cache.redis_client()) is not None:
        checks["redis"] = redis.ping()
    results = await asyncio.gather(*(works(name, check) for name, check in checks.items()))
    if not all(results):
        response.status_code = 503
    return Readiness(ready=all(results), checks=dict(zip(checks, results, strict=True)))
