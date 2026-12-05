import asyncio
from uuid import UUID

from fastapi import APIRouter, HTTPException, UploadFile
from sqlalchemy import select

from app.config import get_settings
from app.deps import AI, CurrentUser, Db, Pagination, enforce_limit, get_owned, paginate
from app.models import Resume
from app.schemas import PageOut, ResumeOut, ResumeSummary
from app.services import parser

router = APIRouter(prefix="/resumes", tags=["resumes"])


@router.post("", status_code=201, dependencies=AI)
async def upload_resume(file: UploadFile, user: CurrentUser, db: Db) -> ResumeOut:
    """PDF or DOCX. Only the text is kept, never the file."""
    settings = get_settings()
    await enforce_limit(settings.rate_limit_analysis, "resume", str(user.id))
    max_bytes = settings.max_resume_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"The file is larger than {settings.max_resume_mb} MB")

    await db.commit()  # do not hold a database connection while the model works
    text = await asyncio.to_thread(parser.extract_text, data)
    parsed = await parser.parse_resume(text, user.id)
    resume = Resume(
        user_id=user.id,
        file_name=clean_file_name(file.filename),
        raw_text=text,
        parsed=parsed.model_dump(),
    )
    db.add(resume)
    await db.commit()
    return ResumeOut.model_validate(resume)


@router.get("")
async def list_resumes(user: CurrentUser, db: Db, page: Pagination) -> PageOut[ResumeSummary]:
    query = select(Resume).where(Resume.user_id == user.id).order_by(Resume.created_at.desc())
    return PageOut[ResumeSummary].model_validate(await paginate(db, query, page))


@router.get("/{resume_id}")
async def read_resume(resume_id: UUID, user: CurrentUser, db: Db) -> ResumeOut:
    return ResumeOut.model_validate(await get_owned(db, Resume, resume_id, user))


@router.delete("/{resume_id}", status_code=204)
async def delete_resume(resume_id: UUID, user: CurrentUser, db: Db) -> None:
    """Also deletes its matches. Finished interviews stay."""
    await db.delete(await get_owned(db, Resume, resume_id, user))
    await db.commit()


def clean_file_name(name: str | None) -> str:
    """Only shown to the user, never used as a path."""
    base = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    printable = "".join(char for char in base if char.isprintable()).strip()
    return printable[-255:] or "resume"
