"""Turn row-level security off for the global tables users and auth_codes (no owner column).

Supabase enables RLS on every new public table through its ensure_rls event trigger. These two tables
have no owner_id, so with RLS on and no policy the app role cannot insert: sign-in failed with
"new row violates row-level security policy for table users". Local databases already have RLS off
here, so this migration changes nothing there. Access to these tables is controlled by the app code.
"""

from alembic import op

revision = "0007_global_tables_rls_off"
down_revision = "0006_embed_progress"
branch_labels = None
depends_on = None

GLOBAL_TABLES = ("users", "auth_codes")


def upgrade() -> None:
    for table in GLOBAL_TABLES:
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    # Intentionally empty: re-enabling RLS without a policy would break sign-in again.
    pass
