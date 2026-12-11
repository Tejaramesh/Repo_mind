"""The two named cross-owner exceptions in constitution 2.0.1, Principle I (T155a)."""

import re
from pathlib import Path

import pytest

import app
from app.db import access
from tests.helpers import ingest, make_public

APP_DIR = Path(app.__file__).parent


@pytest.mark.asyncio
async def test_claim_returns_exactly_job_owner_and_repo_and_locks_the_row(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    job = (await ingest(client, session_for(owner_a))).json()

    claimed = access.claim_job()
    assert claimed is not None
    assert set(claimed) == {"job_id", "owner_id", "repo_id"}
    assert claimed["owner_id"] == owner_a
    assert str(claimed["job_id"]) == job["job_id"]
    assert str(claimed["repo_id"]) == job["repo_id"]
    # The row is locked and now running, so a second claim finds nothing queued.
    assert access.claim_job() is None


@pytest.mark.asyncio
async def test_token_lookup_returns_exactly_owner_and_revocation(seed_users, pat_for) -> None:
    from app.auth import api_tokens

    owner_a, _ = seed_users
    token = pat_for(owner_a)["Authorization"].removeprefix("Bearer ")
    row = access.token_by_hash(api_tokens.hash_token(token))
    assert row is not None
    assert set(row) == {"owner_id", "revoked_at"}
    assert row["owner_id"] == owner_a
    assert access.token_by_hash("0" * 64) is None


def test_only_the_worker_imports_the_claim_wrapper() -> None:
    """Callers of the cross-owner claim must live in app/jobs/ (the worker and its queue)."""
    offenders = []
    for path in APP_DIR.rglob("*.py"):
        rel = path.relative_to(APP_DIR).as_posix()
        if rel.startswith("jobs/") or rel == "db/access.py":
            continue
        if re.search(r"\bclaim_job\b", path.read_text(encoding="utf-8")):
            offenders.append(rel)
    assert offenders == []
