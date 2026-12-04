"""Application factory for the PrepPilot API."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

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


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    # Build these now, so the first request does not pay for them.
    vectorstore.client()
    dummy_hash()
    vectorstore.bm25()
    if get_settings().reranker == "local":
        retriever.reranker()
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
