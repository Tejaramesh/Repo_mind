"""Structured JSON logs with an explicit field allowlist (FR-044, FR-013, research R21).

Only ALLOWED_FIELDS are emitted. Any other key passed to log_event is dropped, so repository text
or secret values cannot reach the log by accident.
"""

import json
import logging
from datetime import UTC, datetime
from typing import Any

ALLOWED_FIELDS = (
    "event",
    "ts",
    "owner_hash",
    "repo_id",
    "job_id",
    "duration_ms",
    "outcome",
    "reason",
    "embedding_tokens",
    "embedding_requests",
)

_logger = logging.getLogger("repomind")


def log_event(
    event: str,
    *,
    outcome: str | None = None,
    duration_ms: int | None = None,
    owner_hash: str | None = None,
    repo_id: str | None = None,
    job_id: str | None = None,
    reason: str | None = None,
    usage: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Emit one JSON log line and return the record that was written."""
    usage = usage or {}
    record: dict[str, Any] = {
        "event": event,
        "ts": datetime.now(UTC).isoformat(),
        "owner_hash": owner_hash,
        "repo_id": repo_id,
        "job_id": job_id,
        "duration_ms": duration_ms,
        "outcome": outcome,
        "reason": reason,
        "embedding_tokens": usage.get("embedding_tokens"),
        "embedding_requests": usage.get("embedding_requests"),
    }
    record = {k: record[k] for k in ALLOWED_FIELDS}
    _logger.info(json.dumps(record, separators=(",", ":")))
    return record


def log_exception(event: str, exc: BaseException, **kwargs: Any) -> dict[str, Any]:
    """Log the exception class name as the reason. The exception message is never logged."""
    kwargs.pop("reason", None)
    return log_event(event, outcome="error", reason=type(exc).__name__, **kwargs)
