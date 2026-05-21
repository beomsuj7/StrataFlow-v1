-- TimescaleDB Initialization Script
-- This script enables TimescaleDB extension and creates the initial schema

-- Enable TimescaleDB extension
CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;

-- Enable other useful extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";

-- Grant necessary permissions
GRANT ALL PRIVILEGES ON DATABASE trading_db TO trading_user;

-- Set timezone
SET timezone = 'UTC';

-- Note: timescaledb.max_background_workers is configured in postgresql.conf by timescaledb_tune.sh
-- Do not set it here as it requires server restart

-- Create schema for separation
CREATE SCHEMA IF NOT EXISTS trading;
GRANT ALL ON SCHEMA trading TO trading_user;

-- Success message
DO $$
BEGIN
    RAISE NOTICE '✓ TimescaleDB initialized successfully';
END $$;
