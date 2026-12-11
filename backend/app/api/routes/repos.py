"""GET /repos and DELETE /repos/{repo_id} (T108)."""

from fastapi import APIRouter, Depends

from app.api.deps import Principal, get_principal
from app.services import repo_service

router = APIRouter()


@router.get("/repos")
def get_repos(principal: Principal = Depends(get_principal)) -> list[dict]:
    return repo_service.list_repos(principal)


@router.delete("/repos/{repo_id}")
def delete_repo(repo_id: str, principal: Principal = Depends(get_principal)) -> dict:
    return repo_service.delete_repo(principal, repo_id)
