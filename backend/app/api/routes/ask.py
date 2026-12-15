"""POST /ask (T076)."""

import uuid

from fastapi import APIRouter, Depends, Request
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
