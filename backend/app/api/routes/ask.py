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


@router.post("/ask")
def post_ask(
    body: AskBody, request: Request, principal: Principal = Depends(get_principal)
) -> dict:
    return qa_service.ask(principal, body.repo_id, body.question, request.app.state.providers)
