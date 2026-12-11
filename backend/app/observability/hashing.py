"""Owner hashing for logs (research R21). Plain SHA-256 is not allowed."""

import hashlib
import hmac

from app.config import get_settings


def owner_hash(owner_id: str, key: bytes | None = None) -> str:
    """Return HMAC-SHA256 hex of the owner ID, keyed by LOG_HASH_KEY."""
    if key is None:
        key = get_settings().log_hash_key.encode()
    if not key:
        raise RuntimeError("LOG_HASH_KEY is not set")
    return hmac.new(key, owner_id.encode(), hashlib.sha256).hexdigest()
