"""Job descriptions, and how a resume matches one."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select, update

from app.config import get_settings
from app.deps import AI, CurrentUser, Db, Pagination, enforce_limit, get_owned, paginate
from app.models import JobDescription, Match, Resume
from app.schemas import JobCreate, JobOut, JobSummary, MatchCreate, MatchOut, PageOut
from app.services import matcher, parser

router = APIRouter(tags=["jobs and matches"])


@router.post("/jobs", status_code=201, dependencies=AI)
async def create_job(body: JobCreate, user: CurrentUser, db: Db) -> JobOut:
    await enforce_limit(get_settings().rate_limit_analysis, "job", str(user.id))
    await db.commit()  # do not hold a database connection while the model works
    parsed = await parser.parse_job(body.raw_text, user.id)
    job = JobDescription(
        user_id=user.id,
        title=body.title or parsed.title.strip()[:200] or "Untitled role",
        company=body.company,
        raw_text=body.raw_text,
        parsed=parsed.model_dump(),
    )
    db.add(job)
    await db.commit()
    return JobOut.model_validate(job)


@router.get("/jobs")
async def list_jobs(user: CurrentUser, db: Db, page: Pagination) -> PageOut[JobSummary]:
    query = (
        select(JobDescription)
        .where(JobDescription.user_id == user.id)
        .order_by(JobDescription.created_at.desc())
    )
    return PageOut[JobSummary].model_validate(await paginate(db, query, page))


@router.get("/jobs/{jd_id}")
async def read_job(jd_id: UUID, user: CurrentUser, db: Db) -> JobOut:
    return JobOut.model_validate(await get_owned(db, JobDescription, jd_id, user))


@router.delete("/jobs/{jd_id}", status_code=204)
async def delete_job(jd_id: UUID, user: CurrentUser, db: Db) -> None:
    """Also deletes its matches. Finished interviews stay."""
    await db.delete(await get_owned(db, JobDescription, jd_id, user))
    await db.commit()


@router.post("/matches", status_code=201, responses={200: {"model": MatchOut}}, dependencies=AI)
async def create_match(
    body: MatchCreate, user: CurrentUser, db: Db, response: Response
) -> MatchOut:
    """Calculated once per resume and job description. Asking again returns it with 200."""
    resume = await get_owned(db, Resume, body.resume_id, user)
    job = await get_owned(db, JobDescription, body.jd_id, user)
    if existing := await matcher.find_match(db, resume.id, job.id):
        response.status_code = 200
        return MatchOut.model_validate(existing)

    await enforce_limit(get_settings().rate_limit_analysis, "match", str(user.id))
    match = await matcher.create_match(db, resume, job)
    if match is None:
        raise HTTPException(404, "Not found")
    return MatchOut.model_validate(match)


@router.post("/matches/{match_id}/improve-bullets", dependencies=AI)
async def improve_bullets(
    match_id: UUID, user: CurrentUser, db: Db, again: bool = False
) -> MatchOut:
    """Rewrites the project bullets of the resume for this job. Stored with the match.

    Asking again returns the same suggestions, or new ones with `again=true`.
    """
    match = await get_owned(db, Match, match_id, user)
    if match.bullet_suggestions and not again:
        return MatchOut.model_validate(match)

    resume = await db.get_one(Resume, match.resume_id)
    job = await db.get_one(JobDescription, match.jd_id)
    if not resume.parsed["projects"]:
        raise HTTPException(422, "Your resume lists no projects. Add one and upload it again")
    await enforce_limit(get_settings().rate_limit_analysis, "bullets", str(user.id))
    await db.commit()  # do not hold a database connection while the model works
    suggestions = await matcher.improve_bullets(resume, job, match)

    query = update(Match).where(Match.id == match_id).values(bullet_suggestions=suggestions)
    stored = await db.scalar(query.returning(Match), execution_options={"populate_existing": True})
    await db.commit()
    if stored is None:
        raise HTTPException(404, "Not found")  # deleted in the meantime
    return MatchOut.model_validate(stored)


@router.get("/matches/{match_id}")
async def read_match(match_id: UUID, user: CurrentUser, db: Db) -> MatchOut:
    return MatchOut.model_validate(await get_owned(db, Match, match_id, user))
