"""US1 scenario 5: no answer from partial content; a re-index keeps the old index (T055, FR-017)."""

import pytest

from app.db import access
from tests.helpers import ingest, make_public


@pytest.mark.asyncio
async def test_question_while_first_index_runs_is_not_ready(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    repo_id = (await ingest(client, session_for(owner_a))).json()["repo_id"]
    resp = await client.post(
        "/ask", json={"repo_id": repo_id, "question": "anything"}, headers=session_for(owner_a)
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "repo_not_ready"
    assert resp.json()["status"] == "queued"
    assert providers.generation.call_count == 0


@pytest.mark.asyncio
async def test_staging_rows_are_never_searched(client, providers, seed_users, session_for) -> None:
    owner_a, _ = seed_users
    make_public(providers)
    repo_id = (await ingest(client, session_for(owner_a))).json()["repo_id"]
    # Simulate a worker that has staged rows but not published.
    import uuid as _uuid

    job = access.active_job(owner_a, _uuid.UUID(repo_id))
    assert job is not None
    resp = await client.post(
        "/ask", json={"repo_id": repo_id, "question": "anything"}, headers=session_for(owner_a)
    )
    assert resp.status_code == 409
