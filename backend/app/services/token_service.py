"""Personal access token management (T126). The token value is returned once, at creation."""

import uuid

from app.api.deps import Principal
from app.api.errors import ApiError
from app.auth import api_tokens
from app.db import access
from app.observability.hashing import owner_hash
from app.observability.logging import log_event


def _iso(value) -> str | None:
    return value.isoformat() if value is not None else None


def _view(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "label": row["label"],
        "created_at": _iso(row["created_at"]),
        "last_used_at": _iso(row["last_used_at"]),
        "revoked_at": _iso(row["revoked_at"]),
    }


def create_token(principal: Principal, label: str) -> dict:
    return create_token_for_owner(principal.owner_id, label)


def create_token_for_owner(owner_id: str, label: str) -> dict:
    """Mint a token for an owner whose identity was just verified (web session or MCP sign-in)."""
    token = api_tokens.generate_token()
    token_id = uuid.uuid4()
    access.insert_api_token(owner_id, token_id, api_tokens.hash_token(token), label)
    log_event(
        "token_create",
        outcome="created",
        owner_hash=owner_hash(owner_id),
    )
    created = next(r for r in access.list_api_tokens(owner_id) if r["id"] == token_id)
    return {**_view(created), "token": token}


def list_tokens(principal: Principal) -> list[dict]:
    return [_view(r) for r in access.list_api_tokens(principal.owner_id)]


def revoke_token(principal: Principal, token_id: str) -> dict:
    """Unknown, foreign, and already-revoked IDs all return the same 404."""
    try:
        parsed = uuid.UUID(token_id)
    except ValueError as exc:
        raise ApiError(404, "token_not_found", "No such token.") from exc
    if not access.revoke_api_token(principal.owner_id, parsed):
        raise ApiError(404, "token_not_found", "No such token.")
    log_event("token_revoke", outcome="revoked", owner_hash=owner_hash(principal.owner_id))
    return {"revoked": True}
