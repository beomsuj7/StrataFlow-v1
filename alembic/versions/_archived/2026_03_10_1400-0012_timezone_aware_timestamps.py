"""Add timezone to all timestamp columns and widen market_data.volume

Revision ID: 0012
Revises: 0011
Create Date: 2026-03-10 14:00:00.000000

Converts all TIMESTAMP WITHOUT TIME ZONE columns to TIMESTAMP WITH TIME ZONE.
Existing naive values are interpreted as Asia/Seoul (KST) since the application
always stored KST times via datetime.now(KST).replace(tzinfo=None).

Also widens market_data.volume from INTEGER to BIGINT to prevent overflow on
high-volume stocks.
"""
from alembic import op
import sqlalchemy as sa

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

# (table_name, column_name, nullable, has_server_default)
_TS_COLUMNS: list[tuple[str, str, bool, bool]] = [
    # market.py
    ("market_data", "timestamp", False, True),
    ("market_data", "created_at", False, True),
    ("yield_curves", "date", False, False),
    ("yield_curves", "created_at", False, True),
    # trading.py -- accounts
    ("accounts", "created_at", False, True),
    ("accounts", "updated_at", False, True),
    # trading.py -- orders
    ("orders", "created_at", False, True),
    ("orders", "submitted_at", True, False),
    ("orders", "accepted_at", True, False),
    ("orders", "filled_at", True, False),
    ("orders", "cancelled_at", True, False),
    ("orders", "updated_at", False, True),
    # trading.py -- order_fills
    ("order_fills", "filled_at", False, True),
    # trading.py -- positions
    ("positions", "last_updated", False, True),
    ("positions", "opened_at", False, True),
    ("positions", "closed_at", True, False),
    # trading.py -- balance_history / balance_snapshots
    ("balance_history", "timestamp", False, True),
    ("balance_snapshots", "timestamp", False, True),
    # journal.py
    ("trading_journal", "timestamp", False, True),
    ("trading_journal", "trigger_timestamp", True, False),
    ("trading_journal", "created_at", False, True),
    ("trading_journal", "updated_at", False, True),
    # account.py
    ("users", "last_login_at", True, False),
    ("users", "last_login", True, False),
    ("users", "created_at", False, True),
    ("users", "updated_at", False, True),
    # analytics.py
    ("news_sentiment", "published_at", True, False),
    ("news_sentiment", "created_at", False, True),
    ("trade_explanations", "created_at", False, True),
    ("earnings_summaries", "generated_at", False, False),
    ("earnings_summaries", "created_at", False, True),
    # news.py
    ("news_articles", "published_at", True, False),
    ("news_articles", "created_at", False, True),
    # strategy.py
    ("strategies", "last_run_at", True, False),
    ("strategies", "created_at", False, True),
    ("strategies", "updated_at", False, True),
    # stock.py
    ("stocks", "last_trade_time", True, False),
    ("stocks", "last_updated", True, False),
    ("stocks", "created_at", False, True),
    ("corporate_actions", "ex_date", False, False),
    ("corporate_actions", "record_date", True, False),
    ("corporate_actions", "payment_date", True, False),
    ("corporate_actions", "created_at", False, True),
    ("corporate_actions", "updated_at", False, True),
    ("stock_financials", "report_date", True, False),
    ("stock_financials", "filing_date", True, False),
    ("stock_financials", "created_at", False, True),
    ("stock_financials", "updated_at", False, True),
    # recommendation.py
    ("stock_recommendations", "created_at", False, True),
    ("pipeline_run_logs", "started_at", False, False),
    ("pipeline_run_logs", "finished_at", True, False),
    ("pipeline_run_logs", "created_at", False, True),
]


def upgrade() -> None:
    conn = op.get_bind()
    # 1. Convert TIMESTAMP -> TIMESTAMPTZ (interpret existing values as KST)
    for table, col, nullable, _ in _TS_COLUMNS:
        # Skip columns that don't exist yet (added by later migrations or model changes)
        exists = conn.execute(
            sa.text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name = :tbl AND column_name = :col"
            ),
            {"tbl": table, "col": col},
        ).scalar()
        if not exists:
            continue
        op.execute(
            f'ALTER TABLE "{table}" '
            f'ALTER COLUMN "{col}" TYPE TIMESTAMPTZ '
            f"USING \"{col}\" AT TIME ZONE 'Asia/Seoul'"
        )

    # 2. Widen market_data.volume: INTEGER -> BIGINT
    op.alter_column(
        "market_data",
        "volume",
        type_=sa.BigInteger(),
        existing_type=sa.Integer(),
        existing_nullable=False,
    )


def downgrade() -> None:
    # Revert volume to INTEGER (may truncate!)
    op.alter_column(
        "market_data",
        "volume",
        type_=sa.Integer(),
        existing_type=sa.BigInteger(),
        existing_nullable=False,
    )

    # Revert TIMESTAMPTZ -> TIMESTAMP (strip timezone info)
    conn = op.get_bind()
    for table, col, nullable, _ in _TS_COLUMNS:
        exists = conn.execute(
            sa.text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name = :tbl AND column_name = :col"
            ),
            {"tbl": table, "col": col},
        ).scalar()
        if not exists:
            continue
        op.execute(
            f'ALTER TABLE "{table}" '
            f'ALTER COLUMN "{col}" TYPE TIMESTAMP WITHOUT TIME ZONE'
        )
