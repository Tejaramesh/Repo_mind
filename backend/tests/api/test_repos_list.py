"""GET /repos lists only the caller's repositories with status (T101, FR-032)."""

import pytest

from tests.helpers import ingest, make_public, run_worker


@pytest.mark.asyncio
async def test_lists_only_callers_repositories_with_status(
    client, providers, seed_users, session_for
) -> None:
    owner_a, owner_b = seed_users
    make_public(providers)
    await ingest(client, session_for(owner_a))
    run_worker(providers)
    rows = (await client.get("/repos", headers=session_for(owner_a))).json()
    assert len(rows) == 1
    assert rows[0]["has_complete_index"] is True
    assert rows[0]["index_status"] == "done"
    assert rows[0]["github_name"] == "small-repo"
    assert (await client.get("/repos", headers=session_for(owner_b))).json() == []
