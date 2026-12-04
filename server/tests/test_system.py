import pytest
from alembic import command
from alembic.config import Config
from httpx2 import ASGITransport, AsyncClient
from qdrant_client import AsyncQdrantClient

from app.main import create_app
from app.services import vectorstore


async def test_health_is_public_and_ok(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})


async def test_startup_and_shutdown_work() -> None:
    app = create_app()
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as http:
            assert (await http.get("/ready")).status_code == 200


async def test_ready_checks_real_services(client: AsyncClient) -> None:
    response = await client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"ready": True, "checks": {"postgres": True, "qdrant": True}}


async def test_ready_is_503_when_qdrant_is_down(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = AsyncQdrantClient(url="http://127.0.0.1:1", timeout=1, check_compatibility=False)
    monkeypatch.setattr(vectorstore, "client", lambda: broken)

    response = await client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"ready": False, "checks": {"postgres": True, "qdrant": False}}
    assert (await client.get("/health")).status_code == 200


async def test_openapi_uses_the_product_name(client: AsyncClient) -> None:
    assert (await client.get("/openapi.json")).json()["info"]["title"] == "PrepPilot API"


def test_migrations_match_the_models() -> None:
    """Fails when models.py changed without a migration."""
    command.check(Config("alembic.ini"))
