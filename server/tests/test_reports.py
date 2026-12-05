"""The report is calculated from the turns, so its numbers can be checked by hand."""

from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import InterviewSession, KnowledgeChunk, Turn
from app.services import reports
from tests.conftest import Account, KnowledgeFiles


def turn(topic: str, overall: float | None, **values: Any) -> Turn:
    scores = None
    if overall is not None:
        scores = dict.fromkeys(("correctness", "depth", "clarity", "structure"), overall)
        scores["overall"] = overall
    defaults = {"is_followup": False, "used_hint": False, "skipped": False, "source_ids": []}
    return Turn(topic=topic, question="?", scores=scores, **(defaults | values))


def test_a_question_and_its_follow_ups_count_once() -> None:
    turns = [
        turn("dbms", 4.0),
        turn("dbms", 8.0, is_followup=True),
        turn("os", 9.0, used_hint=True),
    ]
    report = reports.build_report(turns, planned=3)
    assert report["overall_score"] == 75  # the mean of 60 and 90, not of 40, 80 and 90
    assert report["answered_questions"] == 2
    assert report["hints_used"] == 1
    assert [(t["topic"], t["score"], t["questions"]) for t in report["topics"]] == [
        ("os", 90, 1),
        ("dbms", 60, 1),
    ]
    assert report["strengths"] == ["Operating systems"]
    assert report["weak_topics"] == []  # 60 is neither strong nor weak


def test_skipped_questions_count_as_zero_but_not_in_the_ratings() -> None:
    report = reports.build_report([turn("os", 8.0), turn("cn", 0.0, skipped=True)], planned=5)
    assert report["overall_score"] == 40
    assert report["skipped"] == 1
    assert report["ratings"]["depth"] == 8.0
    assert report["weak_topics"] == ["Computer networks"]


def test_open_questions_are_left_out() -> None:
    report = reports.build_report([turn("os", None)], planned=5)
    assert report["overall_score"] is None
    assert report["answered_questions"] == 0
    assert reports.next_steps(report, []) == [
        "Answer at least one question to get recommendations."
    ]


async def test_next_steps_name_the_notes_behind_weak_answers(
    db: AsyncSession, account: Account, kb: KnowledgeFiles
) -> None:
    chunk = (
        await db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.source.contains("Deadlocks")))
    ).one()
    session = InterviewSession(
        user_id=account.user.id, type="technical", role="sde", difficulty="easy", num_questions=2
    )
    db.add(session)
    await db.flush()
    weak = turn("os", 3.0, session_id=session.id, index=0, source_ids=[chunk.id, uuid4()])
    db.add(weak)
    await db.commit()

    await reports.finish_session(db, session.id)
    await db.refresh(session)
    assert (session.status, session.overall_score) == ("finished", 30)
    assert session.report is not None
    assert session.report["next_steps"][:2] == [
        "Read the notes on: Deadlocks.",
        "Practise this topic next: Operating systems.",
    ]

    first = session.finished_at
    await reports.finish_session(db, session.id)
    await db.refresh(session)
    assert session.finished_at == first


async def test_nothing_answered_means_abandoned(db: AsyncSession, account: Account) -> None:
    session = InterviewSession(
        user_id=account.user.id, type="hr", role="sde", difficulty="easy", num_questions=2
    )
    db.add(session)
    await db.commit()
    await reports.finish_session(db, session.id)
    await db.refresh(session)
    assert (session.status, session.overall_score) == ("abandoned", None)


def problem(overall: float, rating: float, **values: Any) -> Turn:
    scores = dict.fromkeys(("approach", "complexity", "edge_cases", "communication"), rating)
    defaults = {"is_followup": False, "used_hint": False, "skipped": False, "source_ids": []}
    return Turn(
        topic="dsa_problems",
        question="?",
        scores={**scores, "overall": overall},
        **(defaults | values),
    )


def test_a_coding_problem_counts_its_last_answer() -> None:
    turns = [
        problem(4.0, 4),
        problem(7.0, 7, is_followup=True),
        problem(0.0, 0, is_followup=True, skipped=True),  # a skipped follow-up takes nothing away
        turn("os", 9.0),
    ]
    report = reports.build_report(turns, planned=2)
    assert report["overall_score"] == 80  # the mean of 70 and 90
    assert report["ratings"] == {
        "approach": 7.0,
        "complexity": 7.0,
        "edge_cases": 7.0,
        "communication": 7.0,
        "correctness": 9.0,
        "depth": 9.0,
        "clarity": 9.0,
        "structure": 9.0,
    }
    assert report["topics"][1] == {
        "topic": "dsa_problems",
        "name": "Coding problems",
        "score": 70,
        "questions": 1,
    }


def test_a_skipped_coding_problem_counts_as_zero() -> None:
    report = reports.build_report([problem(0.0, 0, skipped=True)], planned=1)
    assert (report["overall_score"], report["ratings"]) == (0, {})


def test_advice_for_the_weakest_part_of_a_coding_problem() -> None:
    weak = problem(5.0, 7)
    assert weak.scores is not None
    weak.scores["edge_cases"] = 2
    report = reports.build_report([weak], planned=1)
    assert reports.next_steps(report, [])[-1].startswith("Name the empty, the smallest")


def test_speaking_summary_only_from_spoken_answers() -> None:
    spoken = {"duration_s": 60.0, "longest_pause_s": 2.0, "words": 130, "fillers": {"um": 3}}
    turns = [turn("os", 6.0, delivery=spoken), turn("os", 6.0), turn("cn", 7.0, delivery=spoken)]
    summary = reports.build_report(turns, planned=3)["speaking"]
    assert (summary["duration_s"], summary["words_per_minute"]) == (120.0, 130)
    assert (summary["fillers"], summary["fillers_per_minute"]) == ({"um": 6}, 3.0)
    assert reports.build_report([turn("os", 6.0)], planned=1)["speaking"] is None
