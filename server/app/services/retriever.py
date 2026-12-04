"""Finds the notes and questions that fit a query.

Hybrid search in Qdrant -> text from Postgres -> cross-encoder reranking -> MMR for variety.
"""

import asyncio
import hashlib
import json
import logging
from collections.abc import Collection, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from uuid import UUID

from fastembed.rerank.cross_encoder import TextCrossEncoder
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import InterviewSession, KnowledgeChunk, PracticeAnswer, Question, Turn
from app.services import cache, llm, vectorstore
from app.services.vectorstore import Hit, Kind, SearchError

logger = logging.getLogger(__name__)

CANDIDATES = 30  # from the hybrid search
FINALISTS = 10  # kept after reranking
MMR_LAMBDA = 0.7  # 1 = only relevance, 0 = only variety
CACHE_SECONDS = 3600
RERANK_THREADS = 4  # the default is all cores of the host, also in a container that may use fewer


@dataclass(frozen=True)
class Stages:
    """Which parts of the pipeline run. The evaluation switches them off one by one."""

    dense: bool = True
    bm25: bool = True
    rerank: bool = True
    mmr: bool = True


ALL_STAGES = Stages()


async def search_chunks(
    db: AsyncSession,
    query: str,
    *,
    topic: str | None = None,
    k: int = 5,
    user_id: UUID | None = None,
    stages: Stages = ALL_STAGES,
) -> list[KnowledgeChunk]:
    """The best passages from the notes, best first."""
    filters = {"topic": [topic]} if topic else {}
    ids = await _search(db, "kb_chunks", query, filters, (), k, user_id, stages)
    rows = await db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.id.in_(ids)))
    found = {row.id: row for row in rows}
    return [found[id_] for id_ in ids if id_ in found]


async def search_questions(
    db: AsyncSession,
    query: str,
    *,
    topic: str | None = None,
    difficulty: str | None = None,
    role: str | None = None,
    exclude: Collection[UUID] = (),
    k: int = 5,
    user_id: UUID | None = None,
    stages: Stages = ALL_STAGES,
) -> list[Question]:
    """The best questions from the bank, best first. `exclude` is for questions already asked."""
    filters: dict[str, list[str]] = {}
    if topic:
        filters["topic"] = [topic]
    if difficulty:
        filters["difficulty"] = [difficulty]
    if role:
        filters["role_tags"] = [role, "all"]
    ids = await _search(db, "kb_questions", query, filters, exclude, k, user_id, stages)
    rows = await db.scalars(select(Question).where(Question.id.in_(ids)))
    found = {row.id: row for row in rows}
    return [found[id_] for id_ in ids if id_ in found]


async def recent_source_ids(db: AsyncSession, user_id: UUID, days: int = 7) -> set[UUID]:
    """Questions (and notes) this user met lately, to avoid repeating them."""
    since = datetime.now(UTC) - timedelta(days=days)
    used = (
        select(func.unnest(Turn.source_ids))
        .join(InterviewSession, InterviewSession.id == Turn.session_id)
        .where(InterviewSession.user_id == user_id, InterviewSession.created_at >= since)
    )
    practised = select(PracticeAnswer.question_id).where(
        PracticeAnswer.user_id == user_id, PracticeAnswer.created_at >= since
    )
    return {*await db.scalars(used), *await db.scalars(practised)}


def question_text(question: Question) -> str:
    """What the search index and the reranker see of a question."""
    return question.text + "\n" + "; ".join(question.key_points)


# --- Pipeline ---


async def _search(
    db: AsyncSession,
    kind: Kind,
    query: str,
    filters: Mapping[str, Sequence[str]],
    exclude: Collection[UUID],
    k: int,
    user_id: UUID | None,
    stages: Stages,
) -> list[UUID]:
    version = await db.scalar(select(func.max(KnowledgeChunk.kb_version)))
    if version is None:
        raise SearchError("The knowledge base is empty. Run scripts/ingest.py first")

    key = _cache_key(version, kind, query, filters, exclude, k, stages)
    if (cached := await cache.get(key)) is not None:
        await llm.log_usage("retrieval", llm.embed_model(), user_id=user_id, cache_hit=True)
        return [UUID(id_) for id_ in json.loads(cached)]

    query_vector = None
    if stages.dense:
        [query_vector] = await llm.embed([query], feature="retrieval", user_id=user_id)
    hits = await vectorstore.search(
        kind,
        query,
        query_vector,
        filters=filters,
        exclude=exclude,
        use_bm25=stages.bm25,
        limit=CANDIDATES,
    )
    if any(hit.embed_model != llm.embed_model() for hit in hits):
        # Vectors of two models cannot be compared, and the results would look only a bit odd.
        raise SearchError("The embedding model has changed. Run scripts/ingest.py again")

    scores = [hit.score for hit in hits]
    if stages.rerank and get_settings().reranker == "local" and hits:
        texts = await _texts(db, kind, [hit.id for hit in hits])
        hits = [hit for hit in hits if hit.id in texts]
        documents = [texts[hit.id] for hit in hits]
        scores = await asyncio.to_thread(_rerank, query, documents)
    best = sorted(zip(scores, hits, strict=True), key=lambda pair: pair[0], reverse=True)
    ranked = [(hit, score) for score, hit in best[: max(FINALISTS, k)]]

    chosen = mmr(ranked, k) if stages.mmr else [hit.id for hit, _ in ranked[:k]]
    await cache.put(key, json.dumps([str(id_) for id_ in chosen]), CACHE_SECONDS)
    return chosen


def mmr(ranked: Sequence[tuple[Hit, float]], k: int, weight: float = MMR_LAMBDA) -> list[UUID]:
    """Maximal marginal relevance: repeatedly take the item that is relevant but not a repeat.

    Each step picks the highest weight * relevance - (1 - weight) * similarity to what is chosen.
    """
    if not ranked:
        return []
    # Reranker and RRF scores have different ranges, so bring relevance to 0..1 first.
    scores = [score for _, score in ranked]
    low, spread = min(scores), (max(scores) - min(scores)) or 1.0
    remaining = {hit.id: (hit.dense, (score - low) / spread) for hit, score in ranked}
    closest = dict.fromkeys(remaining, 0.0)  # similarity to the nearest chosen item

    chosen: list[UUID] = []
    while remaining and len(chosen) < k:
        best = max(remaining, key=lambda i: weight * remaining[i][1] - (1 - weight) * closest[i])
        chosen.append(best)
        vector, _ = remaining.pop(best)
        for id_, (other, _) in remaining.items():
            closest[id_] = max(closest[id_], _cosine(vector, other))
    return chosen


def _cosine(a: list[float], b: list[float]) -> float:
    """Qdrant stores cosine vectors with length 1, so the dot product is enough."""
    return sum(x * y for x, y in zip(a, b, strict=True))


@lru_cache
def reranker() -> TextCrossEncoder:
    return TextCrossEncoder(get_settings().rerank_model, threads=RERANK_THREADS)


def _rerank(query: str, documents: list[str]) -> list[float]:
    # One pair at a time: in a batch, every text is padded to the longest one. Measured with 30
    # passages, a batch of 1 was faster than 64 and used a third of the memory (decision 17).
    return list(reranker().rerank(query, documents, batch_size=1))


async def _texts(db: AsyncSession, kind: Kind, ids: list[UUID]) -> dict[UUID, str]:
    if kind == "kb_chunks":
        chunks = await db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.id.in_(ids)))
        return {chunk.id: chunk.content for chunk in chunks}
    questions = await db.scalars(select(Question).where(Question.id.in_(ids)))
    return {question.id: question_text(question) for question in questions}


def _cache_key(
    version: int,
    kind: Kind,
    query: str,
    filters: Mapping[str, Sequence[str]],
    exclude: Collection[UUID],
    k: int,
    stages: Stages,
) -> str:
    """The same key means the same result for anyone, so sharing it between users is safe."""
    settings = get_settings()
    reranker_name = settings.rerank_model if settings.reranker == "local" else "none"
    parts = [
        kind,
        query,
        dict(filters),
        sorted(str(id_) for id_ in exclude),
        k,
        asdict(stages),
        reranker_name,
        llm.embed_model(),
    ]
    digest = hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()
    return f"ret:{version}:{digest}"
