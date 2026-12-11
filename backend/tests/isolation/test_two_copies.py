"""A and B index the same public repository; A deletes their copy; B's copy is unchanged (T104, FR-033)."""

import uuid

import pytest

from app.db import access
from app.github.client import Visibility
from tests.helpers import ingest, run_worker


def _contents(rows):
    return [(r["file_path"], r["start_line"], r["end_line"], r["content"]) for r in rows]


@pytest.mark.asyncio
async def test_deleting_one_copy_leaves_the_other_intact(
    client, providers, seed_users, session_for
) -> None:
    owner_a, owner_b = seed_users
    providers.visibility.set("acme", "small-repo", Visibility.PUBLIC)
    a = (await ingest(client, session_for(owner_a))).json()
    b = (await ingest(client, session_for(owner_b))).json()
    run_worker(providers)
    run_worker(providers)

    b_repo = uuid.UUID(b["repo_id"])
    b_before = _contents(access.search_chunks(owner_b, b_repo, [0.0] * 1024, k=50))
    assert b_before, "B's copy should be indexed"

    resp = await client.delete(f"/repos/{a['repo_id']}", headers=session_for(owner_a))
    assert resp.status_code == 200

    b_after = _contents(access.search_chunks(owner_b, b_repo, [0.0] * 1024, k=50))
    assert b_after == b_before
    assert access.list_repositories(owner_a) == []
    assert len(access.list_repositories(owner_b)) == 1
