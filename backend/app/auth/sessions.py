"""Signed session tokens (T032). HMAC-SHA256 with SESSION_SIGNING_KEY; no session storage."""

import base64
import hashlib
import hmac
import json
import secrets
import time

from app.config import SESSION_TTL_SECONDS, get_settings


class SessionInvalid(Exception):
    """Raised for malformed, forged, or expired session tokens. The message is fixed."""


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def _key() -> bytes:
    key = get_settings().session_signing_key
    if not key:
        raise RuntimeError("SESSION_SIGNING_KEY is not set")
    return key.encode()


def _sign(payload: bytes) -> bytes:
    return hmac.new(_key(), payload, hashlib.sha256).digest()


def issue_session(owner_id: str, now: float | None = None) -> str:
    issued = int(now if now is not None else time.time())
    claims = {
        "sub": owner_id,
        "exp": issued + SESSION_TTL_SECONDS,
        "jti": secrets.token_urlsafe(16),
    }
    body = json.dumps(claims, separators=(",", ":"))
    payload = _b64(body.encode())
    return f"{payload}.{_b64(_sign(payload.encode()))}"


def verify_session(token: str, now: float | None = None) -> str:
    """Return the owner_id for a valid, unexpired session token. Raises SessionInvalid otherwise."""
    return verify_session_claims(token, now)[0]


def verify_session_claims(token: str, now: float | None = None) -> tuple[str, str]:
    """Return (owner_id, session_id). Tokens issued before session IDs existed are rejected, so those
    users sign in once more. Revocation is checked by the caller, which knows the owner."""
    try:
        payload, signature = token.split(".", 1)
        expected = _sign(payload.encode())
        if not hmac.compare_digest(expected, _unb64(signature)):
            raise SessionInvalid("invalid session")
        claims = json.loads(_unb64(payload))
    except (ValueError, TypeError, KeyError) as exc:
        raise SessionInvalid("invalid session") from exc
    current = now if now is not None else time.time()
    if not isinstance(claims.get("exp"), int) or claims["exp"] <= current:
        raise SessionInvalid("expired session")
    if not isinstance(claims.get("sub"), str) or not claims["sub"]:
        raise SessionInvalid("invalid session")
    if not isinstance(claims.get("jti"), str) or not claims["jti"]:
        raise SessionInvalid("invalid session")
    return claims["sub"], claims["jti"]
