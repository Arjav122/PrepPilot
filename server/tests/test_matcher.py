"""The rules behind the match score. `compare` is pure, so each rule has exact numbers."""

from typing import Any
from uuid import uuid4

import pytest

from app.models import JobDescription, Match, Resume
from app.schemas import Bullet, ParsedJob, ParsedResume, Project, ProjectBullets
from app.services import llm, matcher
from app.services.matcher import IMPLIES, KNOWN_SKILLS, SYNONYMS, compare, normalise


def resume(*skills: str, stack: list[str] | None = None) -> ParsedResume:
    projects = [Project(name="P", stack=stack, summary="")] if stack else []
    return ParsedResume(skills=list(skills), projects=projects, experience=[], education=[])


def job(required: list[str], nice: list[str] | None = None) -> ParsedJob:
    return ParsedJob(title="T", required_skills=required, nice_to_have_skills=nice or [])


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("JS", "javascript"),
        ("React.js 18", "react"),
        (" ReactJS ", "react"),
        ("Python 3.12", "python"),
        ("K8s", "kubernetes"),
        ("ML", "machine learning"),
        ("Amazon Web Services (AWS)", "amazon web services"),
        ("AWS", "amazon web services"),
        ("REST APIs", "rest api"),
        ("CI-CD", "ci/cd"),
        ("C++", "c++"),
        ("C#", "c#"),
        (".NET", ".net"),
        ("Node.js", "node.js"),
        ("scikit-learn", "scikit-learn"),
        ("Dynamic Programming", "dynamic programming"),
        ("Something Unknown", "something unknown"),
    ],
)
def test_normalise(written: str, expected: str) -> None:
    assert normalise(written) == expected


def test_vocabulary_is_consistent() -> None:
    for name in (*KNOWN_SKILLS - {"aws"}, *SYNONYMS.values()):
        assert normalise(name) == name
    for skill, implied in IMPLIES.items():
        # `known_by` looks only one step ahead, so every entry must list the further steps too.
        assert {far for near in implied for far in IMPLIES.get(near, ())} <= set(implied), skill


def test_required_skills_count_twice() -> None:
    wanted = job(["Python", "Kubernetes"], ["Kafka"])
    assert compare(resume("python"), wanted, 0).score == round(70 * 2 / 5)
    assert compare(resume("kafka"), wanted, 0).score == round(70 * 1 / 5)
    assert compare(resume("python", "k8s", "kafka"), wanted, 0).score == 70


def test_text_similarity_is_the_other_30_percent() -> None:
    assert compare(resume("python"), job(["python"]), 1).score == 100
    assert compare(resume("python"), job(["python"]), 0.5).score == 85
    assert compare(resume("python"), job(["rust"]), 0.5).score == 15
    # Rounding errors and opposite vectors stay inside 0 to 100.
    assert compare(resume("python"), job(["python"]), 1.0000001).score == 100
    assert compare(resume("python"), job(["rust"]), -0.2).score == 0


def test_lists_use_the_words_of_the_job_and_put_required_first() -> None:
    fit = compare(resume("js"), job(["Go", "JavaScript", "golang"], ["Kafka", "GO"]), 0)
    assert fit.matched == ["JavaScript"]
    assert fit.missing == ["Go", "Kafka"]


def test_project_stack_and_implied_skills_count() -> None:
    fit = compare(resume(stack=["FastAPI", "Postgres"]), job(["Python", "SQL", "REST API"]), 0)
    assert fit.missing == []
    # Not the other way round: knowing SQL does not mean knowing PostgreSQL.
    assert compare(resume("sql"), job(["PostgreSQL"]), 0).missing == ["PostgreSQL"]


def test_job_without_skills_does_not_crash() -> None:
    assert compare(resume("python"), job([]), 0.4).score == 12


async def test_similar_texts_are_closer() -> None:
    text = "python backend developer with sql"
    same = await matcher.similarity(text, text, uuid4())
    other = await matcher.similarity(text, "pastry chef in a hotel kitchen", uuid4())
    assert same == pytest.approx(1)
    assert other < 0.3


# --- Resume bullets ---

TEXT = """Projects
Campus Cart - a marketplace with FastAPI and PostgreSQL
Built the API for 1,200+ students and cut page load time by 40%."""
CART = ParsedResume(
    skills=["Python", "FastAPI", "PostgreSQL"],
    projects=[
        Project(name="Campus Cart", stack=["FastAPI", "PostgreSQL"], summary="A marketplace.")
    ],
    experience=[],
    education=[],
)


def found(**values: Any) -> Match:
    return Match(
        matched_skills=["python", "postgresql"],
        missing_skills=["kubernetes", "Terraform Cloud"],
        **values,
    )


def bullet(improved: str, original: str = "") -> Bullet:
    return Bullet(original=original, improved=improved, why="Shows the result.")


@pytest.mark.parametrize(
    "improved",
    [
        "Deployed Campus Cart on Kubernetes.",  # in our list, not in the resume
        "Provisioned servers with terraform cloud.",  # missing for the job, not in our list
        "Built a Java client for the API.",
    ],
)
def test_bullets_with_skills_the_resume_lacks_are_dropped(improved: str) -> None:
    assert matcher.honest(bullet(improved), TEXT, CART, found()) is None


def test_skills_the_resume_implies_and_plain_words_are_allowed() -> None:
    kept = "Built a REST API in Python that lets students go from search to checkout."
    assert matcher.honest(bullet(kept), TEXT, CART, found()) is not None


def test_numbers_not_in_the_resume_become_placeholders() -> None:
    improved = "Served 1200 students in 3 cities, 40 percent faster, and cut costs by 25%."
    result = matcher.honest(bullet(improved), TEXT, CART, found())
    assert result is not None
    assert (
        result.improved
        == "Served 1200 students in [X] cities, 40 percent faster, and cut costs by [X%]."
    )


def test_an_original_line_must_be_in_the_resume() -> None:
    real = "Built the API for 1,200+ students and  cut page load time by 40%."
    assert matcher.honest(bullet("Built it.", real), TEXT, CART, found()).original == real  # type: ignore[union-attr]
    made_up = matcher.honest(bullet("Built it.", "Led a team of five."), TEXT, CART, found())
    assert made_up is not None
    assert made_up.original == ""


async def test_improver_keeps_only_honest_bullets(monkeypatch: pytest.MonkeyPatch) -> None:
    drafts = [
        ProjectBullets(
            project="Campus Cart",
            bullets=[bullet("Ran it on Kubernetes."), bullet("Built the API for 500 students.")],
        ),
        ProjectBullets(project="Invented", bullets=[bullet("Used Kubernetes.")]),
    ]

    async def model(*args: object, **kwargs: object) -> matcher.BulletDraft:
        return matcher.BulletDraft(projects=drafts)

    monkeypatch.setattr(llm, "chat_structured", model)
    resume = Resume(user_id=uuid4(), raw_text=TEXT, parsed=CART.model_dump())
    job = JobDescription(title="Backend")
    result = await matcher.improve_bullets(resume, job, found())
    assert result == [
        {
            "project": "Campus Cart",
            "bullets": [
                {
                    "original": "",
                    "improved": "Built the API for [X] students.",
                    "why": "Shows the result.",
                }
            ],
        }
    ]

    drafts.pop(0)
    with pytest.raises(llm.LLMError, match="could not write good bullets"):
        await matcher.improve_bullets(resume, job, found())


async def test_offline_bullets_use_only_the_resume() -> None:
    resume = Resume(user_id=uuid4(), raw_text=TEXT, parsed=CART.model_dump())
    result = await matcher.improve_bullets(resume, JobDescription(title="Backend"), found())
    bullets = result[0]["bullets"]
    assert isinstance(bullets, list)
    assert bullets[0]["improved"] == "A marketplace, using PostgreSQL and FastAPI, for [N users]."
    assert "[X%]" in bullets[1]["improved"]
