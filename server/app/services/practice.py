"""Five questions a day from the topics that need it, with spaced repetition.

A topic that went well comes back after a longer and longer time, a weak one tomorrow. This is a
small version of the SM-2 method, which flashcard apps use, per topic instead of per card.
"""

import hashlib
import json
from collections.abc import Collection, Mapping, Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Bookmark,
    InterviewSession,
    KnowledgeChunk,
    PracticeAnswer,
    Question,
    TopicMastery,
)
from app.schemas import PracticeQuestion, PracticeResult
from app.services import cache, evaluator, interviewer, reports, retriever
from app.services.evaluator import AnsweredQuestion

SET_SIZE = 5
REVISION_PER_DAY = 2  # questions from the user's own revision list
TOPICS_PER_DAY = 3  # enough to mix, few enough to get better at one of them
PASS_MARK = 5.0  # of 10, a worse answer brings the topic back tomorrow
MIN_EASE = 1.3
MAX_INTERVAL = 60  # days
LEVELS = ("easy", "medium", "hard")
IMPORTANCE = ("high", "medium", "low")


# --- Today's questions ---


async def today(db: AsyncSession, user_id: UUID) -> list[PracticeQuestion]:
    """The same questions all day, with the answers given so far."""
    finished = await db.scalar(
        select(func.count())
        .select_from(InterviewSession)
        .where(InterviewSession.user_id == user_id, InterviewSession.status == "finished")
    )
    # The number of interviews is in the key, because each one can show new weak topics.
    key = f"practice:{user_id}:{reports.day_start():%Y-%m-%d}:{finished}"
    answers = await _answers_today(db, user_id)
    ids = [UUID(id_) for id_ in json.loads(await cache.get(key) or "[]")]
    questions = await _load(db, ids)
    if not ids or len(questions) < len(ids):  # a re-ingest can delete questions
        ids = await _choose(db, user_id, list(answers))
        questions = await _load(db, ids)
        wait = (reports.day_start(days=1) - datetime.now(UTC)).total_seconds()
        await cache.put(key, json.dumps([str(id_) for id_ in ids]), int(wait) + 1)
    return [
        PracticeQuestion(
            id=question.id,
            topic=question.topic,
            difficulty=question.difficulty,
            text=question.text,
            result=await describe(db, answers[question.id]) if question.id in answers else None,
        )
        for question in (questions[id_] for id_ in ids)
    ]


async def _answers_today(db: AsyncSession, user_id: UUID) -> dict[UUID, PracticeAnswer]:
    """The last answer to each question, in the order in which the questions were answered."""
    rows = await db.scalars(
        select(PracticeAnswer)
        .where(PracticeAnswer.user_id == user_id, PracticeAnswer.created_at >= reports.day_start())
        .order_by(PracticeAnswer.created_at)
    )
    return {row.question_id: row for row in rows}


async def _load(db: AsyncSession, ids: Collection[UUID]) -> dict[UUID, Question]:
    rows = await db.scalars(select(Question).where(Question.id.in_(ids)))
    return {row.id: row for row in rows}


async def _choose(db: AsyncSession, user_id: UUID, answered: Sequence[UUID]) -> list[UUID]:
    """What was answered today, then the user's revision list, then what the topics need."""
    role = await db.scalar(
        select(InterviewSession.role)
        .where(InterviewSession.user_id == user_id)
        .order_by(InterviewSession.created_at.desc())
        .limit(1)
    )
    mastery = await db.scalars(select(TopicMastery).where(TopicMastery.user_id == user_id))
    questions = (await db.scalars(select(Question))).all()
    seen = await retriever.recent_source_ids(db, user_id)
    marked = await db.scalars(
        select(Bookmark.question_id)
        .where(Bookmark.user_id == user_id, Bookmark.status == "to_revise")
        .order_by(Bookmark.created_at)
    )
    revise = [id_ for id_ in marked if id_ not in seen][:REVISION_PER_DAY]
    kept = list(dict.fromkeys([*answered, *revise]))[:SET_SIZE]
    new = pick(
        [question for question in questions if question.id not in kept],
        {row.topic: row for row in mastery},
        role or "sde",
        seen,
        SET_SIZE - len(kept),
        seed=f"{user_id}{reports.day_start():%Y-%m-%d}",
    )
    return kept + [question.id for question in new]


def topic_order(mastery: Mapping[str, TopicMastery], role: str, now: datetime) -> list[str]:
    """Topics that are due, weakest first, then new ones for this role, then the rest."""
    known = sorted(mastery, key=lambda topic: mastery[topic].score)
    due = [topic for topic in known if mastery[topic].due_at <= now]
    new = [topic for topic in [*interviewer.ROLE_TOPICS[role], "hr"] if topic not in mastery]
    return [*due, *new, *(topic for topic in known if topic not in due)]


def pick(
    questions: Sequence[Question],
    mastery: Mapping[str, TopicMastery],
    role: str,
    seen: Collection[UUID],
    count: int,
    seed: str,
) -> list[Question]:
    """Take turns between the first topics. In a topic, the best question comes first."""

    def rank(question: Question) -> tuple[bool, bool, int, int, str]:
        known = mastery.get(question.topic)
        score = known.score if known else 0
        wanted = 0 if score < 50 else 1 if score < 75 else 2
        return (
            question.id in seen,  # better a question from last week than none
            not {role, "all"} & set(question.role_tags),
            abs(LEVELS.index(question.difficulty) - wanted),
            IMPORTANCE.index(question.importance),
            hashlib.sha256(f"{seed}{question.id}".encode()).hexdigest(),  # another mix every day
        )

    by_topic: dict[str, list[Question]] = {}
    for question in sorted(questions, key=rank):
        by_topic.setdefault(question.topic, []).append(question)
    order = [t for t in topic_order(mastery, role, datetime.now(UTC)) if t in by_topic]
    first = [by_topic[topic] for topic in order[:TOPICS_PER_DAY]]
    chosen = [group[i] for i in range(count) for group in first if i < len(group)]
    chosen += [by_topic[topic][0] for topic in order[TOPICS_PER_DAY:]]
    return chosen[:count]


# --- Answering ---


async def answer(db: AsyncSession, user_id: UUID, question: Question, text: str) -> PracticeResult:
    chunks = await retriever.search_chunks(
        db, question.text, k=interviewer.SOURCES_PER_QUESTION, user_id=user_id
    )
    await db.commit()  # do not hold a database connection while the model works
    result = await evaluator.evaluate(
        AnsweredQuestion(
            question=question.text,
            answer=text,
            topic=question.topic,
            key_points=evaluator.reference_points(question.key_points, question.meta),
            model_answer=question.model_answer,
            sources=[chunk.content for chunk in chunks],
        ),
        user_id,
    )
    row = PracticeAnswer(
        user_id=user_id,
        question_id=question.id,
        answer_text=text,
        scores=result.scores,
        feedback=result.feedback,
        ideal_answer=result.ideal_answer,
        source_ids=[chunk.id for chunk in chunks],
    )
    db.add(row)
    await evaluator.update_mastery(db, user_id, question.topic, result.scores["overall"])
    await _schedule(db, user_id, question.topic, result.scores["overall"])
    await db.commit()
    return await describe(db, row)


async def _schedule(db: AsyncSession, user_id: UUID, topic: str, score: float) -> None:
    """Decide when the topic comes back. The caller commits."""
    row = await db.get_one(
        TopicMastery, (user_id, topic), with_for_update=True, populate_existing=True
    )
    if row.due_at > datetime.now(UTC) and score > PASS_MARK:
        return  # practising ahead of time must not push the topic further and further away
    row.ease, row.interval_days = next_review(row.ease, row.interval_days, score)
    row.due_at = reports.day_start(days=row.interval_days)


def next_review(ease: float, interval: int, score: float) -> tuple[float, int]:
    """SM-2: the new ease and the days until the next review, after an answer with 0 to 10 points.

    `ease` is the factor by which the time grows. Good answers raise it a little, bad ones lower it.
    """
    quality = score / 2  # SM-2 grades answers from 0 to 5
    if score <= PASS_MARK:
        interval = 1
    elif interval < 3:
        interval = 1 if interval == 0 else 3
    else:
        interval = min(round(interval * ease), MAX_INTERVAL)
    ease += 0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)
    return max(round(ease, 2), MIN_EASE), interval


async def describe(db: AsyncSession, row: PracticeAnswer) -> PracticeResult:
    notes = await db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.id.in_(row.source_ids)))
    return PracticeResult(
        answer_text=row.answer_text,
        scores=row.scores,  # type: ignore[arg-type]  # validated by the schema
        feedback=row.feedback,
        ideal_answer=row.ideal_answer,
        sources=reports.numbered(row.source_ids, {note.id: note for note in notes}),
    )
