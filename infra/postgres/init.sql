-- TimescaleDB Initialization Script
-- This script enables TimescaleDB extension and creates the initial schema

-- Enable TimescaleDB extension
CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;

-- Enable other useful extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";
-- pgvector: only create if the extension package is installed
-- (timescale/timescaledb image may not ship pgvector by default)
DO $$
BEGIN
    CREATE EXTENSION IF NOT EXISTS "vector";
EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'pgvector extension not available — skipping (install pgvector package to enable RAG embeddings)';
END $$;

-- Grant necessary permissions
GRANT ALL PRIVILEGES ON DATABASE trading_db TO trading_user;

-- Set timezone
SET timezone = 'UTC';

-- Note: timescaledb.max_background_workers is configured in postgresql.conf by timescaledb_tune.sh
-- Do not set it here as it requires server restart

-- Success message
DO $$
BEGIN
    RAISE NOTICE '✓ TimescaleDB initialized successfully';
END $$;
