"""Create extension, enum types, and all tables (data-model.md, T028)."""

from alembic import op

from app.db.models import metadata

revision = "0001_tables"
down_revision = None
branch_labels = None
depends_on = None


# Tables that a later migration creates. create_all uses the current models, so without this skip a fresh
# database would create them here and then fail in their own migration ("relation already exists").
CREATED_LATER = ("conversations", "conversation_turns")  # 0008_conversations


def _tables_for_this_revision():
    return [t for t in metadata.sorted_tables if t.name not in CREATED_LATER]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE TYPE job_status AS ENUM ('queued', 'running', 'done', 'failed')")
    op.execute("CREATE TYPE link_kind AS ENUM ('static', 'dynamic', 'alias')")
    metadata.create_all(bind=op.get_bind(), tables=_tables_for_this_revision())


def downgrade() -> None:
    metadata.drop_all(bind=op.get_bind(), tables=_tables_for_this_revision())
    op.execute("DROP TYPE IF EXISTS link_kind")
    op.execute("DROP TYPE IF EXISTS job_status")
