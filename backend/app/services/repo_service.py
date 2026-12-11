"""Repository listing and deletion (T107). Foreign and unknown IDs get the same repo_not_available."""

import uuid

from app.api.deps import Principal
from app.api.errors import ApiError
from app.db import access
from app.observability.hashing import owner_hash
from app.observability.logging import log_event


def _iso(value) -> str | None:
    return value.isoformat() if value is not None else None


def list_repos(principal: Principal) -> list[dict]:
    rows = access.list_repositories(principal.owner_id)
    out = []
    for r in rows:
        latest = access.latest_job(principal.owner_id, r["id"])
        out.append(
            {
                "repo_id": str(r["id"]),
                "source_url": r["source_url"],
                "github_owner": r["github_owner"],
                "github_name": r["github_name"],
                "has_complete_index": r["has_complete_index"],
                "index_status": latest["status"] if latest else None,
                "index_stage": latest["stage"] if latest else None,
                "index_embed_done": latest["embed_done"] if latest else None,
                "index_embed_total": latest["embed_total"] if latest else None,
                "failure_reason": latest["failure_reason"] if latest else None,
                "indexed_at": _iso(r["indexed_at"]),
                "file_count": r["file_count"],
                "commit_sha": r["indexed_commit_sha"],
                "created_at": _iso(r["created_at"]),
            }
        )
    return out


def delete_repo(principal: Principal, repo_id: str, *, fault_injection: bool = False) -> dict:
    try:
        repo_uuid = uuid.UUID(repo_id)
    except ValueError as exc:
        raise ApiError(
            404, "repo_not_available", "This repository is not available to you."
        ) from exc
    try:
        deleted = access.delete_repository_transaction(
            principal.owner_id, repo_uuid, fault_injection=fault_injection
        )
    except access.DeletionFailed as exc:
        log_event(
            "repo_delete",
            outcome="deletion_failed",
            owner_hash=owner_hash(principal.owner_id),
            repo_id=repo_id,
        )
        raise ApiError(
            500,
            "deletion_failed",
            "Deletion did not complete. Your indexed data was not removed. Try again.",
        ) from exc
    if not deleted:
        raise ApiError(404, "repo_not_available", "This repository is not available to you.")
    log_event(
        "repo_delete", outcome="deleted", owner_hash=owner_hash(principal.owner_id), repo_id=repo_id
    )
    return {"deleted": True, "repo_id": repo_id}
