"""Worker-side job queue (T064). The claim is the named cross-owner exception (constitution 2.0.1)."""

import uuid

from app.config import LEASE_SECONDS
from app.db import access


def claim() -> dict | None:
    """Claim one queued job. Expired leases are reaped inside claim_next_job (T030)."""
    return access.claim_job()


def renew_lease(owner_id: str, job_id: uuid.UUID) -> bool:
    return access.renew_lease(owner_id, job_id, LEASE_SECONDS)
