"""The rules behind the match score. `compare` is pure, so each rule has exact numbers."""

from uuid import uuid4

import pytest

from app.schemas import ParsedJob, ParsedResume, Project
from app.services import matcher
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
