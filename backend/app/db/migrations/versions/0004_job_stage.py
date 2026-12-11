"""Index job progress: the pipeline stage a running job is in (indexing progress in the UI).

Nullable and set only while a job runs. Existing rows keep NULL. Table grants from 0003 cover the
new column, so no role change is needed.
"""

from alembic import op

revision = "0004_job_stage"
down_revision = "0003_functions_and_roles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # IF NOT EXISTS: 0001 builds tables from the current models, which already include this column
    # on a fresh database. Existing databases get the column here.
    op.execute("ALTER TABLE index_jobs ADD COLUMN IF NOT EXISTS stage text")


def downgrade() -> None:
    op.execute("ALTER TABLE index_jobs DROP COLUMN IF EXISTS stage")
