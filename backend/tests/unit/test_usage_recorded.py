"""Each indexing job records embedding usage on its row (T148, FR-045, SC-025)."""

import uuid

import pytest

from app.db import access
from tests.helpers import ingest, make_public, run_worker


@pytest.mark.asyncio
async def test_completed_job_records_embedding_tokens_and_requests(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    job = (await ingest(client, session_for(owner_a))).json()
    run_worker(providers)

    row = access.get_job(owner_a, uuid.UUID(job["job_id"]))
    usage = row["usage"]
    assert usage is not None
    assert isinstance(usage["embedding_tokens"], int) and usage["embedding_tokens"] > 0
    assert isinstance(usage["embedding_requests"], int) and usage["embedding_requests"] >= 1
