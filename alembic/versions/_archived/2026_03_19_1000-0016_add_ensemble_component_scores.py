"""Add individual ensemble component score columns to stock_recommendations

Revision ID: 0016
Revises: 0015
Create Date: 2026-03-19 10:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers
revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "stock_recommendations",
        sa.Column("ensemble_ml_score", sa.Float(), nullable=True),
    )
    op.add_column(
        "stock_recommendations",
        sa.Column("ensemble_ts_score", sa.Float(), nullable=True),
    )
    op.add_column(
        "stock_recommendations",
        sa.Column("ensemble_anomaly_score", sa.Float(), nullable=True),
    )
    op.add_column(
        "stock_recommendations",
        sa.Column("ensemble_tech_score", sa.Float(), nullable=True),
    )
    op.add_column(
        "stock_recommendations",
        sa.Column("ensemble_sd_score", sa.Float(), nullable=True),
    )
    op.add_column(
        "stock_recommendations",
        sa.Column("ensemble_sent_score", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("stock_recommendations", "ensemble_sent_score")
    op.drop_column("stock_recommendations", "ensemble_sd_score")
    op.drop_column("stock_recommendations", "ensemble_tech_score")
    op.drop_column("stock_recommendations", "ensemble_anomaly_score")
    op.drop_column("stock_recommendations", "ensemble_ts_score")
    op.drop_column("stock_recommendations", "ensemble_ml_score")
