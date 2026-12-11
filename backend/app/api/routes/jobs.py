"""GET /jobs/{job_id} (T063)."""

from fastapi import APIRouter, Depends

from app.api.deps import Principal, get_principal
from app.services import job_service

router = APIRouter()


@router.get("/jobs/{job_id}")
def get_job(job_id: str, principal: Principal = Depends(get_principal)) -> dict:
    return job_service.get_job_status(principal, job_id)
