"""Revoked web sessions (sign-out). One row per signed-out session, keyed by the session's jti.

Owner-scoped with the same row-level-security policy as the other owner tables. The revocation check
runs after the session signature is verified, so the owner is already known and the check stays inside
the owner's transaction.
"""

from alembic import op

revision = "0005_session_revocation"
down_revision = "0004_job_stage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS revoked_sessions (
            owner_id text NOT NULL,
            jti text NOT NULL,
            revoked_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (owner_id, jti)
        )
        """
    )
    op.execute("ALTER TABLE revoked_sessions ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY revoked_sessions_owner_isolation ON revoked_sessions "
        "USING (owner_id = current_setting('app.owner_id', true)) "
        "WITH CHECK (owner_id = current_setting('app.owner_id', true))"
    )
    op.execute("GRANT SELECT, INSERT ON revoked_sessions TO repomind_app")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS revoked_sessions")
