"""GitHub sign-in (T034). Identity only: no scope, and the user token is discarded.

The web app returns to the frontend with a single-use login code, which is exchanged for a session.
"""

import hashlib
import hmac
import secrets
import time
from urllib.parse import urlencode

import httpx

from app.auth import codes
from app.config import get_settings
from app.db import access

AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
TOKEN_URL = "https://github.com/login/oauth/access_token"
USER_URL = "https://api.github.com/user"
STATE_TTL_SECONDS = 600


class SignInFailed(Exception):
    """Sign-in could not complete. The message is fixed and never includes the GitHub response."""


def _state_key() -> bytes:
    key = get_settings().session_signing_key
    if not key:
        raise RuntimeError("SESSION_SIGNING_KEY is not set")
    return key.encode()


def _sign(body: str) -> str:
    return hmac.new(_state_key(), body.encode(), hashlib.sha256).hexdigest()


def _make_state(now: int | None = None) -> str:
    """State is nonce.expires.signature, signed with the session key."""
    nonce = secrets.token_urlsafe(16)
    expires = int(now if now is not None else time.time()) + STATE_TTL_SECONDS
    body = f"{nonce}.{expires}"
    return f"{body}.{_sign(body)}"


def _state_is_valid(state: str, now: int | None = None) -> bool:
    """True only for a genuine, unexpired state that this server issued."""
    try:
        nonce, expires, sig = state.split(".")
    except ValueError:
        return False
    body = f"{nonce}.{expires}"
    current = int(now if now is not None else time.time())
    return hmac.compare_digest(_sign(body), sig) and int(expires) > current


def login_redirect_url() -> str:
    settings = get_settings()
    params = {
        "client_id": settings.github_app_client_id,
        "redirect_uri": settings.github_oauth_redirect_url,
        "state": _make_state(),
    }
    # No scope parameter: sign-in requests no repository permissions (FR-001, SC-022).
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def handle_callback(code: str, state: str, http: httpx.Client | None = None) -> str:
    """Verify state, exchange the code, record the user, and return the frontend URL with a login code."""
    if not (code and state and _state_is_valid(state)):
        raise SignInFailed("signin_failed")
    settings = get_settings()
    client = http or httpx.Client(timeout=10.0)
    try:
        token_resp = client.post(
            TOKEN_URL,
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.github_app_client_id,
                "client_secret": settings.github_app_client_secret,
                "code": code,
                "redirect_uri": settings.github_oauth_redirect_url,
            },
        )
        user_token = (
            token_resp.json().get("access_token") if token_resp.status_code == 200 else None
        )
        if not user_token:
            raise SignInFailed("signin_failed")
        user_resp = client.get(
            USER_URL,
            headers={
                "Authorization": f"Bearer {user_token}",
                "Accept": "application/vnd.github+json",
            },
        )
        if user_resp.status_code != 200:
            raise SignInFailed("signin_failed")
        profile = user_resp.json()
        user_token = None  # discarded: never stored, logged, or returned (FR-003)
    except (httpx.HTTPError, ValueError) as exc:
        raise SignInFailed("signin_failed") from exc
    finally:
        if http is None:
            client.close()

    owner_id = str(profile["id"])
    access.upsert_user(owner_id, str(profile.get("login", "")))
    login_code = codes.create_login_code(owner_id)
    return f"{settings.frontend_origin.rstrip('/')}/?{urlencode({'code': login_code})}"
