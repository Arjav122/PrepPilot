"""Who may call which route. A new route fails these tests until it is listed here."""

import pytest
from httpx2 import ASGITransport, AsyncClient

from app.deps import AdminUser
from app.main import create_app
from tests.conftest import Account, make_account

API = "/api/v1"
PUBLIC = {
    ("GET", "/health"),
    ("GET", "/ready"),
    ("POST", f"{API}/auth/register"),
    ("POST", f"{API}/auth/login"),
    ("POST", f"{API}/auth/refresh"),
    ("POST", f"{API}/auth/logout"),
    ("POST", f"{API}/auth/forgot-password"),
    ("POST", f"{API}/auth/reset-password"),
}
# Each works only on the caller's own account, because the path holds no id.
USER = {
    ("GET", f"{API}/users/me"),
    ("PATCH", f"{API}/users/me"),
    ("DELETE", f"{API}/users/me"),
    ("POST", f"{API}/users/me/password"),
    ("GET", f"{API}/users/me/export"),
}


def all_routes() -> set[tuple[str, str]]:
    paths = create_app().openapi()["paths"]
    return {(method.upper(), path) for path, methods in paths.items() for method in methods}


def test_every_route_is_listed() -> None:
    assert all_routes() == PUBLIC | USER


@pytest.mark.parametrize(("method", "path"), sorted(all_routes() - PUBLIC))
async def test_anonymous_callers_get_401(client: AsyncClient, method: str, path: str) -> None:
    response = await client.request(method, path)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_changes_touch_only_the_callers_account(
    client: AsyncClient, account: Account
) -> None:
    other = await make_account(client, "other@example.com")

    await client.patch(f"{API}/users/me", json={"full_name": "New"}, headers=other.headers)
    await client.delete(f"{API}/users/me", headers=other.headers)

    mine = await client.get(f"{API}/users/me", headers=account.headers)
    assert (mine.status_code, mine.json()["full_name"]) == (200, "Test Person")
    assert (await client.get(f"{API}/users/me", headers=other.headers)).status_code == 401


async def test_admin_routes_need_the_admin_role(client: AsyncClient, account: Account) -> None:
    """The first real admin route arrives in Phase 6, so use a stand-in."""
    app = create_app()

    @app.get("/admin-only")
    async def admin_only(admin: AdminUser) -> str:
        return admin.role

    admin = await make_account(client, "admin@example.com", role="admin")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        assert (await http.get("/admin-only")).status_code == 401
        assert (await http.get("/admin-only", headers=account.headers)).status_code == 403
        assert (await http.get("/admin-only", headers=admin.headers)).json() == "admin"
