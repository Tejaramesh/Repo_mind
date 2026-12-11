"""Embedding progress: chunks embedded so far and the chunk total for a running job.

Both columns are nullable and set only during the embed stage. Existing rows keep NULL. Table
grants from 0003 cover the new columns, so no role change is needed.
"""

from alembic import op

revision = "0006_embed_progress"
down_revision = "0005_session_revocation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # IF NOT EXISTS: 0001 builds tables from the current models, which already include these
    # columns on a fresh database. Existing databases get them here.
    op.execute("ALTER TABLE index_jobs ADD COLUMN IF NOT EXISTS embed_done integer")
    op.execute("ALTER TABLE index_jobs ADD COLUMN IF NOT EXISTS embed_total integer")


def downgrade() -> None:
    op.execute("ALTER TABLE index_jobs DROP COLUMN IF EXISTS embed_total")
    op.execute("ALTER TABLE index_jobs DROP COLUMN IF EXISTS embed_done")
