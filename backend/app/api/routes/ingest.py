"""POST /ingest (T062). The Principal dependency runs first, so unauthenticated calls get 401."""

from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.api.deps import Principal, get_principal
from app.api.errors import ApiError
from app.services import ingest_service

router = APIRouter()


class IngestBody(BaseModel):
    # Extra fields are ignored, so a body owner_id is never read (FR-002).
    url: str = ""
    authorization_confirmed: Any = None


@router.post("/ingest", status_code=202)
def post_ingest(body: IngestBody, request: Request, principal: Principal = Depends(get_principal)):
    if body.authorization_confirmed is not True:
        raise ApiError(
            400, "authorization_required", "Confirm you are authorized to index this repository."
        )
    checker = request.app.state.providers.visibility
    if checker is None:
        raise ApiError(
            503, "visibility_check_unavailable", "The visibility checker is not configured."
        )
    result = ingest_service.submit_ingest(principal, body.url, checker)
    return JSONResponse(status_code=202, content=result)
