"""Multiple-choice quizzes: which questions, checking answers, and writing new questions.

Answers are checked here and the right option leaves the server only after the user has answered.
"""

import logging
import random
import re
from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import KnowledgeChunk, QuizAttempt, QuizItem, TopicMastery, UsageLog
from app.schemas import QuizOut, QuizQuestion, QuizResult, ReviewItem
from app.services import evaluator, llm, reports
from app.services.interviewer import Conflict

logger = logging.getLogger(__name__)

LEVELS = ("easy", "medium", "hard")
SECONDS = {"easy": 30, "medium": 40, "hard": 45}  # per question, in timed mode
NO_ANSWER = -1
PASS_SHARE = 0.5  # with fewer correct answers, the topic comes up in practice at once
SEEN_DAYS = 7
SOURCES_PER_CALL = 3
WRITE_FEATURE = "quiz_write"


# --- Starting a quiz ---


async def create(
    db: AsyncSession,
    user_id: UUID,
    topic: str,
    difficulty: str,
    count: int,
    mode: str,
    *,
    may_write: bool = True,
) -> QuizAttempt:
    items = await _available(db, user_id, topic, mode)
    wanted = [item for item in items if difficulty in (item.difficulty, "mixed")]
    others = [item for item in items if item not in wanted]
    # New questions are not reviewed yet, so a timed quiz with a real score does without them.
    if len(wanted) < count and mode == "practice" and may_write:
        level = "medium" if difficulty == "mixed" else difficulty
        wanted += await write_items(db, topic, level, count - len(wanted), user_id)
    chosen = [*wanted, *others][:count]
    if not chosen:
        raise Conflict("There are no quiz questions on this topic yet")
    chosen.sort(key=lambda item: LEVELS.index(item.difficulty))
    return await _start(db, user_id, topic, difficulty, mode, [item.id for item in chosen])


async def retry(db: AsyncSession, attempt: QuizAttempt) -> QuizAttempt:
    """A new quiz with the questions that went wrong."""
    if attempt.finished_at is None:
        raise Conflict("Finish this quiz first")
    items = await _load(db, attempt.item_ids)
    wrong = [
        id_
        for id_, answer in zip(attempt.item_ids, attempt.answers, strict=True)
        if id_ in items
        and answer != items[id_].correct_index
        and items[id_].review_status != "rejected"
    ]
    if not wrong:
        raise Conflict("There is nothing to repeat")
    return await _start(db, attempt.user_id, attempt.topic, attempt.difficulty, "practice", wrong)


async def _start(
    db: AsyncSession, user_id: UUID, topic: str, difficulty: str, mode: str, ids: list[UUID]
) -> QuizAttempt:
    attempt = QuizAttempt(
        user_id=user_id,
        topic=topic,
        difficulty=difficulty,
        mode=mode,
        item_ids=ids,
        answers=[None] * len(ids),
    )
    db.add(attempt)
    await db.commit()
    return attempt


async def _available(db: AsyncSession, user_id: UUID, topic: str, mode: str) -> list[QuizItem]:
    """Usable questions in random order, those the user had lately at the end."""
    statuses = ["approved", "pending"] if mode == "practice" else ["approved"]
    query = select(QuizItem).where(QuizItem.topic == topic, QuizItem.review_status.in_(statuses))
    items = list(await db.scalars(query))
    since = datetime.now(UTC) - timedelta(days=SEEN_DAYS)
    lately = select(func.unnest(QuizAttempt.item_ids)).where(
        QuizAttempt.user_id == user_id, QuizAttempt.created_at >= since
    )
    seen = set(await db.scalars(lately))
    random.shuffle(items)
    return sorted(items, key=lambda item: item.id in seen)


async def _load(db: AsyncSession, ids: Collection[UUID]) -> dict[UUID, QuizItem]:
    rows = await db.scalars(select(QuizItem).where(QuizItem.id.in_(ids)))
    return {row.id: row for row in rows}


# --- Answering ---


def option_order(attempt_id: UUID, item_id: UUID) -> list[int]:
    """How the options are shuffled in this quiz. Always the same, so nothing has to be stored."""
    order = [0, 1, 2, 3]
    random.Random(f"{attempt_id}{item_id}").shuffle(order)  # noqa: S311  (no secret)
    return order


async def answer(
    db: AsyncSession, attempt: QuizAttempt, item_id: UUID, choice: int | None
) -> QuizAttempt:
    """Store one answer. After the last one the quiz is finished and scored."""
    # Two clicks at once: the second one waits here and then sees the first answer.
    await db.refresh(attempt, with_for_update=True)
    if item_id not in attempt.item_ids:
        raise Conflict("This question is not part of the quiz")
    position = attempt.item_ids.index(item_id)
    if attempt.answers[position] is not None:
        raise Conflict("This question is already answered")
    picked = NO_ANSWER if choice is None else option_order(attempt.id, item_id)[choice]
    attempt.answers = [
        picked if index == position else old for index, old in enumerate(attempt.answers)
    ]
    if None not in attempt.answers:
        await _finish(db, attempt)
    await db.commit()
    return attempt


async def _finish(db: AsyncSession, attempt: QuizAttempt) -> None:
    items = await _load(db, attempt.item_ids)
    pairs = zip(attempt.item_ids, attempt.answers, strict=True)
    attempt.score = sum(id_ in items and items[id_].correct_index == a for id_, a in pairs)
    attempt.finished_at = datetime.now(UTC)
    attempt.time_taken_s = round((attempt.finished_at - attempt.created_at).total_seconds())
    share = attempt.score / attempt.questions
    await evaluator.update_mastery(db, attempt.user_id, attempt.topic, share * 10)
    if share <= PASS_SHARE:
        await db.execute(
            update(TopicMastery)
            .where(TopicMastery.user_id == attempt.user_id, TopicMastery.topic == attempt.topic)
            .values(due_at=func.least(TopicMastery.due_at, func.now()))
        )


async def describe(db: AsyncSession, attempt: QuizAttempt) -> QuizOut:
    """The quiz as the user may see it now."""
    items = await _load(db, attempt.item_ids)
    notes = await _notes(db, items.values())
    finished = attempt.finished_at is not None

    questions = []
    for id_, given in zip(attempt.item_ids, attempt.answers, strict=True):
        item = items[id_]
        order = option_order(attempt.id, id_)
        result = None
        if finished or (attempt.mode == "practice" and given is not None):
            result = QuizResult(
                correct_choice=order.index(item.correct_index),
                explanation=item.explanation,
                sources=reports.numbered(item.source_ids, notes),
            )
        questions.append(
            QuizQuestion(
                id=id_,
                difficulty=item.difficulty,
                text=item.stem,
                options=[item.options[index] for index in order],
                seconds=SECONDS[item.difficulty] if attempt.mode == "timed" else None,
                generated=item.origin == "generated",
                answered=given is not None,
                choice=None if given in (None, NO_ANSWER) else order.index(given),
                result=result,
            )
        )
    return QuizOut(
        id=attempt.id,
        topic=attempt.topic,
        difficulty=attempt.difficulty,
        mode=attempt.mode,
        score=attempt.score,
        time_taken_s=attempt.time_taken_s,
        created_at=attempt.created_at,
        finished_at=attempt.finished_at,
        questions=questions,
    )


async def _notes(db: AsyncSession, items: Iterable[QuizItem]) -> dict[UUID, KnowledgeChunk]:
    ids = {id_ for item in items for id_ in item.source_ids}
    rows = await db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.id.in_(ids)))
    return {row.id: row for row in rows}


async def for_review(db: AsyncSession, items: Sequence[QuizItem]) -> list[ReviewItem]:
    notes = await _notes(db, items)
    columns = [name for name in ReviewItem.model_fields if name != "sources"]
    return [
        ReviewItem(
            **{name: getattr(item, name) for name in columns},
            sources=reports.numbered(item.source_ids, notes),
        )
        for item in items
    ]


# --- Writing new questions ---


class Draft(BaseModel):
    question: str
    options: list[str] = Field(description="Exactly four")
    correct: int = Field(description="Number of the only correct option, 1 to 4")
    explanation: str = Field(description="One or two sentences on why it is correct")
    sources: list[int] = Field(description="Numbers of the sources that prove it")


class Drafts(BaseModel):
    questions: list[Draft]


class Verdict(BaseModel):
    question: int
    correct: list[int] = Field(description="Numbers of all options that are correct")


class Verdicts(BaseModel):
    verdicts: list[Verdict]


WRITE_PROMPT = f"""You write multiple-choice questions for interview preparation. {llm.DATA_RULE}

Use only facts from the numbered sources. Test understanding, not exact wording.
- Four options of similar length. Exactly one is correct, the others are plausible mistakes.
- Never use "all of the above", "none of the above" or options that combine others.
- The question must make sense without the sources, and must not be one of those that exist.
- Easy asks for a definition, medium for a comparison or a consequence, hard for a small case."""

CHECK_PROMPT = f"""You check multiple-choice questions against their sources. {llm.DATA_RULE}

Solve each question yourself, using only the sources. List every option that is correct. List none
if the sources do not settle it."""


async def write_items(
    db: AsyncSession, topic: str, difficulty: str, count: int, user_id: UUID
) -> list[QuizItem]:
    """New questions from the notes, waiting for review. Can be fewer than wanted, or none."""
    if get_settings().llm_provider == "fake":
        return []  # the offline provider cannot write a question that makes sense
    today = select(func.count()).where(
        UsageLog.feature == WRITE_FEATURE, UsageLog.created_at >= reports.day_start()
    )
    if (await db.scalar(today) or 0) >= get_settings().max_quiz_generations_per_day:
        logger.info("the daily limit for new quiz questions is reached")
        return []

    existing = list(await db.scalars(select(QuizItem).where(QuizItem.topic == topic)))
    chunks = list(await db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.topic == topic)))
    used = Counter(id_ for item in existing for id_ in item.source_ids)
    random.shuffle(chunks)
    chunks = sorted(chunks, key=lambda chunk: used[chunk.id])[:SOURCES_PER_CALL]
    stems = [item.stem for item in existing]
    await db.commit()  # do not hold a database connection while the model works
    if not chunks:
        return []
    try:
        drafts = await _draft(chunks, stems, difficulty, count, user_id)
    except llm.LLMError:
        logger.warning("could not write new quiz questions")
        return []  # a shorter quiz is better than none

    items = [
        QuizItem(
            topic=topic,
            difficulty=difficulty,
            stem=draft.question.strip(),
            options=[option.strip() for option in draft.options],
            correct_index=draft.correct - 1,
            explanation=draft.explanation.strip(),
            source_ids=[chunks[number - 1].id for number in dict.fromkeys(draft.sources)],
            origin="generated",
            review_status="pending",
            kb_version=chunks[0].kb_version,
        )
        for draft in drafts[:count]
    ]
    db.add_all(items)
    await db.commit()
    return items


async def _draft(
    chunks: Sequence[KnowledgeChunk],
    stems: Sequence[str],
    difficulty: str,
    count: int,
    user_id: UUID,
) -> list[Draft]:
    """Written by one model call, checked by our rules, then solved by a second, cheaper call."""
    numbered = [f"[{number}] {chunk.content}" for number, chunk in enumerate(chunks, 1)]
    sources = llm.as_data("sources", "\n\n".join(numbered))
    written = await llm.chat_structured(
        Drafts,
        [
            {"role": "system", "content": WRITE_PROMPT},
            {
                "role": "user",
                "content": f"Write {count} questions. Difficulty: {difficulty}.\n\n{sources}\n\n"
                + llm.as_data("existing", "\n".join(stems)),
            },
        ],
        feature=WRITE_FEATURE,
        user_id=user_id,
        kind="eval",
    )
    known = {_plain(stem) for stem in stems}
    valid: list[Draft] = []
    for draft in written.questions:
        reason = problem(draft, len(chunks), known)
        if reason:
            logger.info("discarded a quiz question: %s", reason)
            continue
        known.add(_plain(draft.question))
        valid.append(draft)
    if not valid:
        return []

    blocks = [
        "\n".join(
            [f"Question {number}: {draft.question}"]
            + [f"{index}. {option}" for index, option in enumerate(draft.options, 1)]
        )
        for number, draft in enumerate(valid, 1)
    ]
    checked = await llm.chat_structured(
        Verdicts,
        [
            {"role": "system", "content": CHECK_PROMPT},
            {
                "role": "user",
                "content": sources + "\n\n" + llm.as_data("questions", "\n\n".join(blocks)),
            },
        ],
        feature="quiz_check",
        user_id=user_id,
    )
    solved = {verdict.question: verdict.correct for verdict in checked.verdicts}
    return [draft for number, draft in enumerate(valid, 1) if solved.get(number) == [draft.correct]]


def problem(draft: Draft, source_count: int, known: Collection[str]) -> str | None:
    """Why this question cannot be used, or None."""
    options = {_plain(option) for option in draft.options}
    if len(draft.options) != 4 or len(options) != 4 or "" in options:
        return "not four different options"
    if not 1 <= draft.correct <= 4:
        return "no correct option"
    if any(
        re.search(r"\b(all|none|both|neither) of (the above|these|them)\b", option)
        for option in options
    ):
        return "an option refers to the others"
    if not draft.sources or not all(1 <= number <= source_count for number in draft.sources):
        return "cites a source that does not exist"
    if not draft.question.strip() or not draft.explanation.strip():
        return "question or explanation is empty"
    if _plain(draft.question) in known:
        return "exists already"
    return None


def _plain(text: str) -> str:
    """For comparing: "A  B-tree." and "a b-tree" are the same option, "C++" and "C" are not."""
    return " ".join(text.lower().split()).rstrip(" .?!")
