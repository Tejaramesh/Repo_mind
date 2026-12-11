"""Single-use login codes (T033). Only the SHA-256 of a code is stored."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from app.config import LOGIN_CODE_TTL_SECONDS
from app.db import access


class InvalidCode(Exception):
    """Unknown, used, or expired login code."""


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def create_login_code(owner_id: str, now: datetime | None = None) -> str:
    current = now or datetime.now(UTC)
    code = secrets.token_urlsafe(32)
    access.insert_auth_code(
        _hash(code), owner_id, current + timedelta(seconds=LOGIN_CODE_TTL_SECONDS)
    )
    return code


def exchange_login_code(code: str, now: datetime | None = None) -> str:
    """Delete the row on use and return the owner_id. Rejects unknown, used, or expired codes."""
    if not code:
        raise InvalidCode("invalid code")
    owner_id = access.consume_auth_code(_hash(code), now or datetime.now(UTC))
    if owner_id is None:
        raise InvalidCode("invalid code")
    return owner_id
