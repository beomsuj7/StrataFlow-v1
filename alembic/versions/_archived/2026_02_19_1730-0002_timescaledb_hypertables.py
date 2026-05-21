"""TimescaleDB: hypertables, continuous aggregates, compression & retention

Revision ID: 0002
Revises: 0001
Create Date: 2026-02-19 17:30:00.000000

Converts time-series tables to TimescaleDB hypertables and creates
multi-timeframe continuous aggregates for the ``market_data`` OHLCV table.

Prerequisites:
  - PostgreSQL 15+ with ``timescaledb`` extension enabled
  - Revision 0001 (initial schema) already applied
"""

from alembic import op


# revision identifiers, used by Alembic.
revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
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
