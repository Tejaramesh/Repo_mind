"""Submit an indexing job (T061, contracts/rest-api.md POST /ingest).

Checks run in the contract's order: invalid_url, visibility, index_in_progress, repo limit. The
visibility check runs before any row is written, on both first index and re-index (FR-006).
"""

from app.api.deps import Principal
from app.api.errors import ApiError
from app.config import MAX_REPOS_PER_USER
from app.db import access
from app.github.client import Visibility, VisibilityChecker
from app.ingestion.url import InvalidUrl, parse_github_url
from app.observability.hashing import owner_hash
from app.observability.logging import log_event
from app.services.errors import repo_not_public


def submit_ingest(principal: Principal, url: str, checker: VisibilityChecker) -> dict:
    try:
        parsed = parse_github_url(url)
    except InvalidUrl as exc:
        raise ApiError(
            400, "invalid_url", "Use a URL of the form https://github.com/owner/name."
        ) from exc

    outcome = checker.check(parsed.owner, parsed.name)
    if outcome is Visibility.NOT_PUBLIC:
        log_event(
            "ingest_refused", outcome="repo_not_public", owner_hash=owner_hash(principal.owner_id)
        )
        raise repo_not_public()
    if outcome is Visibility.UNAVAILABLE:
        raise ApiError(
            503, "visibility_check_unavailable", "GitHub could not be checked. Try again later."
        )

    existing = access.find_repository_by_key(principal.owner_id, parsed.repo_key)
    if existing is not None:
        if access.active_job(principal.owner_id, existing["id"]) is not None:
            raise ApiError(409, "index_in_progress", "This repository is already being indexed.")
    else:
        if access.count_indexed_repositories(principal.owner_id) >= MAX_REPOS_PER_USER:
            raise ApiError(
                409,
                "repo_limit_reached",
                f"You already have {MAX_REPOS_PER_USER} indexed repositories. Delete one to add another.",
            )
        repo_id = access.create_repository(
            principal.owner_id,
            parsed.repo_key,
            parsed.owner,
            parsed.name,
            parsed.source_url,
        )
        existing = {"id": repo_id}

    repo_id = existing["id"]
    job_id = access.create_job(principal.owner_id, repo_id)
    log_event(
        "ingest_submitted",
        outcome="queued",
        owner_hash=owner_hash(principal.owner_id),
        repo_id=str(repo_id),
        job_id=str(job_id),
    )
    return {"job_id": str(job_id), "repo_id": str(repo_id), "status": "queued"}
