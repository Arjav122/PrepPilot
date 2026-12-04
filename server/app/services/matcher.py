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
from app.schemas import Bullet, ParsedJob, ParsedResume, ProjectBullets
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

# In a sentence these are skills only with a capital letter.
ENGLISH_WORDS = {"express", "go", "node", "oracle", "react", "rest", "spring", "swift"}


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


def find_known_skills(text: str, *, sentence: bool = False) -> list[str]:
    """Skills from our own list that appear as whole words, in order of appearance.

    In a `sentence`, "users go to the page" does not mention the language Go.
    """
    found: dict[str, int] = {}
    lowered = text.lower()
    for term in KNOWN_SKILLS | set(SYNONYMS):
        for match in re.finditer(rf"(?<![\w+#.]){re.escape(term)}(?![\w+#])", lowered):
            if sentence and term in ENGLISH_WORDS and text[match.start()].islower():
                continue
            key = normalise(term)
            found[key] = min(found.get(key, match.start()), match.start())
    return sorted(found, key=lambda skill: found[skill])


# --- Better resume bullets ---

MAX_PROJECTS = 4
NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*(?:\s?(?:%|\+|k\b|x\b|ms\b|percent\b))*")


class BulletDraft(BaseModel):
    projects: list[ProjectBullets] = Field(description="Two or three bullets for each project")


BULLETS_PROMPT = f"""You improve the project bullets of a resume for one job. {llm.DATA_RULE}

For each listed project write two or three bullets: a strong verb, what was built, how, and the
impact. Put first what this job asks for and the candidate really used in that project.
- Use only facts from the resume. Never add a technology, a task, a team or a result.
- Never write a number that is not in the resume. Where an impact belongs, leave a placeholder for
  the candidate: [X%], [N users], [X ms].
- A skill that the job wants and the resume lacks stays out, also as "exposure to" or "similar to".
- original: the line of the resume you improve, copied word for word, or empty if there is none.
- improved: one sentence of at most 30 words, without "I".
- why: one short sentence to the candidate as "you"."""


async def improve_bullets(
    resume: Resume, job: JobDescription, match: Match
) -> list[dict[str, object]]:
    """Suggestions for the projects of the resume. What invents something is thrown away."""
    parsed = ParsedResume.model_validate(resume.parsed)
    projects = parsed.projects[:MAX_PROJECTS]
    listed = "\n".join(f"{p.name} ({', '.join(p.stack)}): {p.summary}" for p in projects)
    wanted = f"{job.title}\nUsed by the candidate: {', '.join(match.matched_skills) or 'none'}"
    wanted += f"\nNot in the resume, so never write it: {', '.join(match.missing_skills) or 'none'}"
    draft = await llm.chat_structured(
        BulletDraft,
        [
            {"role": "system", "content": BULLETS_PROMPT},
            {
                "role": "user",
                "content": "\n\n".join(
                    [
                        llm.as_data("job", wanted),
                        llm.as_data("projects", listed),
                        llm.as_data("resume", resume.raw_text),
                    ]
                ),
            },
        ],
        feature="bullets",
        user_id=resume.user_id,
        kind="eval",
        offline=lambda: _offline_bullets(parsed, match.matched_skills),
    )
    result = []
    for entry in draft.projects:
        bullets = [honest(bullet, resume.raw_text, parsed, match) for bullet in entry.bullets]
        if kept := [bullet for bullet in bullets if bullet is not None]:
            result.append(ProjectBullets(project=entry.project, bullets=kept).model_dump())
    if not result:
        raise llm.LLMError("We could not write good bullets this time, please try again")
    return result


def honest(bullet: Bullet, text: str, resume: ParsedResume, match: Match) -> Bullet | None:
    """The bullet without invented numbers, or None if it claims a skill the resume lacks."""
    allowed = known_by(resume) | {
        skill for found in find_known_skills(text) for skill in (found, *IMPLIES.get(found, ()))
    }
    if set(find_known_skills(bullet.improved, sentence=True)) - allowed:
        return None
    lowered = bullet.improved.lower()
    for skill in match.missing_skills:  # also those that are not in our own list
        if normalise(skill) not in allowed and re.search(
            rf"(?<!\w){re.escape(skill.lower())}(?!\w)", lowered
        ):
            return None

    known_numbers = {_plain(number) for number in NUMBER.findall(text)}

    def check(found: re.Match[str]) -> str:
        number = found.group()
        if _plain(number) in known_numbers:
            return number
        return "[X%]" if "%" in _plain(number) else "[X]"

    # A line that is not in the resume was made up, too.
    is_there = " ".join(bullet.original.split()) in " ".join(text.split())
    return Bullet(
        original=bullet.original.strip() if is_there else "",
        improved=NUMBER.sub(check, bullet.improved).strip(),
        why=bullet.why.strip(),
    )


def _plain(number: str) -> str:
    """ "1,200+" and "1200" are the same number, "40 percent" and "40%" too."""
    return re.sub(r"[\s,+]", "", number).replace("percent", "%")


def _offline_bullets(resume: ParsedResume, matched: list[str]) -> BulletDraft:
    """Fills templates with facts of the resume."""
    wanted = {normalise(skill) for skill in matched}
    projects = []
    for project in resume.projects[:MAX_PROJECTS]:
        stack = sorted(project.stack, key=lambda skill: normalise(skill) not in wanted)
        tools = f", using {' and '.join(stack[:2])}" if stack else ""
        bullets = [
            Bullet(
                original=project.summary,
                improved=f"{project.summary.strip().rstrip('.')}{tools}, for [N users].",
                why="You say what it is, how you built it and for how many people.",
            ),
            Bullet(
                original="",
                improved=f"Used {stack[0] if stack else '[your main tool]'} in {project.name} to "
                "[what you built with it], which improved [what you measured] by [X%].",
                why="You show a result. Put in your own facts, and only what you can prove.",
            ),
        ]
        projects.append(ProjectBullets(project=project.name, bullets=bullets))
    return BulletDraft(projects=projects)
