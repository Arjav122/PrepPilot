"""Shared FastAPI dependencies: database session, current user, rate limits, pagination."""

import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from limits import RateLimitItem, parse
from limits.aio.storage import MemoryStorage, RedisStorage
from limits.aio.strategies import FixedWindowRateLimiter
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import SessionLocal
from app.models import InterviewSession, JobDescription, Match, QuizAttempt, Resume, User
from app.security import AuthError, decode_token

logger = logging.getLogger(__name__)

# --- Database ---


async def get_db() -> AsyncIterator[AsyncSession]:
    """One session per request. Anything not committed is rolled back."""
    async with SessionLocal() as session:
        yield session


Db = Annotated[AsyncSession, Depends(get_db)]

# --- Who is calling ---

bearer = HTTPBearer(auto_error=False)


async def current_user(
    db: Db, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> User:
    """Load the user from the database every time, so deactivation works at once."""
    if credentials is None:
        raise AuthError("Not authenticated")
    user_id, _ = decode_token(credentials.credentials, "access")
    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise AuthError("Invalid or expired token")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def require_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Admin access required")
    return user


async def require_ai_access(user: CurrentUser) -> User:
    """For routes that call the AI, which costs money per call (decisions, 57)."""
    if not user.can_use_ai:
        if user.is_demo:
            raise HTTPException(
                403,
                "The demo can look around, but not use the AI. Create an account to ask for access",
            )
        raise HTTPException(
            403,
            "Your account is waiting for approval. The AI features open once an admin approves it",
        )
    return user


AI = [Depends(require_ai_access)]


async def get_owned[T: (Resume, JobDescription, Match, InterviewSession, QuizAttempt)](
    db: AsyncSession, model: type[T], id_: UUID, user: User
) -> T:
    """The caller's own row. Someone else's id looks the same as one that does not exist."""
    row = (
        await db.scalars(select(model).where(model.id == id_, model.user_id == user.id))
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Not found")
    return row


# --- Rate limits ---


@lru_cache
def memory_limiter() -> FixedWindowRateLimiter:
    return FixedWindowRateLimiter(MemoryStorage())


@lru_cache
def redis_limiter() -> FixedWindowRateLimiter | None:
    url = get_settings().redis_url
    if not url:
        return None
    storage = RedisStorage(f"async+{url}", implementation="redispy", socket_timeout=2)
    return FixedWindowRateLimiter(storage)


async def _hit(limiter: FixedWindowRateLimiter, limit: RateLimitItem, *key: str) -> float | None:
    """Count one request. Returns the window's reset time if the limit is used up."""
    if await limiter.hit(limit, *key):
        return None
    return (await limiter.get_window_stats(limit, *key)).reset_time


async def enforce_limit(rate: str, scope: str, key: str) -> None:
    """Raise 429 when `key` made more than `rate` requests, e.g. "10/minute", in this scope."""
    limit = parse(rate)
    try:
        reset_time = await _hit(redis_limiter() or memory_limiter(), limit, scope, key)
    except Exception:
        # Redis is down: keep limiting per process rather than block everyone or stop limiting.
        logger.warning("rate limit store failed, using memory", exc_info=True)
        reset_time = await _hit(memory_limiter(), limit, scope, key)
    if reset_time is not None:
        wait = max(1, round(reset_time - time.time()))
        raise HTTPException(
            429, "Too many requests, please try again later", {"Retry-After": str(wait)}
        )


def client_ip(request: Request) -> str:
    """The visitor's address. A visitor can invent X-Forwarded-For, so it is not used for limits
    where the proxy offers a header of its own (docs/decisions.md, 35)."""
    header = get_settings().client_ip_header
    if header and (address := request.headers.get(header)):
        return address
    return request.client.host if request.client else "unknown"


def limit_by_ip(scope: str, setting: str) -> Callable[[Request], Awaitable[None]]:
    """Dependency for public routes. `setting` names the limit in config.py."""

    async def check(request: Request) -> None:
        await enforce_limit(getattr(get_settings(), setting), scope, client_ip(request))

    return check


# --- Pagination ---


@dataclass
class Page:
    limit: Annotated[int, Query(ge=1, le=100)] = 20
    offset: Annotated[int, Query(ge=0)] = 0


Pagination = Annotated[Page, Depends()]


async def paginate(db: AsyncSession, query: Select[Any], page: Page) -> dict[str, Any]:
    """One page of `query`, in the shape of schemas.PageOut."""
    total = await db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    items = (await db.scalars(query.limit(page.limit).offset(page.offset))).all()
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}
