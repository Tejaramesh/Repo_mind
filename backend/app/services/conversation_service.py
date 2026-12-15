"""Saved conversations: list, open, delete (spec 003). Foreign and missing IDs get the same response."""

import uuid

from app.api.deps import Principal
from app.api.errors import ApiError
from app.db import access


def _conversation_not_found() -> ApiError:
    return ApiError(404, "conversation_not_found", "This conversation is not available to you.")


def list_for_repo(principal: Principal, repo_id: uuid.UUID) -> list[dict]:
    if access.get_repository(principal.owner_id, repo_id) is None:
        raise ApiError(404, "repo_not_available", "This repository is not available to you.")
    return access.list_conversations(principal.owner_id, repo_id)


def open_conversation(principal: Principal, conversation_id: uuid.UUID) -> dict:
    conversation = access.get_conversation(principal.owner_id, conversation_id)
    if conversation is None:
        raise _conversation_not_found()
    return conversation


def delete_conversation(principal: Principal, conversation_id: uuid.UUID) -> None:
    if not access.delete_conversation(principal.owner_id, conversation_id):
        raise _conversation_not_found()
