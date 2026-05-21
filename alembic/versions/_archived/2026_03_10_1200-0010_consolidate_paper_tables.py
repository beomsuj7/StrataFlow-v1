"""Consolidate paper_* tables into shared trading tables

Revision ID: 0010
Revises: 0009
Create Date: 2026-03-10 12:00:00.000000

Merges 5 paper_* tables into the shared accounts/orders/positions/
order_fills/balance_snapshots tables.  Paper trading rows are
distinguished by accounts.is_real_account = FALSE.

Steps:
  1. ADD columns to accounts, orders, order_fills, positions
  2. CREATE balance_snapshots table
  3. MIGRATE data from paper_* -> shared tables
  4. DROP paper_* tables (reverse order for FK)
"""
from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ------------------------------------------------------------------
    # 1. Add new columns to existing tables
    # ------------------------------------------------------------------
    # accounts: total_equity, realized_pnl, unrealized_pnl
    op.add_column("accounts", sa.Column("total_equity", sa.NUMERIC(20, 8), server_default="0", nullable=False))
    op.add_column("accounts", sa.Column("realized_pnl", sa.NUMERIC(20, 8), server_default="0", nullable=False))
    op.add_column("accounts", sa.Column("unrealized_pnl", sa.NUMERIC(20, 8), server_default="0", nullable=False))

    # orders: commission, tax
    op.add_column("orders", sa.Column("commission", sa.NUMERIC(12, 2), server_default="0.00"))
    op.add_column("orders", sa.Column("tax", sa.NUMERIC(12, 2), server_default="0.00"))

    # order_fills: tax
    op.add_column("order_fills", sa.Column("tax", sa.NUMERIC(12, 2), server_default="0.00"))

    # positions: unrealized_pnl, realized_pnl, total_commission, total_tax
    op.add_column("positions", sa.Column("unrealized_pnl", sa.NUMERIC(20, 8), server_default="0"))
    op.add_column("positions", sa.Column("realized_pnl", sa.NUMERIC(20, 8), server_default="0"))
    op.add_column("positions", sa.Column("total_commission", sa.NUMERIC(12, 2), server_default="0.00"))
    op.add_column("positions", sa.Column("total_tax", sa.NUMERIC(12, 2), server_default="0.00"))

    # ------------------------------------------------------------------
    # 2. Create balance_snapshots table
    # ------------------------------------------------------------------
    op.create_table(
        "balance_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("balance", sa.NUMERIC(20, 8), nullable=False),
        sa.Column("equity", sa.NUMERIC(20, 8), nullable=False),
        sa.Column("positions_value", sa.NUMERIC(20, 8), nullable=False),
        sa.Column("realized_pnl", sa.NUMERIC(20, 8), nullable=False),
        sa.Column("unrealized_pnl", sa.NUMERIC(20, 8), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_snapshot_account_time", "balance_snapshots", ["account_id", "timestamp"])
    op.create_index("idx_snapshot_timestamp", "balance_snapshots", ["timestamp"])

    # ------------------------------------------------------------------
    # 3. Migrate data from paper_* -> shared tables
    # ------------------------------------------------------------------
    # 3a. paper_accounts -> accounts
    op.execute("""
        INSERT INTO accounts (uuid, account_number, account_name, account_type, broker,
                              initial_balance, cash_balance, available_cash,
                              total_equity, realized_pnl, unrealized_pnl,
                              is_active, is_real_account, created_at, updated_at)
        SELECT pa.account_id,                             -- uuid
               pa.account_id,                             -- account_number
               'Paper Trading (' || pa.account_id || ')', -- account_name
               'STOCK',                                   -- account_type
               'PAPER',                                   -- broker
               pa.initial_balance::DECIMAL(20,8),
               pa.current_balance::DECIMAL(20,8),
               pa.buying_power::DECIMAL(20,8),
               pa.total_equity::DECIMAL(20,8),
               pa.realized_pnl::DECIMAL(20,8),
               pa.unrealized_pnl::DECIMAL(20,8),
               TRUE,
               FALSE,
               pa.created_at,
               pa.updated_at
        FROM paper_accounts pa
        WHERE NOT EXISTS (
            SELECT 1 FROM accounts a WHERE a.account_number = pa.account_id
        )
    """)

    # 3b. paper_orders -> orders
    op.execute("""
        INSERT INTO orders (uuid, account_id, symbol, order_type, order_side,
                            quantity, filled_quantity, price, stop_price,
                            average_fill_price, commission, tax,
                            status, created_at, filled_at, updated_at)
        SELECT po.order_id,
               a.id,
               po.symbol,
               po.order_type,
               po.side,
               po.quantity,
               po.filled_quantity,
               po.price::DECIMAL(12,2),
               po.stop_price::DECIMAL(12,2),
               po.avg_fill_price::DECIMAL(12,2),
               po.commission::DECIMAL(12,2),
               po.tax::DECIMAL(12,2),
               po.status,
               po.created_at,
               po.filled_at,
               po.updated_at
        FROM paper_orders po
        JOIN accounts a ON a.account_number = po.account_id
        WHERE NOT EXISTS (
            SELECT 1 FROM orders o WHERE o.uuid = po.order_id
        )
    """)

    # 3c. paper_positions -> positions
    op.execute("""
        INSERT INTO positions (uuid, account_id, symbol, quantity, average_price,
                               current_price, unrealized_pnl, realized_pnl,
                               total_commission, total_tax,
                               opened_at, closed_at)
        SELECT pp.position_id,
               a.id,
               pp.symbol,
               pp.quantity,
               pp.avg_entry_price::DECIMAL(12,2),
               pp.current_price::DECIMAL(12,2),
               pp.unrealized_pnl::DECIMAL(20,8),
               pp.realized_pnl::DECIMAL(20,8),
               pp.total_commission::DECIMAL(12,2),
               pp.total_tax::DECIMAL(12,2),
               pp.opened_at,
               pp.closed_at
        FROM paper_positions pp
        JOIN accounts a ON a.account_number = pp.account_id
        WHERE NOT EXISTS (
            SELECT 1 FROM positions p WHERE p.uuid = pp.position_id
        )
    """)

    # 3d. paper_trades -> order_fills
    op.execute("""
        INSERT INTO order_fills (order_id, fill_quantity, fill_price,
                                 commission, tax, external_fill_id, filled_at)
        SELECT o.id,
               pt.quantity,
               pt.price::DECIMAL(12,2),
               pt.commission::DECIMAL(12,2),
               pt.tax::DECIMAL(12,2),
               pt.trade_id,
               pt.timestamp
        FROM paper_trades pt
        JOIN orders o ON o.uuid = pt.order_id
        WHERE NOT EXISTS (
            SELECT 1 FROM order_fills f WHERE f.external_fill_id = pt.trade_id
        )
    """)

    # 3e. paper_balance_snapshots -> balance_snapshots
    op.execute("""
        INSERT INTO balance_snapshots (account_id, balance, equity, positions_value,
                                       realized_pnl, unrealized_pnl, timestamp)
        SELECT a.id,
               pbs.balance::DECIMAL(20,8),
               pbs.equity::DECIMAL(20,8),
               pbs.positions_value::DECIMAL(20,8),
               pbs.realized_pnl::DECIMAL(20,8),
               pbs.unrealized_pnl::DECIMAL(20,8),
               pbs.timestamp
        FROM paper_balance_snapshots pbs
        JOIN accounts a ON a.account_number = pbs.account_id
    """)

    # ------------------------------------------------------------------
    # 4. Drop paper_* tables (reverse FK order)
    # ------------------------------------------------------------------
    op.drop_table("paper_balance_snapshots")
    op.drop_table("paper_trades")
    op.drop_table("paper_positions")
    op.drop_table("paper_orders")
    op.drop_table("paper_accounts")


def downgrade() -> None:
    # Recreate paper tables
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
    op.create_table(
        "paper_orders",
        sa.Column("order_id", sa.String(50), primary_key=True),
        sa.Column("account_id", sa.String(50), sa.ForeignKey("paper_accounts.account_id"), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("side", sa.String(10), nullable=False),
        sa.Column("order_type", sa.String(20), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("price", sa.Float()),
        sa.Column("stop_price", sa.Float()),
        sa.Column("filled_quantity", sa.Integer(), server_default="0"),
        sa.Column("remaining_quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), server_default="PENDING"),
        sa.Column("avg_fill_price", sa.Float(), server_default="0.0"),
        sa.Column("commission", sa.Float(), server_default="0.0"),
        sa.Column("tax", sa.Float(), server_default="0.0"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("filled_at", sa.DateTime()),
    )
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
        sa.Column("closed_at", sa.DateTime()),
    )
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

    # Drop balance_snapshots
    op.drop_table("balance_snapshots")

    # Remove new columns
    op.drop_column("positions", "total_tax")
    op.drop_column("positions", "total_commission")
    op.drop_column("positions", "realized_pnl")
    op.drop_column("positions", "unrealized_pnl")
    op.drop_column("order_fills", "tax")
    op.drop_column("orders", "tax")
    op.drop_column("orders", "commission")
    op.drop_column("accounts", "unrealized_pnl")
    op.drop_column("accounts", "realized_pnl")
    op.drop_column("accounts", "total_equity")
