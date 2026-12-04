"""Everything that talks to Qdrant.

Postgres is the source of truth and Qdrant is a search index over it, with the same ids. Each kind
of content lives in a numbered collection behind an alias. A new index is built next to the old
one, and then the alias moves, so a search never sees a half-built index.
"""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal
from uuid import UUID

from fastembed import SparseTextEmbedding
from qdrant_client import AsyncQdrantClient, models
from qdrant_client.http.exceptions import ApiException

from app.config import get_settings
from app.services.llm import EMBED_DIM

Kind = Literal["kb_chunks", "kb_questions"]
KINDS: tuple[Kind, ...] = ("kb_chunks", "kb_questions")
FILTER_FIELDS: dict[Kind, tuple[str, ...]] = {
    "kb_chunks": ("topic",),
    "kb_questions": ("topic", "difficulty", "role_tags", "importance"),
}
UPLOAD_BATCH = 32


class SearchError(Exception):
    """The knowledge base cannot be searched. Shown to the client as a 503."""


@dataclass(frozen=True)
class Point:
    id: UUID
    text: str
    dense: list[float]
    payload: dict[str, Any]


@dataclass(frozen=True)
class Hit:
    id: UUID
    score: float
    dense: list[float]
    embed_model: str


@lru_cache
def client() -> AsyncQdrantClient:
    settings = get_settings()
    return AsyncQdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key.get_secret_value() or None,
        timeout=15,
        check_compatibility=False,  # would make a blocking network call here
    )


@lru_cache
def bm25() -> SparseTextEmbedding:
    """Word counts and stop words, no neural network. Qdrant adds the word rarity (IDF)."""
    return SparseTextEmbedding("Qdrant/bm25")


async def ping() -> None:
    """Raise if Qdrant does not answer or rejects the API key."""
    await client().get_collections()


# --- Search ---


async def search(
    kind: Kind,
    query: str,
    query_vector: list[float] | None,
    *,
    filters: Mapping[str, Sequence[str]],
    exclude: Collection[UUID] = (),
    use_bm25: bool = True,
    limit: int = 30,
) -> list[Hit]:
    """One request: search by meaning and by words, then merge both rankings (RRF) on the server.

    A filter maps a payload field to the accepted values.
    """
    condition = models.Filter(
        must=[
            models.FieldCondition(key=field, match=models.MatchAny(any=list(values)))
            for field, values in filters.items()
        ],
        must_not=[models.HasIdCondition(has_id=list(exclude))] if exclude else None,
    )
    searches = []
    if query_vector is not None:
        searches.append(
            models.Prefetch(query=query_vector, using="dense", filter=condition, limit=limit)
        )
    if use_bm25:
        words = _sparse(next(iter(bm25().query_embed(query))))
        searches.append(models.Prefetch(query=words, using="sparse", filter=condition, limit=limit))
    try:
        response = await client().query_points(
            _alias(kind),
            prefetch=searches,
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit,
            with_payload=["embed_model"],
            with_vectors=["dense"],
        )
    except ApiException as error:
        raise SearchError("The knowledge base is unavailable right now") from error
    return [
        Hit(UUID(str(p.id)), p.score, _dense(p.vector), (p.payload or {})["embed_model"])
        for p in response.points
    ]


# --- Building an index ---


async def live_points(kind: Kind) -> dict[UUID, models.Record]:
    """Everything in the current index, or nothing if there is none yet."""
    if _alias(kind) not in await _aliases():
        return {}
    records: list[models.Record] = []
    offset = None
    while True:
        page, offset = await client().scroll(
            _alias(kind), limit=100, offset=offset, with_payload=True, with_vectors=["dense"]
        )
        records += page
        if offset is None:
            return {UUID(str(record.id)): record for record in records}


def dense_vector(record: models.Record) -> list[float]:
    return _dense(record.vector)


async def newest_version() -> int:
    """Highest number used by any collection, including one left over from a failed build."""
    return max([version for _, version in await _collections()], default=0)


async def build(kind: Kind, version: int, points: Sequence[Point]) -> None:
    """Fill a new collection. Searches keep using the old one until `switch`."""
    name = _collection(kind, version)
    await client().create_collection(
        name,
        vectors_config={
            "dense": models.VectorParams(size=EMBED_DIM, distance=models.Distance.COSINE)
        },
        sparse_vectors_config={"sparse": models.SparseVectorParams(modifier=models.Modifier.IDF)},
    )
    for field in FILTER_FIELDS[kind]:
        await client().create_payload_index(name, field, models.PayloadSchemaType.KEYWORD)

    sparse = bm25().embed([point.text for point in points])
    structs = [
        models.PointStruct(
            id=str(point.id),
            vector={"dense": point.dense, "sparse": _sparse(words)},
            payload=point.payload,
        )
        for point, words in zip(points, sparse, strict=True)
    ]
    for start in range(0, len(structs), UPLOAD_BATCH):
        await client().upsert(name, structs[start : start + UPLOAD_BATCH], wait=True)

    stored = (await client().count(name, exact=True)).count
    if stored != len(points):
        raise SearchError(f"{name} holds {stored} points instead of {len(points)}")


async def switch(version: int) -> None:
    """Point all aliases at the new collections in one atomic step."""
    existing = await _aliases()
    changes: list[models.CreateAliasOperation | models.DeleteAliasOperation] = []
    for kind in KINDS:
        alias = _alias(kind)
        if alias in existing:
            changes.append(
                models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=alias))
            )
        changes.append(
            models.CreateAliasOperation(
                create_alias=models.CreateAlias(
                    collection_name=_collection(kind, version), alias_name=alias
                )
            )
        )
    await client().update_collection_aliases(changes)


async def delete_other_versions(keep: int) -> None:
    for name, version in await _collections():
        if version != keep:
            await client().delete_collection(name)


# --- Helpers ---


def _alias(kind: Kind) -> str:
    return get_settings().qdrant_prefix + kind


def _collection(kind: Kind, version: int) -> str:
    return f"{_alias(kind)}_v{version}"


async def _aliases() -> set[str]:
    return {item.alias_name for item in (await client().get_aliases()).aliases}


async def _collections() -> list[tuple[str, int]]:
    """Our own collections and their versions. Anything else on the server is left alone."""
    pattern = re.compile(rf"(?:{'|'.join(re.escape(_alias(kind)) for kind in KINDS)})_v(\d+)")
    names = [item.name for item in (await client().get_collections()).collections]
    return [(name, int(match[1])) for name in names if (match := pattern.fullmatch(name))]


def _sparse(words: Any) -> models.SparseVector:
    return models.SparseVector(indices=words.indices.tolist(), values=words.values.tolist())


def _dense(vector: Any) -> list[float]:
    """The client types named vectors as a wide union; ours always have a `dense` list."""
    dense: list[float] = vector["dense"]
    return dense
