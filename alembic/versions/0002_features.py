"""Feature tables

News articles, outbox events, price alerts, earnings summaries,
paper trading, stock recommendations, and order indexes.
Squashed from original migrations 0003-0009.

Revision ID: 0002
Revises: 0001
Create Date: 2026-02-20 12:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:

    # --- 0003_news_articles_and_symbols.py ---
    # -- news_articles ----------------------------------------------------
    op.create_table(
        "news_articles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("source", sa.String(100), nullable=True),
        sa.Column("category", sa.String(50), nullable=True),
        sa.Column("author", sa.String(200), nullable=True),
        sa.Column("symbol", sa.String(20), nullable=True),
        sa.Column("language", sa.String(5), server_default="ko", nullable=True),
        sa.Column("sentiment_score", sa.Numeric(5, 4), nullable=True),
        sa.Column("positive_prob", sa.Numeric(6, 4), nullable=True),
        sa.Column("negative_prob", sa.Numeric(6, 4), nullable=True),
        sa.Column("neutral_prob", sa.Numeric(6, 4), nullable=True),
        sa.Column("published_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )
    # Individual column indexes
    op.create_index("idx_news_published_at", "news_articles", [sa.text("published_at DESC")])
    op.create_index("idx_news_category", "news_articles", ["category"])
    op.create_index("idx_news_symbol", "news_articles", ["symbol"])
    op.create_index(op.f("ix_news_articles_id"), "news_articles", ["id"])

    # Unique URL for deduplication
    op.create_index("idx_news_url", "news_articles", ["url"], unique=True)

    # Composite: category + time
    op.create_index("idx_news_category_time", "news_articles", ["category", sa.text("published_at DESC")])

    # Sentiment probability index
    op.create_index("idx_news_positive_prob", "news_articles", ["positive_prob"])

    # Full-text search (GIN index)
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_news_fulltext "
        "ON news_articles USING gin("
        "to_tsvector('english', title || ' ' || COALESCE(summary, '') || ' ' || COALESCE(content, ''))"
        ")"
    )

    # -- news_symbols -----------------------------------------------------
    op.create_table(
        "news_symbols",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("news_id", sa.Integer(), sa.ForeignKey("news_articles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_news_symbols_news_id", "news_symbols", ["news_id"])
    op.create_index("idx_news_symbols_symbol", "news_symbols", ["symbol"])
    op.create_index("idx_news_symbols_symbol_time", "news_symbols", ["symbol", "news_id"])
    op.create_index(op.f("ix_news_symbols_id"), "news_symbols", ["id"])

    # -- Materialized Views -----------------------------------------------
    op.execute("""
        CREATE MATERIALIZED VIEW IF NOT EXISTS trending_topics_24h AS
        SELECT
            category,
            COUNT(*) as count,
            MAX(published_at) as last_article_at
        FROM news_articles
        WHERE published_at >= NOW() - INTERVAL '24 hours'
        GROUP BY category
        ORDER BY count DESC
    """)
    op.execute("CREATE INDEX IF NOT EXISTS idx_trending_topics_count ON trending_topics_24h(count DESC)")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_trending_topics_unique ON trending_topics_24h(category)")

    op.execute("""
        CREATE MATERIALIZED VIEW IF NOT EXISTS symbol_news_count_72h AS
        SELECT
            ns.symbol,
            COUNT(DISTINCT n.id) as article_count,
            MAX(n.published_at) as latest_article_at
        FROM news_symbols ns
        JOIN news_articles n ON ns.news_id = n.id
        WHERE n.published_at >= NOW() - INTERVAL '72 hours'
        GROUP BY ns.symbol
        ORDER BY article_count DESC
    """)
    op.execute("CREATE INDEX IF NOT EXISTS idx_symbol_news_count ON symbol_news_count_72h(article_count DESC)")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_symbol_news_count_unique ON symbol_news_count_72h(symbol)")

    # -- Refresh function -------------------------------------------------
    op.execute("""
        CREATE OR REPLACE FUNCTION refresh_news_materialized_views()
        RETURNS void AS $$
        BEGIN
            REFRESH MATERIALIZED VIEW CONCURRENTLY trending_topics_24h;
            REFRESH MATERIALIZED VIEW CONCURRENTLY symbol_news_count_72h;
        END;
        $$ LANGUAGE plpgsql
    """)


    # --- 0004_outbox_events.py ---
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.String(100), nullable=False),
        sa.Column("event_type", sa.String(50), nullable=False),
        sa.Column("aggregate_id", sa.String(100), nullable=False),
        sa.Column("aggregate_type", sa.String(50), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("processed_at", sa.DateTime(), nullable=True),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(100), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_outbox_idempotency_key"),
    )
    op.create_index("ix_outbox_event_type", "outbox_events", ["event_type"])
    op.create_index("ix_outbox_aggregate_id", "outbox_events", ["aggregate_id"])
    op.create_index("ix_outbox_status", "outbox_events", ["status"])
    op.create_index("ix_outbox_status_created", "outbox_events", ["status", "created_at"])
    op.create_index("ix_outbox_aggregate", "outbox_events", ["aggregate_type", "aggregate_id"])


    # --- 0005_price_alerts.py ---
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


    # --- 0006_earnings_summaries.py ---
    op.create_table(
        "earnings_summaries",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("symbol", sa.String(20), nullable=False, index=True),
        sa.Column("company", sa.String(200), nullable=True),
        sa.Column("fiscal_year", sa.Integer(), nullable=False),
        sa.Column("fiscal_quarter", sa.Integer(), nullable=False),
        sa.Column("summary_text", sa.Text(), nullable=False),
        sa.Column("source", sa.String(50), nullable=True),
        sa.Column("llm_model", sa.String(100), nullable=True),
        sa.Column("prompt_version", sa.String(50), nullable=True),
        sa.Column("tokens_used", sa.Integer(), nullable=True),
        sa.Column("generated_at", sa.DateTime(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    op.create_index(
        "uq_earnings_summary_period",
        "earnings_summaries",
        ["symbol", "fiscal_year", "fiscal_quarter"],
        unique=True,
    )


    # --- 0007_paper_trading_tables.py ---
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


    # --- 0008_stock_recommendations.py ---
    # -- stock_recommendations --
    op.create_table(
        "stock_recommendations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        # Scoring
        sa.Column("total_score", sa.NUMERIC(8, 4), nullable=False),
        sa.Column("dart_score", sa.NUMERIC(8, 4), server_default="0"),
        sa.Column("llm_strength", sa.NUMERIC(8, 4), server_default="0"),
        sa.Column("volume_ratio", sa.NUMERIC(10, 4), server_default="0"),
        # LLM 분석 결과
        sa.Column("summary", sa.Text()),
        sa.Column("keywords", sa.JSON()),
        sa.Column("catalyst_strength", sa.Integer()),
        # 소스 참조
        sa.Column("dart_disclosure_ids", sa.JSON()),
        sa.Column("news_article_ids", sa.JSON()),
        # 종목 정보 (스냅샷)
        sa.Column("market_cap", sa.NUMERIC(20, 2)),
        sa.Column("current_price", sa.NUMERIC(12, 2)),
        sa.Column("price_change_pct", sa.NUMERIC(8, 4)),
        # 1차 필터 정보
        sa.Column("positive_prob", sa.NUMERIC(6, 4)),
        # 리스크
        sa.Column("passed_risk_filter", sa.Boolean(), server_default="true"),
        # 메타
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_stock_recommendations"),
        sa.UniqueConstraint("run_date", "rank", name="uq_recommendation_date_rank"),
    )
    op.create_index(
        "idx_recommendation_run_date",
        "stock_recommendations",
        ["run_date"],
    )
    op.create_index(
        "idx_recommendation_date_symbol",
        "stock_recommendations",
        ["run_date", "symbol"],
    )

    # -- pipeline_run_logs --
    op.create_table(
        "pipeline_run_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime()),
        sa.Column("status", sa.String(20), server_default="running"),
        # 통계
        sa.Column("total_news_collected", sa.Integer(), server_default="0"),
        sa.Column("total_dart_collected", sa.Integer(), server_default="0"),
        sa.Column("passed_sentiment_filter", sa.Integer(), server_default="0"),
        sa.Column("passed_risk_filter", sa.Integer(), server_default="0"),
        sa.Column("final_recommendations", sa.Integer(), server_default="0"),
        # LLM 사용량
        sa.Column("llm_calls", sa.Integer(), server_default="0"),
        sa.Column("llm_tokens_used", sa.Integer(), server_default="0"),
        # 에러
        sa.Column("error_message", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_pipeline_run_logs"),
    )
    op.create_index(
        "idx_pipeline_run_date",
        "pipeline_run_logs",
        ["run_date"],
    )


    # --- 0009_add_order_filled_at_index.py ---
    op.create_index("idx_order_filled_at", "orders", ["filled_at"])



def downgrade() -> None:

    # --- 0009_add_order_filled_at_index.py (reverse) ---
    op.drop_index("idx_order_filled_at", table_name="orders")
    # --- 0008_stock_recommendations.py (reverse) ---
    op.drop_table("pipeline_run_logs")
    op.drop_table("stock_recommendations")
    # --- 0007_paper_trading_tables.py (reverse) ---
    op.drop_table("paper_balance_snapshots")
    op.drop_table("paper_trades")
    op.drop_table("paper_positions")
    op.drop_table("paper_orders")
    op.drop_table("paper_accounts")
    # --- 0006_earnings_summaries.py (reverse) ---
    op.drop_index("uq_earnings_summary_period", table_name="earnings_summaries")
    op.drop_table("earnings_summaries")
    # --- 0005_price_alerts.py (reverse) ---
    op.drop_index("idx_price_alert_symbol", table_name="price_alerts")
    op.drop_index("idx_price_alert_user", table_name="price_alerts")
    op.drop_table("price_alerts")
    # --- 0004_outbox_events.py (reverse) ---
    op.drop_index("ix_outbox_aggregate", table_name="outbox_events")
    op.drop_index("ix_outbox_status_created", table_name="outbox_events")
    op.drop_index("ix_outbox_status", table_name="outbox_events")
    op.drop_index("ix_outbox_aggregate_id", table_name="outbox_events")
    op.drop_index("ix_outbox_event_type", table_name="outbox_events")
    op.drop_table("outbox_events")
    # --- 0003_news_articles_and_symbols.py (reverse) ---
    op.execute("DROP FUNCTION IF EXISTS refresh_news_materialized_views()")
    op.execute("DROP MATERIALIZED VIEW IF EXISTS symbol_news_count_72h CASCADE")
    op.execute("DROP MATERIALIZED VIEW IF EXISTS trending_topics_24h CASCADE")
    op.drop_table("news_symbols")
    op.drop_table("news_articles")