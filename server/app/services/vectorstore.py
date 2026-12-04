"""Qdrant client. Collections and search arrive in Phase 2."""

from functools import lru_cache

from qdrant_client import AsyncQdrantClient

from app.config import get_settings


@lru_cache
def client() -> AsyncQdrantClient:
    settings = get_settings()
    return AsyncQdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key.get_secret_value() or None,
        timeout=5,
        check_compatibility=False,  # would make a blocking network call here
    )


async def ping() -> None:
    """Raise if Qdrant does not answer or rejects the API key."""
    await client().get_collections()
