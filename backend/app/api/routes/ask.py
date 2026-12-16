"""POST /ask (T076) and POST /ask/stream (spec 004, server-sent events)."""

import json
import uuid
from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import Principal, get_principal
from app.services import qa_service

router = APIRouter()


class AskBody(BaseModel):
    repo_id: uuid.UUID
    question: str = Field(min_length=1, max_length=1000)
    # Omit to start a new conversation. Given, the answer is appended to that conversation.
    conversation_id: uuid.UUID | None = None


@router.post("/ask")
def post_ask(
    body: AskBody, request: Request, principal: Principal = Depends(get_principal)
) -> dict:
    return qa_service.ask(
        principal,
        body.repo_id,
        body.question,
        request.app.state.providers,
        conversation_id=body.conversation_id,
    )


def _sse(event: dict[str, Any]) -> str:
    return f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"


def _frames(events: Iterator[dict[str, Any]]) -> Iterator[str]:
    for event in events:
        yield _sse(event)


@router.post("/ask/stream")
def post_ask_stream(
    body: AskBody, request: Request, principal: Principal = Depends(get_principal)
) -> StreamingResponse:
    # Refusals (repo, readiness, conversation, rate limit) raise here as normal JSON errors.
    events = qa_service.ask_stream(
        principal,
        body.repo_id,
        body.question,
        request.app.state.providers,
        conversation_id=body.conversation_id,
    )
    return StreamingResponse(
        _frames(events),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
