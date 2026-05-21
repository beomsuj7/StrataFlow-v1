"""fix positions trigger column name

Revision ID: 0017
Revises: 0016_add_ensemble_component_scores
Create Date: 2026-03-31 23:30:00

The ``positions`` table uses ``last_updated`` while every other table uses
``updated_at``.  The shared ``update_updated_at()`` trigger function
references ``NEW.updated_at`` which raises "record has no field updated_at"
when any UPDATE is executed against ``positions``.

This migration creates a dedicated trigger function for ``positions`` that
references ``NEW.last_updated`` instead.
"""
from alembic import op


# revision identifiers
revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION update_positions_last_updated()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            NEW.last_updated = NOW();
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_positions_updated ON positions;")
    op.execute("""
        CREATE TRIGGER trg_positions_updated
            BEFORE UPDATE ON positions
            FOR EACH ROW EXECUTE FUNCTION update_positions_last_updated();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_positions_updated ON positions;")
    op.execute("DROP FUNCTION IF EXISTS update_positions_last_updated();")
    op.execute("""
        CREATE TRIGGER trg_positions_updated
            BEFORE UPDATE ON positions
            FOR EACH ROW EXECUTE FUNCTION update_updated_at();
    """)
