"""Row-level security as the second layer: repomind_app sees only the owner it names (T088, constitution I)."""

import os
import uuid

from sqlalchemy import text

from app.db import access
from app.db.session import make_engine

pytestmark = []


def _seed_owner_a_repo(owner: str) -> uuid.UUID:
    repo_id = access.create_repository(
        owner, "acme/rls", "acme", "rls", "https://github.com/acme/rls"
    )
    job_id = access.create_job(owner, repo_id)
    access.write_staging_chunks(
        owner,
        repo_id,
        job_id,
        [
            {
                "file_path": "a.py",
                "start_line": 1,
                "end_line": 1,
                "content": "a",
                "embedding": [0.0] * 1024,
                "commit_sha": None,
            }
        ],
    )
    access.publish_job(owner, repo_id, job_id, summary={}, usage={}, commit_sha=None, file_count=1)
    return repo_id


TABLES = ["repositories", "chunks", "index_jobs", "dependency_links", "api_tokens"]


def test_app_role_sees_zero_rows_of_another_owner(seed_users) -> None:
    owner_a, owner_b = seed_users
    _seed_owner_a_repo(owner_a)
    engine = make_engine(os.environ["TEST_DATABASE_URL"])
    try:
        with engine.begin() as conn:
            conn.execute(text("SELECT set_config('app.owner_id', :o, true)"), {"o": owner_b})
            for table in TABLES:
                count = conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()  # noqa: S608 - constant table names
                assert count == 0, f"{table} leaked {count} rows to another owner"
        with engine.begin() as conn:
            # With no owner set, nothing is visible at all.
            for table in TABLES:
                count = conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()  # noqa: S608 - constant table names
                assert count == 0, f"{table} visible without an owner context"
        with engine.begin() as conn:
            conn.execute(text("SELECT set_config('app.owner_id', :o, true)"), {"o": owner_a})
            assert conn.execute(text("SELECT count(*) FROM chunks")).scalar_one() == 1
    finally:
        engine.dispose()
