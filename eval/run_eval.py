"""Measures retrieval, scoring, interviews and quiz writing: the source of the README's numbers.

Run from server/, against the local Docker stack after `python -m scripts.ingest`:

    uv run python ../eval/run_eval.py retrieval      # or scoring, interviews, quiz, all

With the fake provider (the default) this costs nothing and checks that the script works; its
results go to eval/results/offline/, which git ignores. Real numbers need LLM_PROVIDER=openai, here
and for the ingest before it (docs/learn/phase-8.md has the steps). Each part writes <part>.json
with the settings it ran with, and <part>.md with the table for the README.
"""

import argparse
import asyncio
import json
import logging
import math
import random
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from itertools import cycle
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

SERVER = Path(__file__).resolve().parents[1] / "server"
sys.path.insert(0, str(SERVER))

from httpx2 import ASGITransport, AsyncClient  # noqa: E402
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver  # noqa: E402
from sqlalchemy import delete, func, select  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import InterviewSession, KnowledgeChunk, Question, UsageLog, User  # noqa: E402
from app.security import hash_password, issue_tokens  # noqa: E402
from app.services import cache, evaluator, interviewer, llm, quizzes, retriever, vectorstore  # noqa: E402
from app.services.retriever import Stages  # noqa: E402
from scripts.ingest import question_id  # noqa: E402
from tests.documents import JOB, RESUME, pdf  # noqa: E402

EVAL = Path(__file__).resolve().parent
API = "/api/v1"
K = 5

# The ablation: each line adds one technique to the one before.
RETRIEVAL_RUNS = {
    "dense only": Stages(dense=True, bm25=False, rerank=False, mmr=False),
    "BM25 only": Stages(dense=False, bm25=True, rerank=False, mmr=False),
    "hybrid (RRF)": Stages(dense=True, bm25=True, rerank=False, mmr=False),
    "hybrid + MMR (the app's default)": Stages(dense=True, bm25=True, rerank=False, mmr=True),
    "hybrid + rerank": Stages(dense=True, bm25=True, rerank=True, mmr=False),
    "hybrid + rerank + MMR": Stages(),
}
EMBEDDING_FEATURES = {"retrieval", "match"}  # the calls that embed text
SESSIONS = 5  # simulated interviews per user for the repeat rate
INTERVIEW = {"type": "technical", "role": "sde", "difficulty": "medium", "num_questions": 6}
PROJECT_ANSWER = (
    "In Campus Cart I chose PostgreSQL because orders and payments need transactions, and the data "
    "is relational: users, listings and orders with foreign keys. MongoDB would have made the "
    "listings flexible, but I would have lost joins and constraints. Full-text search runs in "
    "Postgres too, so there was one service less to run. At ten times the users I would add an "
    "index review, a read replica and a cache for the listing pages."
)
UNSURE = "I am not completely sure about that part."
QUIZ_DIFFICULTIES = ("easy", "medium", "hard")
QUIZ_COUNT = 5
SPOT_CHECK = 20


# --- Metrics: pure functions, tested in server/tests/test_eval.py ---


def recall_at_k(found: Sequence[Any], wanted: set[Any], k: int = K) -> float:
    """Share of the relevant items that are in the first k results."""
    return len(set(found[:k]) & wanted) / len(wanted)


def reciprocal_rank(found: Sequence[Any], wanted: set[Any]) -> float:
    """1 / the position of the first relevant result, 0 if there is none."""
    return next((1 / rank for rank, item in enumerate(found, 1) if item in wanted), 0.0)


def ranks(values: Sequence[float]) -> list[float]:
    """Positions from 1, ties get the average of the positions they share."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    result = [0.0] * len(values)
    start = 0
    while start < len(order):
        end = start
        while end + 1 < len(order) and values[order[end + 1]] == values[order[start]]:
            end += 1
        for i in order[start : end + 1]:
            result[i] = (start + end) / 2 + 1
        start = end + 1
    return result


def spearman(a: Sequence[float], b: Sequence[float]) -> float:
    """Rank correlation: 1 = the same order, 0 = unrelated, -1 = reversed."""
    return statistics.correlation(ranks(a), ranks(b))


def mean_absolute_error(a: Sequence[float], b: Sequence[float]) -> float:
    return statistics.fmean(abs(x - y) for x, y in zip(a, b, strict=True))


def percentile(values: Sequence[float], share: float) -> float:
    """Nearest-rank percentile: the smallest value with at least `share` of the values below it."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def repeat_rate(sessions: Sequence[Sequence[Any]]) -> float:
    """Share of the questions after the first session that were already asked in an earlier one."""
    seen: set[Any] = set(sessions[0])
    repeated = later = 0
    for session in sessions[1:]:
        repeated += sum(item in seen for item in session)
        later += len(session)
        seen.update(session)
    return repeated / later


def table(header: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(str(cell) for cell in line) + " |" for line in lines)


def ms(values: Sequence[float]) -> str:
    return f"{statistics.median(values):.0f} / {percentile(values, 0.95):.0f}"


# --- Shared helpers ---


async def new_user() -> tuple[UUID, dict[str, str]]:
    """A throwaway account, made in the database: the sign-up limit would stop a long run."""
    async with SessionLocal() as db:
        user = User(
            email=f"eval-{uuid4().hex[:12]}@example.com",
            full_name="Evaluation",
            password_hash=await hash_password(uuid4().hex),
        )
        db.add(user)
        await db.flush()
        access, _ = await issue_tokens(db, user.id)
        await db.commit()
        return user.id, {"Authorization": f"Bearer {access}"}


async def remove_user(user_id: UUID) -> None:
    async with SessionLocal() as db:
        sessions = await db.scalars(
            select(InterviewSession.id).where(InterviewSession.user_id == user_id)
        )
        for session_id in sessions:
            await AsyncPostgresSaver(interviewer.checkpoint_pool()).adelete_thread(str(session_id))
        await db.execute(delete(User).where(User.id == user_id))
        await db.commit()


async def usage(user_id: UUID) -> list[UsageLog]:
    async with SessionLocal() as db:
        return list(await db.scalars(select(UsageLog).where(UsageLog.user_id == user_id)))


async def clear_caches() -> None:
    """Empties every cache the measured requests use, so the next run starts cold."""
    cache.clear_memory()
    if (redis := cache.redis_client()) is not None:
        for pattern in ("emb:*", "ret:*", "plan:*", "match:*", "practice:*"):
            async for key in redis.scan_iter(match=pattern):
                await redis.delete(key)
        await redis.aclose()


async def kb_version() -> int | None:
    async with SessionLocal() as db:
        return await db.scalar(select(func.max(KnowledgeChunk.kb_version)))


# --- 1. Retrieval ---


@contextmanager
def reranker_on() -> Iterator[None]:
    """The ablation measures the reranker even where RERANKER=none, the default (decision 56)."""
    settings = get_settings()
    saved = settings.reranker
    settings.reranker = "local"
    try:
        yield
    finally:
        settings.reranker = saved


async def run_retrieval() -> tuple[dict[str, Any], str]:
    entries = json.loads((EVAL / "retrieval_set.json").read_text(encoding="utf-8"))
    retriever.reranker()
    vectorstore.bm25()
    async with SessionLocal() as db:
        with reranker_on():
            results, rows = await ablation(db, entries)
            rerank = await reranker_latency(db, entries)
        repeats = {
            "with the already-asked filter": await simulated_repeat_rate(db, use_filter=True),
            "without it": await simulated_repeat_rate(db, use_filter=False),
        }
    data = {
        "queries": len(entries),
        "k": K,
        "runs": results,
        "reranker": rerank,
        "repeat_rate": repeats,
    }
    markdown = "\n\n".join(
        [
            table(
                [
                    "Retrieval",
                    "Notes recall@5",
                    "Notes MRR",
                    "Questions recall@5",
                    "Questions MRR",
                    "Latency ms (median / p95)",
                ],
                rows,
            ),
            f"Reranker alone: {rerank['median_ms']} ms median, {rerank['p95_ms']} ms p95 for "
            f"{rerank['documents']} passages per query.",
            table(
                ["Questions repeated across 5 interviews", "Repeat rate"],
                [[name, f"{rate:.0%}"] for name, rate in repeats.items()],
            ),
        ]
    )
    return data, markdown


async def ablation(
    db: Any, entries: list[dict[str, Any]]
) -> tuple[dict[str, Any], list[list[Any]]]:
    """Every row of RETRIEVAL_RUNS on every query, with an empty cache each time."""
    results: dict[str, Any] = {}
    rows: list[list[Any]] = []
    await retriever.search_chunks(db, "warm up")  # model loading is not part of the latency
    for name, stages in RETRIEVAL_RUNS.items():
        results[name] = {}
        for kind in ("chunks", "questions"):
            recalls, mrrs, latencies = [], [], []
            for entry in entries:
                if not entry[kind]:
                    continue
                cache.clear_memory()
                started = time.perf_counter()
                if kind == "chunks":
                    found: list[Any] = [
                        chunk.source
                        for chunk in await retriever.search_chunks(
                            db, entry["query"], k=K, stages=stages
                        )
                    ]
                    wanted = set(entry["chunks"])
                else:
                    found = [
                        question.id
                        for question in await retriever.search_questions(
                            db, entry["query"], k=K, stages=stages
                        )
                    ]
                    wanted = {question_id(key) for key in entry["questions"]}
                latencies.append((time.perf_counter() - started) * 1000)
                recalls.append(recall_at_k(found, wanted))
                mrrs.append(reciprocal_rank(found, wanted))
            results[name][kind] = {
                "queries": len(recalls),
                "recall_at_5": round(statistics.fmean(recalls), 3),
                "mrr": round(statistics.fmean(mrrs), 3),
                "median_ms": round(statistics.median(latencies)),
                "p95_ms": round(percentile(latencies, 0.95)),
            }
        chunks, questions = results[name]["chunks"], results[name]["questions"]
        rows.append(
            [
                name,
                chunks["recall_at_5"],
                chunks["mrr"],
                questions["recall_at_5"],
                questions["mrr"],
                f"{chunks['median_ms']} / {chunks['p95_ms']}",
            ]
        )
    return results, rows


async def reranker_latency(db: Any, entries: list[dict[str, Any]]) -> dict[str, Any]:
    """The cross-encoder on the candidates that hybrid search hands it, timed on its own."""
    if get_settings().reranker != "local":
        return {"median_ms": None, "p95_ms": None, "documents": 0}
    latencies, sizes = [], []
    for entry in entries:
        cache.clear_memory()
        candidates = await retriever.search_chunks(
            db,
            entry["query"],
            k=retriever.CANDIDATES,
            stages=Stages(rerank=False, mmr=False),
        )
        documents = [chunk.content for chunk in candidates]
        started = time.perf_counter()
        retriever._rerank(entry["query"], documents)
        latencies.append((time.perf_counter() - started) * 1000)
        sizes.append(len(documents))
    return {
        "median_ms": round(statistics.median(latencies)),
        "p95_ms": round(percentile(latencies, 0.95)),
        "documents": round(statistics.fmean(sizes)),
    }


async def simulated_repeat_rate(db: Any, *, use_filter: bool) -> float:
    """Plans five interviews in a row for one user, the way the interviewer's plan step does.

    The real filter reads the last seven days from the database. Here the earlier sessions'
    questions are passed in directly, which is the same set without running whole interviews.
    """
    user_id, _ = await new_user()
    state: Any = {"role": INTERVIEW["role"], "gaps": [], "user_id": str(user_id)}
    slots = interviewer.plan_slots(
        str(INTERVIEW["type"]), state["role"], str(INTERVIEW["difficulty"]), 8
    )
    spare = cycle(interviewer.ROLE_TOPICS[state["role"]])  # no resume: no project questions
    slots = [(next(spare) if topic == "project" else topic, level) for topic, level in slots]
    sessions: list[list[UUID]] = []
    for _ in range(SESSIONS):
        recent = {id_ for session in sessions for id_ in session} if use_filter else set()
        chosen: set[UUID] = set()
        asked = []
        for topic, difficulty in slots:
            question = await interviewer._pick_question(
                db, state, topic, difficulty, chosen, recent
            )
            chosen.add(question.id)
            asked.append(question.id)
        sessions.append(asked)
    await remove_user(user_id)
    return round(repeat_rate(sessions), 3)


# --- 2. Scoring reliability ---


async def run_scoring(repeats: int) -> tuple[dict[str, Any], str]:
    answers = json.loads((EVAL / "answers_labeled.json").read_text(encoding="utf-8"))
    items, cost = await score_answers(answers, repeats)
    return scoring_summary(items, repeats, cost)


def add_marks(saved: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Puts the marks from answers_labeled.json next to scores saved earlier: no model calls."""
    answers = json.loads((EVAL / "answers_labeled.json").read_text(encoding="utf-8"))
    marks = {answer["id"]: answer["human_score"] for answer in answers}
    items = [{**item, "human": marks[item["id"]]} for item in saved["items"]]
    return scoring_summary(items, saved["repeats"], saved["evaluation_cost_usd"])


async def score_answers(
    answers: list[dict[str, Any]], repeats: int
) -> tuple[list[dict[str, Any]], float]:
    user_id, _ = await new_user()
    items = []
    async with SessionLocal() as db:
        for answer in answers:
            question = await db.get_one(Question, question_id(answer["question_key"]))
            chunks = await retriever.search_chunks(
                db, question.text, k=interviewer.SOURCES_PER_QUESTION, user_id=user_id
            )
            await db.commit()
            scores = []
            for _ in range(repeats):
                result = await evaluator.evaluate(
                    evaluator.AnsweredQuestion(
                        question=answer["question"],
                        answer=answer["answer"],
                        topic=question.topic,
                        key_points=evaluator.reference_points(question.key_points, question.meta),
                        model_answer=question.model_answer,
                        sources=[chunk.content for chunk in chunks],
                    ),
                    user_id,
                )
                scores.append(result.scores["overall"])
            items.append(
                {
                    "id": answer["id"],
                    "topic": question.topic,
                    "human": answer["human_score"],
                    "model": scores,
                    "model_mean": round(statistics.fmean(scores), 2),
                    "model_std": round(statistics.stdev(scores), 2) if repeats > 1 else 0.0,
                }
            )
    rows = await usage(user_id)
    await remove_user(user_id)
    return items, sum(row.cost_usd for row in rows)


def scoring_summary(
    items: list[dict[str, Any]], repeats: int, cost: float
) -> tuple[dict[str, Any], str]:
    labelled = [item for item in items if item["human"] is not None]
    human = [float(item["human"]) for item in labelled]
    model = [item["model_mean"] for item in labelled]
    stds = [item["model_std"] for item in items]
    summary: dict[str, Any] = {
        "answers": len(items),
        "labelled": len(labelled),
        "repeats": repeats,
        "spearman": round(spearman(model, human), 3) if len(labelled) > 2 else None,
        "mae": round(mean_absolute_error(model, human), 2) if labelled else None,
        "mean_std": round(statistics.fmean(stds), 2),
        "max_std": round(max(stds), 2),
        "evaluation_cost_usd": round(cost, 4),
    }
    data = {**summary, "items": items}
    markdown = table(
        ["Scoring (evaluator vs my marks)", "Value"],
        [
            ["Answers marked by me", f"{summary['labelled']} of {summary['answers']}"],
            [
                "Spearman correlation",
                summary["spearman"] if summary["spearman"] is not None else "-",
            ],
            [
                "Mean absolute error (points of 10)",
                summary["mae"] if summary["mae"] is not None else "-",
            ],
            [
                f"Std dev of the score over {repeats} runs (mean / max)",
                f"{summary['mean_std']} / {summary['max_std']}",
            ],
        ],
    )
    return data, markdown


# --- 3 and 5. Whole interviews: speed, cost and the cache ---


async def run_interviews(count: int) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    """The same interview, start to report, `count` times, each by a new user. The first is cold.

    The answers follow a fixed script: the bank's model answer for planned questions, a paragraph
    about the resume project for project questions, and "not sure" for every follow-up.
    """
    await clear_caches()
    transport = ASGITransport(app=create_app())
    runs = []
    async with AsyncClient(transport=transport, base_url="http://eval", timeout=180) as client:
        for _ in range(count):
            runs.append(await one_interview(client))

    def summed(run: dict[str, Any], key: str, features: set[str] | None = None) -> float:
        return float(
            sum(row[key] for row in run["usage"] if features is None or row["feature"] in features)
        )

    by_feature: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for run in runs:
        for row in run["usage"]:
            by_feature[row["feature"]].append(row)
    features = {}
    for feature, rows in sorted(by_feature.items()):
        paid = [row for row in rows if not row["cache_hit"]]
        latencies = [row["latency_ms"] for row in paid]
        features[feature] = {
            "calls": len(paid),
            "cache_hits": len(rows) - len(paid),
            "avg_ms": round(statistics.fmean(latencies)) if latencies else None,
            "p95_ms": round(percentile(latencies, 0.95)) if latencies else None,
            "tokens_per_interview": round(
                sum(row["prompt_tokens"] + row["completion_tokens"] for row in rows) / count
            ),
            "cost_per_interview_usd": round(sum(row["cost_usd"] for row in rows) / count, 5),
        }
    interview_only = {"ask", "evaluate", "retrieval", "match", "match_summary"}
    streams = [t for run in runs for t in run["stream_s"]]
    answers = [t for run in runs for t in run["answer_s"]]
    performance: dict[str, Any] = {
        "interviews": count,
        "settings": INTERVIEW,
        "turns_per_interview": round(statistics.fmean(len(run["answer_s"]) for run in runs), 1),
        "features": features,
        "question_request_s": {
            "avg": round(statistics.fmean(streams), 2),
            "p95": round(percentile(streams, 0.95), 2),
        },
        "answer_request_s": {
            "avg": round(statistics.fmean(answers), 2),
            "p95": round(percentile(answers, 0.95), 2),
        },
        "tokens_per_interview": round(
            statistics.fmean(
                summed(run, "prompt_tokens") + summed(run, "completion_tokens") for run in runs
            )
        ),
        "cost_per_interview_usd": round(
            statistics.fmean(summed(run, "cost_usd") for run in runs), 4
        ),
        "cost_without_parsing_usd": round(
            statistics.fmean(summed(run, "cost_usd", interview_only) for run in runs), 4
        ),
        "scores": [run["score"] for run in runs],
    }

    def cache_numbers(run: dict[str, Any]) -> dict[str, Any]:
        lookups = [row for row in run["usage"] if row["feature"] in EMBEDDING_FEATURES]
        hits = sum(row["cache_hit"] for row in lookups)
        requests = run["stream_s"] + run["answer_s"]
        return {
            "embedding_calls": len(lookups) - hits,
            "cache_hits": hits,
            "hit_rate": round(hits / len(lookups), 3) if lookups else None,
            "avg_request_s": round(statistics.fmean(requests), 2),
        }

    caching = {"cold": cache_numbers(runs[0])}
    if count > 1:
        caching["warm"] = cache_numbers(runs[1])

    perf_md = table(
        ["Model call", "Calls", "Avg ms", "p95 ms", "Tokens / interview", "Cost / interview"],
        [
            [
                name,
                values["calls"],
                values["avg_ms"] if values["avg_ms"] is not None else "-",
                values["p95_ms"] if values["p95_ms"] is not None else "-",
                values["tokens_per_interview"],
                f"${values['cost_per_interview_usd']:.4f}",
            ]
            for name, values in features.items()
        ],
    )
    perf_md += (
        f"\n\n{count} interviews of {INTERVIEW['num_questions']} questions, "
        f"{performance['turns_per_interview']} answers each with follow-ups. Next question: "
        f"{performance['question_request_s']['avg']} s avg, "
        f"{performance['question_request_s']['p95']} s p95. Answer feedback: "
        f"{performance['answer_request_s']['avg']} s avg, "
        f"{performance['answer_request_s']['p95']} s p95. Cost per interview "
        f"${performance['cost_per_interview_usd']:.4f} "
        f"(${performance['cost_without_parsing_usd']:.4f} without reading the resume and job)."
    )
    cache_md = table(
        ["Same interview", "Embedding calls", "Cache hits", "Hit rate", "Avg request s"],
        [
            [
                name,
                values["embedding_calls"],
                values["cache_hits"],
                f"{values['hit_rate']:.0%}" if values["hit_rate"] is not None else "-",
                values["avg_request_s"],
            ]
            for name, values in caching.items()
        ],
    )
    return (
        {"performance": performance, "caching": caching},
        {"performance": perf_md, "caching": cache_md},
    )


async def one_interview(client: AsyncClient) -> dict[str, Any]:
    user_id, headers = await new_user()
    files = {"file": ("resume.pdf", pdf(RESUME), "application/pdf")}
    resume = await client.post(f"{API}/resumes", files=files, headers=headers)
    job = await client.post(f"{API}/jobs", json={"raw_text": JOB}, headers=headers)
    body = {**INTERVIEW, "resume_id": resume.json()["id"], "jd_id": job.json()["id"]}
    created = await client.post(f"{API}/interviews", json=body, headers=headers)
    created.raise_for_status()
    id_ = created.json()["id"]
    graph, config = await interviewer.open_graph(UUID(id_))

    stream_s, answer_s = [], []
    while True:
        started = time.perf_counter()
        response = await client.get(f"{API}/interviews/{id_}/stream", headers=headers)
        stream_s.append(time.perf_counter() - started)
        kind, turn = last_event(response.text)
        if kind == "done":
            break
        if kind != "question":
            raise RuntimeError(f"the interview stream sent {kind}: {turn}")
        state = (await graph.aget_state(config)).values
        item = state["plan"][state["item"]]
        text = scripted_answer(item, state["followups"])
        started = time.perf_counter()
        answered = await client.post(
            f"{API}/interviews/{id_}/answer",
            json={"turn_id": turn["id"], "text": text},
            headers=headers,
        )
        answer_s.append(time.perf_counter() - started)
        answered.raise_for_status()
        if answered.json()["finished"]:
            break
    report = await client.get(f"{API}/interviews/{id_}/report", headers=headers)
    report.raise_for_status()
    rows = await usage(user_id)
    await remove_user(user_id)
    return {
        "stream_s": stream_s,
        "answer_s": answer_s,
        "score": report.json()["report"]["overall_score"],
        "usage": [
            {
                "feature": row.feature,
                "model": row.model,
                "prompt_tokens": row.prompt_tokens,
                "completion_tokens": row.completion_tokens,
                "cost_usd": row.cost_usd,
                "latency_ms": row.latency_ms,
                "cache_hit": row.cache_hit,
            }
            for row in rows
        ],
    }


def last_event(text: str) -> tuple[str, Any]:
    block = text.strip().split("\n\n")[-1]
    fields = dict(line.split(": ", 1) for line in block.splitlines() if not line.startswith(":"))
    return fields["event"], json.loads(fields["data"])


def scripted_answer(item: dict[str, Any], followups: int) -> str:
    if followups:
        return UNSURE
    if item["question_id"] is None:
        return PROJECT_ANSWER
    return str(item["model_answer"] or "; ".join(item["key_points"]))


# --- 4. Quiz writing ---


async def run_quiz() -> tuple[dict[str, Any], str]:
    """Asks the model for questions on every topic and difficulty, and counts what survives.

    The rule checks run inside quizzes._draft and log every discarded question; the second model
    call keeps only the questions it solved the same way. Nothing is saved to the database.
    """
    written: list[int] = []
    original = llm.chat_structured

    async def counting(schema: Any, *args: Any, **kwargs: Any) -> Any:
        result = await original(schema, *args, **kwargs)
        if kwargs.get("feature") == quizzes.WRITE_FEATURE:
            written.append(len(result.questions))
        return result

    discarded: Counter[str] = Counter()

    class Discards(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            prefix = "discarded a quiz question: "
            if record.getMessage().startswith(prefix):
                discarded[record.getMessage().removeprefix(prefix)] += 1

    handler = Discards()
    quizzes.logger.addHandler(handler)
    quizzes.logger.setLevel(logging.INFO)
    llm.chat_structured = counting
    user_id, _ = await new_user()
    kept: list[dict[str, Any]] = []
    try:
        async with SessionLocal() as db:
            topics = list(await db.scalars(select(KnowledgeChunk.topic).distinct()))
            for topic in sorted(topics):
                chunks = list(
                    await db.scalars(
                        select(KnowledgeChunk)
                        .where(KnowledgeChunk.topic == topic)
                        .order_by(KnowledgeChunk.source)
                    )
                )
                for difficulty in QUIZ_DIFFICULTIES:
                    sources = random.Random(f"{topic}-{difficulty}").sample(  # noqa: S311
                        chunks, min(quizzes.SOURCES_PER_CALL, len(chunks))
                    )
                    drafts = await quizzes._draft(sources, [], difficulty, QUIZ_COUNT, user_id)
                    kept.extend(
                        {
                            "topic": topic,
                            "difficulty": difficulty,
                            "question": draft.question,
                            "options": draft.options,
                            "correct": draft.correct,
                            "explanation": draft.explanation,
                            "sources": [sources[n - 1].source for n in draft.sources],
                            "my_verdict": None,  # correct, ambiguous or wrong
                        }
                        for draft in drafts
                    )
    finally:
        llm.chat_structured = original
        quizzes.logger.removeHandler(handler)
    rows = await usage(user_id)
    await remove_user(user_id)

    total = sum(written)
    failed_rules = sum(discarded.values())
    checked = total - failed_rules
    rng = random.Random(0)  # noqa: S311 (a fixed sample, not a secret)
    sample = rng.sample(kept, min(SPOT_CHECK, len(kept)))
    data = {
        "calls": len(written),
        "written": total,
        "failed_rules": failed_rules,
        "rule_reasons": dict(discarded),
        "failed_second_check": checked - len(kept),
        "kept": len(kept),
        "kept_share": round(len(kept) / total, 3) if total else None,
        "cost_usd": round(sum(row.cost_usd for row in rows), 4),
        "spot_check": sample,
    }
    markdown = table(
        ["Generated quiz questions", "Count", "Share"],
        [
            ["Written by the model", total, "100%" if total else "-"],
            ["Failed the rule checks", failed_rules, share(failed_rules, total)],
            [
                "Failed the second model's check",
                checked - len(kept),
                share(checked - len(kept), total),
            ],
            ["Kept", len(kept), share(len(kept), total)],
        ],
    )
    return data, markdown


def share(part: int, whole: int) -> str:
    return f"{part / whole:.0%}" if whole else "-"


# --- Running ---


def run_info() -> dict[str, Any]:
    settings = get_settings()
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    return {
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": commit,
        "provider": settings.llm_provider,
        "chat_model": settings.openai_chat_model,
        "eval_model": settings.openai_eval_model,
        "embed_model": llm.embed_model(),
        "reranker": settings.reranker,
        "rerank_model": settings.rerank_model,
    }


def save(
    folder: Path, name: str, data: dict[str, Any], markdown: str, info: dict[str, Any]
) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    write = {"encoding": "utf-8", "newline": "\n"}  # the same bytes on Windows and Linux
    (folder / f"{name}.json").write_text(
        json.dumps({"run": info, **data}, indent=2, ensure_ascii=False) + "\n", **write
    )
    note = f"Measured {info['date'][:10]}, {info['provider']} provider, commit {info['commit']}."
    (folder / f"{name}.md").write_text(f"{markdown}\n\n{note}\n", **write)
    print(f"\n## {name}\n\n{markdown}\n")


async def main(parts: list[str], repeats: int, interviews: int, marks_only: bool) -> None:
    info = {**run_info(), "kb_version": await kb_version()}
    if info["kb_version"] is None:
        raise SystemExit("The knowledge base is empty. Run python -m scripts.ingest first.")
    folder = EVAL / "results" / ("offline" if info["provider"] == "fake" else "")

    async def retrieval() -> None:
        save(folder, "retrieval", *await run_retrieval(), info)

    async def scoring() -> None:
        if marks_only:
            saved = json.loads((folder / "scoring.json").read_text(encoding="utf-8"))
            data, markdown = add_marks(saved)
            save(folder, "scoring", data, markdown, saved["run"])
        else:
            save(folder, "scoring", *await run_scoring(repeats), info)

    async def interviews_() -> None:
        data, markdown = await run_interviews(interviews)
        for name in data:
            save(folder, name, data[name], markdown[name], info)

    async def quiz() -> None:
        save(folder, "quiz", *await run_quiz(), info)

    steps: dict[str, Callable[[], Awaitable[None]]] = {
        "retrieval": retrieval,
        "scoring": scoring,
        "interviews": interviews_,
        "quiz": quiz,
    }
    try:
        for part in steps if "all" in parts else parts:
            await steps[part]()
    finally:
        await interviewer.checkpoint_pool().close()
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "parts", nargs="+", choices=["retrieval", "scoring", "interviews", "quiz", "all"]
    )
    parser.add_argument("--repeats", type=int, default=3, help="scoring runs per answer")
    parser.add_argument("--interviews", type=int, default=3, help="whole interviews to run")
    parser.add_argument(
        "--marks-only",
        action="store_true",
        help="scoring: add the marks to the scores saved by an earlier run, without model calls",
    )
    options = parser.parse_args()
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(
        main(options.parts, options.repeats, options.interviews, options.marks_only),
        loop_factory=loop_factory,
    )
