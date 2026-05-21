"""Add es_synced_at column to trading_journal for ES sync tracking

Revision ID: 0005
Revises: 0004
Create Date: 2026-05-20
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "trading_journal",
        sa.Column("es_synced_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("trading_journal", "es_synced_at")
