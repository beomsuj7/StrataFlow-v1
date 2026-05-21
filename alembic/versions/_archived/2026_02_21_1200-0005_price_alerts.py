"""Add price_alerts table (squashed)

Includes reference_price column (from former 0008).

Revision ID: 0005
Revises: 0004
Create Date: 2026-02-21 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "price_alerts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("condition", sa.String(20), nullable=False),  # ABOVE / BELOW / PERCENT_CHANGE
        sa.Column("target_price", sa.NUMERIC(18, 4), nullable=False),
        sa.Column("reference_price", sa.NUMERIC(18, 4), nullable=True),
        sa.Column("note", sa.String(200), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("is_triggered", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("triggered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("triggered_price", sa.NUMERIC(18, 4), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_price_alerts"),
    )
    op.create_index("idx_price_alert_user", "price_alerts", ["user_id", "is_active"])
    op.create_index("idx_price_alert_symbol", "price_alerts", ["symbol", "is_active"])


def downgrade() -> None:
    op.drop_index("idx_price_alert_symbol", table_name="price_alerts")
    op.drop_index("idx_price_alert_user", table_name="price_alerts")
    op.drop_table("price_alerts")
