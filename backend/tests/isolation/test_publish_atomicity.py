"""A failed publish leaves the previous live index intact and removes staging rows (T058, FR-017, SC-013)."""

import pytest

from app.db import access

pytestmark = pytest.mark.asyncio


def _seed_live_repo(owner: str):
    repo_id = access.create_repository(
        owner, "acme/live", "acme", "live", "https://github.com/acme/live"
    )
    job_id = access.create_job(owner, repo_id)
    access.write_staging_chunks(
        owner,
        repo_id,
        job_id,
        [
            {
                "file_path": "old.py",
                "start_line": 1,
                "end_line": 2,
                "content": "old",
                "embedding": [0.0] * 1024,
                "commit_sha": "old-sha",
            }
        ],
    )
    access.publish_job(
        owner,
        repo_id,
        job_id,
        summary={"files_indexed": 1, "skipped": []},
        usage={},
        commit_sha="old-sha",
        file_count=1,
    )
    return repo_id


@pytest.mark.parametrize("fault_step", [1, 2, 3, 4, 5, 6, 7, 8])
def test_injected_failure_keeps_previous_live_rows(seed_users, fault_step: int) -> None:
    owner_a, _ = seed_users
    repo_id = _seed_live_repo(owner_a)
    job_id = access.create_job(owner_a, repo_id)
    access.write_staging_chunks(
        owner_a,
        repo_id,
        job_id,
        [
            {
                "file_path": "new.py",
                "start_line": 1,
                "end_line": 2,
                "content": "new",
                "embedding": [0.0] * 1024,
                "commit_sha": "new-sha",
            }
        ],
    )
    with pytest.raises(RuntimeError, match="injected publish fault"):
        access.publish_job(
            owner_a,
            repo_id,
            job_id,
            summary={},
            usage={},
            commit_sha="new-sha",
            file_count=1,
            fault_after_step=fault_step,
        )
    repo = access.get_repository(owner_a, repo_id)
    assert repo["has_complete_index"] is True
    live = access.search_chunks(owner_a, repo_id, [0.0] * 1024, k=8)
    assert [r["file_path"] for r in live] == ["old.py"]


def test_failed_job_cleanup_removes_staging_rows(seed_users) -> None:
    owner_a, _ = seed_users
    repo_id = _seed_live_repo(owner_a)
    job_id = access.create_job(owner_a, repo_id)
    access.write_staging_chunks(
        owner_a,
        repo_id,
        job_id,
        [
            {
                "file_path": "partial.py",
                "start_line": 1,
                "end_line": 1,
                "content": "x",
                "embedding": [0.0] * 1024,
                "commit_sha": None,
            }
        ],
    )
    access.cleanup_failed_job(owner_a, repo_id, job_id, "embedding_failed")
    job = access.get_job(owner_a, job_id)
    assert job["status"] == "failed"
    assert job["failure_reason"] == "embedding_failed"
    remaining = access.search_chunks(owner_a, repo_id, [0.0] * 1024, k=8)
    assert [r["file_path"] for r in remaining] == ["old.py"]
