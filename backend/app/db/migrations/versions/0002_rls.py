"""Row-level security on owner-scoped tables (T029). No FORCE (research R3).

Runs only after spike S2 (T017). S2 was verified locally; the Railway check is still pending (T151).
"""

from alembic import op

from app.db.models import OWNER_SCOPED_TABLES

revision = "0002_rls"
down_revision = "0001_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in OWNER_SCOPED_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_owner_isolation ON {table} "
            "USING (owner_id = current_setting('app.owner_id', true)) "
            "WITH CHECK (owner_id = current_setting('app.owner_id', true))"
        )


def downgrade() -> None:
    for table in OWNER_SCOPED_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {table}_owner_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
