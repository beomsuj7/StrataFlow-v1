"""Schema refinements

Paper trading consolidation, column width changes, timezone-aware
timestamps, trading journal extensions, news sync tracking,
ensemble scoring columns, and positions trigger fix.
Squashed from original migrations 0010-0017.

Revision ID: 0003
Revises: 0002
Create Date: 2026-03-10 12:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

# (table_name, column_name, nullable, has_server_default)
# Used by the 0012_timezone_aware_timestamps section to convert
# TIMESTAMP WITHOUT TIME ZONE -> TIMESTAMP WITH TIME ZONE.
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

    # ------------------------------------------------------------------
    # Idempotent helpers – allow 0003 to succeed regardless of prior DB state
    # ------------------------------------------------------------------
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

    def _table_exists(table: str) -> bool:
        return bool(
            conn.execute(
                sa.text(
                    "SELECT 1 FROM information_schema.tables "
                    "WHERE table_schema = 'public' AND table_name = :tbl"
                ),
                {"tbl": table},
            ).scalar()
        )

    def _safe_add_column(table: str, col_name: str, col: sa.Column) -> None:
        """Add column only if it does not already exist."""
        if not _col_exists(table, col_name):
            op.add_column(table, col)

    # --- 0010_consolidate_paper_tables.py ---
    # ------------------------------------------------------------------
    # 1. Add new columns to existing tables
    # ------------------------------------------------------------------
    # accounts: total_equity, realized_pnl, unrealized_pnl
    _safe_add_column("accounts", "total_equity", sa.Column("total_equity", sa.NUMERIC(20, 8), server_default="0", nullable=False))
    _safe_add_column("accounts", "realized_pnl", sa.Column("realized_pnl", sa.NUMERIC(20, 8), server_default="0", nullable=False))
    _safe_add_column("accounts", "unrealized_pnl", sa.Column("unrealized_pnl", sa.NUMERIC(20, 8), server_default="0", nullable=False))

    # orders: commission, tax
    _safe_add_column("orders", "commission", sa.Column("commission", sa.NUMERIC(12, 2), server_default="0.00"))
    _safe_add_column("orders", "tax", sa.Column("tax", sa.NUMERIC(12, 2), server_default="0.00"))

    # order_fills: tax
    _safe_add_column("order_fills", "tax", sa.Column("tax", sa.NUMERIC(12, 2), server_default="0.00"))

    # positions: unrealized_pnl, realized_pnl, total_commission, total_tax
    _safe_add_column("positions", "unrealized_pnl", sa.Column("unrealized_pnl", sa.NUMERIC(20, 8), server_default="0"))
    _safe_add_column("positions", "realized_pnl", sa.Column("realized_pnl", sa.NUMERIC(20, 8), server_default="0"))
    _safe_add_column("positions", "total_commission", sa.Column("total_commission", sa.NUMERIC(12, 2), server_default="0.00"))
    _safe_add_column("positions", "total_tax", sa.Column("total_tax", sa.NUMERIC(12, 2), server_default="0.00"))

    # ------------------------------------------------------------------
    # 2. Create balance_snapshots table
    # ------------------------------------------------------------------
    if not _table_exists("balance_snapshots"):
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
    # 2b. Normalize ENUM columns to VARCHAR (defensive)
    #     Pre-existing databases (e.g. from schema.sql) may have
    #     order_type_db / order_side_db / order_status_db ENUM columns
    #     instead of VARCHAR.  The INSERT below needs VARCHAR columns.
    # ------------------------------------------------------------------
    op.execute("""
        DO $$ DECLARE col_type TEXT;
        BEGIN
            -- orders.order_type
            SELECT data_type INTO col_type FROM information_schema.columns
            WHERE table_name = 'orders' AND column_name = 'order_type';
            IF col_type = 'USER-DEFINED' THEN
                ALTER TABLE orders ALTER COLUMN order_type TYPE VARCHAR(20) USING order_type::text;
            END IF;

            -- orders.order_side
            SELECT data_type INTO col_type FROM information_schema.columns
            WHERE table_name = 'orders' AND column_name = 'order_side';
            IF col_type = 'USER-DEFINED' THEN
                ALTER TABLE orders ALTER COLUMN order_side TYPE VARCHAR(10) USING order_side::text;
            END IF;

            -- orders.status
            SELECT data_type INTO col_type FROM information_schema.columns
            WHERE table_name = 'orders' AND column_name = 'status';
            IF col_type = 'USER-DEFINED' THEN
                ALTER TABLE orders ALTER COLUMN status TYPE VARCHAR(20) USING status::text;
            END IF;

            -- strategies.status
            SELECT data_type INTO col_type FROM information_schema.columns
            WHERE table_name = 'strategies' AND column_name = 'status';
            IF col_type = 'USER-DEFINED' THEN
                ALTER TABLE strategies ALTER COLUMN status TYPE VARCHAR(20) USING status::text;
            END IF;

            -- strategies.strategy_type
            SELECT data_type INTO col_type FROM information_schema.columns
            WHERE table_name = 'strategies' AND column_name = 'strategy_type';
            IF col_type = 'USER-DEFINED' THEN
                ALTER TABLE strategies ALTER COLUMN strategy_type TYPE VARCHAR(20) USING strategy_type::text;
            END IF;

            -- stocks.market_status
            SELECT data_type INTO col_type FROM information_schema.columns
            WHERE table_name = 'stocks' AND column_name = 'market_status';
            IF col_type = 'USER-DEFINED' THEN
                ALTER TABLE stocks ALTER COLUMN market_status TYPE VARCHAR(20) USING market_status::text;
            END IF;

            -- stocks.stock_type
            SELECT data_type INTO col_type FROM information_schema.columns
            WHERE table_name = 'stocks' AND column_name = 'stock_type';
            IF col_type = 'USER-DEFINED' THEN
                ALTER TABLE stocks ALTER COLUMN stock_type TYPE VARCHAR(20) USING stock_type::text;
            END IF;
        END $$;
    """)

    # ------------------------------------------------------------------
    # 3. Migrate data from paper_* -> shared tables
    #    Guard: paper tables may not exist (FRESH run where 0001 never
    #    created them, or a previous 0003 already dropped them).
    # ------------------------------------------------------------------
    _has_paper_accounts = _table_exists("paper_accounts")

    # 3a. paper_accounts -> accounts
    if _has_paper_accounts:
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
    if _has_paper_accounts:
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
    if _has_paper_accounts:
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
    if _has_paper_accounts:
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
    if _has_paper_accounts:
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
    # 4. Drop paper_* tables (reverse FK order) -- skip if absent
    # ------------------------------------------------------------------
    for _ptbl in ["paper_balance_snapshots", "paper_trades", "paper_positions",
                  "paper_orders", "paper_accounts"]:
        if _table_exists(_ptbl):
            op.drop_table(_ptbl)


    # --- 0011_widen_news_url_column.py ---
    op.alter_column(
        "news_articles",
        "url",
        type_=sa.String(2048),
        existing_type=sa.String(500),
        existing_nullable=False,
    )


    # --- 0012_timezone_aware_timestamps.py ---

    # 0a. Ensure market_data is a hypertable.
    #     In the STAMP scenario (tables created by legacy schema.sql, 0001 stamped
    #     but never executed), market_data exists as a plain table.  Convert it now
    #     so that subsequent TimescaleDB operations succeed.
    _is_hypertable = conn.execute(
        sa.text(
            "SELECT 1 FROM timescaledb_information.hypertables "
            "WHERE hypertable_name = 'market_data'"
        )
    ).scalar()

    if not _is_hypertable:
        # Replicate the hypertable setup from 0001 (PK change + conversion)
        op.execute("""
            DO $$
            DECLARE pk_name TEXT;
            BEGIN
                SELECT constraint_name INTO pk_name
                FROM information_schema.table_constraints
                WHERE table_name = 'market_data' AND constraint_type = 'PRIMARY KEY';
                IF pk_name IS NOT NULL THEN
                    EXECUTE format('ALTER TABLE market_data DROP CONSTRAINT %I', pk_name);
                END IF;
            END $$;
        """)
        op.execute("""
            DO $$ BEGIN
                ALTER TABLE market_data
                    ADD CONSTRAINT market_data_pkey PRIMARY KEY (id, timestamp);
            EXCEPTION WHEN duplicate_object THEN NULL;
            END $$;
        """)
        op.execute("""
            SELECT create_hypertable(
                'market_data', 'timestamp',
                chunk_time_interval => INTERVAL '1 day',
                if_not_exists => TRUE,
                migrate_data => TRUE
            );
        """)

    # 0b. Same for balance_history
    _bh_is_hypertable = conn.execute(
        sa.text(
            "SELECT 1 FROM timescaledb_information.hypertables "
            "WHERE hypertable_name = 'balance_history'"
        )
    ).scalar()

    if not _bh_is_hypertable:
        op.execute("""
            DO $$
            DECLARE pk_name TEXT;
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
            DO $$ BEGIN
                ALTER TABLE balance_history
                    ADD CONSTRAINT balance_history_pkey PRIMARY KEY (id, timestamp);
            EXCEPTION WHEN duplicate_object THEN NULL;
            END $$;
        """)
        op.execute("""
            SELECT create_hypertable(
                'balance_history', 'timestamp',
                chunk_time_interval => INTERVAL '7 days',
                if_not_exists => TRUE,
                migrate_data => TRUE
            );
        """)

    # 0c. Drop ALL materialized views that depend on columns we are about
    #     to ALTER.  This includes TimescaleDB continuous aggregates on
    #     market_data AND regular materialized views on news_articles.
    _ALL_MATVIEWS = [
        # TimescaleDB continuous aggregates (market_data)
        "market_data_5min",
        "market_data_1hour",
        "market_data_daily",
        # Regular materialized views (news_articles)
        "trending_topics_24h",
        "symbol_news_count_72h",
    ]
    for view in _ALL_MATVIEWS:
        op.execute(f"DROP MATERIALIZED VIEW IF EXISTS {view} CASCADE;")

    # Drop the refresh helper function (depends on the views above)
    op.execute("DROP FUNCTION IF EXISTS refresh_news_materialized_views();")

    # Also remove any compression / retention / aggregate policies that
    # reference the hypertables so the ALTER succeeds cleanly.
    op.execute("""
        DO $$ BEGIN
            PERFORM remove_compression_policy('market_data', if_exists => true);
            PERFORM remove_retention_policy('market_data', if_exists => true);
        EXCEPTION WHEN OTHERS THEN NULL;
        END $$;
    """)

    # Decompress any compressed chunks before altering
    op.execute("""
        DO $$ DECLARE r RECORD; BEGIN
            FOR r IN
                SELECT format('%I.%I', chunk_schema, chunk_name) AS chunk
                FROM timescaledb_information.chunks
                WHERE hypertable_name = 'market_data'
                  AND is_compressed = true
            LOOP
                EXECUTE format('SELECT decompress_chunk(''%s'')', r.chunk);
            END LOOP;
        EXCEPTION WHEN OTHERS THEN NULL;
        END $$;
    """)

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
    #    (must happen BEFORE re-creating continuous aggregates that use volume)
    op.alter_column(
        "market_data",
        "volume",
        type_=sa.BigInteger(),
        existing_type=sa.Integer(),
        existing_nullable=False,
    )

    # 3. Re-create TimescaleDB continuous aggregates after type conversion
    for view_name, bucket_interval in [
        ("market_data_5min", "5 minutes"),
        ("market_data_1hour", "1 hour"),
        ("market_data_daily", "1 day"),
    ]:
        op.execute(f"""
            CREATE MATERIALIZED VIEW IF NOT EXISTS {view_name}
            WITH (timescaledb.continuous) AS
            SELECT
                time_bucket('{bucket_interval}', timestamp) AS bucket,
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

    # 3. Re-create news materialized views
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

    op.execute("""
        CREATE OR REPLACE FUNCTION refresh_news_materialized_views()
        RETURNS void AS $$
        BEGIN
            REFRESH MATERIALIZED VIEW CONCURRENTLY trending_topics_24h;
            REFRESH MATERIALIZED VIEW CONCURRENTLY symbol_news_count_72h;
        END;
        $$ LANGUAGE plpgsql
    """)

    # 4. Re-add TimescaleDB policies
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
    op.execute("""
        SELECT add_retention_policy('market_data',
            drop_after => INTERVAL '90 days',
            if_not_exists => TRUE
        );
    """)


    # --- 0013_extend_trading_journal.py ---
    # In FRESH runs, 0001 already creates trading_journal with the final
    # schema.  This section is only needed for the STAMP scenario where
    # the old schema.sql created trading_journal with legacy columns.
    # Guard: skip entirely if the table does not exist (0001 handles it).
    if _table_exists("trading_journal"):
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
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_trading_journal_entry_id "
            "ON trading_journal (entry_id)"
        )
        # Create composite indexes
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_trading_journal_symbol_ts "
            "ON trading_journal (symbol, timestamp)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_trading_journal_strategy_ts "
            "ON trading_journal (strategy, timestamp)"
        )


    # --- 0014_news_sync_tracking_columns.py ---
    _safe_add_column(
        "news_articles", "es_synced_at",
        sa.Column("es_synced_at", sa.DateTime(timezone=True), nullable=True),
    )
    _safe_add_column(
        "news_articles", "sentiment_updated_at",
        sa.Column("sentiment_updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_news_es_synced_at "
        "ON news_articles (es_synced_at)"
    )


    # --- 0015_add_ensemble_columns.py ---
    _safe_add_column(
        "stock_recommendations", "ensemble_total",
        sa.Column("ensemble_total", sa.Float(), nullable=True),
    )
    _safe_add_column(
        "stock_recommendations", "ensemble_action",
        sa.Column("ensemble_action", sa.String(length=20), nullable=True),
    )
    _safe_add_column(
        "stock_recommendations", "ensemble_confidence",
        sa.Column("ensemble_confidence", sa.Float(), nullable=True),
    )
    _safe_add_column(
        "stock_recommendations", "ensemble_risk_flags",
        sa.Column("ensemble_risk_flags", sa.Text(), nullable=True),
    )


    # --- 0016_add_ensemble_component_scores.py ---
    _safe_add_column(
        "stock_recommendations", "ensemble_ml_score",
        sa.Column("ensemble_ml_score", sa.Float(), nullable=True),
    )
    _safe_add_column(
        "stock_recommendations", "ensemble_ts_score",
        sa.Column("ensemble_ts_score", sa.Float(), nullable=True),
    )
    _safe_add_column(
        "stock_recommendations", "ensemble_anomaly_score",
        sa.Column("ensemble_anomaly_score", sa.Float(), nullable=True),
    )
    _safe_add_column(
        "stock_recommendations", "ensemble_tech_score",
        sa.Column("ensemble_tech_score", sa.Float(), nullable=True),
    )
    _safe_add_column(
        "stock_recommendations", "ensemble_sd_score",
        sa.Column("ensemble_sd_score", sa.Float(), nullable=True),
    )
    _safe_add_column(
        "stock_recommendations", "ensemble_sent_score",
        sa.Column("ensemble_sent_score", sa.Float(), nullable=True),
    )


    # --- 0017_fix_positions_trigger.py ---
    op.execute("""
        CREATE OR REPLACE FUNCTION update_positions_last_updated()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            NEW.last_updated = NOW();
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_positions_updated ON positions;")
    op.execute("""
        CREATE TRIGGER trg_positions_updated
            BEFORE UPDATE ON positions
            FOR EACH ROW EXECUTE FUNCTION update_positions_last_updated();
    """)

    # --- fix_stocks_trigger (stocks uses last_updated, not updated_at) ---
    op.execute("""
        CREATE OR REPLACE FUNCTION update_stocks_last_updated()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            NEW.last_updated = NOW();
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_stocks_updated ON stocks;")
    op.execute("""
        CREATE TRIGGER trg_stocks_updated
            BEFORE UPDATE ON stocks
            FOR EACH ROW EXECUTE FUNCTION update_stocks_last_updated();
    """)



def downgrade() -> None:

    # --- 0017_fix_positions_trigger.py (reverse) ---
    op.execute("DROP TRIGGER IF EXISTS trg_positions_updated ON positions;")
    op.execute("DROP FUNCTION IF EXISTS update_positions_last_updated();")
    op.execute("""
        CREATE TRIGGER trg_positions_updated
            BEFORE UPDATE ON positions
            FOR EACH ROW EXECUTE FUNCTION update_updated_at();
    """)
    # --- fix_stocks_trigger (reverse) ---
    op.execute("DROP TRIGGER IF EXISTS trg_stocks_updated ON stocks;")
    op.execute("DROP FUNCTION IF EXISTS update_stocks_last_updated();")
    op.execute("""
        CREATE TRIGGER trg_stocks_updated
            BEFORE UPDATE ON stocks
            FOR EACH ROW EXECUTE FUNCTION update_updated_at();
    """)
    # --- 0016_add_ensemble_component_scores.py (reverse) ---
    op.drop_column("stock_recommendations", "ensemble_sent_score")
    op.drop_column("stock_recommendations", "ensemble_sd_score")
    op.drop_column("stock_recommendations", "ensemble_tech_score")
    op.drop_column("stock_recommendations", "ensemble_anomaly_score")
    op.drop_column("stock_recommendations", "ensemble_ts_score")
    op.drop_column("stock_recommendations", "ensemble_ml_score")
    # --- 0015_add_ensemble_columns.py (reverse) ---
    op.drop_column("stock_recommendations", "ensemble_risk_flags")
    op.drop_column("stock_recommendations", "ensemble_confidence")
    op.drop_column("stock_recommendations", "ensemble_action")
    op.drop_column("stock_recommendations", "ensemble_total")
    # --- 0014_news_sync_tracking_columns.py (reverse) ---
    op.drop_index("idx_news_es_synced_at", table_name="news_articles")
    op.drop_column("news_articles", "sentiment_updated_at")
    op.drop_column("news_articles", "es_synced_at")
    # --- 0013_extend_trading_journal.py (reverse) ---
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
    # --- 0012_timezone_aware_timestamps.py (reverse) ---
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
    # --- 0011_widen_news_url_column.py (reverse) ---
    op.alter_column(
        "news_articles",
        "url",
        type_=sa.String(500),
        existing_type=sa.String(2048),
        existing_nullable=False,
    )
    # --- 0010_consolidate_paper_tables.py (reverse) ---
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