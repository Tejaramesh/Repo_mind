"""Job status for the owner only (T063). Unknown and foreign jobs both return job_not_found."""

import uuid

from app.api.deps import Principal
from app.api.errors import ApiError
from app.db import access


def _iso(value) -> str | None:
    return value.isoformat() if value is not None else None


def get_job_status(principal: Principal, job_id: str) -> dict:
    try:
        job_uuid = uuid.UUID(job_id)
    except ValueError as exc:
        raise ApiError(404, "job_not_found", "No job with that ID.") from exc
    job = access.get_job(principal.owner_id, job_uuid)
    if job is None:
        raise ApiError(404, "job_not_found", "No job with that ID.")
    summary = job["summary"] if job["status"] == "done" else None
    return {
        "job_id": str(job["id"]),
        "repo_id": str(job["repo_id"]),
        "status": job["status"],
        "requested_at": _iso(job["requested_at"]),
        "started_at": _iso(job["started_at"]),
        "finished_at": _iso(job["finished_at"]),
        "failure_reason": job["failure_reason"],
        "stage": job["stage"],
        "embed_done": job["embed_done"],
        "embed_total": job["embed_total"],
        "summary": summary,
    }
