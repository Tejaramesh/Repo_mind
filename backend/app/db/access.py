"""The single owner-filter module (constitution Principle I, FR-037, T031).

Every read and write of owner data goes through a function here. Each function adds owner_id (and
repo_id where relevant) to its SQL, and runs in a transaction that also sets app.owner_id, so
row-level security is a second layer. Callers never build these predicates.

Two functions are the named cross-owner exceptions in constitution 2.0.1:
  - claim_job() wraps claim_next_job() for the worker.
  - token_by_hash() looks up a PAT before the owner is known.

Auth code rows (auth_codes) are looked up by hash before a session exists, so consume_auth_code
runs without an owner context. That table has no RLS and holds no repository data.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, insert, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection, RowMapping

from app.db import models as m
from app.db.session import owner_transaction, system_transaction


def scope(table, owner_id: str, repo_id: uuid.UUID | None = None) -> list:
    """Private helper: the owner (and optionally repo) predicates for a table.

    On repositories the repo is the row itself (column id); elsewhere it is the repo_id column.
    """
    conditions = [table.c.owner_id == owner_id]
    if repo_id is not None:
        repo_column = table.c.id if table is m.repositories else table.c.repo_id
        conditions.append(repo_column == repo_id)
    return conditions


def _run(owner_id: str, conn: Connection | None, fn: Callable[[Connection], Any]) -> Any:
    if conn is not None:
        return fn(conn)
    with owner_transaction(owner_id) as c:
        return fn(c)


def _rows(result) -> list[dict[str, Any]]:
    return [dict(r) for r in result.mappings().all()]


def _row(result) -> dict[str, Any] | None:
    row: RowMapping | None = result.mappings().first()
    return dict(row) if row is not None else None


# ---------------------------------------------------------------- users


def upsert_user(owner_id: str, github_login: str, conn: Connection | None = None) -> None:
    def fn(c: Connection) -> None:
        stmt = (
            pg_insert(m.users)
            .values(owner_id=owner_id, github_login=github_login)
            .on_conflict_do_update(
                index_elements=[m.users.c.owner_id],
                set_={"github_login": github_login, "last_seen_at": text("now()")},
            )
        )
        c.execute(stmt)

    _run(owner_id, conn, fn)


# ---------------------------------------------------------------- repositories

_REPO_COLUMNS = (
    m.repositories.c.id,
    m.repositories.c.github_owner,
    m.repositories.c.github_name,
    m.repositories.c.repo_key,
    m.repositories.c.source_url,
    m.repositories.c.has_complete_index,
    m.repositories.c.active_job_id,
    m.repositories.c.indexed_at,
    m.repositories.c.file_count,
    m.repositories.c.indexed_commit_sha,
    m.repositories.c.created_at,
)


def list_repositories(owner_id: str, conn: Connection | None = None) -> list[dict[str, Any]]:
    def fn(c: Connection):
        stmt = (
            select(*_REPO_COLUMNS)
            .where(*scope(m.repositories, owner_id))
            .order_by(m.repositories.c.repo_key)
        )
        return _rows(c.execute(stmt))

    return _run(owner_id, conn, fn)


def get_repository(
    owner_id: str, repo_id: uuid.UUID, conn: Connection | None = None
) -> dict[str, Any] | None:
    def fn(c: Connection):
        stmt = select(*_REPO_COLUMNS).where(*scope(m.repositories, owner_id, repo_id))
        return _row(c.execute(stmt))

    return _run(owner_id, conn, fn)


def find_repository_by_key(
    owner_id: str, repo_key: str, conn: Connection | None = None
) -> dict[str, Any] | None:
    def fn(c: Connection):
        stmt = select(*_REPO_COLUMNS).where(
            m.repositories.c.owner_id == owner_id,
            m.repositories.c.repo_key == repo_key,
        )
        return _row(c.execute(stmt))

    return _run(owner_id, conn, fn)


def count_repositories(owner_id: str, conn: Connection | None = None) -> int:
    def fn(c: Connection) -> int:
        stmt = (
            select(text("count(*)"))
            .select_from(m.repositories)
            .where(m.repositories.c.owner_id == owner_id)
        )
        return int(c.execute(stmt).scalar_one())

    return _run(owner_id, conn, fn)


# ---------------------------------------------------------------- jobs

_JOB_COLUMNS = (
    m.index_jobs.c.id,
    m.index_jobs.c.repo_id,
    m.index_jobs.c.status,
    m.index_jobs.c.failure_reason,
    m.index_jobs.c.stage,
    m.index_jobs.c.embed_done,
    m.index_jobs.c.embed_total,
    m.index_jobs.c.requested_at,
    m.index_jobs.c.started_at,
    m.index_jobs.c.finished_at,
    m.index_jobs.c.summary,
    m.index_jobs.c.usage,
)


def get_job(
    owner_id: str, job_id: uuid.UUID, conn: Connection | None = None
) -> dict[str, Any] | None:
    def fn(c: Connection):
        stmt = select(*_JOB_COLUMNS).where(
            m.index_jobs.c.owner_id == owner_id, m.index_jobs.c.id == job_id
        )
        return _row(c.execute(stmt))

    return _run(owner_id, conn, fn)


def claim_job() -> dict[str, Any] | None:
    """Named exception (constitution 2.0.1). Called only by app.jobs.queue.

    Runs claim_next_job(), which reaps expired leases and claims one queued job. Returns only
    job_id, owner_id, and repo_id of the claimed job, or None when no job is queued.
    """
    with system_transaction() as c:
        row = (
            c.execute(text("SELECT job_id, owner_id, repo_id FROM claim_next_job()"))
            .mappings()
            .first()
        )
    return dict(row) if row is not None else None


# ---------------------------------------------------------------- api tokens


def token_by_hash(token_hash: str) -> dict[str, Any] | None:
    """Named exception (constitution 2.0.1). Returns only owner_id and revoked_at for a hash."""
    with system_transaction() as c:
        row = (
            c.execute(text("SELECT owner_id, revoked_at FROM token_by_hash(:h)"), {"h": token_hash})
            .mappings()
            .first()
        )
    return dict(row) if row is not None else None


def insert_api_token(
    owner_id: str, token_id: uuid.UUID, token_hash: str, label: str, conn: Connection | None = None
) -> None:
    def fn(c: Connection) -> None:
        c.execute(
            insert(m.api_tokens).values(
                id=token_id, owner_id=owner_id, token_hash=token_hash, label=label
            )
        )

    _run(owner_id, conn, fn)


def list_api_tokens(owner_id: str, conn: Connection | None = None) -> list[dict[str, Any]]:
    """Never selects token_hash or the token value (FR-043, SC-024)."""

    def fn(c: Connection):
        stmt = select(
            m.api_tokens.c.id,
            m.api_tokens.c.label,
            m.api_tokens.c.created_at,
            m.api_tokens.c.last_used_at,
            m.api_tokens.c.revoked_at,
        ).where(*scope(m.api_tokens, owner_id))
        return _rows(c.execute(stmt))

    return _run(owner_id, conn, fn)


def revoke_api_token(owner_id: str, token_id: uuid.UUID, conn: Connection | None = None) -> bool:
    def fn(c: Connection) -> bool:
        stmt = (
            update(m.api_tokens)
            .where(*scope(m.api_tokens, owner_id), m.api_tokens.c.id == token_id)
            .where(m.api_tokens.c.revoked_at.is_(None))
            .values(revoked_at=text("now()"))
        )
        return c.execute(stmt).rowcount == 1

    return bool(_run(owner_id, conn, fn))


# ---------------------------------------------------------------- auth codes


def insert_auth_code(code_hash: str, owner_id: str, expires_at: datetime) -> None:
    with owner_transaction(owner_id) as c:
        c.execute(
            insert(m.auth_codes).values(
                code_hash=code_hash, owner_id=owner_id, expires_at=expires_at
            )
        )


def consume_auth_code(code_hash: str, now: datetime) -> str | None:
    """Delete and return the owner for an unexpired code. Otherwise return None."""
    with system_transaction() as c:
        row = c.execute(
            delete(m.auth_codes)
            .where(m.auth_codes.c.code_hash == code_hash, m.auth_codes.c.expires_at > now)
            .returning(m.auth_codes.c.owner_id)
        ).first()
    return row[0] if row is not None else None


def purge_expired_auth_codes(now: datetime) -> int:
    with system_transaction() as c:
        result = c.execute(delete(m.auth_codes).where(m.auth_codes.c.expires_at <= now))
        return result.rowcount


def session_revoked(owner_id: str, session_id: str, conn: Connection | None = None) -> bool:
    """True when this owner signed this session out. Runs inside the owner's transaction (RLS)."""

    def fn(c: Connection) -> bool:
        stmt = select(m.revoked_sessions.c.jti).where(
            m.revoked_sessions.c.owner_id == owner_id, m.revoked_sessions.c.jti == session_id
        )
        return c.execute(stmt).first() is not None

    return bool(_run(owner_id, conn, fn))


def revoke_session(owner_id: str, session_id: str, conn: Connection | None = None) -> None:
    def fn(c: Connection) -> None:
        c.execute(
            pg_insert(m.revoked_sessions)
            .values(owner_id=owner_id, jti=session_id)
            .on_conflict_do_nothing()
        )

    _run(owner_id, conn, fn)


def get_user_login(owner_id: str, conn: Connection | None = None) -> str | None:
    """Display login for the owner. Used only for the owner's own session responses."""

    def fn(c: Connection) -> str | None:
        row = c.execute(
            select(m.users.c.github_login).where(m.users.c.owner_id == owner_id)
        ).first()
        return row[0] if row is not None else None

    return _run(owner_id, conn, fn)


# ---------------------------------------------------------------- indexing (US1)


class RepoGone(Exception):
    """The repository row is gone or deletion was requested. Publish aborts (data-model step 1)."""


ACTIVE_STATUSES = ("queued", "running")


def create_repository(
    owner_id: str,
    repo_key: str,
    github_owner: str,
    github_name: str,
    source_url: str,
    conn: Connection | None = None,
) -> uuid.UUID:
    def fn(c: Connection) -> uuid.UUID:
        row = c.execute(
            insert(m.repositories)
            .values(
                owner_id=owner_id,
                repo_key=repo_key,
                github_owner=github_owner,
                github_name=github_name,
                source_url=source_url,
            )
            .returning(m.repositories.c.id)
        ).one()
        return row[0]

    return _run(owner_id, conn, fn)


def create_job(owner_id: str, repo_id: uuid.UUID, conn: Connection | None = None) -> uuid.UUID:
    """Create a queued job and point the repository at it."""

    def fn(c: Connection) -> uuid.UUID:
        # Foreign keys ignore RLS, so the owner check must be explicit: the repository must be the
        # caller's own. Without it, a job could be queued for another owner's repository.
        owned = c.execute(
            select(m.repositories.c.id).where(*scope(m.repositories, owner_id, repo_id))
        ).first()
        if owned is None:
            raise LookupError("repository not found for owner")
        job_id = uuid.uuid4()
        c.execute(
            insert(m.index_jobs).values(
                id=job_id, owner_id=owner_id, repo_id=repo_id, status="queued"
            )
        )
        c.execute(
            update(m.repositories)
            .where(*scope(m.repositories, owner_id, repo_id))
            .values(active_job_id=job_id, updated_at=text("now()"))
        )
        return job_id

    return _run(owner_id, conn, fn)


def active_job(
    owner_id: str, repo_id: uuid.UUID, conn: Connection | None = None
) -> dict[str, Any] | None:
    def fn(c: Connection):
        stmt = (
            select(m.index_jobs.c.id, m.index_jobs.c.status)
            .where(*scope(m.index_jobs, owner_id, repo_id))
            .where(m.index_jobs.c.status.in_(ACTIVE_STATUSES))
            .limit(1)
        )
        return _row(c.execute(stmt))

    return _run(owner_id, conn, fn)


def set_job_stage(owner_id: str, repo_id: uuid.UUID, job_id: uuid.UUID, stage: str) -> None:
    """Record the pipeline stage of a running job so the UI can show progress."""
    with owner_transaction(owner_id) as c:
        c.execute(
            update(m.index_jobs)
            .where(*scope(m.index_jobs, owner_id, repo_id), m.index_jobs.c.id == job_id)
            .values(stage=stage)
        )


def assert_job_active(owner_id: str, repo_id: uuid.UUID, job_id: uuid.UUID) -> None:
    """Raise RepoGone when the repository or the job was deleted or cancelled.

    Called between embedding batches, so a deletion stops a running job early instead of letting it
    embed every remaining chunk first.
    """
    with owner_transaction(owner_id) as c:
        repo_row = c.execute(
            select(m.repositories.c.id).where(*scope(m.repositories, owner_id, repo_id))
        ).first()
        job_row = c.execute(
            select(m.index_jobs.c.cancel_requested).where(
                *scope(m.index_jobs, owner_id, repo_id), m.index_jobs.c.id == job_id
            )
        ).first()
    if repo_row is None or job_row is None or job_row[0]:
        raise RepoGone("repo_deleted")


def set_job_progress(
    owner_id: str, repo_id: uuid.UUID, job_id: uuid.UUID, done: int, total: int
) -> None:
    """Record how many chunks of a running job are embedded so far, out of the total."""
    with owner_transaction(owner_id) as c:
        c.execute(
            update(m.index_jobs)
            .where(*scope(m.index_jobs, owner_id, repo_id), m.index_jobs.c.id == job_id)
            .values(embed_done=done, embed_total=total)
        )


def latest_job(
    owner_id: str, repo_id: uuid.UUID, conn: Connection | None = None
) -> dict[str, Any] | None:
    """Status, stage, and failure reason of the most recent job for a repository."""

    def fn(c: Connection):
        stmt = (
            select(
                m.index_jobs.c.status,
                m.index_jobs.c.stage,
                m.index_jobs.c.failure_reason,
                m.index_jobs.c.embed_done,
                m.index_jobs.c.embed_total,
            )
            .where(*scope(m.index_jobs, owner_id, repo_id))
            .order_by(m.index_jobs.c.requested_at.desc())
            .limit(1)
        )
        return _row(c.execute(stmt))

    return _run(owner_id, conn, fn)


def latest_job_status(
    owner_id: str, repo_id: uuid.UUID, conn: Connection | None = None
) -> str | None:
    def fn(c: Connection) -> str | None:
        stmt = (
            select(m.index_jobs.c.status)
            .where(*scope(m.index_jobs, owner_id, repo_id))
            .order_by(m.index_jobs.c.requested_at.desc())
            .limit(1)
        )
        row = c.execute(stmt).first()
        return row[0] if row is not None else None

    return _run(owner_id, conn, fn)


def count_indexed_repositories(owner_id: str, conn: Connection | None = None) -> int:
    """Repositories that count toward the 5-repo limit: a complete index or an active job (FR-015)."""

    def fn(c: Connection) -> int:
        stmt = (
            select(text("count(*)"))
            .select_from(m.repositories)
            .where(
                m.repositories.c.owner_id == owner_id,
                (m.repositories.c.has_complete_index.is_(True))
                | (m.repositories.c.active_job_id.is_not(None)),
            )
        )
        return int(c.execute(stmt).scalar_one())

    return _run(owner_id, conn, fn)


def renew_lease(
    owner_id: str, job_id: uuid.UUID, lease_seconds: int, conn: Connection | None = None
) -> bool:
    def fn(c: Connection) -> bool:
        stmt = (
            update(m.index_jobs)
            .where(*scope(m.index_jobs, owner_id), m.index_jobs.c.id == job_id)
            .where(m.index_jobs.c.status == "running")
            .values(lease_expires_at=text(f"now() + interval '{int(lease_seconds)} seconds'"))
        )
        return c.execute(stmt).rowcount == 1

    return bool(_run(owner_id, conn, fn))


def write_staging_chunks(
    owner_id: str,
    repo_id: uuid.UUID,
    job_id: uuid.UUID,
    rows: list[dict[str, Any]],
    conn: Connection | None = None,
) -> int:
    """Replace staging rows for this repository (earlier attempts included) with rows for job_id."""

    def fn(c: Connection) -> int:
        c.execute(m.staging_chunks.delete().where(*scope(m.staging_chunks, owner_id, repo_id)))
        if rows:
            payload = [
                {**r, "owner_id": owner_id, "repo_id": repo_id, "job_id": job_id} for r in rows
            ]
            c.execute(insert(m.staging_chunks), payload)
        return len(rows)

    return _run(owner_id, conn, fn)


def search_chunks(
    owner_id: str,
    repo_id: uuid.UUID,
    query_vector: list[float],
    k: int = 8,
    conn: Connection | None = None,
) -> list[dict[str, Any]]:
    """Top-k live chunks by cosine distance. score = 1 - distance (research R4: exact scan, no index)."""

    def fn(c: Connection):
        distance = m.chunks.c.embedding.cosine_distance(query_vector)
        stmt = (
            select(
                m.chunks.c.file_path,
                m.chunks.c.start_line,
                m.chunks.c.end_line,
                m.chunks.c.content,
                (1 - distance).label("score"),
            )
            .where(*scope(m.chunks, owner_id, repo_id))
            .order_by(distance)
            .limit(k)
        )
        return _rows(c.execute(stmt))

    return _run(owner_id, conn, fn)


def publish_job(
    owner_id: str,
    repo_id: uuid.UUID,
    job_id: uuid.UUID,
    *,
    summary: dict[str, Any],
    usage: dict[str, Any],
    commit_sha: str | None,
    file_count: int,
    fault_after_step: int | None = None,
) -> None:
    """Publish staging into live in one transaction (data-model.md, research R5).

    fault_after_step is a test hook: raise after that numbered step to prove the rollback.
    """
    import datetime as dt

    def step_done(n: int) -> None:
        if fault_after_step == n:
            raise RuntimeError("injected publish fault")

    with owner_transaction(owner_id) as c:
        # 1. Lock the repository and refuse when it is gone or deletion was requested.
        repo_row = c.execute(
            select(m.repositories.c.id)
            .where(*scope(m.repositories, owner_id, repo_id))
            .with_for_update()
        ).first()
        if repo_row is None:
            raise RepoGone("repo_deleted")
        job_row = c.execute(
            select(m.index_jobs.c.cancel_requested).where(
                *scope(m.index_jobs, owner_id, repo_id), m.index_jobs.c.id == job_id
            )
        ).first()
        if job_row is None or job_row[0]:
            raise RepoGone("repo_deleted")
        step_done(1)

        # 2-3. Replace live rows.
        c.execute(m.chunks.delete().where(*scope(m.chunks, owner_id, repo_id)))
        step_done(2)
        c.execute(m.dependency_links.delete().where(*scope(m.dependency_links, owner_id, repo_id)))
        step_done(3)

        # 4-5. Copy staging rows into live tables.
        chunk_cols = [
            m.chunks.c.owner_id,
            m.chunks.c.repo_id,
            m.chunks.c.file_path,
            m.chunks.c.start_line,
            m.chunks.c.end_line,
            m.chunks.c.content,
            m.chunks.c.embedding,
            m.chunks.c.commit_sha,
            m.chunks.c.indexed_at,
            m.chunks.c.job_id,
        ]
        c.execute(
            insert(m.chunks).from_select(
                chunk_cols,
                select(
                    m.staging_chunks.c.owner_id,
                    m.staging_chunks.c.repo_id,
                    m.staging_chunks.c.file_path,
                    m.staging_chunks.c.start_line,
                    m.staging_chunks.c.end_line,
                    m.staging_chunks.c.content,
                    m.staging_chunks.c.embedding,
                    m.staging_chunks.c.commit_sha,
                    m.staging_chunks.c.indexed_at,
                    m.staging_chunks.c.job_id,
                ).where(
                    *scope(m.staging_chunks, owner_id, repo_id), m.staging_chunks.c.job_id == job_id
                ),
            )
        )
        step_done(4)
        link_cols = [
            m.dependency_links.c.owner_id,
            m.dependency_links.c.repo_id,
            m.dependency_links.c.from_path,
            m.dependency_links.c.to_path,
            m.dependency_links.c.kind,
            m.dependency_links.c.job_id,
        ]
        c.execute(
            insert(m.dependency_links).from_select(
                link_cols,
                select(
                    m.staging_dependency_links.c.owner_id,
                    m.staging_dependency_links.c.repo_id,
                    m.staging_dependency_links.c.from_path,
                    m.staging_dependency_links.c.to_path,
                    m.staging_dependency_links.c.kind,
                    m.staging_dependency_links.c.job_id,
                ).where(
                    *scope(m.staging_dependency_links, owner_id, repo_id),
                    m.staging_dependency_links.c.job_id == job_id,
                ),
            )
        )
        step_done(5)

        # 6. Mark the repository ready.
        now = dt.datetime.now(dt.UTC)
        c.execute(
            update(m.repositories)
            .where(*scope(m.repositories, owner_id, repo_id))
            .values(
                has_complete_index=True,
                indexed_commit_sha=commit_sha,
                indexed_at=now,
                file_count=file_count,
                active_job_id=None,
                updated_at=now,
            )
        )
        step_done(6)

        # 7. Mark the job done.
        c.execute(
            update(m.index_jobs)
            .where(*scope(m.index_jobs, owner_id, repo_id), m.index_jobs.c.id == job_id)
            .values(
                status="done",
                finished_at=now,
                summary=summary,
                usage=usage,
                lease_expires_at=None,
                commit_sha=commit_sha,
            )
        )
        step_done(7)

        # 8. Remove staging rows for this job.
        c.execute(
            m.staging_chunks.delete().where(
                *scope(m.staging_chunks, owner_id, repo_id), m.staging_chunks.c.job_id == job_id
            )
        )
        c.execute(
            m.staging_dependency_links.delete().where(
                *scope(m.staging_dependency_links, owner_id, repo_id),
                m.staging_dependency_links.c.job_id == job_id,
            )
        )
        step_done(8)
        # 9. Commit happens when the context exits.


def cleanup_failed_job(owner_id: str, repo_id: uuid.UUID, job_id: uuid.UUID, reason: str) -> None:
    """Delete this job's staging rows and mark it failed. Live rows are not touched."""
    import datetime as dt

    now = dt.datetime.now(dt.UTC)
    with owner_transaction(owner_id) as c:
        c.execute(
            m.staging_chunks.delete().where(
                *scope(m.staging_chunks, owner_id, repo_id), m.staging_chunks.c.job_id == job_id
            )
        )
        c.execute(
            m.staging_dependency_links.delete().where(
                *scope(m.staging_dependency_links, owner_id, repo_id),
                m.staging_dependency_links.c.job_id == job_id,
            )
        )
        c.execute(
            update(m.index_jobs)
            .where(*scope(m.index_jobs, owner_id, repo_id), m.index_jobs.c.id == job_id)
            .values(status="failed", failure_reason=reason, finished_at=now, lease_expires_at=None)
        )
        c.execute(
            update(m.repositories)
            .where(
                *scope(m.repositories, owner_id, repo_id), m.repositories.c.active_job_id == job_id
            )
            .values(active_job_id=None, updated_at=now)
        )


# ---------------------------------------------------------------- deletion (US5)


class DeletionFailed(Exception):
    """The deletion transaction rolled back. Maps to 500 deletion_failed (FR-033)."""


def delete_repository_transaction(
    owner_id: str, repo_id: uuid.UUID, *, fault_injection: bool = False
) -> bool:
    """Delete all stored data for one repository in one transaction (FR-033, FR-034, data-model).

    First set cancel_requested on any active job so a running publish aborts. Deleting the repository row
    cascades to chunks, dependency_links, index_jobs, and staging tables. Returns False when the repository
    is not the caller's, or does not exist. Any error rolls back everything and raises DeletionFailed.
    """
    try:
        with owner_transaction(owner_id) as c:
            exists = c.execute(
                select(m.repositories.c.id).where(*scope(m.repositories, owner_id, repo_id))
            ).first()
            if exists is None:
                return False
            c.execute(
                update(m.index_jobs)
                .where(*scope(m.index_jobs, owner_id, repo_id))
                .where(m.index_jobs.c.status.in_(ACTIVE_STATUSES))
                .values(cancel_requested=True)
            )
            c.execute(m.repositories.delete().where(*scope(m.repositories, owner_id, repo_id)))
            if fault_injection:
                raise RuntimeError("injected deletion fault")
        return True
    except Exception as exc:  # noqa: BLE001 - every failure becomes one user-facing code
        raise DeletionFailed("deletion_failed") from exc


def delete_repository(owner_id: str, repo_id: uuid.UUID, **kwargs) -> bool:
    return delete_repository_transaction(owner_id, repo_id, **kwargs)


# ---------------------------------------------------------------- saved conversations (spec 003)

_CONVERSATION_COLUMNS = (
    m.conversations.c.id,
    m.conversations.c.repo_id,
    m.conversations.c.title,
    m.conversations.c.created_at,
    m.conversations.c.updated_at,
)


def conversation_exists(
    owner_id: str, repo_id: uuid.UUID, conversation_id: uuid.UUID, conn: Connection | None = None
) -> bool:
    def fn(c: Connection) -> bool:
        stmt = select(m.conversations.c.id).where(
            *scope(m.conversations, owner_id, repo_id), m.conversations.c.id == conversation_id
        )
        return c.execute(stmt).first() is not None

    return _run(owner_id, conn, fn)


def save_turn(
    owner_id: str,
    repo_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    title: str,
    question: str,
    answer: str,
    citations: list[dict[str, Any]],
    confidence: str | None,
    conn: Connection | None = None,
) -> uuid.UUID | None:
    """Append one question and answer, in one transaction.

    With conversation_id None, a new conversation with this title is created first. Returns the conversation
    ID, or None when the given conversation is not the caller's (or not in this repository).
    """

    def fn(c: Connection) -> uuid.UUID | None:
        if conversation_id is None:
            target = c.execute(
                insert(m.conversations)
                .values(owner_id=owner_id, repo_id=repo_id, title=title)
                .returning(m.conversations.c.id)
            ).scalar_one()
        else:
            if not conversation_exists(owner_id, repo_id, conversation_id, conn=c):
                return None
            target = conversation_id
        c.execute(
            insert(m.conversation_turns).values(
                owner_id=owner_id,
                conversation_id=target,
                question=question,
                answer=answer,
                citations=citations,
                confidence=confidence,
            )
        )
        c.execute(
            update(m.conversations)
            .where(*scope(m.conversations, owner_id, repo_id), m.conversations.c.id == target)
            .values(updated_at=func.now())
        )
        return target

    return _run(owner_id, conn, fn)


def list_conversations(
    owner_id: str, repo_id: uuid.UUID, conn: Connection | None = None
) -> list[dict[str, Any]]:
    def fn(c: Connection) -> list[dict[str, Any]]:
        turn_count = (
            select(func.count(m.conversation_turns.c.id))
            .where(m.conversation_turns.c.conversation_id == m.conversations.c.id)
            .correlate(m.conversations)
            .scalar_subquery()
        )
        stmt = (
            select(*_CONVERSATION_COLUMNS, turn_count.label("turn_count"))
            .where(*scope(m.conversations, owner_id, repo_id))
            .order_by(m.conversations.c.updated_at.desc(), m.conversations.c.id)
        )
        return _rows(c.execute(stmt))

    return _run(owner_id, conn, fn)


def get_conversation(
    owner_id: str, conversation_id: uuid.UUID, conn: Connection | None = None
) -> dict[str, Any] | None:
    """The conversation with its turns in order, or None when it is not the caller's."""

    def fn(c: Connection) -> dict[str, Any] | None:
        conv = _row(
            c.execute(
                select(*_CONVERSATION_COLUMNS).where(
                    *scope(m.conversations, owner_id), m.conversations.c.id == conversation_id
                )
            )
        )
        if conv is None:
            return None
        turns = c.execute(
            select(
                m.conversation_turns.c.id,
                m.conversation_turns.c.question,
                m.conversation_turns.c.answer,
                m.conversation_turns.c.citations,
                m.conversation_turns.c.confidence,
                m.conversation_turns.c.created_at,
            )
            .where(
                *scope(m.conversation_turns, owner_id),
                m.conversation_turns.c.conversation_id == conversation_id,
            )
            .order_by(m.conversation_turns.c.created_at, m.conversation_turns.c.id)
        )
        conv["turns"] = _rows(turns)
        return conv

    return _run(owner_id, conn, fn)


def delete_conversation(
    owner_id: str, conversation_id: uuid.UUID, conn: Connection | None = None
) -> bool:
    def fn(c: Connection) -> bool:
        result = c.execute(
            delete(m.conversations).where(
                *scope(m.conversations, owner_id), m.conversations.c.id == conversation_id
            )
        )
        return result.rowcount > 0

    return _run(owner_id, conn, fn)


# ---------------------------------------------------------------- import graph and impact (US6)


def write_staging_links(
    owner_id: str,
    repo_id: uuid.UUID,
    job_id: uuid.UUID,
    rows: list[dict[str, Any]],
    conn: Connection | None = None,
) -> int:
    """Replace staging link rows for this repository with rows for job_id (T117)."""

    def fn(c: Connection) -> int:
        c.execute(
            m.staging_dependency_links.delete().where(
                *scope(m.staging_dependency_links, owner_id, repo_id)
            )
        )
        if rows:
            payload = [
                {**r, "owner_id": owner_id, "repo_id": repo_id, "job_id": job_id} for r in rows
            ]
            c.execute(insert(m.staging_dependency_links), payload)
        return len(rows)

    return _run(owner_id, conn, fn)


def file_is_indexed(
    owner_id: str, repo_id: uuid.UUID, file_path: str, conn: Connection | None = None
) -> bool:
    def fn(c: Connection) -> bool:
        stmt = (
            select(m.chunks.c.id)
            .where(*scope(m.chunks, owner_id, repo_id), m.chunks.c.file_path == file_path)
            .limit(1)
        )
        return c.execute(stmt).first() is not None

    return bool(_run(owner_id, conn, fn))


def file_chunks(
    owner_id: str,
    repo_id: uuid.UUID,
    file_path: str,
    limit: int = 3,
    conn: Connection | None = None,
) -> list[str]:
    def fn(c: Connection) -> list[str]:
        stmt = (
            select(m.chunks.c.content)
            .where(*scope(m.chunks, owner_id, repo_id), m.chunks.c.file_path == file_path)
            .order_by(m.chunks.c.start_line)
            .limit(limit)
        )
        return [row[0] for row in c.execute(stmt).all()]

    return _run(owner_id, conn, fn)


def file_chunk_rows(
    owner_id: str,
    repo_id: uuid.UUID,
    file_path: str,
    limit: int = 6,
    conn: Connection | None = None,
) -> list[dict[str, Any]]:
    """The first chunks of one indexed file, with line ranges, for the read-file tool."""

    def fn(c: Connection) -> list[dict[str, Any]]:
        stmt = (
            select(
                m.chunks.c.file_path,
                m.chunks.c.start_line,
                m.chunks.c.end_line,
                m.chunks.c.content,
            )
            .where(*scope(m.chunks, owner_id, repo_id), m.chunks.c.file_path == file_path)
            .order_by(m.chunks.c.start_line)
            .limit(limit)
        )
        return _rows(c.execute(stmt))

    return _run(owner_id, conn, fn)


def reverse_links(
    owner_id: str, repo_id: uuid.UUID, conn: Connection | None = None
) -> list[tuple[str, str]]:
    """(to_path, from_path) pairs: the imported file and the file that imports it."""

    def fn(c: Connection) -> list[tuple[str, str]]:
        stmt = select(m.dependency_links.c.to_path, m.dependency_links.c.from_path).where(
            *scope(m.dependency_links, owner_id, repo_id)
        )
        return [(row[0], row[1]) for row in c.execute(stmt).all()]

    return _run(owner_id, conn, fn)


def indexed_paths(
    owner_id: str, repo_id: uuid.UUID, limit: int = 300, conn: Connection | None = None
) -> list[str]:
    """Distinct indexed file paths for one repository, sorted. Used by the overview tool."""

    def fn(c: Connection) -> list[str]:
        stmt = (
            select(m.chunks.c.file_path)
            .where(*scope(m.chunks, owner_id, repo_id))
            .distinct()
            .order_by(m.chunks.c.file_path)
            .limit(limit)
        )
        return [row[0] for row in c.execute(stmt).all()]

    return _run(owner_id, conn, fn)


def keyword_chunks(
    owner_id: str,
    repo_id: uuid.UUID,
    terms: list[str],
    k: int = 8,
    conn: Connection | None = None,
) -> list[dict[str, Any]]:
    """Live chunks whose content or file path contains any term (case-insensitive). Ranked by term hits.

    Returns rows with file_path, start_line, end_line, content, and hits (number of distinct terms).
    """
    if not terms:
        return []

    def fn(c: Connection) -> list[dict[str, Any]]:
        conditions = []
        for term in terms:
            conditions.append(m.chunks.c.content.icontains(term, autoescape=True))
            conditions.append(m.chunks.c.file_path.icontains(term, autoescape=True))
        stmt = (
            select(
                m.chunks.c.file_path,
                m.chunks.c.start_line,
                m.chunks.c.end_line,
                m.chunks.c.content,
            )
            .where(*scope(m.chunks, owner_id, repo_id), or_(*conditions))
            .limit(500)
        )
        rows = _rows(c.execute(stmt))
        for row in rows:
            haystack = (row["file_path"] + "\n" + row["content"]).lower()
            row["hits"] = sum(1 for t in terms if t.lower() in haystack)
        rows.sort(key=lambda r: (-r["hits"], r["file_path"], r["start_line"]))
        return rows[:k]

    return _run(owner_id, conn, fn)
