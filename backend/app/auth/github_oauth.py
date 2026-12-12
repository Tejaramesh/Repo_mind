"""GitHub sign-in (T034). Identity only: no scope, and the user token is discarded.

Two callers share this flow. The web app returns to the frontend with a login code. The MCP adapter
(app/mcp/browser_auth.py) returns to a loopback address on its own machine with a login code and its
own state value; the code is then exchanged for a personal access token.
"""

import base64
import hashlib
import hmac
import json
import secrets
import time
from urllib.parse import urlencode, urlparse

import httpx

from app.auth import codes
from app.config import get_settings
from app.db import access

AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
TOKEN_URL = "https://github.com/login/oauth/access_token"
USER_URL = "https://api.github.com/user"
STATE_TTL_SECONDS = 600
LOOPBACK_HOSTS = ("127.0.0.1", "localhost")
MAX_CLIENT_STATE_CHARS = 128


class SignInFailed(Exception):
    """Sign-in could not complete. The message is fixed and never includes the GitHub response."""


class InvalidCallback(Exception):
    """The MCP adapter's callback is not a loopback URL on /callback."""


def _state_key() -> bytes:
    key = get_settings().session_signing_key
    if not key:
        raise RuntimeError("SESSION_SIGNING_KEY is not set")
    return key.encode()


def _sign(body: str) -> str:
    return hmac.new(_state_key(), body.encode(), hashlib.sha256).hexdigest()


def _make_state(payload: str = "", now: int | None = None) -> str:
    """State is nonce.expires.payload.signature. The payload is base64url with no dots."""
    nonce = secrets.token_urlsafe(16)
    expires = int(now if now is not None else time.time()) + STATE_TTL_SECONDS
    body = f"{nonce}.{expires}.{payload}"
    return f"{body}.{_sign(body)}"


def _state_payload(state: str, now: int | None = None) -> str | None:
    """Return the signed payload when the state is genuine and unexpired, otherwise None."""
    try:
        nonce, expires, payload, sig = state.split(".")
    except ValueError:
        return None
    body = f"{nonce}.{expires}.{payload}"
    current = int(now if now is not None else time.time())
    if not hmac.compare_digest(_sign(body), sig) or not int(expires) > current:
        return None
    return payload


def _validated_callback(callback: str) -> str:
    parsed = urlparse(callback)
    valid = (
        parsed.scheme == "http"
        and parsed.hostname in LOOPBACK_HOSTS
        and parsed.port is not None
        and parsed.path == "/callback"
        and not parsed.query
        and not parsed.fragment
    )
    if not valid:
        raise InvalidCallback("invalid callback")
    return callback


def login_redirect_url() -> str:
    settings = get_settings()
    params = {
        "client_id": settings.github_app_client_id,
        "redirect_uri": settings.github_oauth_redirect_url,
        "state": _make_state(),
    }
    # No scope parameter: sign-in requests no repository permissions (FR-001, SC-022).
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def mcp_login_redirect_url(callback: str, client_state: str) -> str:
    """GitHub sign-in that ends at the adapter's loopback callback instead of the web app."""
    callback = _validated_callback(callback)
    if not client_state or len(client_state) > MAX_CLIENT_STATE_CHARS:
        raise InvalidCallback("invalid state")
    target = json.dumps({"cb": callback, "st": client_state}, separators=(",", ":"))
    payload = base64.urlsafe_b64encode(target.encode()).rstrip(b"=").decode()
    settings = get_settings()
    params = {
        "client_id": settings.github_app_client_id,
        "redirect_uri": settings.github_oauth_redirect_url,
        "state": _make_state(payload),
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def _mcp_target(payload: str) -> tuple[str, str] | None:
    """Decode the adapter's callback and state from a verified payload. Empty means web sign-in."""
    if not payload:
        return None
    try:
        padded = payload + "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded))
        return _validated_callback(data["cb"]), str(data["st"])
    except (ValueError, KeyError, TypeError, InvalidCallback) as exc:
        raise SignInFailed("signin_failed") from exc


def handle_callback(code: str, state: str, http: httpx.Client | None = None) -> str:
    """Verify state, exchange the code, record the user, and return where to send the browser."""
    payload = _state_payload(state) if code and state else None
    if payload is None:
        raise SignInFailed("signin_failed")
    mcp_target = _mcp_target(payload)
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
    if mcp_target is not None:
        callback, client_state = mcp_target
        return f"{callback}?{urlencode({'code': login_code, 'state': client_state})}"
    return f"{settings.frontend_origin.rstrip('/')}/?{urlencode({'code': login_code})}"
