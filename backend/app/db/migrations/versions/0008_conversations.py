"""Saved conversation history: conversations and their turns (spec 003).

Both tables are owner-scoped, so they get the same owner_isolation policy as the other owner tables.
Deleting a repository cascades to its conversations through the foreign key.
"""

from alembic import op

revision = "0008_conversations"
down_revision = "0007_global_tables_rls_off"
branch_labels = None
depends_on = None

OWNER_TABLES = ("conversations", "conversation_turns")


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE conversations (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            owner_id text NOT NULL,
            repo_id uuid NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
            title text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_conversations_owner_repo ON conversations (owner_id, repo_id, updated_at)"
    )
    op.execute(
        """
        CREATE TABLE conversation_turns (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            owner_id text NOT NULL,
            conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            question text NOT NULL,
            answer text NOT NULL,
            citations jsonb NOT NULL DEFAULT '[]'::jsonb,
            confidence text NULL,
            created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_conversation_turns_owner_conv ON conversation_turns (owner_id, conversation_id, created_at)"
    )
    for table in OWNER_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_owner_isolation ON {table} "
            "USING (owner_id = current_setting('app.owner_id', true)) "
            "WITH CHECK (owner_id = current_setting('app.owner_id', true))"
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO repomind_app")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS conversation_turns")
    op.execute("DROP TABLE IF EXISTS conversations")
