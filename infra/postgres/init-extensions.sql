-- PostgreSQL Extensions Initialization
-- This script enables all necessary PostgreSQL extensions for the trading platform

-- ============================================================================
-- PGVector Extension (for RAG/Embeddings)
-- ============================================================================
-- pgvector enables storing and querying vector embeddings for:
-- - News article similarity search
-- - Historical event matching
-- - Semantic search across financial documents
--
-- Installation (if not already installed):
--   Ubuntu/Debian:  apt-get install postgresql-15-pgvector
--   macOS:          brew install pgvector
--   Docker:         FROM ankane/pgvector:latest
--
-- Documentation: https://github.com/pgvector/pgvector
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS vector;

-- Verify installation
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_extension WHERE extname = 'vector'
    ) THEN
        RAISE NOTICE '✓ pgvector extension installed successfully';
    ELSE
        RAISE WARNING '✗ pgvector extension not available. Install it first.';
    END IF;
END $$;


-- ============================================================================
-- TimescaleDB Extension (for time-series data)
-- ============================================================================
-- TimescaleDB enables efficient storage and querying of time-series data:
-- - OHLCV candles
-- - Order book snapshots
-- - Real-time market data
--
-- Documentation: https://docs.timescale.com/
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;


-- ============================================================================
-- UUID Extension (for unique identifiers)
-- ============================================================================
-- uuid-ossp enables UUID generation functions:
-- - uuid_generate_v4() for random UUIDs
-- - uuid_generate_v5() for namespaced UUIDs
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";


-- ============================================================================
-- pg_stat_statements (for query performance monitoring)
-- ============================================================================
-- pg_stat_statements tracks execution statistics of SQL statements:
-- - Identify slow queries
-- - Monitor query performance over time
-- - Optimize database access patterns
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";


-- ============================================================================
-- pg_trgm (for fuzzy text search)
-- ============================================================================
-- pg_trgm enables trigram matching for:
-- - Fuzzy stock symbol search
-- - Company name autocomplete
-- - News article similarity
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pg_trgm";


-- ============================================================================
-- btree_gin (for composite indexes)
-- ============================================================================
-- btree_gin enables GIN indexes on scalar data types:
-- - Faster lookups on multi-column indexes
-- - Combine full-text search with other filters
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "btree_gin";


-- ============================================================================
-- Create sample vector table for news embeddings
-- ============================================================================

-- News embeddings table for RAG (Retrieval-Augmented Generation)
CREATE TABLE IF NOT EXISTS news_embeddings (
    id SERIAL PRIMARY KEY,
    uuid UUID DEFAULT uuid_generate_v4() UNIQUE NOT NULL,
    
    -- News article reference
    news_id INTEGER,  -- Foreign key to news_articles table
    symbol VARCHAR(20),  -- Stock symbol mentioned in news
    
    -- Embedding data
    embedding vector(1536),  -- OpenAI text-embedding-3-small dimension
    -- embedding vector(768),   -- Alternative: all-MiniLM-L6-v2 dimension
    -- embedding vector(384),   -- Alternative: paraphrase-MiniLM-L3-v2 dimension
    
    -- Metadata
    title TEXT,
    summary TEXT,
    published_at TIMESTAMP WITH TIME ZONE,
    
    -- Indexing
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Create index for vector similarity search (HNSW algorithm)
-- HNSW (Hierarchical Navigable Small World) is faster than IVFFlat for high recall
CREATE INDEX IF NOT EXISTS idx_news_embeddings_vector_hnsw 
ON news_embeddings USING hnsw (embedding vector_cosine_ops);

-- Alternative: IVFFlat index (faster inserts, slower queries)
-- CREATE INDEX idx_news_embeddings_vector_ivfflat 
-- ON news_embeddings USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- Index for filtering by symbol
CREATE INDEX IF NOT EXISTS idx_news_embeddings_symbol 
ON news_embeddings(symbol);

-- Index for filtering by published date
CREATE INDEX IF NOT EXISTS idx_news_embeddings_published_at 
ON news_embeddings(published_at DESC);

-- Composite index for symbol + date filtering
CREATE INDEX IF NOT EXISTS idx_news_embeddings_symbol_date 
ON news_embeddings(symbol, published_at DESC);


-- ============================================================================
-- Grant permissions
-- ============================================================================

GRANT ALL PRIVILEGES ON TABLE news_embeddings TO trading_user;
GRANT USAGE, SELECT ON SEQUENCE news_embeddings_id_seq TO trading_user;


-- ============================================================================
-- Success message
-- ============================================================================

DO $$
DECLARE
    extension_count INTEGER;
BEGIN
    SELECT COUNT(*) INTO extension_count
    FROM pg_extension 
    WHERE extname IN ('vector', 'timescaledb', 'uuid-ossp', 'pg_stat_statements', 'pg_trgm', 'btree_gin');
    
    RAISE NOTICE '✓ %/6 PostgreSQL extensions installed successfully', extension_count;
    
    IF extension_count < 6 THEN
        RAISE WARNING 'Some extensions are missing. Check installation.';
    END IF;
END $$;


-- ============================================================================
-- Example queries for vector similarity search
-- ============================================================================

-- Example 1: Find top 10 most similar news articles to a given embedding
/*
SELECT 
    news_id,
    symbol,
    title,
    published_at,
    1 - (embedding <=> '[0.1, 0.2, ..., 0.5]'::vector) AS similarity
FROM news_embeddings
ORDER BY embedding <=> '[0.1, 0.2, ..., 0.5]'::vector
LIMIT 10;
*/

-- Example 2: Find similar news for a specific stock within last 30 days
/*
SELECT 
    news_id,
    title,
    summary,
    published_at,
    1 - (embedding <=> :query_embedding::vector) AS similarity
FROM news_embeddings
WHERE 
    symbol = '005930'
    AND published_at >= NOW() - INTERVAL '30 days'
ORDER BY embedding <=> :query_embedding::vector
LIMIT 5;
*/

-- Example 3: Calculate average embedding for clustering
/*
SELECT 
    symbol,
    AVG(embedding) AS centroid
FROM news_embeddings
WHERE published_at >= NOW() - INTERVAL '7 days'
GROUP BY symbol;
*/

-- Example 4: Find outlier news (distant from cluster center)
/*
WITH cluster_centers AS (
    SELECT 
        symbol,
        AVG(embedding) AS centroid
    FROM news_embeddings
    GROUP BY symbol
)
SELECT 
    ne.news_id,
    ne.symbol,
    ne.title,
    ne.embedding <=> cc.centroid AS distance_from_center
FROM news_embeddings ne
JOIN cluster_centers cc ON ne.symbol = cc.symbol
WHERE ne.embedding <=> cc.centroid > 0.5  -- Outliers
ORDER BY distance_from_center DESC;
*/
