"""Five-repository limit (T058b, FR-015, SC-012)."""

import pytest

from app.db import access
from tests.helpers import ingest, make_public

pytestmark = pytest.mark.asyncio


def _complete_repo(owner: str, n: int):
    repo_id = access.create_repository(
        owner, f"acme/r{n}", "acme", f"r{n}", f"https://github.com/acme/r{n}"
    )
    job_id = access.create_job(owner, repo_id)
    access.publish_job(owner, repo_id, job_id, summary={}, usage={}, commit_sha=None, file_count=0)
    return repo_id


async def test_sixth_new_repository_is_refused(client, providers, seed_users, session_for) -> None:
    owner_a, _ = seed_users
    for n in range(5):
        _complete_repo(owner_a, n)
    make_public(providers, "acme", "sixth")
    resp = await ingest(client, session_for(owner_a), url="https://github.com/acme/sixth")
    assert resp.status_code == 409
    assert resp.json()["error"] == "repo_limit_reached"


async def test_reindexing_one_of_the_five_is_allowed(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    for n in range(5):
        _complete_repo(owner_a, n)
    make_public(providers, "acme", "r0")
    resp = await ingest(client, session_for(owner_a), url="https://github.com/acme/r0")
    assert resp.status_code == 202


async def test_incomplete_repo_without_active_job_does_not_count(
    client, providers, seed_users, session_for
) -> None:
    owner_a, _ = seed_users
    for n in range(4):
        _complete_repo(owner_a, n)
    stale = access.create_repository(
        owner_a, "acme/stale", "acme", "stale", "https://github.com/acme/stale"
    )
    assert stale is not None  # has_complete_index false, no active job
    make_public(providers, "acme", "fifth")
    resp = await ingest(client, session_for(owner_a), url="https://github.com/acme/fifth")
    assert resp.status_code == 202
