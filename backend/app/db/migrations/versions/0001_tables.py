"""Create extension, enum types, and all tables (data-model.md, T028)."""

from alembic import op

from app.db.models import metadata

revision = "0001_tables"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE TYPE job_status AS ENUM ('queued', 'running', 'done', 'failed')")
    op.execute("CREATE TYPE link_kind AS ENUM ('static', 'dynamic', 'alias')")
    metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    metadata.drop_all(bind=op.get_bind())
    op.execute("DROP TYPE IF EXISTS link_kind")
    op.execute("DROP TYPE IF EXISTS job_status")
