"""Sign-in requests no scope, keeps no GitHub token, and logs no token (T083, FR-003, SC-016, SC-022)."""

import logging
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.auth import github_oauth
from app.db import access

USER_TOKEN = "gho_test_user_token_value_123"


def test_login_redirect_has_no_scope() -> None:
    url = github_oauth.login_redirect_url()
    assert "scope" not in parse_qs(urlparse(url).query)


def test_callback_stores_no_token_and_logs_none(seed_users, caplog) -> None:
    state = parse_qs(urlparse(github_oauth.login_redirect_url()).query)["state"][0]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/login/oauth/access_token":
            return httpx.Response(200, json={"access_token": USER_TOKEN, "scope": ""})
        if request.url.path == "/user":
            assert request.headers["authorization"] == f"Bearer {USER_TOKEN}"
            return httpx.Response(200, json={"id": 4242, "login": "octo"})
        return httpx.Response(404)

    caplog.set_level(logging.DEBUG)
    http = httpx.Client(transport=httpx.MockTransport(handler))
    redirect = github_oauth.handle_callback("github-code", state, http=http)

    assert "code=" in redirect
    assert USER_TOKEN not in redirect
    assert access.get_user_login("4242") == "octo"
    assert USER_TOKEN not in caplog.text
    # No table holds the GitHub token: the only stored values are the owner and login.
    from sqlalchemy import text

    from app.db.session import owner_transaction

    with owner_transaction("4242") as c:
        dump = " ".join(str(v) for row in c.execute(text("SELECT * FROM users")).all() for v in row)
    assert USER_TOKEN not in dump


def test_callback_rejects_forged_state() -> None:
    from app.auth.github_oauth import SignInFailed

    with pytest.raises(SignInFailed):
        github_oauth.handle_callback("code", "forged.0.sig")
