"""Isolation sweep (T155a, SC-027): owner B calls every owner-scoped access function with A's IDs.

Every read must return nothing for B, and every write must leave A's data unchanged. The two named
cross-owner exceptions (constitution 2.0.1) are tested in test_cross_owner_exceptions.py.
"""

import uuid

import pytest

from app.db import access
from tests.helpers import ingest, make_public, run_worker


@pytest.fixture
async def a_repo(client, providers, seed_users, session_for):
    owner_a, owner_b = seed_users
    make_public(providers)
    job = (await ingest(client, session_for(owner_a))).json()
    run_worker(providers)
    return {
        "owner_a": owner_a,
        "owner_b": owner_b,
        "repo_id": uuid.UUID(job["repo_id"]),
        "job_id": uuid.UUID(job["job_id"]),
    }


def _a_snapshot(a):
    return (
        [r["id"] for r in access.list_repositories(a["owner_a"])],
        access.get_repository(a["owner_a"], a["repo_id"]),
        access.get_job(a["owner_a"], a["job_id"]),
        # score is NaN for every row (NaN != NaN), so compare the content only.
        [
            (r["file_path"], r["start_line"], r["end_line"], r["content"])
            for r in access.search_chunks(a["owner_a"], a["repo_id"], [0.0] * 1024, k=50)
        ],
    )


@pytest.mark.asyncio
async def test_every_read_returns_nothing_for_owner_b(a_repo) -> None:
    a, b = a_repo, a_repo["owner_b"]
    rid, jid = a["repo_id"], a["job_id"]
    key = "acme/small-repo"

    assert access.list_repositories(b) == []
    assert access.count_repositories(b) == 0
    assert access.count_indexed_repositories(b) == 0
    assert access.get_repository(b, rid) is None
    assert access.find_repository_by_key(b, key) is None
    assert access.get_job(b, jid) is None
    assert access.active_job(b, rid) is None
    assert access.latest_job_status(b, rid) is None
    assert access.search_chunks(b, rid, [0.0] * 1024, k=50) == []
    assert access.file_is_indexed(b, rid, "app/main.py") is False
    assert access.file_chunks(b, rid, "app/main.py") == []
    assert access.reverse_links(b, rid) == []
    assert access.list_api_tokens(b) == []


@pytest.mark.asyncio
async def test_every_write_leaves_owner_a_data_unchanged(a_repo) -> None:
    a, b = a_repo, a_repo["owner_b"]
    before = _a_snapshot(a)

    assert access.renew_lease(b, a["job_id"], 120) is False
    access.cleanup_failed_job(b, a["repo_id"], a["job_id"], "attack")
    assert access.delete_repository(b, a["repo_id"]) is False
    assert access.revoke_api_token(b, uuid.uuid4()) is False

    assert _a_snapshot(a) == before
    assert access.get_repository(a["owner_a"], a["repo_id"]) is not None


@pytest.mark.asyncio
async def test_owner_b_cannot_create_a_job_on_owner_a_repo(a_repo) -> None:
    a, b = a_repo, a_repo["owner_b"]
    jobs_before = access.latest_job_status(a["owner_a"], a["repo_id"])
    with pytest.raises(Exception):  # noqa: B017  (FK or RLS refusal; the exact class is an impl detail)
        access.create_job(b, a["repo_id"])
    assert access.latest_job_status(a["owner_a"], a["repo_id"]) == jobs_before
