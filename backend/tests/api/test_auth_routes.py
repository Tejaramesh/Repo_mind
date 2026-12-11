"""Sign-in routes: no scope requested, exchange rules, /me session-only (T039, T083 part)."""

import pytest

from app.auth import codes, sessions


@pytest.mark.asyncio
async def test_login_redirect_has_no_scope(client) -> None:
    resp = await client.get("/auth/github/login", follow_redirects=False)
    assert resp.status_code == 302
    assert "scope=" not in resp.headers["location"]
    assert "github.com/login/oauth/authorize" in resp.headers["location"]


@pytest.mark.asyncio
async def test_exchange_with_unknown_code_returns_400(client) -> None:
    resp = await client.post("/auth/exchange", json={"code": "never-issued"})
    assert resp.status_code == 400
    assert resp.json()["error"] == "invalid_code"


@pytest.mark.asyncio
async def test_exchange_code_is_single_use(client, seed_users) -> None:
    owner_a, _ = seed_users
    code = codes.create_login_code(owner_a)
    first = await client.post("/auth/exchange", json={"code": code})
    assert first.status_code == 200
    body = first.json()
    assert body["owner_login"] == "owner-a"
    assert sessions.verify_session(body["session_token"]) == owner_a
    second = await client.post("/auth/exchange", json={"code": code})
    assert second.status_code == 400


@pytest.mark.asyncio
async def test_me_requires_session(client, seed_users, session_for) -> None:
    owner_a, _ = seed_users
    ok = await client.get("/me", headers=session_for(owner_a))
    assert ok.status_code == 200
    assert ok.json() == {"owner_login": "owner-a"}


@pytest.mark.asyncio
async def test_me_refuses_forged_session(client) -> None:
    resp = await client.get("/me", headers={"Authorization": "Bearer not.a-real-token"})
    assert resp.status_code == 401
