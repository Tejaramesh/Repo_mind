"""CORS and auth on data routes (T037a, FR-040, SC-023)."""

import pytest

PROD = "https://repomind.example"


@pytest.mark.asyncio
async def test_production_origin_is_allowed(client) -> None:
    resp = await client.get("/auth/github/login", headers={"Origin": PROD})
    assert resp.headers.get("access-control-allow-origin") == PROD
    assert resp.headers.get("access-control-allow-credentials") is None


@pytest.mark.asyncio
async def test_preview_origin_matches_anchored_pattern(client) -> None:
    origin = "https://repomind-web-git-feature-abc123.vercel.app"
    resp = await client.get("/auth/github/login", headers={"Origin": origin})
    assert resp.headers.get("access-control-allow-origin") == origin


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "origin",
    [
        "https://evil-repomind-web.vercel.app.example.com",
        "https://repomind-web.vercel.app.evil.com",
        "https://otherproject-abc.vercel.app",
        "http://repomind.example",
    ],
)
async def test_other_origins_are_refused(client, origin: str) -> None:
    resp = await client.get("/auth/github/login", headers={"Origin": origin})
    assert resp.headers.get("access-control-allow-origin") is None


@pytest.mark.asyncio
async def test_unauthenticated_data_route_returns_401_from_allowed_origin(client) -> None:
    resp = await client.get("/me", headers={"Origin": PROD})
    assert resp.status_code == 401
    assert resp.json()["error"] == "unauthenticated"
