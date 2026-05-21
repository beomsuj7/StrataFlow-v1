"""Add paper trading tables

Revision ID: 0007
Revises: 0006
Create Date: 2026-02-25 22:00:00.000000

Creates tables for paper trading:
- paper_accounts
- paper_orders
- paper_positions
- paper_trades
- paper_balance_snapshots
"""

from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # paper_accounts
    op.create_table(
        "paper_accounts",
        sa.Column("account_id", sa.String(50), primary_key=True),
        sa.Column("initial_balance", sa.Float(), nullable=False),
        sa.Column("current_balance", sa.Float(), nullable=False),
        sa.Column("buying_power", sa.Float(), nullable=False),
        sa.Column("total_equity", sa.Float(), nullable=False),
        sa.Column("realized_pnl", sa.Float(), server_default="0.0"),
        sa.Column("unrealized_pnl", sa.Float(), server_default="0.0"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
    )

    # paper_orders
    op.create_table(
        "paper_orders",
        sa.Column("order_id", sa.String(50), primary_key=True),
        sa.Column("account_id", sa.String(50), sa.ForeignKey("paper_accounts.account_id"), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("side", sa.String(10), nullable=False),
        sa.Column("order_type", sa.String(20), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("price", sa.Float(), nullable=True),
        sa.Column("stop_price", sa.Float(), nullable=True),
        sa.Column("filled_quantity", sa.Integer(), server_default="0"),
        sa.Column("remaining_quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), server_default="PENDING"),
        sa.Column("avg_fill_price", sa.Float(), server_default="0.0"),
        sa.Column("commission", sa.Float(), server_default="0.0"),
        sa.Column("tax", sa.Float(), server_default="0.0"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("filled_at", sa.DateTime(), nullable=True),
    )

    # paper_positions
    op.create_table(
        "paper_positions",
        sa.Column("position_id", sa.String(50), primary_key=True),
        sa.Column("account_id", sa.String(50), sa.ForeignKey("paper_accounts.account_id"), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("avg_entry_price", sa.Float(), nullable=False),
        sa.Column("current_price", sa.Float(), nullable=False),
        sa.Column("unrealized_pnl", sa.Float(), server_default="0.0"),
        sa.Column("realized_pnl", sa.Float(), server_default="0.0"),
        sa.Column("total_commission", sa.Float(), server_default="0.0"),
        sa.Column("total_tax", sa.Float(), server_default="0.0"),
        sa.Column("opened_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
    )

    # paper_trades
    op.create_table(
        "paper_trades",
        sa.Column("trade_id", sa.String(50), primary_key=True),
        sa.Column("order_id", sa.String(50), sa.ForeignKey("paper_orders.order_id"), nullable=False),
        sa.Column("account_id", sa.String(50), sa.ForeignKey("paper_accounts.account_id"), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("side", sa.String(10), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("price", sa.Float(), nullable=False),
        sa.Column("commission", sa.Float(), nullable=False),
        sa.Column("tax", sa.Float(), nullable=False),
        sa.Column("timestamp", sa.DateTime(), server_default=sa.func.now()),
    )

    # paper_balance_snapshots
    op.create_table(
        "paper_balance_snapshots",
        sa.Column("snapshot_id", sa.String(50), primary_key=True),
        sa.Column("account_id", sa.String(50), sa.ForeignKey("paper_accounts.account_id"), nullable=False),
        sa.Column("balance", sa.Float(), nullable=False),
        sa.Column("equity", sa.Float(), nullable=False),
        sa.Column("positions_value", sa.Float(), nullable=False),
        sa.Column("realized_pnl", sa.Float(), nullable=False),
        sa.Column("unrealized_pnl", sa.Float(), nullable=False),
        sa.Column("timestamp", sa.DateTime(), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("paper_balance_snapshots")
    op.drop_table("paper_trades")
    op.drop_table("paper_positions")
    op.drop_table("paper_orders")
    op.drop_table("paper_accounts")
