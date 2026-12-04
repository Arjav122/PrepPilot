"""How well a resume fits a job description, and what is missing."""

import re
from dataclasses import dataclass
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import JobDescription, Match, Resume
from app.schemas import ParsedJob, ParsedResume
from app.services import llm

SKILL_SHARE = 0.7  # the rest of the score is how similar the two texts are
REQUIRED_WEIGHT = 2  # a required skill counts twice as much as a nice-to-have
EMBED_CHARS = 8000  # stays below the embedding model's limit in any language

# Other ways to write a skill -> the name we compare by.
SYNONYMS = {
    "js": "javascript",
    "ecmascript": "javascript",
    "ts": "typescript",
    "py": "python",
    "golang": "go",
    "cpp": "c++",
    "c sharp": "c#",
    "dotnet": ".net",
    "asp.net": ".net",
    "reactjs": "react",
    "react.js": "react",
    "nextjs": "next.js",
    "vuejs": "vue",
    "vue.js": "vue",
    "angularjs": "angular",
    "node": "node.js",
    "nodejs": "node.js",
    "expressjs": "express",
    "express.js": "express",
    "springboot": "spring boot",
    "drf": "django rest framework",
    "postgres": "postgresql",
    "postgre sql": "postgresql",
    "mongo": "mongodb",
    "mssql": "sql server",
    "k8s": "kubernetes",
    "ci cd": "ci/cd",
    "cicd": "ci/cd",
    "continuous integration": "ci/cd",
    "aws": "amazon web services",
    "gcp": "google cloud",
    "google cloud platform": "google cloud",
    "microsoft azure": "azure",
    "ml": "machine learning",
    "dl": "deep learning",
    "ai": "artificial intelligence",
    "nlp": "natural language processing",
    "llm": "large language models",
    "llms": "large language models",
    "retrieval augmented generation": "rag",
    "sklearn": "scikit-learn",
    "scikit learn": "scikit-learn",
    "tf": "tensorflow",
    "html5": "html",
    "css3": "css",
    "rest": "rest api",
    "rest apis": "rest api",
    "restful api": "rest api",
    "restful apis": "rest api",
    "dsa": "data structures and algorithms",
    "data structures": "data structures and algorithms",
    "algorithms": "data structures and algorithms",
    "oop": "object-oriented programming",
    "oops": "object-oriented programming",
    "object oriented programming": "object-oriented programming",
    "powerbi": "power bi",
    "ms excel": "excel",
    "microsoft excel": "excel",
    "unix": "linux",
    "tailwindcss": "tailwind css",
    "tailwind": "tailwind css",
}

# Who knows the first also knows the second. Only relations nobody would argue about.
IMPLIES = {
    "postgresql": ("sql",),
    "mysql": ("sql",),
    "sqlite": ("sql",),
    "sql server": ("sql",),
    "oracle": ("sql",),
    "typescript": ("javascript",),
    "react": ("javascript",),
    "next.js": ("react", "javascript"),
    "vue": ("javascript",),
    "angular": ("typescript", "javascript"),
    "node.js": ("javascript",),
    "express": ("node.js", "javascript"),
    "django": ("python",),
    "django rest framework": ("django", "python", "rest api"),
    "flask": ("python",),
    "fastapi": ("python", "rest api"),
    "pandas": ("python",),
    "numpy": ("python",),
    "pytorch": ("deep learning", "machine learning", "python"),
    "tensorflow": ("deep learning", "machine learning"),
    "scikit-learn": ("machine learning", "python"),
    "deep learning": ("machine learning",),
    "spring boot": ("spring", "java"),
    "spring": ("java",),
    "github": ("git",),
    "gitlab": ("git",),
    "github actions": ("ci/cd",),
    "jenkins": ("ci/cd",),
}

KNOWN_SKILLS = (
    {*SYNONYMS.values(), *IMPLIES}
    | {skill for implied in IMPLIES.values() for skill in implied}
    | {"aws", "css", "docker", "git", "graphql", "html", "kafka", "kotlin", "qdrant", "redis"}
    | {"rabbitmq", "rust", "statistics", "swift", "system design", "tableau", "terraform"}
)


def normalise(skill: str) -> str:
    """ "React.js 18" and "ReactJS" are the same skill."""
    name = re.sub(r"\(.*?\)", " ", skill.lower())  # "Amazon Web Services (AWS)"
    name = re.sub(r"\s+", " ", name).strip(" ,;:").rstrip(".")  # ".NET" keeps its dot
    name = re.sub(r"\s+v?\d+(\.\d+)*\+?$", "", name)  # a version at the end
    if name not in SYNONYMS and name.replace("-", " ") in SYNONYMS:
        name = name.replace("-", " ")
    return SYNONYMS.get(name, name)


def known_by(resume: ParsedResume) -> set[str]:
    """Normalised skills from the skill list and all projects, with what they imply."""
    listed = [*resume.skills, *(skill for project in resume.projects for skill in project.stack)]
    skills = {normalise(skill) for skill in listed}
    return skills | {implied for skill in skills for implied in IMPLIES.get(skill, ())}


@dataclass(frozen=True)
class Fit:
    score: int
    matched: list[str]
    missing: list[str]  # required skills first


def compare(resume: ParsedResume, job: ParsedJob, similarity: float) -> Fit:
    """70% weighted share of the job's skills, 30% similarity of the two texts (0 to 1)."""
    known = known_by(resume)
    weights: dict[str, int] = {}
    names: dict[str, str] = {}  # as the job description writes them
    for skills, weight in ((job.required_skills, REQUIRED_WEIGHT), (job.nice_to_have_skills, 1)):
        for skill in skills:
            key = normalise(skill)
            weights.setdefault(key, weight)
            names.setdefault(key, skill)

    total = sum(weights.values())
    overlap = sum(weight for key, weight in weights.items() if key in known) / total if total else 0
    closeness = min(max(similarity, 0.0), 1.0)
    return Fit(
        score=round(100 * (SKILL_SHARE * overlap + (1 - SKILL_SHARE) * closeness)),
        matched=[name for key, name in names.items() if key in known],
        missing=[name for key, name in names.items() if key not in known],
    )


async def similarity(resume_text: str, job_text: str, user_id: UUID) -> float:
    texts = [resume_text[:EMBED_CHARS], job_text[:EMBED_CHARS]]
    a, b = await llm.embed(texts, feature="match", user_id=user_id)
    return sum(x * y for x, y in zip(a, b, strict=True))  # both have length 1


async def find_match(db: AsyncSession, resume_id: UUID, jd_id: UUID) -> Match | None:
    query = select(Match).where(Match.resume_id == resume_id, Match.jd_id == jd_id)
    return (await db.scalars(query)).one_or_none()


async def create_match(db: AsyncSession, resume: Resume, job: JobDescription) -> Match | None:
    """Compare and store. Returns None if the resume or job was deleted in the meantime."""
    user_id = resume.user_id
    await db.commit()  # do not hold a database connection while the model works
    parsed_resume = ParsedResume.model_validate(resume.parsed)
    parsed_job = ParsedJob.model_validate(job.parsed)
    closeness = await similarity(resume.raw_text, job.raw_text, user_id)
    fit = compare(parsed_resume, parsed_job, closeness)
    summary = await focus_summary(parsed_resume, parsed_job, fit, user_id)

    values = {
        "user_id": user_id,
        "resume_id": resume.id,
        "jd_id": job.id,
        "score": fit.score,
        "matched_skills": fit.matched,
        "missing_skills": fit.missing,
        "summary": summary,
    }
    try:
        # A double click can get here twice. The first result wins, and both requests return it.
        await db.execute(insert(Match).values(values).on_conflict_do_nothing())
        await db.commit()
    except IntegrityError:
        await db.rollback()
        return None
    return await find_match(db, resume.id, job.id)


# --- What to focus on ---


class Focus(BaseModel):
    lines: list[str] = Field(
        min_length=3, max_length=3, description="Three sentences of at most 25 words each"
    )


FOCUS_PROMPT = f"""You help a candidate prepare for an interview. {llm.DATA_RULE}

Write three short sentences, addressed as "you": the strongest fit to talk about, naming one of the
candidate's own projects if one fits; the most important gap and how to prepare for it; and one
thing to practise before the interview. Use only the facts given. Be friendly and specific."""


async def focus_summary(resume: ParsedResume, job: ParsedJob, fit: Fit, user_id: UUID) -> str:
    projects = "; ".join(f"{p.name} ({', '.join(p.stack)})" for p in resume.projects[:6])
    facts = (
        f"Job: {job.title}\nMatched skills: {', '.join(fit.matched) or 'none'}\n"
        f"Missing skills, most important first: {', '.join(fit.missing) or 'none'}\n"
        f"Projects: {projects or 'none'}"
    )
    focus = await llm.chat_structured(
        Focus,
        [
            {"role": "system", "content": FOCUS_PROMPT},
            {"role": "user", "content": llm.as_data("facts", facts)},
        ],
        feature="match_summary",
        user_id=user_id,
        offline=lambda: _offline_focus(fit),
    )
    return "\n".join(line.strip() for line in focus.lines)


def _offline_focus(fit: Fit) -> Focus:
    strong = ", ".join(fit.matched[:3]) or "your projects"
    weak = ", ".join(fit.missing[:3])
    gap = f"Read up on {weak} before the interview." if weak else "You cover every listed skill."
    return Focus(
        lines=[
            f"Lead with your experience in {strong}.",
            gap,
            "Practise explaining one project from problem to result in two minutes.",
        ]
    )


def find_known_skills(text: str) -> list[str]:
    """Skills from our own list that appear as whole words, in order of appearance."""
    found: dict[str, int] = {}
    lowered = text.lower()
    for term in KNOWN_SKILLS | set(SYNONYMS):
        if match := re.search(rf"(?<![\w+#.]){re.escape(term)}(?![\w+#])", lowered):
            key = normalise(term)
            found[key] = min(found.get(key, match.start()), match.start())
    return sorted(found, key=lambda skill: found[skill])
