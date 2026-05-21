"""Add missing index on orders.filled_at

Revision ID: 0009
Revises: 0008
Create Date: 2026-03-07 12:00:00.000000

Adds idx_order_filled_at index defined in OrderModel but missing from prior migrations.
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("idx_order_filled_at", "orders", ["filled_at"])


def downgrade() -> None:
    op.drop_index("idx_order_filled_at", table_name="orders")
