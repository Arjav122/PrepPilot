"""Uploaded file -> plain text -> structured resume or job description."""

import io
import logging
import re
import zipfile
from collections.abc import Iterator
from typing import Any
from uuid import UUID

from app.schemas import ParsedJob, ParsedResume, Project
from app.services import llm, matcher

logger = logging.getLogger(__name__)

MIN_RESUME_CHARS = 100
MAX_RESUME_CHARS = 30_000
MAX_PDF_PAGES = 15
MAX_UNZIPPED_BYTES = 50 * 1024 * 1024


class UnusableDocument(Exception):
    """The user can fix this with another file or text. Shown as a 422."""


# --- File to text ---


def extract_text(data: bytes) -> str:
    """The file type is decided by the content, because a name can claim anything.

    Runs in a thread (see the route), because a large file takes a moment.
    """
    if data.startswith(b"%PDF-"):
        read = _read_pdf
    elif data.startswith(b"PK\x03\x04"):
        read = _read_docx
    else:
        raise UnusableDocument("Please upload a PDF or DOCX file")
    try:
        text = read(data)
    except UnusableDocument:
        raise
    except Exception as error:
        # The libraries raise many types for broken files. The message could quote the content.
        logger.warning("could not read an uploaded file: %s", type(error).__name__)
        raise UnusableDocument("This file seems to be damaged, please export it again") from None

    # Postgres cannot store NUL, and some PDFs produce halves of characters.
    text = text.replace("\x00", "").encode("utf-8", "ignore").decode()
    lines = [" ".join(line.split()) for line in text.splitlines()]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    if len(text) < MIN_RESUME_CHARS:
        raise UnusableDocument("We found almost no text. Scanned pages cannot be read")
    if len(text) > MAX_RESUME_CHARS:
        raise UnusableDocument("This document is too long for a resume")
    return text


# The readers are imported where they are used, so that the API starts faster (decisions, 55).


def _read_pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise UnusableDocument("This PDF is protected with a password")
    if len(reader.pages) > MAX_PDF_PAGES:
        raise UnusableDocument(f"This PDF has more than {MAX_PDF_PAGES} pages")
    return "\n".join(page.extract_text() for page in reader.pages)


def _read_docx(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if "word/document.xml" not in archive.namelist():
            raise UnusableDocument("Please upload a PDF or DOCX file")
        # A few kilobytes can unpack to gigabytes ("zip bomb").
        if sum(entry.file_size for entry in archive.infolist()) > MAX_UNZIPPED_BYTES:
            raise UnusableDocument("This document is too large")
    import docx

    return "\n".join(_docx_lines(docx.Document(io.BytesIO(data))))


def _docx_lines(container: Any) -> Iterator[str]:
    """Paragraphs and table cells in reading order. Many resume templates are tables."""
    from docx.table import Table

    for block in container.iter_inner_content():
        if not isinstance(block, Table):
            yield block.text
            continue
        seen = set()  # a merged cell is listed once for every column it covers
        for row in block.rows:
            for cell in row.cells:
                if cell._tc not in seen:
                    seen.add(cell._tc)
                    yield from _docx_lines(cell)


# --- Text to structure ---

RESUME_PROMPT = f"""You extract structured data from resumes. {llm.DATA_RULE}

Copy what is there and never add, guess or improve anything. Leave a list empty if the resume has
nothing for it.
- skills: every technology, tool, language and method the candidate claims, including those only
  mentioned in projects and jobs. One per entry, by its short common name: "React", not "experience
  with React".
- projects: personal, college and open-source projects. Paid work belongs in experience."""

JOB_PROMPT = f"""You extract structured data from job descriptions. {llm.DATA_RULE}

Copy what is there and never add anything.
- title: the job title only, without company or place.
- required_skills: skills, technologies and methods the job asks for. One per entry, by its short
  common name: split "Python and SQL" into two entries. Leave out degrees, years of experience and
  general traits such as "hard-working".
- nice_to_have_skills: the same for what is called preferred, a plus, a bonus or good to have."""


async def parse_resume(text: str, user_id: UUID) -> ParsedResume:
    parsed = await llm.chat_structured(
        ParsedResume,
        [
            {"role": "system", "content": RESUME_PROMPT},
            {"role": "user", "content": llm.as_data("resume", text)},
        ],
        feature="parse_resume",
        user_id=user_id,
        offline=lambda: _offline_resume(text),
    )
    if not (parsed.skills or parsed.projects or parsed.experience):
        raise UnusableDocument("We could not find skills, projects or experience in this document")
    return parsed


async def parse_job(text: str, user_id: UUID) -> ParsedJob:
    parsed = await llm.chat_structured(
        ParsedJob,
        [
            {"role": "system", "content": JOB_PROMPT},
            {"role": "user", "content": llm.as_data("job", text)},
        ],
        feature="parse_job",
        user_id=user_id,
        offline=lambda: _offline_job(text),
    )
    if not (parsed.required_skills or parsed.nice_to_have_skills):
        raise UnusableDocument("We could not find any skills in this job description")
    return parsed


# --- Without a language model: rough, but good enough for tests and demos ---


# Headings that end the projects section of a resume.
HEADINGS = re.compile(
    r"(education|experience|work experience|internships?|skills|technical skills|certifications?"
    r"|achievements|awards|publications|activities|extracurricular|languages|interests"
    r"|summary|objective|positions of responsibility|coursework)\b.{0,20}",
    re.I,
)
BULLET = re.compile("^[\u2022\u25cf\u25aa\u25e6\u00b7*\u2013-]\\s*")  # bullets and dashes
NAME_END = re.compile("\\s+[|\u2013\u2014-]\\s+")


def _offline_resume(text: str) -> ParsedResume:
    return ParsedResume(
        skills=matcher.find_known_skills(text),
        projects=_offline_projects(text),
        experience=[],
        education=[],
    )


def _offline_projects(text: str) -> list[Project]:
    """Every project under "Projects": a name line, then bullets or one line of summary."""
    section = re.search(r"^projects?\b[^\n]*\n(.*)", text, re.I | re.M | re.S)
    if not section:
        return []
    found: list[tuple[str, list[str]]] = []  # the name line, then the lines below it
    for raw in section[1].splitlines():
        line = raw.strip()
        if not line:
            continue
        if HEADINGS.fullmatch(line):
            break
        bullet = BULLET.match(line)
        line = BULLET.sub("", line)
        if found and (bullet or line[0].islower() or not found[-1][1]):
            found[-1][1].append(line)  # a bullet, a wrapped line, or the one line of summary
        else:
            found.append((line, []))
    projects = []
    for heading, below in found:
        # "Campus Cart | FastAPI" or "Campus Cart - a marketplace": the name comes first.
        name, *about = NAME_END.split(heading, maxsplit=1)
        summary = " ".join(below) or " ".join(about)  # lines of the resume, for bullet suggestions
        stack = matcher.find_known_skills(f"{heading}\n{summary}")
        projects.append(Project(name=name[:80], stack=stack, summary=summary[:500]))
    return projects


def _offline_job(text: str) -> ParsedJob:
    optional = re.search(r"nice to have|good to have|preferred|bonus|a plus", text, re.I)
    split = optional.start() if optional else len(text)
    required = matcher.find_known_skills(text[:split])
    extra = [skill for skill in matcher.find_known_skills(text[split:]) if skill not in required]
    title = text.strip().splitlines()[0][:100]
    return ParsedJob(title=title, required_skills=required, nice_to_have_skills=extra)
