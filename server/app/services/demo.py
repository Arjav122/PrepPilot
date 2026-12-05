"""Accounts for visitors who want to look around without signing up.

Every visitor gets a new account with the sample data of knowledge/demo.json. One account for all
would show each visitor what the others typed, and anybody could spoil it.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    DEMO_DOMAIN,
    InterviewSession,
    JobDescription,
    KnowledgeChunk,
    Match,
    Resume,
    Turn,
    User,
)
from app.schemas import ParsedJob, ParsedResume
from app.services import delivery, evaluator, matcher, reports

FILE = Path(__file__).parents[2] / "knowledge" / "demo.json"
LIFETIME = timedelta(days=1)


async def create_account(db: AsyncSession) -> User:
    """A new account with sample data. Also deletes old ones. The caller commits."""
    old = User.created_at < datetime.now(UTC) - LIFETIME
    await db.execute(delete(User).where(User.email.endswith(f"@{DEMO_DOMAIN}"), old))

    sample = json.loads(FILE.read_text(encoding="utf-8"))
    user = User(
        email=f"{uuid4().hex}@{DEMO_DOMAIN}",
        full_name="Demo visitor",
        password_hash="none",  # noqa: S106  (no password has this hash)
    )
    db.add(user)
    await db.flush()
    resume = Resume(user_id=user.id, **sample["resume"])
    job = JobDescription(user_id=user.id, **sample["job"])
    db.add_all([resume, job])
    await db.flush()
    fit = matcher.compare(
        ParsedResume.model_validate(resume.parsed),
        ParsedJob.model_validate(job.parsed),
        sample["match"]["similarity"],
    )
    db.add(
        Match(
            user_id=user.id,
            resume_id=resume.id,
            jd_id=job.id,
            score=fit.score,
            matched_skills=fit.matched,
            missing_skills=fit.missing,
            summary=sample["match"]["summary"],
        )
    )
    rows = await db.execute(select(KnowledgeChunk.source, KnowledgeChunk.id))
    notes = {source: id_ for source, id_ in rows}
    for interview in sample["interviews"]:
        await _add_interview(db, user, resume, job, interview, notes)
    return user


async def _add_interview(
    db: AsyncSession,
    user: User,
    resume: Resume,
    job: JobDescription,
    sample: dict[str, Any],
    notes: dict[str, Any],
) -> None:
    started = datetime.now(UTC) - timedelta(days=sample["days_ago"])
    session = InterviewSession(
        user_id=user.id,
        resume_id=resume.id,
        jd_id=job.id,
        created_at=started,
        **{key: sample[key] for key in ("type", "role", "difficulty", "num_questions")},
    )
    db.add(session)
    await db.flush()
    for index, turn in enumerate(sample["turns"]):
        hint = turn.get("hint")
        overall = evaluator.overall(turn["ratings"], turn["topic"], used_hint=hint is not None)
        spoken = turn.get("spoken")  # the times of a recording; the words are in the answer
        db.add(
            Turn(
                session_id=session.id,
                index=index,
                topic=turn["topic"],
                question=turn["question"],
                is_followup=turn.get("followup", False),
                source_ids=[notes[turn["source"]]] if turn["source"] in notes else [],
                answer_text=turn["answer"],
                answer_mode="voice" if spoken else "text",
                delivery={
                    **spoken,
                    "words": delivery.count_words(turn["answer"]),
                    "fillers": delivery.count_fillers(turn["answer"]),
                }
                if spoken
                else None,
                used_hint=hint is not None,
                hint=hint,
                scores={**turn["ratings"], "overall": overall},
                feedback=turn["feedback"],
                ideal_answer=turn["ideal_answer"],
            )
        )
        await evaluator.update_mastery(db, user.id, turn["topic"], overall)
    await reports.finish_session(db, session.id)  # the report is calculated like any other
    session.finished_at = started + timedelta(minutes=15)
