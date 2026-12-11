"""POST /impact (T122)."""

import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.api.deps import Principal, get_principal
from app.services import impact_service

router = APIRouter()


class ImpactBody(BaseModel):
    repo_id: uuid.UUID
    file_path: str


@router.post("/impact")
def post_impact(
    body: ImpactBody, request: Request, principal: Principal = Depends(get_principal)
) -> dict:
    return impact_service.analyze(
        principal, body.repo_id, body.file_path, request.app.state.providers
    )
