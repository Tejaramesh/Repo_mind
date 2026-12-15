"""Saved conversations: list per repository, open, delete (spec 003, FR-H3 to FR-H5)."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from app.api.deps import Principal, get_principal
from app.services import conversation_service

router = APIRouter()


class CitationOut(BaseModel):
    file_path: str
    start_line: int
    end_line: int
    excerpt: str


class TurnOut(BaseModel):
    id: uuid.UUID
    question: str
    answer: str
    citations: list[CitationOut]
    confidence: str | None
    created_at: datetime


class ConversationSummary(BaseModel):
    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime
    turn_count: int


class ConversationDetail(BaseModel):
    id: uuid.UUID
    repo_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime
    turns: list[TurnOut]


@router.get("/repos/{repo_id}/conversations", response_model=list[ConversationSummary])
def list_conversations(
    repo_id: uuid.UUID, principal: Principal = Depends(get_principal)
) -> list[dict]:
    return conversation_service.list_for_repo(principal, repo_id)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def open_conversation(
    conversation_id: uuid.UUID, principal: Principal = Depends(get_principal)
) -> dict:
    return conversation_service.open_conversation(principal, conversation_id)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: uuid.UUID, principal: Principal = Depends(get_principal)
) -> Response:
    conversation_service.delete_conversation(principal, conversation_id)
    return Response(status_code=204)
