"""Mock interviews: start one, stream its questions, answer them and read the report."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.deps import AI, CurrentUser, Db, Pagination, enforce_limit, get_owned, paginate
from app.models import InterviewSession, JobDescription, Resume, Turn
from app.schemas import (
    AnswerRequest,
    AnswerResult,
    InterviewCreate,
    InterviewOut,
    InterviewSummary,
    PageOut,
    PresetOut,
    Report,
    ReportOut,
    Transcript,
    TurnOut,
    TurnRequest,
)
from app.services import delivery, interviewer, reports, speech
from app.services.interviewer import Conflict
from app.services.llm import LLMError
from app.services.vectorstore import SearchError

router = APIRouter(prefix="/interviews", tags=["interviews"])


async def own_interview(interview_id: UUID, user: CurrentUser, db: Db) -> InterviewSession:
    session = await get_owned(db, InterviewSession, interview_id, user)
    await db.commit()  # do not hold a database connection while the model works
    return session


OwnInterview = Annotated[InterviewSession, Depends(own_interview)]


async def limit_model_calls(user: CurrentUser) -> None:
    await enforce_limit(get_settings().rate_limit_answer, "answer", str(user.id))


LIMITED = [Depends(limit_model_calls)]


@router.get("/presets")
async def list_presets(user: CurrentUser) -> list[PresetOut]:
    return [PresetOut.model_validate(preset) for preset in interviewer.presets()]


@router.post("", status_code=201, dependencies=AI)
async def create_interview(body: InterviewCreate, user: CurrentUser, db: Db) -> InterviewOut:
    """Plans the questions. Open the stream to get the first one."""
    resume = await get_owned(db, Resume, body.resume_id, user) if body.resume_id else None
    job = await get_owned(db, JobDescription, body.jd_id, user) if body.jd_id else None
    if body.type == "project_deep_dive" and not (resume and resume.parsed["projects"]):
        raise HTTPException(422, "A project deep-dive needs a resume with at least one project")

    slots = None
    values = body.model_dump(include={"type", "role", "difficulty", "num_questions"})
    if body.preset:
        preset = next((p for p in interviewer.presets() if p["key"] == body.preset), None)
        if preset is None:
            raise HTTPException(422, "Unknown preset")
        slots = list(zip(preset["topics"], preset["difficulties"], strict=True))
        values |= {key: preset[key] for key in ("type", "role", "num_questions")}

    session = InterviewSession(
        user_id=user.id, resume_id=body.resume_id, jd_id=body.jd_id, **values
    )
    if not await interviewer.create(db, user, session, slots, resume, job):
        wait = int((reports.day_start(days=1) - datetime.now(UTC)).total_seconds()) + 1
        raise HTTPException(
            429, "You reached today's limit of interviews", {"Retry-After": str(wait)}
        )
    return await _describe(db, session)


@router.get("")
async def list_interviews(user: CurrentUser, db: Db, page: Pagination) -> PageOut[InterviewSummary]:
    query = (
        select(InterviewSession)
        .where(InterviewSession.user_id == user.id)
        .order_by(InterviewSession.created_at.desc())
    )
    return PageOut[InterviewSummary].model_validate(await paginate(db, query, page))


@router.get("/{interview_id}")
async def read_interview(session: OwnInterview, db: Db) -> InterviewOut:
    return await _describe(db, session)


@router.get("/{interview_id}/stream", response_class=EventSourceResponse, dependencies=LIMITED)
async def stream_question(session: OwnInterview) -> AsyncIterator[ServerSentEvent]:
    """The next question while it is written.

    Events: `token` (a piece of text), then `question` (the finished turn) or `done` (the interview
    is over). `error` has a `detail` to show, and opening the stream again is safe. An open question
    is sent again as `question`.
    """
    try:
        async for piece in interviewer.stream_question(session.id):
            yield ServerSentEvent(event="token", data=piece)
    except (Conflict, LLMError, SearchError) as error:
        yield ServerSentEvent(event="error", data={"detail": str(error)})
        return
    async with SessionLocal() as db:
        current = await db.get(InterviewSession, session.id)
        turns = await reports.describe_turns(db, session.id)
    turn = next((turn for turn in turns if current and turn.id == current.current_turn_id), None)
    if turn is not None:
        yield ServerSentEvent(event="question", data=turn)
    elif current is not None and current.status != "active":
        yield ServerSentEvent(event="done", data={})
    else:  # the server stopped while it planned the questions
        detail = "This interview could not be started. Please finish it and start a new one"
        yield ServerSentEvent(event="error", data={"detail": detail})


@router.post("/{interview_id}/answer", dependencies=AI + LIMITED)
async def answer(body: AnswerRequest, session: OwnInterview, db: Db) -> AnswerResult:
    """Scores the answer. 409 if this question was answered before."""
    await interviewer.reply(session.id, body.turn_id, "answer", body.text, body.mode)
    return await _result(db, session, body.turn_id)


@router.post("/{interview_id}/answer-audio", dependencies=AI)
async def transcribe_answer(
    file: UploadFile,
    session: OwnInterview,
    user: CurrentUser,
    db: Db,
    more: Annotated[bool, Form(description="Adds to the last recording for this answer")] = False,
) -> Transcript:
    """Turns a recording into text, and stores neither. Send the checked text as the answer.

    Only numbers about the way of speaking are kept.

    The file is WAV, mono, 16 bits, 16 kHz, so its size says how long it is.
    """
    settings = get_settings()
    await enforce_limit(settings.rate_limit_audio_upload, "audio", str(user.id))
    if session.current_turn_id is None:
        raise Conflict("There is no open question")
    data = await file.read(speech.max_bytes() + 1)
    if len(data) > speech.max_bytes():
        raise HTTPException(413, f"A recording can last {settings.max_audio_seconds} seconds")
    samples = speech.read_samples(data)
    text = await speech.transcribe(samples, user_id=user.id)
    heard = None if settings.llm_provider == "fake" else text
    measured = await asyncio.to_thread(delivery.measure, heard, samples)

    turn = await db.get(Turn, session.current_turn_id, with_for_update=True)
    if turn is None or turn.scores is not None:
        raise Conflict("This question is not open any more")
    if more and turn.delivery:
        measured = delivery.join(turn.delivery, measured)
    turn.delivery = dict(measured)
    await db.commit()
    return Transcript(text=text, delivery=delivery.describe(measured))


@router.post("/{interview_id}/skip", dependencies=AI + LIMITED)
async def skip(body: TurnRequest, session: OwnInterview, db: Db) -> AnswerResult:
    """Counts as zero and shows the ideal answer."""
    await interviewer.reply(session.id, body.turn_id, "skip")
    return await _result(db, session, body.turn_id)


@router.post("/{interview_id}/hint", dependencies=AI + LIMITED)
async def hint(body: TurnRequest, session: OwnInterview, db: Db) -> TurnOut:
    """One per question. It costs one of ten points."""
    await interviewer.reply(session.id, body.turn_id, "hint")
    return (await _result(db, session, body.turn_id)).turn


@router.post("/{interview_id}/finish")
async def finish(session: OwnInterview, db: Db) -> ReportOut:
    """End the interview now. Doing it again returns the same report."""
    if session.status == "active":
        await interviewer.finish_early(session.id)
    return await _report(db, session)


@router.get("/{interview_id}/report")
async def read_report(session: OwnInterview, db: Db) -> ReportOut:
    if session.status == "active":
        raise Conflict("The report is ready when the interview is finished")
    return await _report(db, session)


async def _describe(db: Db, session: InterviewSession) -> InterviewOut:
    return InterviewOut(
        **dict(InterviewSummary.model_validate(session)),
        resume_id=session.resume_id,
        jd_id=session.jd_id,
        current_turn_id=session.current_turn_id,
        turns=await reports.describe_turns(db, session.id),
    )


async def _result(db: Db, session: InterviewSession, turn_id: UUID) -> AnswerResult:
    await db.refresh(session)
    turns = await reports.describe_turns(db, session.id)
    turn = next(turn for turn in turns if turn.id == turn_id)
    return AnswerResult(turn=turn, finished=session.status != "active")


async def _report(db: Db, session: InterviewSession) -> ReportOut:
    await db.refresh(session)
    return ReportOut(
        interview=InterviewSummary.model_validate(session),
        report=Report.model_validate(session.report),
        turns=await reports.describe_turns(db, session.id),
    )
