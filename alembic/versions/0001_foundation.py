"""Consolidated foundation schema

Core tables, indexes, triggers, and TimescaleDB hypertables.
Squashed from original migrations 0001-0002.

Revision ID: 0001
Revises: None
Create Date: 2026-02-19 16:40:00
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:

    # --- 0001_initial_schema.py ---
    # -- Independent tables (no FK) ---------------------------------------

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("uuid", sa.String(36), nullable=False, unique=True),
        sa.Column("username", sa.String(100), nullable=False, unique=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=True),
        sa.Column("phone", sa.String(20), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_superuser", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("scopes", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("last_login_at", sa.DateTime(), nullable=True),
        sa.Column("last_login", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=True, onupdate=sa.func.now()),
        sa.Column("settings", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_user_active", "users", ["is_active"])
    op.create_index("idx_user_email_active", "users", ["email", "is_active"])

    op.create_table(
        "stocks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("uuid", sa.String(36), nullable=False, unique=True),
        sa.Column("symbol", sa.String(20), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("stock_type", sa.String(20), nullable=False, server_default="COMMON"),
        sa.Column("market", sa.String(20), nullable=False, server_default="KOSPI"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="KRW"),
        sa.Column("current_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("open_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("high_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("low_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("close_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("previous_close", sa.Numeric(12, 2), nullable=True),
        sa.Column("volume", sa.BigInteger(), nullable=True),
        sa.Column("average_volume", sa.BigInteger(), nullable=True),
        sa.Column("market_cap", sa.Numeric(20, 2), nullable=True),
        sa.Column("shares_outstanding", sa.BigInteger(), nullable=True),
        sa.Column("lot_size", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("tick_size", sa.Numeric(12, 2), nullable=False, server_default="1.00"),
        sa.Column("is_tradable", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("market_status", sa.String(20), nullable=False, server_default="CLOSED"),
        sa.Column("is_halted", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("halt_reason", sa.Text(), nullable=True),
        sa.Column("last_trade_time", sa.DateTime(), nullable=True),
        sa.Column("last_updated", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_stock_market", "stocks", ["market"])
    op.create_index("idx_stock_tradable", "stocks", ["is_tradable"])
    op.create_index("idx_stock_status", "stocks", ["market_status"])

    op.create_table(
        "symbol_mappings",
        sa.Column("standard_code", sa.String(6), nullable=False),
        sa.Column("ticker_name", sa.String(50), nullable=False),
        sa.Column("isin_code", sa.String(12), nullable=True, unique=True),
        sa.Column("short_code", sa.String(20), nullable=True),
        sa.Column("exchange", sa.String(10), nullable=False, server_default="KRX"),
        sa.Column("market_type", sa.String(20), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=True, server_default="true"),
        sa.Column("listing_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delisting_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True, onupdate=sa.func.now()),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dart_corp_code", sa.String(8), nullable=True, comment="DART 8-digit corp code"),
        sa.PrimaryKeyConstraint("standard_code"),
    )
    op.create_index("idx_ticker_name", "symbol_mappings", ["ticker_name"])
    op.create_index("idx_isin_code", "symbol_mappings", ["isin_code"])
    op.create_index("idx_short_code", "symbol_mappings", ["short_code"])
    op.create_index("idx_exchange_market", "symbol_mappings", ["exchange", "market_type"])
    op.create_index("idx_is_active", "symbol_mappings", ["is_active"])
    op.create_index("idx_dart_corp_code", "symbol_mappings", ["dart_corp_code"])

    # -- accounts -> users -------------------------------------------------

    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("uuid", sa.String(36), nullable=False, unique=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("account_number", sa.String(50), nullable=False, unique=True),
        sa.Column("account_name", sa.String(100), nullable=True),
        sa.Column("account_type", sa.String(20), nullable=False, server_default="STOCK"),
        sa.Column("broker", sa.String(50), nullable=False, server_default="KIS"),
        sa.Column("initial_balance", sa.Numeric(20, 8), nullable=False, server_default="0"),
        sa.Column("cash_balance", sa.Numeric(20, 8), nullable=False, server_default="0"),
        sa.Column("available_cash", sa.Numeric(20, 8), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_real_account", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index("idx_account_active", "accounts", ["is_active"])
    op.create_index("idx_account_broker", "accounts", ["broker"])
    op.create_index("idx_account_user", "accounts", ["user_id"])

    # -- strategies -> accounts --------------------------------------------

    op.create_table(
        "strategies",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("uuid", sa.String(36), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("strategy_type", sa.String(30), nullable=False, server_default="CUSTOM"),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="DRAFT"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_paper_trading", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("parameters", sa.JSON(), nullable=True),
        sa.Column("entry_rules", sa.JSON(), nullable=True),
        sa.Column("exit_rules", sa.JSON(), nullable=True),
        sa.Column("risk_management", sa.JSON(), nullable=True),
        sa.Column("symbols", sa.JSON(), nullable=True),
        sa.Column("universe_filter", sa.JSON(), nullable=True),
        sa.Column("total_pnl", sa.Numeric(20, 2), nullable=True, server_default="0"),
        sa.Column("total_return_pct", sa.Numeric(10, 4), nullable=True, server_default="0"),
        sa.Column("win_rate", sa.Numeric(10, 4), nullable=True),
        sa.Column("sharpe_ratio", sa.Numeric(10, 4), nullable=True),
        sa.Column("max_drawdown", sa.Numeric(10, 4), nullable=True),
        sa.Column("total_trades", sa.Integer(), nullable=True, server_default="0"),
        sa.Column("winning_trades", sa.Integer(), nullable=True, server_default="0"),
        sa.Column("losing_trades", sa.Integer(), nullable=True, server_default="0"),
        sa.Column("last_run_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=True, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
    )
    op.create_index("idx_strategy_account", "strategies", ["account_id"])
    op.create_index("idx_strategy_status", "strategies", ["status"])
    op.create_index("idx_strategy_enabled", "strategies", ["is_enabled"])

    # -- orders -> accounts, strategies ------------------------------------

    op.create_table(
        "orders",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("uuid", sa.String(36), nullable=False, unique=True),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("order_type", sa.String(20), nullable=False),
        sa.Column("order_side", sa.String(10), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("filled_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("price", sa.Numeric(12, 2), nullable=True),
        sa.Column("stop_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("average_fill_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="CREATED"),
        sa.Column("external_order_id", sa.String(100), nullable=True),
        sa.Column("order_branch", sa.String(10), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("strategy_id", sa.Integer(), nullable=True),
        sa.Column("trade_rationale", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("submitted_at", sa.DateTime(), nullable=True),
        sa.Column("accepted_at", sa.DateTime(), nullable=True),
        sa.Column("filled_at", sa.DateTime(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("stop_loss", sa.Numeric(12, 2), nullable=True),
        sa.Column("take_profit", sa.Numeric(12, 2), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["strategy_id"], ["strategies.id"]),
    )
    op.create_index("idx_order_account_symbol", "orders", ["account_id", "symbol"])
    op.create_index("idx_order_status", "orders", ["status"])
    op.create_index("idx_order_created", "orders", ["created_at"])
    op.create_index("idx_order_external", "orders", ["external_order_id"])

    # -- order_fills -> orders ---------------------------------------------

    op.create_table(
        "order_fills",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("fill_quantity", sa.Integer(), nullable=False),
        sa.Column("fill_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("commission", sa.Numeric(12, 2), nullable=True, server_default="0"),
        sa.Column("external_fill_id", sa.String(100), nullable=True),
        sa.Column("filled_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
    )
    op.create_index("idx_fill_order", "order_fills", ["order_id"])
    op.create_index("idx_fill_time", "order_fills", ["filled_at"])

    # -- positions -> accounts ---------------------------------------------

    op.create_table(
        "positions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("uuid", sa.String(36), nullable=False, unique=True),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("average_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("current_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("last_updated", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("opened_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
        sa.Column("strategy_name", sa.String(100), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
    )
    op.create_index("idx_position_account_symbol", "positions", ["account_id", "symbol"])
    op.create_index("idx_position_open", "positions", ["closed_at"])

    # -- balance_history -> accounts, orders -------------------------------

    op.create_table(
        "balance_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("old_balance", sa.Numeric(20, 8), nullable=False),
        sa.Column("new_balance", sa.Numeric(20, 8), nullable=False),
        sa.Column("delta", sa.Numeric(20, 8), nullable=False),
        sa.Column("cash_balance", sa.Numeric(20, 8), nullable=False),
        sa.Column("available_cash", sa.Numeric(20, 8), nullable=False),
        sa.Column("equity", sa.Numeric(20, 8), nullable=True),
        sa.Column("reason", sa.String(255), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=True),
        sa.Column("timestamp", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"]),
    )
    op.create_index("idx_balance_account_time", "balance_history", ["account_id", "timestamp"])

    # -- corporate_actions -> stocks ---------------------------------------

    op.create_table(
        "corporate_actions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("uuid", sa.String(36), nullable=False, unique=True),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("action_type", sa.String(30), nullable=False),
        sa.Column("ex_date", sa.DateTime(), nullable=False),
        sa.Column("record_date", sa.DateTime(), nullable=True),
        sa.Column("payment_date", sa.DateTime(), nullable=True),
        sa.Column("split_ratio", sa.Numeric(10, 6), nullable=True),
        sa.Column("dividend_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("dividend_currency", sa.String(3), nullable=True, server_default="KRW"),
        sa.Column("stock_dividend_ratio", sa.Numeric(10, 6), nullable=True),
        sa.Column("rights_ratio", sa.Numeric(10, 6), nullable=True),
        sa.Column("subscription_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("bonus_ratio", sa.Numeric(10, 6), nullable=True),
        sa.Column("is_processed", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("adjustment_factor", sa.Numeric(12, 8), nullable=True),
        sa.Column("source", sa.String(100), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=True, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["symbol"], ["stocks.symbol"]),
    )
    op.create_index("idx_corpaction_symbol_exdate", "corporate_actions", ["symbol", "ex_date"])
    op.create_index("idx_corpaction_type_exdate", "corporate_actions", ["action_type", "ex_date"])
    op.create_index("idx_corpaction_processed", "corporate_actions", ["is_processed"])

    # -- stock_financials -------------------------------------------------

    op.create_table(
        "stock_financials",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("company_name", sa.String(255), nullable=True),
        sa.Column("fiscal_year", sa.Integer(), nullable=False),
        sa.Column("fiscal_quarter", sa.Integer(), nullable=True),
        sa.Column("report_date", sa.DateTime(), nullable=False),
        sa.Column("filing_date", sa.DateTime(), nullable=True),
        sa.Column("report_type", sa.String(20), nullable=False),
        sa.Column("currency", sa.String(3), nullable=True, server_default="KRW"),
        sa.Column("revenue", sa.Numeric(20, 2), nullable=True),
        sa.Column("operating_income", sa.Numeric(20, 2), nullable=True),
        sa.Column("net_income", sa.Numeric(20, 2), nullable=True),
        sa.Column("ebitda", sa.Numeric(20, 2), nullable=True),
        sa.Column("gross_profit", sa.Numeric(20, 2), nullable=True),
        sa.Column("eps", sa.Numeric(12, 4), nullable=True),
        sa.Column("eps_diluted", sa.Numeric(12, 4), nullable=True),
        sa.Column("shares_outstanding", sa.Numeric(20, 0), nullable=True),
        sa.Column("total_assets", sa.Numeric(20, 2), nullable=True),
        sa.Column("total_liabilities", sa.Numeric(20, 2), nullable=True),
        sa.Column("total_equity", sa.Numeric(20, 2), nullable=True),
        sa.Column("cash_and_equivalents", sa.Numeric(20, 2), nullable=True),
        sa.Column("total_debt", sa.Numeric(20, 2), nullable=True),
        sa.Column("operating_cash_flow", sa.Numeric(20, 2), nullable=True),
        sa.Column("investing_cash_flow", sa.Numeric(20, 2), nullable=True),
        sa.Column("financing_cash_flow", sa.Numeric(20, 2), nullable=True),
        sa.Column("free_cash_flow", sa.Numeric(20, 2), nullable=True),
        sa.Column("capital_expenditure", sa.Numeric(20, 2), nullable=True),
        sa.Column("roe", sa.Numeric(10, 4), nullable=True),
        sa.Column("roa", sa.Numeric(10, 4), nullable=True),
        sa.Column("debt_to_equity_ratio", sa.Numeric(10, 4), nullable=True),
        sa.Column("quick_ratio", sa.Numeric(10, 4), nullable=True),
        sa.Column("operating_margin", sa.Numeric(10, 4), nullable=True),
        sa.Column("net_profit_margin", sa.Numeric(10, 4), nullable=True),
        sa.Column("revenue_growth_yoy", sa.Numeric(10, 4), nullable=True),
        sa.Column("net_income_growth_yoy", sa.Numeric(10, 4), nullable=True),
        sa.Column("eps_growth_yoy", sa.Numeric(10, 4), nullable=True),
        sa.Column("source", sa.String(100), nullable=True),
        sa.Column("is_audited", sa.Boolean(), nullable=True, server_default="false"),
        sa.Column("is_consolidated", sa.Boolean(), nullable=True, server_default="true"),
        sa.Column("is_restated", sa.Boolean(), nullable=True, server_default="false"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("current_ratio", sa.Numeric(10, 4), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=True, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["symbol"], ["stocks.symbol"], ondelete="CASCADE"),
    )
    op.create_index("idx_financials_symbol_year", "stock_financials", ["symbol", "fiscal_year", "fiscal_quarter"])
    op.create_index("idx_financials_report_date", "stock_financials", ["symbol", "report_date"])
    op.create_index("idx_financials_report_type", "stock_financials", ["report_type", "fiscal_year"])

    # -- market_data ------------------------------------------------------

    op.create_table(
        "market_data",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("timestamp", sa.DateTime(), nullable=False),
        sa.Column("timeframe", sa.String(10), nullable=False),
        sa.Column("open", sa.Numeric(12, 2), nullable=False),
        sa.Column("high", sa.Numeric(12, 2), nullable=False),
        sa.Column("low", sa.Numeric(12, 2), nullable=False),
        sa.Column("close", sa.Numeric(12, 2), nullable=False),
        sa.Column("volume", sa.Integer(), nullable=False),
        sa.Column("vwap", sa.Numeric(12, 2), nullable=True),
        sa.Column("trades", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("symbol", "timeframe", "timestamp", name="uq_market_data_symbol_tf_ts"),
    )
    op.create_index("idx_market_data_symbol_timeframe_timestamp", "market_data", ["symbol", "timeframe", "timestamp"], unique=False)
    op.create_index("idx_market_data_timestamp", "market_data", ["timestamp"])

    # -- yield_curves -----------------------------------------------------

    op.create_table(
        "yield_curves",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("date", sa.DateTime(), nullable=False, unique=True),
        sa.Column("tenor_1m", sa.Numeric(10, 4), nullable=True),
        sa.Column("tenor_3m", sa.Numeric(10, 4), nullable=True),
        sa.Column("tenor_6m", sa.Numeric(10, 4), nullable=True),
        sa.Column("tenor_1y", sa.Numeric(10, 4), nullable=True),
        sa.Column("tenor_2y", sa.Numeric(10, 4), nullable=True),
        sa.Column("tenor_3y", sa.Numeric(10, 4), nullable=True),
        sa.Column("tenor_5y", sa.Numeric(10, 4), nullable=True),
        sa.Column("tenor_10y", sa.Numeric(10, 4), nullable=True),
        sa.Column("tenor_20y", sa.Numeric(10, 4), nullable=True),
        sa.Column("tenor_30y", sa.Numeric(10, 4), nullable=True),
        sa.Column("source", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_yield_curve_date", "yield_curves", ["date"], unique=True)

    # -- news_sentiment ---------------------------------------------------

    op.create_table(
        "news_sentiment",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("article_id", sa.String(255), nullable=True),
        sa.Column("article_title", sa.Text(), nullable=True),
        sa.Column("article_url", sa.String(500), nullable=True),
        sa.Column("published_at", sa.DateTime(), nullable=False),
        sa.Column("source", sa.String(100), nullable=True),
        sa.Column("sentiment_score", sa.Numeric(5, 4), nullable=True),
        sa.Column("sentiment_label", sa.String(20), nullable=True),
        sa.Column("confidence", sa.Numeric(5, 4), nullable=True),
        sa.Column("model_version", sa.String(50), nullable=True),
        sa.Column("language", sa.String(5), nullable=True, server_default="ko"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_news_sentiment_symbol_published", "news_sentiment", ["symbol", "published_at"])
    op.create_index("idx_news_sentiment_published", "news_sentiment", ["published_at"])

    # -- trade_explanations -> orders --------------------------------------

    op.create_table(
        "trade_explanations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False, unique=True),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("summary", sa.String(500), nullable=True),
        sa.Column("market_context", sa.JSON(), nullable=True),
        sa.Column("strategy_context", sa.JSON(), nullable=True),
        sa.Column("risk_context", sa.JSON(), nullable=True),
        sa.Column("llm_model", sa.String(100), nullable=True),
        sa.Column("llm_version", sa.String(50), nullable=True),
        sa.Column("prompt_version", sa.String(50), nullable=True),
        sa.Column("tokens_used", sa.Integer(), nullable=True),
        sa.Column("confidence_score", sa.Numeric(5, 4), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"]),
    )
    op.create_index("idx_trade_explanation_order", "trade_explanations", ["order_id"])

    # -- trading_journal --------------------------------------------------

    op.create_table(
        "trading_journal",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("entry_id", sa.String(64), nullable=False, unique=True),
        sa.Column("timestamp", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("side", sa.String(10), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("price", sa.Numeric(18, 4), nullable=False),
        sa.Column("strategy", sa.String(128), nullable=False),
        sa.Column("trigger_strategy_name", sa.String(128), nullable=True),
        sa.Column("trigger_condition", sa.Text(), nullable=True),
        sa.Column("trigger_indicator_values", sa.JSON(), nullable=True),
        sa.Column("trigger_timestamp", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"),
        sa.Column("executed_price", sa.Numeric(18, 4), nullable=True),
        sa.Column("commission", sa.Numeric(18, 4), nullable=True),
        sa.Column("tax", sa.Numeric(18, 4), nullable=True),
        sa.Column("realized_pnl", sa.Numeric(18, 4), nullable=True),
        sa.Column("pnl_percentage", sa.Numeric(18, 4), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("market_conditions", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=True, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_trading_journal_symbol_ts", "trading_journal", ["symbol", "timestamp"])
    op.create_index("ix_trading_journal_strategy_ts", "trading_journal", ["strategy", "timestamp"])

    # -- user_notes -------------------------------------------------------

    op.create_table(
        "user_notes",
        sa.Column("note_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=True),
        sa.Column("order_id", sa.String(50), nullable=True),
        sa.Column("trade_id", sa.String(50), nullable=True),
        sa.Column("note_type", sa.String(20), nullable=False, server_default="other"),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("tags", sa.String(500), nullable=True),
        sa.Column("is_pinned", sa.Boolean(), nullable=True, server_default="false"),
        sa.Column("is_archived", sa.Boolean(), nullable=True, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("note_id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index("idx_user_symbol", "user_notes", ["user_id", "symbol"])
    op.create_index("idx_user_created", "user_notes", ["user_id", "created_at"])
    op.create_index("idx_symbol_type", "user_notes", ["symbol", "note_type"])

    # -- watchlists -------------------------------------------------------

    op.create_table(
        "watchlists",
        sa.Column("watchlist_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("color", sa.String(7), nullable=True),
        sa.Column("icon", sa.String(50), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=True, server_default="0"),
        sa.Column("is_default", sa.Boolean(), nullable=True, server_default="false"),
        sa.Column("is_public", sa.Boolean(), nullable=True, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("watchlist_id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index("idx_user_watchlists", "watchlists", ["user_id", "sort_order"])

    # -- watchlist_items (association) -> watchlists -----------------------

    op.create_table(
        "watchlist_items",
        sa.Column("watchlist_id", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("sort_order", sa.Integer(), nullable=True, server_default="0"),
        sa.PrimaryKeyConstraint("watchlist_id", "symbol"),
        sa.ForeignKeyConstraint(["watchlist_id"], ["watchlists.watchlist_id"], ondelete="CASCADE"),
    )
    op.create_index("idx_watchlist_symbol", "watchlist_items", ["watchlist_id", "symbol"])


    # --- 0002_timescaledb_hypertables.py ---
    # ------------------------------------------------------------------
    # 0.  Ensure TimescaleDB extension is available
    # ------------------------------------------------------------------
    op.execute("CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;")

    # ------------------------------------------------------------------
    # 1.  Convert ``market_data`` to a hypertable
    #     (must drop the auto-increment PK first -- hypertables require
    #      the partitioning column to be part of any unique constraint)
    # ------------------------------------------------------------------
    # Drop existing PK that doesn't include the time column
    # PK name may be 'pk_market_data' (SQLAlchemy naming) or 'market_data_pkey' (Postgres default)
    op.execute("""
        DO $$
        DECLARE
            pk_name TEXT;
        BEGIN
            SELECT constraint_name INTO pk_name
            FROM information_schema.table_constraints
            WHERE table_name = 'market_data' AND constraint_type = 'PRIMARY KEY';
            IF pk_name IS NOT NULL THEN
                EXECUTE format('ALTER TABLE market_data DROP CONSTRAINT %I', pk_name);
            END IF;
        END $$;
    """)
    # Add a composite PK that includes the time dimension
    op.execute("""
        ALTER TABLE market_data
            ADD CONSTRAINT market_data_pkey
            PRIMARY KEY (id, timestamp);
    """)
    op.execute("""
        SELECT create_hypertable(
            'market_data',
            'timestamp',
            chunk_time_interval => INTERVAL '1 day',
            if_not_exists => TRUE,
            migrate_data => TRUE
        );
    """)

    # ------------------------------------------------------------------
    # 2.  Convert ``balance_history`` to a hypertable
    # ------------------------------------------------------------------
    op.execute("""
        DO $$
        DECLARE
            pk_name TEXT;
        BEGIN
            SELECT constraint_name INTO pk_name
            FROM information_schema.table_constraints
            WHERE table_name = 'balance_history' AND constraint_type = 'PRIMARY KEY';
            IF pk_name IS NOT NULL THEN
                EXECUTE format('ALTER TABLE balance_history DROP CONSTRAINT %I', pk_name);
            END IF;
        END $$;
    """)
    op.execute("""
        ALTER TABLE balance_history
            ADD CONSTRAINT balance_history_pkey
            PRIMARY KEY (id, timestamp);
    """)
    op.execute("""
        SELECT create_hypertable(
            'balance_history',
            'timestamp',
            chunk_time_interval => INTERVAL '7 days',
            if_not_exists => TRUE,
            migrate_data => TRUE
        );
    """)

    # ------------------------------------------------------------------
    # 3.  Continuous Aggregates -- market_data roll-ups
    # ------------------------------------------------------------------

    # 3a.  5-minute OHLCV
    op.execute("""
        CREATE MATERIALIZED VIEW IF NOT EXISTS market_data_5min
        WITH (timescaledb.continuous) AS
        SELECT
            time_bucket('5 minutes', timestamp) AS bucket,
            symbol,
            first(open,  timestamp) AS open,
            max(high)               AS high,
            min(low)                AS low,
            last(close, timestamp)  AS close,
            sum(volume)             AS volume,
            sum(trades)             AS trades
        FROM market_data
        GROUP BY bucket, symbol
        WITH NO DATA;
    """)

    # 3b.  1-hour OHLCV
    op.execute("""
        CREATE MATERIALIZED VIEW IF NOT EXISTS market_data_1hour
        WITH (timescaledb.continuous) AS
        SELECT
            time_bucket('1 hour', timestamp) AS bucket,
            symbol,
            first(open,  timestamp) AS open,
            max(high)               AS high,
            min(low)                AS low,
            last(close, timestamp)  AS close,
            sum(volume)             AS volume,
            sum(trades)             AS trades
        FROM market_data
        GROUP BY bucket, symbol
        WITH NO DATA;
    """)

    # 3c.  1-day OHLCV
    op.execute("""
        CREATE MATERIALIZED VIEW IF NOT EXISTS market_data_daily
        WITH (timescaledb.continuous) AS
        SELECT
            time_bucket('1 day', timestamp) AS bucket,
            symbol,
            first(open,  timestamp) AS open,
            max(high)               AS high,
            min(low)                AS low,
            last(close, timestamp)  AS close,
            sum(volume)             AS volume,
            sum(trades)             AS trades
        FROM market_data
        GROUP BY bucket, symbol
        WITH NO DATA;
    """)

    # ------------------------------------------------------------------
    # 4.  Refresh Policies -- auto-materialize new data
    # ------------------------------------------------------------------
    op.execute("""
        SELECT add_continuous_aggregate_policy('market_data_5min',
            start_offset  => INTERVAL '30 minutes',
            end_offset    => INTERVAL '5 minutes',
            schedule_interval => INTERVAL '5 minutes',
            if_not_exists => TRUE
        );
    """)
    op.execute("""
        SELECT add_continuous_aggregate_policy('market_data_1hour',
            start_offset  => INTERVAL '3 hours',
            end_offset    => INTERVAL '1 hour',
            schedule_interval => INTERVAL '1 hour',
            if_not_exists => TRUE
        );
    """)
    op.execute("""
        SELECT add_continuous_aggregate_policy('market_data_daily',
            start_offset  => INTERVAL '3 days',
            end_offset    => INTERVAL '1 day',
            schedule_interval => INTERVAL '1 day',
            if_not_exists => TRUE
        );
    """)

    # ------------------------------------------------------------------
    # 5.  Compression Policy -- compress market_data chunks older than 7 days
    # ------------------------------------------------------------------
    op.execute("""
        ALTER TABLE market_data SET (
            timescaledb.compress,
            timescaledb.compress_segmentby = 'symbol',
            timescaledb.compress_orderby = 'timestamp DESC'
        );
    """)
    op.execute("""
        SELECT add_compression_policy('market_data',
            compress_after => INTERVAL '7 days',
            if_not_exists => TRUE
        );
    """)

    # ------------------------------------------------------------------
    # 6.  Retention Policy -- drop raw tick data older than 90 days
    #     (aggregated views retain long-term summaries)
    # ------------------------------------------------------------------
    op.execute("""
        SELECT add_retention_policy('market_data',
            drop_after => INTERVAL '90 days',
            if_not_exists => TRUE
        );
    """)



def downgrade() -> None:

    # --- 0002_timescaledb_hypertables.py (reverse) ---
    # Remove policies (order matters)
    op.execute("SELECT remove_retention_policy('market_data', if_exists => TRUE);")
    op.execute("SELECT remove_compression_policy('market_data', if_exists => TRUE);")

    # Remove continuous aggregate policies
    op.execute("SELECT remove_continuous_aggregate_policy('market_data_daily', if_exists => TRUE);")
    op.execute("SELECT remove_continuous_aggregate_policy('market_data_1hour', if_exists => TRUE);")
    op.execute("SELECT remove_continuous_aggregate_policy('market_data_5min', if_exists => TRUE);")

    # Drop continuous aggregates
    op.execute("DROP MATERIALIZED VIEW IF EXISTS market_data_daily CASCADE;")
    op.execute("DROP MATERIALIZED VIEW IF EXISTS market_data_1hour CASCADE;")
    op.execute("DROP MATERIALIZED VIEW IF EXISTS market_data_5min CASCADE;")

    # Note: Converting back from hypertable is not straightforward.
    # TimescaleDB does not support reverting a hypertable to a plain table.
    # To fully revert, you would need to dump data, drop table, recreate, reimport.
    # This downgrade only removes policies and aggregates.
    # --- 0001_initial_schema.py (reverse) ---
    # Drop in reverse dependency order
    op.drop_table("watchlist_items")
    op.drop_table("watchlists")
    op.drop_table("user_notes")
    op.drop_table("trading_journal")
    op.drop_table("trade_explanations")
    op.drop_table("news_sentiment")
    op.drop_table("yield_curves")
    op.drop_table("market_data")
    op.drop_table("stock_financials")
    op.drop_table("corporate_actions")
    op.drop_table("balance_history")
    op.drop_table("positions")
    op.drop_table("order_fills")
    op.drop_table("orders")
    op.drop_table("strategies")
    op.drop_table("accounts")
    op.drop_table("symbol_mappings")
    op.drop_table("stocks")
    op.drop_table("users")