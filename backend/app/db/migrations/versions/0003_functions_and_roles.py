"""Named cross-owner functions, app role grants (T030).

claim_next_job(): the worker's job claim. It reaps expired leases, then claims one queued job. It
returns only job_id, owner_id, and repo_id of the claimed job (constitution 2.0.1, Principle I).
token_by_hash(): PAT lookup before the owner is known. Returns only owner_id and revoked_at.
Both are SECURITY DEFINER and owned by the owner role, so they bypass RLS because FORCE is off.
The application role is created here without a password; the password is set out of band.
"""

from alembic import op

revision = "0003_functions_and_roles"
down_revision = "0002_rls"
branch_labels = None
depends_on = None

CLAIM_SQL = """
CREATE OR REPLACE FUNCTION claim_next_job()
RETURNS TABLE (job_id uuid, owner_id text, repo_id uuid)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
#variable_conflict use_column
BEGIN
    -- Reap expired leases: requeue while attempts < 2, otherwise fail with reason interrupted.
    UPDATE index_jobs
       SET status = CASE WHEN attempts < 2 THEN 'queued'::job_status ELSE 'failed'::job_status END,
           failure_reason = CASE WHEN attempts < 2 THEN failure_reason ELSE 'interrupted' END,
           finished_at = CASE WHEN attempts < 2 THEN NULL ELSE now() END,
           lease_expires_at = NULL
     WHERE status = 'running' AND lease_expires_at < now();

    UPDATE repositories r
       SET active_job_id = NULL
      FROM index_jobs j
     WHERE j.id = r.active_job_id AND j.status IN ('done', 'failed');

    RETURN QUERY
    WITH picked AS (
        SELECT j.id
          FROM index_jobs j
         WHERE j.status = 'queued'
         ORDER BY j.requested_at
         FOR UPDATE SKIP LOCKED
         LIMIT 1
    )
    UPDATE index_jobs j
       SET status = 'running',
           started_at = COALESCE(j.started_at, now()),
           lease_expires_at = now() + interval '120 seconds',
           attempts = j.attempts + 1
      FROM picked
     WHERE j.id = picked.id
    RETURNING j.id, j.owner_id, j.repo_id;
END;
$$;
"""

TOKEN_SQL = """
CREATE OR REPLACE FUNCTION token_by_hash(p_hash text)
RETURNS TABLE (owner_id text, revoked_at timestamptz)
LANGUAGE sql
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT t.owner_id, t.revoked_at
      FROM api_tokens t
     WHERE t.token_hash = p_hash
     LIMIT 1;
$$;
"""


def upgrade() -> None:
    op.execute(
        "DO $$ BEGIN "
        "IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'repomind_app') THEN "
        "CREATE ROLE repomind_app NOLOGIN NOSUPERUSER NOBYPASSRLS; "
        "END IF; END $$"
    )
    op.execute("GRANT USAGE ON SCHEMA public TO repomind_app")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON "
        "users, repositories, index_jobs, chunks, staging_chunks, dependency_links, "
        "staging_dependency_links, api_tokens, auth_codes TO repomind_app"
    )
    op.execute("GRANT USAGE, SELECT ON SEQUENCE dependency_links_id_seq TO repomind_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE staging_dependency_links_id_seq TO repomind_app")
    op.execute(CLAIM_SQL)
    op.execute(TOKEN_SQL)
    op.execute("REVOKE ALL ON FUNCTION claim_next_job() FROM PUBLIC")
    op.execute("REVOKE ALL ON FUNCTION token_by_hash(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION claim_next_job() TO repomind_app")
    op.execute("GRANT EXECUTE ON FUNCTION token_by_hash(text) TO repomind_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS token_by_hash(text)")
    op.execute("DROP FUNCTION IF EXISTS claim_next_job()")
