"""POST /tokens, GET /tokens, DELETE /tokens/{token_id} (T127). Session only."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import Principal, get_session_principal
from app.services import token_service

router = APIRouter()


class TokenBody(BaseModel):
    label: str = Field(min_length=1, max_length=64)


@router.post("/tokens", status_code=201)
def post_token(body: TokenBody, principal: Principal = Depends(get_session_principal)) -> dict:
    return token_service.create_token(principal, body.label)


@router.get("/tokens")
def get_tokens(principal: Principal = Depends(get_session_principal)) -> list[dict]:
    return token_service.list_tokens(principal)


@router.delete("/tokens/{token_id}")
def delete_token(token_id: str, principal: Principal = Depends(get_session_principal)) -> dict:
    return token_service.revoke_token(principal, token_id)
