"""MCP sign-in: the adapter's loopback callback receives a single-use login code, which becomes a working
personal access token. No web UI and no session token are involved."""

from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.auth import github_oauth
from app.config import get_settings

CALLBACK = "http://127.0.0.1:53123/callback"
CLIENT_STATE = "adapter-state-abc"
USER_TOKEN = "gho_mcp_test_user_token_value"


def _github() -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/login/oauth/access_token":
            return httpx.Response(200, json={"access_token": USER_TOKEN})
        if request.url.path == "/user":
            return httpx.Response(200, json={"id": 5150, "login": "mcp-user"})
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_mcp_login_redirects_to_github_without_scope(client) -> None:
    resp = await client.get(
        "/auth/mcp/login",
        params={"callback": CALLBACK, "state": CLIENT_STATE},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    location = resp.headers["location"]
    assert location.startswith("https://github.com/login/oauth/authorize?")
    assert "scope" not in parse_qs(urlparse(location).query)


@pytest.mark.asyncio
async def test_mcp_login_refuses_callbacks_that_are_not_loopback(client) -> None:
    for bad in (
        "https://evil.example/callback",
        "http://127.0.0.1:5000/other",
        "http://127.0.0.1/callback",
        "http://10.0.0.5:5000/callback",
    ):
        resp = await client.get(
            "/auth/mcp/login",
            params={"callback": bad, "state": CLIENT_STATE},
            follow_redirects=False,
        )
        assert resp.status_code == 400, bad
        assert resp.json()["error"] == "invalid_callback"


@pytest.mark.asyncio
async def test_mcp_sign_in_issues_a_token_that_authenticates(client, seed_users) -> None:
    state = parse_qs(urlparse(github_oauth.mcp_login_redirect_url(CALLBACK, CLIENT_STATE)).query)[
        "state"
    ][0]
    redirect = github_oauth.handle_callback("github-code", state, http=_github())

    parsed = urlparse(redirect)
    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == CALLBACK
    returned = parse_qs(parsed.query)
    assert returned["state"] == [CLIENT_STATE]
    assert USER_TOKEN not in redirect

    login_code = returned["code"][0]
    resp = await client.post("/auth/mcp/exchange", json={"code": login_code})
    assert resp.status_code == 200
    body = resp.json()
    assert body["token"].startswith("rmpat_")
    assert body["owner_login"] == "mcp-user"

    # Login codes are single-use.
    again = await client.post("/auth/mcp/exchange", json={"code": login_code})
    assert again.status_code == 400

    # The new token authenticates as a personal access token on a data route.
    repos = await client.get("/repos", headers={"Authorization": f"Bearer {body['token']}"})
    assert repos.status_code == 200


def test_web_sign_in_still_returns_to_the_frontend(seed_users) -> None:
    state = parse_qs(urlparse(github_oauth.login_redirect_url()).query)["state"][0]
    redirect = github_oauth.handle_callback("github-code", state, http=_github())
    frontend = get_settings().frontend_origin.rstrip("/")
    assert redirect.startswith(f"{frontend}/?code=")


def test_tampered_mcp_payload_is_rejected() -> None:
    state = parse_qs(urlparse(github_oauth.mcp_login_redirect_url(CALLBACK, CLIENT_STATE)).query)[
        "state"
    ][0]
    nonce, expires, payload, sig = state.split(".")
    evil = "eyJjYiI6Imh0dHA6Ly8xMjcuMC4wLjE6MS9jYWxsYmFjayIsInN0IjoieCJ9"
    forged = f"{nonce}.{expires}.{evil}.{sig}"
    assert payload != evil
    with pytest.raises(github_oauth.SignInFailed):
        github_oauth.handle_callback("github-code", forged, http=_github())
