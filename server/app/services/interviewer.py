"""The interviewer: a LangGraph graph that asks, waits, evaluates and decides.

    plan -> ready -> ask -> wait -> evaluate -> decide -> ready (follow-up or next question)
                             ^  |                     `-> finish
                             hint

One interview is one thread. The graph pauses in `ready` until the browser opens the stream, so the
question can be shown while it is written, and in `wait` until the user replies. Its state is saved
in Postgres after every step, so an interview survives a page reload or a server restart.

`durability="sync"` means a step starts only after the one before it is saved.

The tables `interview_sessions` and `turns` hold what the rest of the app needs. A step can run
twice if the server stops between saving its row and saving the graph, so each step first checks
whether its row is already there.
"""

import asyncio
import json
import logging
import operator
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from itertools import cycle, islice
from pathlib import Path
from time import monotonic
from typing import Annotated, Any, Literal, NotRequired, TypedDict
from uuid import UUID

import anyio
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, StreamWriter, interrupt
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import SessionLocal
from app.models import (
    InterviewSession,
    JobDescription,
    KnowledgeChunk,
    Question,
    Resume,
    TopicMastery,
    Turn,
    User,
)
from app.schemas import ParsedJob, ParsedResume
from app.services import evaluator, llm, matcher, reports, retriever
from app.services.evaluator import PROBLEMS, TOPIC_NAMES, AnsweredQuestion
from app.services.vectorstore import SearchError

logger = logging.getLogger(__name__)

MAX_FOLLOWUPS = 2
SOURCES_PER_QUESTION = 3
BUSY = timedelta(minutes=5)  # longer than the slowest model call with all its retries
STREAM_PATIENCE = 30.0  # seconds a stream waits, for example for the one before a page reload
PRESETS_FILE = Path(__file__).parents[2] / "knowledge" / "presets.json"

ROLE_NAMES = {
    "sde": "software engineer",
    "backend": "backend developer",
    "frontend": "frontend developer",
    "data_analyst": "data analyst",
    "ml_engineer": "machine learning engineer",
}
ROLE_TOPICS = {
    "sde": ["dsa", "dbms", "os", "oop", "cn", "system_design"],
    "backend": ["dbms", "cn", "system_design", "dsa", "os", "python"],
    "frontend": ["javascript_web", "cn", "dsa", "oop"],
    "data_analyst": ["dbms", "ml_basics", "python"],
    "ml_engineer": ["ml_basics", "python", "dsa", "dbms"],
}
# What to ask about a project, with a hint for each.
ANGLES = [
    (
        "design choice",
        "Why did you build {name} the way you did? Pick one design choice and explain it.",
        "Compare your choice with one real alternative.",
    ),
    (
        "trade-off",
        "Which trade-off did you make in {name}, and what did it cost you?",
        "Every choice gives something up: speed, simplicity, cost or flexibility.",
    ),
    (
        "scaling",
        "What would break first in {name} if it had ten times as many users?",
        "Follow one request through the system and look for the slowest part.",
    ),
    (
        "failure and debugging",
        "Tell me about the hardest bug or failure in {name}. How did you find the cause?",
        "Describe what you saw, what you suspected and how you checked it.",
    ),
    (
        "what you would change",
        "What would you do differently if you started {name} again today?",
        "Think of something you learned too late.",
    ),
]

# Follow-ups without a model, when the evaluator named no missing point.
OFFLINE_FOLLOWUPS = [
    "Can you give me a concrete example?",
    "How would you know that it worked? What would you measure?",
]

# Follow-ups of a coding problem and their hints. How to do better depends on the problem.
STEP_QUESTIONS = {
    "complexity": "What does your approach cost in time and in memory, and why?",
    "edge_cases": "Which inputs could break it, and what happens with them?",
}
STEP_HINTS = {
    "complexity": "Count how often each element is looked at, and what you keep in memory.",
    "edge_cases": "Try the smallest inputs, repeated values and the extremes.",
    "optimisation": "Look for work that is done more than once. What could you remember instead?",
}


class Conflict(Exception):
    """The interview or quiz is not in a state where this is possible. Shown as a 409."""


class PlanItem(TypedDict):
    topic: str
    difficulty: str
    text: str
    key_points: list[str]
    model_answer: str
    hints: list[str]
    question_id: str | None  # from the question bank
    about: str  # facts about the project, for project questions
    steps: NotRequired[dict[str, str]]  # follow-ups, for coding problems


class InterviewState(TypedDict, total=False):
    session_id: str
    user_id: str
    role: str
    slots: list[tuple[str, str]]  # topic and difficulty of each question
    projects: list[dict[str, Any]]
    gaps: list[str]  # skills the job asks for and the resume lacks

    plan: list[PlanItem]
    item: int  # position in the plan
    followups: int  # asked so far for this item
    step: str | None  # of a coding problem: the last follow-up, see evaluator.STEPS
    hinted: bool  # of a coding problem: a hint was used in any of its parts
    source_ids: list[str]  # notes for this item
    exchange: list[tuple[str, str]]  # questions and answers of this item
    reply: dict[str, str]  # what the user did last: answer, skip or hint
    scores: dict[str, float]  # of the last answer
    missing: str  # what the last answer left out

    # Nodes append to these and never replace them.
    turns: Annotated[list[str], operator.add]
    overall: Annotated[list[float], operator.add]


# --- Planning ---


@lru_cache
def presets() -> list[dict[str, Any]]:
    loaded: list[dict[str, Any]] = json.loads(PRESETS_FILE.read_text(encoding="utf-8"))
    return loaded


def plan_slots(
    type_: str, role: str, difficulty: str, count: int, weak: Sequence[str] = ()
) -> list[tuple[str, str]]:
    """Topic and difficulty of each question. Weak topics come first, and the start is easier."""
    technical = sorted(ROLE_TOPICS[role], key=lambda topic: topic not in weak)
    if type_ == "hr":
        topics = ["hr"] * count
    elif type_ == "dsa_approach":
        topics = [PROBLEMS] * count
    elif type_ == "project_deep_dive":
        topics = ["project"] * count
    elif type_ == "mixed":
        topic = cycle(technical)
        pattern = cycle(["technical", "project", "technical", "hr"])
        topics = [next(topic) if p == "technical" else p for p in islice(pattern, count)]
    else:
        projects = max(1, count // 4)
        topics = [*islice(cycle(technical), count - projects), *["project"] * projects]
    first = {"hard": "medium"}.get(difficulty, "easy")
    return [(topic, first if i == 0 else difficulty) for i, topic in enumerate(topics)]


async def plan(state: InterviewState) -> InterviewState:
    """Choose all questions now, so the interview covers the topics it should."""
    user_id = UUID(state["user_id"])
    projects = state["projects"]
    slots = _fit_projects(state["slots"], projects, state["role"])

    items: list[PlanItem] = []
    project_count = sum(topic == "project" for topic, _ in slots)
    async with SessionLocal() as db:
        recent = await retriever.recent_source_ids(db, user_id)
        chosen: set[UUID] = set()
        for topic, difficulty in slots:
            if topic == "project":
                number = sum(item["topic"] == "project" for item in items)
                items.append(_project_item(projects, number, project_count, difficulty))
                continue
            question = await _pick_question(db, state, topic, difficulty, chosen, recent)
            chosen.add(question.id)
            items.append(_bank_item(question))
    return {"plan": items, "item": 0, "followups": 0, "exchange": [], "source_ids": []}


def _bank_item(question: Question) -> PlanItem:
    item: PlanItem = {
        "topic": question.topic,
        "difficulty": question.difficulty,
        "text": question.text,
        "key_points": evaluator.reference_points(question.key_points, question.meta),
        "model_answer": question.model_answer,
        "hints": [f"Think about this: {point}" for point in question.key_points],
        "question_id": str(question.id),
        "about": "",
    }
    if question.topic == PROBLEMS:
        item["hints"] = [question.meta["hint"]]
        item["steps"] = {**STEP_QUESTIONS, "optimisation": question.meta["optimisation"]}
    return item


async def _pick_question(
    db: AsyncSession,
    state: InterviewState,
    topic: str,
    difficulty: str,
    chosen: set[UUID],
    recent: set[UUID],
) -> Question:
    """The best new question. Give up wishes one by one if the bank has nothing left."""
    role = state["role"]
    query = f"{TOPIC_NAMES[topic]} for a {ROLE_NAMES[role]}. {', '.join(state['gaps'])}".strip()
    attempts: list[dict[str, Any]] = [
        {"difficulty": difficulty, "role": role, "exclude": chosen | recent},
        {"role": role, "exclude": chosen | recent},
        {"exclude": chosen | recent},
        {"exclude": chosen},  # better a question from last week than none
    ]
    user_id = UUID(state["user_id"])
    for wishes in attempts:
        found = await retriever.search_questions(
            db, query, topic=topic, k=1, user_id=user_id, **wishes
        )
        if found:
            return found[0]
    used_up = await retriever.search_questions(db, query, topic=topic, k=1, user_id=user_id)
    if not used_up:
        raise SearchError(f"The question bank has nothing about {topic}")
    # Long interviews: every question on this topic is in the plan, so borrow from the role.
    for other in ROLE_TOPICS[role]:
        found = await retriever.search_questions(
            db, TOPIC_NAMES[other], topic=other, k=1, user_id=user_id, exclude=chosen
        )
        if found:
            return found[0]
    return used_up[0]


def _fit_projects(
    slots: list[tuple[str, str]], projects: list[dict[str, Any]], role: str
) -> list[tuple[str, str]]:
    """Each project has one question per angle. Slots beyond that get the topics of the role."""
    room = len(projects) * len(ANGLES)
    spare = cycle(ROLE_TOPICS[role])
    fitted = []
    for topic, level in slots:
        if topic == "project":
            if room:
                room -= 1
            else:
                topic = next(spare)
        fitted.append((topic, level))
    return fitted


def _project_item(
    projects: list[dict[str, Any]], number: int, total: int, difficulty: str
) -> PlanItem:
    """Every project in turn, several angles each, like a real interviewer."""
    used = projects[:total]
    base, extra = divmod(total, len(used))
    index = start = 0
    while number >= start + base + (index < extra):  # find the project of this question
        start += base + (index < extra)
        index += 1
    project = used[index]
    # Projects start at different angles, so one question each still differs.
    angle, question, hint = ANGLES[(number - start + index) % len(ANGLES)]
    facts = [
        f"Angle: {angle}",
        f"Project: {project['name']}",
        f"Stack: {', '.join(project['stack'])}",
        project["summary"],
    ]
    return {
        "topic": "project",
        "difficulty": difficulty,
        "text": question.format(name=project["name"]),
        "key_points": [],
        "model_answer": "",
        "hints": [hint],
        "question_id": None,
        "about": "\n".join(facts),
    }


# --- Asking ---

ASK_PROMPT = f"""You are a friendly, professional interviewer for a {{role}} position.
{llm.DATA_RULE}

Write only the words you say next: one question, one to three sentences, no lists, no greeting, and
never an answer or a hint.
- For a planned question: ask it in natural spoken words and keep its meaning.
- If facts about the candidate's project are given, be specific: keep the angle of the planned
  question, but ask it about one technology or feature from the facts, if possible one that was not
  asked about yet. For example, why this database and not a common alternative.
- For a follow-up: react in a few words to the last answer, then ask about the missing point without
  naming the solution.
Do not repeat a question from the list of earlier ones."""


async def ready(state: InterviewState) -> InterviewState:
    """Pause until the browser is there to receive the question."""
    interrupt("ready")
    return {}


async def ask(state: InterviewState, writer: StreamWriter) -> InterviewState:
    session_id, user_id = UUID(state["session_id"]), UUID(state["user_id"])
    index = len(state.get("turns", []))
    item = state["plan"][state["item"]]
    source_ids = state["source_ids"]
    async with SessionLocal() as db:
        existing = await db.scalar(
            select(Turn).where(Turn.session_id == session_id, Turn.index == index)
        )
        if existing is not None:
            return {"turns": [str(existing.id)], "source_ids": source_ids}
        if state["followups"] == 0:
            # A coding problem is about algorithms, whatever words its story uses.
            chunks = await retriever.search_chunks(
                db,
                f"{item['text']}\n{item['about']}",
                topic="dsa" if item["topic"] == PROBLEMS else None,
                k=SOURCES_PER_QUESTION,
                user_id=user_id,
            )
            source_ids = [str(chunk.id) for chunk in chunks]
        earlier = select(Turn.question).where(Turn.session_id == session_id).order_by(Turn.index)
        asked = (await db.scalars(earlier)).all()

    question = ""
    async for piece in _words_of(state, item, asked):
        question += piece
        writer(piece)
    if not question.strip():
        raise llm.LLMError("The AI service returned an empty question, please try again")

    # The notes come first, because the ideal answer cites them by their position.
    used = [item["question_id"]] if item["question_id"] else []
    turn = Turn(
        session_id=session_id,
        index=index,
        topic=item["topic"],
        question=question.strip(),
        is_followup=state["followups"] > 0,
        source_ids=[UUID(id_) for id_ in [*source_ids, *used]],
    )
    async with SessionLocal() as db:
        db.add(turn)
        await db.flush()
        await db.execute(
            update(InterviewSession)
            .where(InterviewSession.id == session_id)
            .values(current_turn_id=turn.id)
        )
        await db.commit()
    return {"turns": [str(turn.id)], "source_ids": source_ids}


async def _words_of(
    state: InterviewState, item: PlanItem, asked: Sequence[str]
) -> AsyncIterator[str]:
    if item["topic"] == PROBLEMS and not state["followups"]:
        yield item["text"]  # in other words, the problem could become another one
        return
    stream = llm.chat_stream(
        _ask_messages(state, item, asked),
        feature="ask",
        user_id=UUID(state["user_id"]),
        offline=_offline_followup(state, item) if state["followups"] else item["text"],
    )
    async for piece in stream:
        yield piece


def _offline_followup(state: InterviewState, item: PlanItem) -> str:
    """Without a model: ask about the missing point, else about the angle, then for an example.

    Never the same follow-up twice for one question.
    """
    options = [*(item["hints"] if item["topic"] == "project" else []), *OFFLINE_FOLLOWUPS]
    start = (state["followups"] - 1) % len(options)
    points = [state["missing"]] if state["missing"] else []
    points += options[start:] + options[:start]
    questions = [f"Let's go deeper. {point}" for point in points]
    asked = {question for question, _ in state.get("exchange", [])}
    return next((question for question in questions if question not in asked), questions[0])


def _ask_messages(
    state: InterviewState, item: PlanItem, asked: Sequence[str]
) -> list[llm.ChatMessage]:
    parts = [llm.as_data("planned", item["text"])]
    if asked:
        parts.append(llm.as_data("earlier_questions", "\n".join(asked)))
    if item["about"]:
        parts.append(llm.as_data("project", item["about"]))
    if state["exchange"]:
        talk = "\n".join(f"You: {q}\nCandidate: {a}" for q, a in state["exchange"])
        parts.append(llm.as_data("conversation", talk))
    if state["followups"]:
        parts.append(llm.as_data("missing", state["missing"] or "a concrete example"))
        parts.append("Ask a follow-up.")
    else:
        parts.append("Ask the planned question.")
    return [
        {"role": "system", "content": ASK_PROMPT.format(role=ROLE_NAMES[state["role"]])},
        {"role": "user", "content": "\n\n".join(parts)},
    ]


# --- Waiting and reacting ---


async def wait(state: InterviewState) -> InterviewState:
    """Pause until the user replies. Code before `interrupt` would run again, so there is none."""
    return {"reply": interrupt("wait")}


def after_wait(state: InterviewState) -> Literal["hint", "evaluate"]:
    return "hint" if state["reply"]["action"] == "hint" else "evaluate"


async def hint(state: InterviewState) -> InterviewState:
    hints = state["plan"][state["item"]]["hints"]
    if step := state.get("step"):
        text = STEP_HINTS[step]
    else:
        text = hints[min(state["followups"], len(hints) - 1)]
    async with SessionLocal() as db:
        turn_id = UUID(state["turns"][-1])
        await db.execute(update(Turn).where(Turn.id == turn_id).values(used_hint=True, hint=text))
        await db.commit()
    return {"hinted": True}


async def evaluate(state: InterviewState) -> InterviewState:
    user_id = UUID(state["user_id"])
    item = state["plan"][state["item"]]
    reply = state["reply"]
    async with SessionLocal() as db:
        turn = await db.get_one(Turn, UUID(state["turns"][-1]))
        rows = await db.scalars(
            select(KnowledgeChunk).where(KnowledgeChunk.id.in_(turn.source_ids))
        )
        chunks = {chunk.id: chunk.content for chunk in rows}

    missing = ""
    if turn.scores is not None:
        pass  # evaluated and saved just before the server stopped
    elif reply["action"] == "skip":
        turn.skipped = True
        turn.delivery = None
        turn.scores = evaluator.skipped(item["topic"])
        turn.feedback = "You skipped this question."
        turn.ideal_answer = item["model_answer"] or None
        await _save_evaluation(turn, user_id)
    else:
        result = await evaluator.evaluate(
            AnsweredQuestion(
                question=turn.question,
                answer=reply["text"],
                topic=item["topic"],
                key_points=item["key_points"],
                model_answer=item["model_answer"],
                sources=[chunks.get(UUID(id_), "(deleted)") for id_ in state["source_ids"]],
                earlier=state["exchange"],
                # Each rating of a coding problem covers all of it, so a hint does, too.
                used_hint=turn.used_hint
                or (item["topic"] == PROBLEMS and state.get("hinted", False)),
            ),
            user_id,
        )
        missing = result.missing
        turn.answer_text = reply["text"]
        turn.answer_mode = reply.get("mode", "text")  # older saved states have no mode
        if turn.answer_mode == "text":
            turn.delivery = None  # a recording that was replaced by typing
        turn.scores = result.scores
        turn.feedback = result.feedback
        turn.ideal_answer = result.ideal_answer
        turn.topic = result.topic
        await _save_evaluation(turn, user_id)
    return {
        "scores": turn.scores,
        "missing": missing,
        "overall": [turn.scores["overall"]],
        "exchange": [*state["exchange"], (turn.question, turn.answer_text or "")],
    }


async def _save_evaluation(turn: Turn, user_id: UUID) -> None:
    """All or nothing, so running the step again cannot count an answer twice."""
    scores = turn.scores or {}
    async with SessionLocal() as db:
        await db.merge(turn)
        # Skipping a follow-up of a coding problem says nothing new: it was open before, too.
        if not (turn.skipped and turn.is_followup and turn.topic == PROBLEMS):
            await evaluator.update_mastery(db, user_id, turn.topic, scores["overall"])
        await db.execute(
            update(InterviewSession)
            .where(InterviewSession.id == turn.session_id)
            .values(current_turn_id=None)
        )
        await db.commit()


async def decide(state: InterviewState) -> InterviewState:
    """A shallow answer gets a follow-up, at most two. Otherwise go to the next question.

    A coding problem gets one for each step that the candidate has not covered.
    """
    answered = state["reply"]["action"] == "answer"
    item = state["plan"][state["item"]]
    if item["topic"] == PROBLEMS:
        step = evaluator.next_step(state["scores"], state.get("step")) if answered else None
        if step is not None:
            question = item["steps"][step]
            return {"followups": state["followups"] + 1, "step": step, "missing": question}
    elif answered and state["followups"] < MAX_FOLLOWUPS and evaluator.is_shallow(state["scores"]):
        return {"followups": state["followups"] + 1}
    return {
        "item": state["item"] + 1,
        "followups": 0,
        "step": None,
        "hinted": False,
        "exchange": [],
        "source_ids": [],
    }


def after_decide(state: InterviewState) -> Literal["follow_up", "next_item", "finish"]:
    if state["item"] >= len(state["plan"]):
        return "finish"
    return "follow_up" if state["followups"] else "next_item"


async def finish(state: InterviewState) -> InterviewState:
    async with SessionLocal() as db:
        await reports.finish_session(db, UUID(state["session_id"]))
    return {}


def build_graph() -> StateGraph[InterviewState]:
    graph = StateGraph(InterviewState)
    for node in (plan, ready, ask, wait, hint, evaluate, decide, finish):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "ready")
    graph.add_edge("ready", "ask")
    graph.add_edge("ask", "wait")
    graph.add_conditional_edges("wait", after_wait, ["hint", "evaluate"])
    graph.add_edge("hint", "wait")
    graph.add_edge("evaluate", "decide")
    graph.add_conditional_edges(
        "decide", after_decide, {"follow_up": "ready", "next_item": "ready", "finish": "finish"}
    )
    graph.add_edge("finish", END)
    return graph


# --- Saved state ---


@lru_cache
def checkpoint_pool() -> AsyncConnectionPool[Any]:
    """LangGraph needs autocommit connections, so it cannot share SQLAlchemy's pool."""
    return AsyncConnectionPool(
        get_settings().database_url.replace("+psycopg", "", 1),
        min_size=0,
        max_size=4,
        open=False,
        check=AsyncConnectionPool.check_connection,
        kwargs={"autocommit": True, "prepare_threshold": None},
    )


async def open_graph(session_id: UUID) -> tuple[CompiledStateGraph[Any], RunnableConfig]:
    await checkpoint_pool().open()  # does nothing if it is open
    graph = build_graph().compile(checkpointer=AsyncPostgresSaver(checkpoint_pool()))
    return graph, {"configurable": {"thread_id": str(session_id)}}


@asynccontextmanager
async def exclusive(session_id: UUID, patience: float = 0) -> AsyncIterator[None]:
    """Only one request at a time may work on an interview. Others get a Conflict after `patience`.

    The UPDATE is atomic, so only one request can win. Holding a row lock instead would occupy a
    database connection during the model call. If the server stops, the claim runs out by itself.
    """
    free = or_(InterviewSession.busy_until.is_(None), InterviewSession.busy_until < func.now())
    mine = update(InterviewSession).where(InterviewSession.id == session_id)
    give_up = monotonic() + patience
    while True:
        until = datetime.now(UTC) + BUSY
        async with SessionLocal() as db:
            claim = mine.where(free).values(busy_until=until).returning(InterviewSession.id)
            claimed = await db.scalar(claim)
            await db.commit()
        if claimed is not None:
            break
        if monotonic() >= give_up:
            raise Conflict("The interviewer is still working on your last request")
        await asyncio.sleep(0.3)
    try:
        yield
    finally:
        with anyio.CancelScope(shield=True):  # also when the server shuts down
            async with SessionLocal() as db:
                await db.execute(
                    mine.where(InterviewSession.busy_until == until).values(busy_until=None)
                )
                await db.commit()
                if await db.get(InterviewSession, session_id) is None:
                    # Deleted while we worked: remove what was saved after that.
                    await AsyncPostgresSaver(checkpoint_pool()).adelete_thread(str(session_id))


# --- What the routes call ---


async def create(
    db: AsyncSession,
    user: User,
    session: InterviewSession,
    slots: list[tuple[str, str]] | None,
    resume: Resume | None,
    job: JobDescription | None,
) -> bool:
    """Store the session and plan its questions. Returns False if today's limit is reached."""
    await db.execute(select(User.id).where(User.id == user.id).with_for_update())  # one at a time
    today = await db.scalar(
        select(func.count())
        .select_from(InterviewSession)
        .where(
            InterviewSession.user_id == user.id, InterviewSession.created_at >= reports.day_start()
        )
    )
    if (today or 0) >= get_settings().max_sessions_per_day:
        await db.rollback()
        return False

    weak = await db.scalars(
        select(TopicMastery.topic)
        .where(TopicMastery.user_id == user.id, TopicMastery.score < reports.WEAK)
        .order_by(TopicMastery.score)
    )
    slots = slots or plan_slots(
        session.type, session.role, session.difficulty, session.num_questions, weak.all()
    )
    db.add(session)
    await db.commit()

    parsed = ParsedResume.model_validate(resume.parsed) if resume else None
    state: InterviewState = {
        "session_id": str(session.id),
        "user_id": str(user.id),
        "role": session.role,
        "slots": slots,
        "projects": [project.model_dump() for project in parsed.projects] if parsed else [],
        "gaps": _gaps(parsed, ParsedJob.model_validate(job.parsed) if job else None),
    }
    try:
        graph, config = await open_graph(session.id)
        await graph.ainvoke(state, config, durability="sync")
    except BaseException:
        with anyio.CancelScope(shield=True):
            await db.delete(session)  # a failed start must not count for the daily limit
            await db.commit()
        raise
    return True


def _gaps(resume: ParsedResume | None, job: ParsedJob | None) -> list[str]:
    if job is None:
        return []
    nothing = ParsedResume(skills=[], projects=[], experience=[], education=[])
    return matcher.compare(resume or nothing, job, 0).missing[:5]


_asking: set[asyncio.Task[None]] = set()  # asyncio itself does not keep tasks alive


async def stream_question(session_id: UUID) -> AsyncIterator[str]:
    """Run the graph until it waits for a reply, yielding the question while it is written.

    Yields nothing if the question was asked before or the interview is over. The graph runs in a
    task of its own: if the browser goes away, the question is still finished and saved, and the
    next stream shows it without paying for it again.
    """
    pieces: asyncio.Queue[str | None] = asyncio.Queue()

    def done(task: asyncio.Task[None]) -> None:
        _asking.discard(task)
        pieces.put_nowait(None)
        if not task.cancelled() and (error := task.exception()):
            logger.warning("asking a question failed: %s", type(error).__name__)

    task = asyncio.create_task(_ask_next(session_id, pieces))
    _asking.add(task)
    task.add_done_callback(done)
    while (piece := await pieces.get()) is not None:
        yield piece
    await task  # raises what went wrong


async def _ask_next(session_id: UUID, pieces: asyncio.Queue[str | None]) -> None:
    async with exclusive(session_id, patience=STREAM_PATIENCE):
        graph, config = await open_graph(session_id)
        while (state := await graph.aget_state(config)).next not in {(), ("wait",)}:
            if await _is_over(session_id):
                return
            # Any other node than `ready` is one that failed or was interrupted: run it again.
            command: Command[Any] | None = (
                Command(resume=True) if state.next == ("ready",) else None
            )
            stream = graph.astream(command, config, stream_mode="custom", durability="sync")
            async for piece in stream:
                pieces.put_nowait(str(piece))


async def reply(
    session_id: UUID, turn_id: UUID, action: str, text: str = "", mode: str = "text"
) -> None:
    """Pass an answer, a skip or a request for a hint to the waiting graph."""
    value = {"action": action, "text": text, "mode": mode}
    async with exclusive(session_id):
        async with SessionLocal() as db:
            session = await db.get_one(InterviewSession, session_id)
            if session.status != "active" or session.current_turn_id != turn_id:
                raise Conflict("This question is not open any more")
            turn = await db.get_one(Turn, turn_id)
            if action == "hint" and turn.used_hint:
                raise Conflict("You already got a hint for this question")

        graph, config = await open_graph(session_id)
        command: Command[Any] | None = Command(resume=value)
        while (state := await graph.aget_state(config)).next != ("wait",):
            if state.next in {("evaluate",), ("hint",)}:
                # The last attempt failed after `wait`, so replace that reply and go on from there.
                await graph.aupdate_state(config, {"reply": value}, as_node="wait")
                command = None
                break
            await graph.ainvoke(None, config, durability="sync")
        await graph.ainvoke(command, config, durability="sync")
        if await _is_over(session_id):
            await _forget_steps(session_id)


async def finish_early(session_id: UUID) -> None:
    async with exclusive(session_id):
        async with SessionLocal() as db:
            await reports.finish_session(db, session_id)
        await _forget_steps(session_id)


async def _is_over(session_id: UUID) -> bool:
    async with SessionLocal() as db:
        return (await db.get_one(InterviewSession, session_id)).status != "active"


async def _forget_steps(session_id: UUID) -> None:
    """Keep only the last saved state of a finished interview."""
    await checkpoint_pool().open()
    await AsyncPostgresSaver(checkpoint_pool()).aprune([str(session_id)], strategy="keep_latest")
