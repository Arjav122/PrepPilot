"""Application factory for the PrepPilot API."""

import asyncio
import importlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import engine
from app.middleware import (
    BodySizeLimitMiddleware,
    RequestContextMiddleware,
    UnexpectedErrorMiddleware,
    configure_logging,
)
from app.routes import (
    admin,
    auth,
    dashboard,
    interviews,
    jobs,
    practice,
    questions,
    quizzes,
    resumes,
    system,
    users,
)
from app.security import AuthError, dummy_hash
from app.services import retriever, vectorstore
from app.services.interviewer import Conflict, checkpoint_pool
from app.services.llm import LLMError
from app.services.parser import UnusableDocument
from app.services.speech import UnusableAudio
from app.services.vectorstore import SearchError

logger = logging.getLogger(__name__)


def migrate() -> None:
    """Brings the database to the newest schema before the first request.

    In this process rather than a second one before it: on a small host every Python process pays
    for its imports again (docs/decisions.md, 55).
    """
    config = Config(Path(__file__).parents[1] / "alembic.ini")
    config.attributes["configure_logger"] = False  # keep our JSON logs
    command.upgrade(config, "head")


def warm_up() -> None:
    """Loads what searches, uploads and real model calls need (docs/decisions.md, 55)."""
    settings = get_settings()
    try:
        vectorstore.bm25()
        if settings.reranker == "local":
            retriever.reranker()
        libraries = ["pypdf", "docx"] + (["openai"] if settings.llm_provider == "openai" else [])
        for name in libraries:
            importlib.import_module(name)
    except Exception:
        logger.exception("warming up failed, the first request that needs it will try again")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    await asyncio.to_thread(migrate)
    # Build these now, so the first request does not pay for them.
    vectorstore.client()
    dummy_hash()
    # The rest is slow on a small host, so it loads while the API already answers. A request that
    # needs it before then loads it itself: slower, but correct.
    app.state.warm_up = asyncio.create_task(asyncio.to_thread(warm_up))
    yield
    await checkpoint_pool().close()
    await engine.dispose()


async def auth_error(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 401, {"WWW-Authenticate": "Bearer"})


async def service_error(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 503)


async def conflict(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 409)


async def unusable_upload(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 422)


async def validation_error(request: Request, error: Exception) -> JSONResponse:
    """FastAPI's default also echoes the input, which could be a password."""
    assert isinstance(error, RequestValidationError)  # noqa: S101  (registered for it below)
    problems = [{key: item[key] for key in ("type", "loc", "msg")} for item in error.errors()]
    return JSONResponse({"detail": problems}, 422)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="PrepPilot API",
        description="Your AI co-pilot for interview prep.",
        lifespan=lifespan,
        redoc_url=None,
    )

    # The last one added runs first: request id, then CORS, then errors, then the size limit.
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(UnexpectedErrorMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    app.add_middleware(RequestContextMiddleware)

    app.add_exception_handler(AuthError, auth_error)
    app.add_exception_handler(LLMError, service_error)
    app.add_exception_handler(SearchError, service_error)
    app.add_exception_handler(Conflict, conflict)
    app.add_exception_handler(UnusableDocument, unusable_upload)
    app.add_exception_handler(UnusableAudio, unusable_upload)
    app.add_exception_handler(RequestValidationError, validation_error)

    app.include_router(system.router)
    for module in (auth, users, resumes, jobs, interviews, practice, questions, quizzes):
        app.include_router(module.router, prefix="/api/v1")
    for module in (dashboard, admin):
        app.include_router(module.router, prefix="/api/v1")
    return app


app = create_app()
