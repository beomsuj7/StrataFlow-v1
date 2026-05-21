"""Add AI ensemble scoring columns to stock_recommendations

Revision ID: 0015
Revises: 0014
Create Date: 2026-03-17 12:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers
revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "stock_recommendations",
        sa.Column("ensemble_total", sa.Float(), nullable=True),
    )
    op.add_column(
        "stock_recommendations",
        sa.Column("ensemble_action", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "stock_recommendations",
        sa.Column("ensemble_confidence", sa.Float(), nullable=True),
    )
    op.add_column(
        "stock_recommendations",
        sa.Column("ensemble_risk_flags", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("stock_recommendations", "ensemble_risk_flags")
    op.drop_column("stock_recommendations", "ensemble_confidence")
    op.drop_column("stock_recommendations", "ensemble_action")
    op.drop_column("stock_recommendations", "ensemble_total")
