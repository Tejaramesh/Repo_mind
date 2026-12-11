"""Personal access tokens (T035). Stored only as SHA-256 of the full rmpat_ value (FR-043)."""

import base64
import hashlib
import secrets

from app.db import access

TOKEN_PREFIX = "rmpat_"


class TokenInvalid(Exception):
    """Unknown or revoked token. The message never includes the token value."""


def generate_token() -> str:
    raw = secrets.token_bytes(32)
    return TOKEN_PREFIX + base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def resolve_token(token: str) -> str:
    """Return the owner_id for an active token. Refuses unknown and revoked tokens."""
    if not token.startswith(TOKEN_PREFIX):
        raise TokenInvalid("invalid token")
    row = access.token_by_hash(hash_token(token))
    if row is None or row["revoked_at"] is not None:
        raise TokenInvalid("invalid token")
    return row["owner_id"]
