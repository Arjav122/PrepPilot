"""Reports, the dashboard and usage figures, calculated from stored rows without a model."""

from collections import defaultdict
from collections.abc import Collection, Sequence
from datetime import UTC, date, datetime, timedelta, timezone
from statistics import mean
from typing import Any
from uuid import UUID

from sqlalchemy import Date, cast, func, literal_column, select, union
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Bookmark,
    InterviewSession,
    KnowledgeChunk,
    PracticeAnswer,
    QuizAttempt,
    TopicMastery,
    Turn,
    UsageLog,
    User,
)
from app.schemas import (
    Dashboard,
    InterviewSummary,
    Mastery,
    QuizSummary,
    SourceOut,
    TrendPoint,
    TurnOut,
    TurnRow,
    Usage,
    UsageDay,
    UsageFeature,
)
from app.services import delivery
from app.services.evaluator import PROBLEMS, TOPIC_NAMES

STRONG = 70
WEAK = 60
IST = timezone(timedelta(hours=5, minutes=30))  # days begin and end in India, where our users are


def day_start(days: int = 0) -> datetime:
    """Midnight in India, when today began or `days` later."""
    today = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0)
    return today + timedelta(days=days)


def group_by_question(turns: Sequence[Turn]) -> list[list[Turn]]:
    """A main question together with its follow-ups."""
    groups: list[list[Turn]] = []
    for turn in turns:
        if turn.is_followup and groups:
            groups[-1].append(turn)
        else:
            groups.append([turn])
    return groups


def counted(group: Sequence[Turn]) -> Sequence[Turn]:
    """The turns that make the score of a question.

    Each rating of a coding problem covers everything said about it so far, so the last one counts.
    """
    answered = [turn for turn in group if not turn.skipped]
    return answered[-1:] if answered and group[0].topic == PROBLEMS else group


def build_report(turns: Sequence[Turn], planned: int) -> dict[str, Any]:
    """Scores from 0 to 100. A question and its follow-ups count as one, whatever their number."""
    done = [turn for turn in turns if turn.scores is not None]
    by_topic: dict[str, list[float]] = defaultdict(list)
    question_scores = []
    by_rating: dict[str, list[float]] = defaultdict(list)
    for group in group_by_question(done):
        turns_that_count = counted(group)
        score = mean(turn.scores["overall"] for turn in turns_that_count if turn.scores) * 10
        for turn in turns_that_count:
            for name, rating in (turn.scores or {}).items():
                if name != "overall" and not turn.skipped:
                    by_rating[name].append(rating)
        question_scores.append(score)
        by_topic[group[0].topic].append(score)

    topics: list[dict[str, Any]] = [
        {"topic": topic, "name": TOPIC_NAMES.get(topic, topic), "score": round(mean(scores))}
        | {"questions": len(scores)}
        for topic, scores in by_topic.items()
    ]
    topics.sort(key=lambda entry: entry["score"], reverse=True)
    spoken = delivery.summarise([turn.delivery for turn in done])
    return {
        "overall_score": round(mean(question_scores)) if question_scores else None,
        "planned_questions": planned,
        "answered_questions": len(question_scores),
        "skipped": sum(turn.skipped for turn in done),
        "hints_used": sum(turn.used_hint for turn in done),
        "ratings": {name: round(mean(values), 1) for name, values in by_rating.items()},
        "speaking": spoken.model_dump() if spoken else None,
        "topics": topics,
        "strengths": [entry["name"] for entry in topics if entry["score"] >= STRONG],
        "weak_topics": [entry["name"] for entry in reversed(topics) if entry["score"] < WEAK],
    }


def next_steps(report: dict[str, Any], notes: Sequence[str]) -> list[str]:
    """Concrete things to do next. `notes` are headings behind the weak answers."""
    steps = [f"Read the notes on: {', '.join(notes)}."] if notes else []
    if report["weak_topics"]:
        steps.append(f"Practise this topic next: {report['weak_topics'][0]}.")
    ratings = report["ratings"]
    if ratings:
        weakest = min(ratings, key=lambda name: ratings[name])
        advice = {
            "correctness": "Compare the facts with the ideal answers and explain them yourself.",
            "depth": "Go one step deeper: say why, name a trade-off and give an example.",
            "clarity": "Start with a one-sentence answer, then explain. Short sentences help.",
            "structure": "Plan the order before you speak. For behavioural questions use STAR.",
            "approach": "Solve it the simple way first, then look for work that is done twice.",
            "complexity": "Finish every approach with its cost in time and memory, and the reason.",
            "edge_cases": "Name the empty, the smallest and the strangest input before you stop.",
            "communication": "Say what you assume, then explain one step at a time.",
        }
        steps.append(advice[weakest])
    return steps or ["Answer at least one question to get recommendations."]


def numbered(source_ids: Sequence[UUID], notes: dict[UUID, KnowledgeChunk]) -> list[SourceOut]:
    """The notes that still exist, with the numbers the ideal answer uses for them."""
    return [
        SourceOut(number=position, source=note.source, content=note.content)
        for position, id_ in enumerate(source_ids, 1)
        if (note := notes.get(id_))
    ]


async def describe_turns(db: AsyncSession, session_id: UUID) -> list[TurnOut]:
    """All turns as the API shows them, with the notes behind each answered question."""
    query = select(Turn).where(Turn.session_id == session_id).order_by(Turn.index)
    turns = (await db.scalars(query)).all()
    ids = {id_ for turn in turns for id_ in turn.source_ids}
    chunks = await db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.id.in_(ids)))
    notes = {chunk.id: chunk for chunk in chunks}

    described = []
    number = 0
    for turn in turns:
        number += not turn.is_followup
        sources = numbered(turn.source_ids, notes)
        row = dict(TurnRow.model_validate(turn))
        # Before the question is answered, the notes would give the answer away.
        visible = sources if turn.scores is not None else []
        spoken = delivery.summarise([turn.delivery]) if turn.scores is not None else None
        described.append(TurnOut(**row, number=number, sources=visible, delivery=spoken))
    return described


async def finish_session(db: AsyncSession, session_id: UUID) -> None:
    """Store the report and close the interview. Doing it again changes nothing."""
    session = await db.get(InterviewSession, session_id, with_for_update=True)
    if session is None or session.status != "active":
        return
    query = select(Turn).where(Turn.session_id == session_id).order_by(Turn.index)
    turns = (await db.scalars(query)).all()
    report = build_report(turns, session.num_questions)

    weak_ids = [
        id_
        for turn in turns
        if turn.scores and turn.scores["overall"] * 10 < WEAK
        for id_ in turn.source_ids[:1]  # the best note
    ]
    sources = await db.scalars(
        select(KnowledgeChunk.source).where(KnowledgeChunk.id.in_(weak_ids)).limit(5)
    )
    report["next_steps"] = next_steps(report, [source.partition("#")[2] for source in sources])

    session.report = report
    session.overall_score = report["overall_score"]
    session.status = "finished" if report["answered_questions"] else "abandoned"
    session.current_turn_id = None
    session.finished_at = datetime.now(UTC)
    await db.commit()


# --- Dashboard ---

TREND_LENGTH = 20


def _day(column: Any) -> Any:
    """The date in India. The zone is no parameter, because GROUP BY needs the same expression."""
    return cast(func.timezone(literal_column("'Asia/Kolkata'"), column), Date)


def streak(days: Collection[date], today: date) -> int:
    """Days in a row up to today. Today may still be empty without ending the streak."""
    day = today if today in days else today - timedelta(days=1)
    length = 0
    while day in days:
        length += 1
        day -= timedelta(days=1)
    return length


def _is_due(row: TopicMastery) -> bool:
    """Worth a reminder: weak, or practised before and up for review. No practice for projects."""
    if row.topic == "project" or row.due_at > datetime.now(UTC):
        return False
    return row.score < STRONG or row.interval_days > 0


async def dashboard(db: AsyncSession, user_id: UUID) -> Dashboard:
    mine = select(InterviewSession).where(InterviewSession.user_id == user_id)
    finished = mine.where(InterviewSession.status == "finished")
    newest = finished.order_by(InterviewSession.finished_at.desc()).limit(TREND_LENGTH)
    trend = (await db.scalars(newest)).all()
    recent = await db.scalars(mine.order_by(InterviewSession.created_at.desc()).limit(5))
    mastery = await db.scalars(
        select(TopicMastery).where(TopicMastery.user_id == user_id).order_by(TopicMastery.score)
    )

    today = day_start()
    monday = today - timedelta(days=today.weekday())
    this_week = finished.where(InterviewSession.finished_at >= monday)
    active_days = union(
        finished.with_only_columns(_day(InterviewSession.finished_at)),
        select(_day(PracticeAnswer.created_at)).where(PracticeAnswer.user_id == user_id),
        select(_day(QuizAttempt.finished_at)).where(
            QuizAttempt.user_id == user_id, QuizAttempt.finished_at.is_not(None)
        ),
    )
    quizzes = await db.scalars(
        select(QuizAttempt)
        .where(QuizAttempt.user_id == user_id)
        .order_by(QuizAttempt.created_at.desc())
        .limit(3)
    )
    to_revise = select(func.count()).where(
        Bookmark.user_id == user_id, Bookmark.status == "to_revise"
    )
    practised = select(func.count(PracticeAnswer.question_id.distinct())).where(
        PracticeAnswer.user_id == user_id, PracticeAnswer.created_at >= today
    )
    return Dashboard(
        trend=[TrendPoint.model_validate(session) for session in reversed(trend)],
        mastery=[
            Mastery(
                topic=row.topic,
                name=TOPIC_NAMES.get(row.topic, row.topic),
                score=round(row.score),
                attempts=row.attempts,
                due=_is_due(row),
            )
            for row in mastery
        ],
        interviews_this_week=await db.scalar(select(func.count()).select_from(this_week.subquery()))
        or 0,
        streak_days=streak(set((await db.scalars(active_days)).all()), today.date()),
        practised_today=await db.scalar(practised) or 0,
        recent=[InterviewSummary.model_validate(session) for session in recent],
        recent_quizzes=[QuizSummary.model_validate(quiz) for quiz in quizzes],
        to_revise=await db.scalar(to_revise) or 0,
    )


# --- Usage ---

CACHED_FEATURES = ("retrieval", "match")  # these look into the cache before they call a model


async def usage(db: AsyncSession, days: int) -> Usage:
    since = day_start(days=1 - days)
    recent = UsageLog.created_at >= since
    lookup = UsageLog.feature.in_(CACHED_FEATURES)
    by_day = await db.execute(
        select(
            _day(UsageLog.created_at),
            func.count(),
            func.sum(UsageLog.cost_usd),
            func.count().filter(lookup, UsageLog.cache_hit),
            func.count().filter(lookup),
        )
        .where(recent)
        .group_by(_day(UsageLog.created_at))
    )
    found = {day: tuple(values) for day, *values in by_day}
    calendar = [since.date() + timedelta(days=number) for number in range(days)]

    features = await db.execute(
        select(
            UsageLog.feature,
            UsageLog.model,
            func.count().label("calls"),
            func.sum(UsageLog.prompt_tokens).label("prompt_tokens"),
            func.sum(UsageLog.completion_tokens).label("completion_tokens"),
            func.sum(UsageLog.cost_usd).label("cost_usd"),
            func.coalesce(
                func.round(func.avg(UsageLog.latency_ms).filter(~UsageLog.cache_hit)), 0
            ).label("avg_latency_ms"),
        )
        .where(recent)
        .group_by(UsageLog.feature, UsageLog.model)
        .order_by(func.sum(UsageLog.cost_usd).desc(), func.count().desc())
    )
    started = select(func.count()).select_from(InterviewSession)
    return Usage(
        days=[
            UsageDay(day=day, calls=calls, cost_usd=cost, cache_hits=hits, cache_lookups=lookups)
            for day in calendar
            for calls, cost, hits, lookups in [found.get(day, (0, 0.0, 0, 0))]
        ],
        features=[UsageFeature.model_validate(row) for row in features],
        users=await db.scalar(select(func.count()).select_from(User)) or 0,
        interviews=await db.scalar(started.where(InterviewSession.created_at >= since)) or 0,
    )
