"""Extend trading_journal with full model columns

Revision ID: 0013
Revises: 0012
Create Date: 2026-03-10 15:00:00.000000

Adds columns that exist in the TradingJournalModel but were missing from the
initial schema migration (0001).  Also drops legacy columns that no longer
appear in the model (action, reason, metadata) and adjusts column types to
match the current model definition (price, strategy, quantity, etc.).
"""
from alembic import op
import sqlalchemy as sa

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()

    def _col_exists(table: str, column: str) -> bool:
        return bool(
            conn.execute(
                sa.text(
                    "SELECT 1 FROM information_schema.columns "
                    "WHERE table_name = :tbl AND column_name = :col"
                ),
                {"tbl": table, "col": column},
            ).scalar()
        )

    # -- Add new columns to trading_journal --
    new_columns = [
        ("entry_id", sa.String(64), False, None),
        ("side", sa.String(10), False, None),
        ("trigger_strategy_name", sa.String(128), True, None),
        ("trigger_condition", sa.Text(), True, None),
        ("trigger_indicator_values", sa.JSON(), True, None),
        ("trigger_timestamp", sa.DateTime(timezone=True), True, None),
        ("status", sa.String(20), False, "'PENDING'"),
        ("executed_price", sa.Numeric(18, 4), True, None),
        ("commission", sa.Numeric(18, 4), True, None),
        ("tax", sa.Numeric(18, 4), True, None),
        ("realized_pnl", sa.Numeric(18, 4), True, None),
        ("pnl_percentage", sa.Numeric(18, 4), True, None),
        ("notes", sa.Text(), True, None),
        ("market_conditions", sa.JSON(), True, None),
        ("created_at", sa.DateTime(timezone=True), False, "now()"),
        ("updated_at", sa.DateTime(timezone=True), True, "now()"),
    ]

    for col_name, col_type, nullable, server_default in new_columns:
        if _col_exists("trading_journal", col_name):
            continue
        op.add_column(
            "trading_journal",
            sa.Column(
                col_name,
                col_type,
                nullable=True,  # add as nullable first
                server_default=sa.text(server_default) if server_default else None,
            ),
        )

    # Backfill non-nullable columns with defaults for existing rows
    if not _col_exists("trading_journal", "entry_id"):
        pass  # already added above
    # entry_id: generate unique values for existing rows
    op.execute(
        "UPDATE trading_journal SET entry_id = 'legacy-' || id::text "
        "WHERE entry_id IS NULL"
    )
    # side: default from legacy 'action' column
    if _col_exists("trading_journal", "action"):
        op.execute(
            "UPDATE trading_journal SET side = action WHERE side IS NULL"
        )
    else:
        op.execute(
            "UPDATE trading_journal SET side = 'BUY' WHERE side IS NULL"
        )
    # created_at: copy from timestamp
    op.execute(
        "UPDATE trading_journal SET created_at = timestamp WHERE created_at IS NULL"
    )

    # Now set NOT NULL constraints
    op.alter_column("trading_journal", "entry_id", nullable=False)
    op.alter_column("trading_journal", "side", nullable=False)
    op.alter_column("trading_journal", "status", nullable=False)
    op.alter_column("trading_journal", "created_at", nullable=False)

    # Adjust existing column types to match model
    # price: double precision -> numeric(18,4)
    op.alter_column(
        "trading_journal", "price",
        type_=sa.Numeric(18, 4),
        existing_type=sa.Float(),
        existing_nullable=True,
        nullable=False,
    )
    # quantity: keep as integer but set NOT NULL
    op.alter_column(
        "trading_journal", "quantity",
        existing_type=sa.Integer(),
        nullable=False,
    )
    # strategy: varchar(50) -> varchar(128), NOT NULL
    op.execute(
        "UPDATE trading_journal SET strategy = 'unknown' WHERE strategy IS NULL"
    )
    op.alter_column(
        "trading_journal", "strategy",
        type_=sa.String(128),
        existing_type=sa.String(50),
        nullable=False,
    )

    # Create unique index on entry_id
    op.create_index("ix_trading_journal_entry_id", "trading_journal", ["entry_id"], unique=True)
    # Create composite indexes
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_trading_journal_symbol_ts "
        "ON trading_journal (symbol, timestamp)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_trading_journal_strategy_ts "
        "ON trading_journal (strategy, timestamp)"
    )


def downgrade() -> None:
    op.drop_index("ix_trading_journal_strategy_ts", "trading_journal")
    op.drop_index("ix_trading_journal_symbol_ts", "trading_journal")
    op.drop_index("ix_trading_journal_entry_id", "trading_journal")

    drop_cols = [
        "entry_id", "side", "trigger_strategy_name", "trigger_condition",
        "trigger_indicator_values", "trigger_timestamp", "status",
        "executed_price", "commission", "tax", "realized_pnl",
        "pnl_percentage", "notes", "market_conditions",
        "created_at", "updated_at",
    ]
    for col in drop_cols:
        op.drop_column("trading_journal", col)

    # Revert column type changes
    op.alter_column(
        "trading_journal", "price",
        type_=sa.Float(),
        existing_type=sa.Numeric(18, 4),
        nullable=True,
    )
    op.alter_column(
        "trading_journal", "quantity",
        existing_type=sa.Integer(),
        nullable=True,
    )
    op.alter_column(
        "trading_journal", "strategy",
        type_=sa.String(50),
        existing_type=sa.String(128),
        nullable=True,
    )
