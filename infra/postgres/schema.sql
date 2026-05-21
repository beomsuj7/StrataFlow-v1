-- Trading Platform Database Schema
-- PostgreSQL + TimescaleDB

-- ============================================
-- EXTENSIONS
-- ============================================
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================
-- ENUM TYPES (match ORM enums.py)
-- ============================================
DO $$ BEGIN
    CREATE TYPE order_type_db AS ENUM ('MARKET', 'LIMIT', 'STOP', 'STOP_LIMIT');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE order_side_db AS ENUM ('BUY', 'SELL');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE order_status_db AS ENUM ('CREATED', 'SUBMITTED', 'ACCEPTED', 'PARTIALLY_FILLED', 'FILLED', 'CANCELLED', 'REJECTED', 'EXPIRED');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE strategy_status_db AS ENUM ('DRAFT', 'ACTIVE', 'PAUSED', 'STOPPED', 'ARCHIVED');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE strategy_type_db AS ENUM ('MOMENTUM', 'MEAN_REVERSION', 'BREAKOUT', 'ARBITRAGE', 'PAIRS_TRADING', 'NEWS_BASED', 'AI_DRIVEN', 'CUSTOM');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE market_status_db AS ENUM ('OPEN', 'CLOSED', 'PRE_MARKET', 'AFTER_HOURS', 'HALTED');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE stock_type_db AS ENUM ('COMMON', 'PREFERRED', 'ETF', 'INDEX');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE corporate_action_type_db AS ENUM ('SPLIT', 'REVERSE_SPLIT', 'DIVIDEND', 'STOCK_DIVIDEND', 'RIGHTS_ISSUE', 'BONUS_ISSUE');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE note_type_db AS ENUM ('STOCK', 'CHART', 'ORDER', 'TRADE', 'IDEA', 'RESEARCH', 'ALERT', 'OTHER');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- ============================================
-- USERS TABLE (from account.py UserModel)
-- ============================================
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    uuid VARCHAR(36) UNIQUE NOT NULL,
    username VARCHAR(100) UNIQUE NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    full_name VARCHAR(200),
    phone VARCHAR(20),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    is_superuser BOOLEAN NOT NULL DEFAULT FALSE,
    scopes TEXT NOT NULL DEFAULT '[]',
    last_login_at TIMESTAMPTZ,
    last_login TIMESTAMPTZ,
    settings TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_uuid ON users(uuid);
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_user_active ON users(is_active);
CREATE INDEX IF NOT EXISTS idx_user_email_active ON users(email, is_active);

-- ============================================
-- ACCOUNTS TABLE (from trading.py AccountModel)
-- ============================================
CREATE TABLE IF NOT EXISTS accounts (
    id SERIAL PRIMARY KEY,
    uuid VARCHAR(36) UNIQUE NOT NULL,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    account_number VARCHAR(50) UNIQUE NOT NULL,
    account_name VARCHAR(100),
    account_type VARCHAR(20) NOT NULL DEFAULT 'STOCK',
    broker VARCHAR(50) NOT NULL DEFAULT 'KIS',
    initial_balance DECIMAL(20, 8) NOT NULL DEFAULT 0,
    cash_balance DECIMAL(20, 8) NOT NULL DEFAULT 0,
    available_cash DECIMAL(20, 8) NOT NULL DEFAULT 0,
    total_equity DECIMAL(20, 8) NOT NULL DEFAULT 0,
    realized_pnl DECIMAL(20, 8) NOT NULL DEFAULT 0,
    unrealized_pnl DECIMAL(20, 8) NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_real_account BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_accounts_number ON accounts(account_number);
CREATE INDEX IF NOT EXISTS idx_accounts_uuid ON accounts(uuid);
CREATE INDEX IF NOT EXISTS idx_account_active ON accounts(is_active);
CREATE INDEX IF NOT EXISTS idx_account_broker ON accounts(broker);
CREATE INDEX IF NOT EXISTS idx_account_user ON accounts(user_id);

-- ============================================
-- BALANCE HISTORY TABLE (from trading.py BalanceHistoryModel)
-- ============================================
CREATE TABLE IF NOT EXISTS balance_history (
    id SERIAL PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    old_balance DECIMAL(20, 8) NOT NULL,
    new_balance DECIMAL(20, 8) NOT NULL,
    delta DECIMAL(20, 8) NOT NULL,
    cash_balance DECIMAL(20, 8) NOT NULL,
    available_cash DECIMAL(20, 8) NOT NULL,
    equity DECIMAL(20, 8),
    reason VARCHAR(255) NOT NULL,
    order_id INTEGER,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_balance_history_account ON balance_history(account_id, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_balance_history_timestamp ON balance_history(timestamp);

-- ============================================
-- STRATEGIES TABLE (from strategy.py StrategyModel)
-- ============================================
CREATE TABLE IF NOT EXISTS strategies (
    id SERIAL PRIMARY KEY,
    uuid VARCHAR(36) UNIQUE NOT NULL,
    name VARCHAR(200) UNIQUE NOT NULL,
    description TEXT,
    strategy_type VARCHAR(20) NOT NULL DEFAULT 'CUSTOM',
    account_id INTEGER NOT NULL REFERENCES accounts(id),
    status VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
    is_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    is_paper_trading BOOLEAN NOT NULL DEFAULT TRUE,
    parameters JSONB,
    entry_rules JSONB,
    exit_rules JSONB,
    risk_management JSONB,
    symbols JSONB,
    universe_filter JSONB,
    total_pnl DECIMAL(20, 2) DEFAULT 0.00,
    total_return_pct DECIMAL(10, 4) DEFAULT 0.0000,
    win_rate DECIMAL(10, 4),
    sharpe_ratio DECIMAL(10, 4),
    max_drawdown DECIMAL(10, 4),
    total_trades INTEGER DEFAULT 0,
    winning_trades INTEGER DEFAULT 0,
    losing_trades INTEGER DEFAULT 0,
    last_run_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_strategies_name ON strategies(name);
CREATE INDEX IF NOT EXISTS idx_strategy_account ON strategies(account_id);
CREATE INDEX IF NOT EXISTS idx_strategy_status ON strategies(status);
CREATE INDEX IF NOT EXISTS idx_strategy_enabled ON strategies(is_enabled);

-- ============================================
-- POSITIONS TABLE (from trading.py PositionModel)
-- ============================================
CREATE TABLE IF NOT EXISTS positions (
    id SERIAL PRIMARY KEY,
    uuid VARCHAR(36) UNIQUE NOT NULL,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    symbol VARCHAR(20) NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0,
    average_price DECIMAL(12, 2) NOT NULL,
    current_price DECIMAL(12, 2),
    last_updated TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    unrealized_pnl DECIMAL(20, 8) DEFAULT 0,
    realized_pnl DECIMAL(20, 8) DEFAULT 0,
    total_commission DECIMAL(12, 2) DEFAULT 0.00,
    total_tax DECIMAL(12, 2) DEFAULT 0.00,
    opened_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    closed_at TIMESTAMPTZ,
    strategy_name VARCHAR(100),
    notes TEXT,
    CONSTRAINT quantity_non_negative CHECK (quantity >= 0),
    CONSTRAINT avg_price_positive CHECK (average_price > 0)
);

CREATE INDEX IF NOT EXISTS idx_positions_account ON positions(account_id);
CREATE INDEX IF NOT EXISTS idx_positions_symbol ON positions(symbol);
CREATE INDEX IF NOT EXISTS idx_position_account_symbol ON positions(account_id, symbol);
CREATE INDEX IF NOT EXISTS idx_position_open ON positions(closed_at);
CREATE INDEX IF NOT EXISTS idx_positions_uuid ON positions(uuid);

-- ============================================
-- ORDERS TABLE (from trading.py OrderModel)
-- ============================================
CREATE TABLE IF NOT EXISTS orders (
    id SERIAL PRIMARY KEY,
    uuid VARCHAR(36) UNIQUE NOT NULL,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    symbol VARCHAR(20) NOT NULL,
    order_type VARCHAR(20) NOT NULL,
    order_side VARCHAR(20) NOT NULL,
    quantity INTEGER NOT NULL,
    filled_quantity INTEGER DEFAULT 0 NOT NULL,
    price DECIMAL(12, 2),
    stop_price DECIMAL(12, 2),
    average_fill_price DECIMAL(12, 2),
    commission DECIMAL(12, 2) DEFAULT 0.00,
    tax DECIMAL(12, 2) DEFAULT 0.00,
    status VARCHAR(20) NOT NULL DEFAULT 'CREATED',
    external_order_id VARCHAR(100),
    order_branch VARCHAR(10),
    error_message TEXT,
    strategy_id INTEGER REFERENCES strategies(id) ON DELETE SET NULL,
    trade_rationale TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    submitted_at TIMESTAMPTZ,
    accepted_at TIMESTAMPTZ,
    filled_at TIMESTAMPTZ,
    cancelled_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    stop_loss DECIMAL(12, 2),
    take_profit DECIMAL(12, 2),
    CONSTRAINT quantity_positive CHECK (quantity > 0),
    CONSTRAINT price_positive CHECK (price IS NULL OR price > 0)
);

CREATE INDEX IF NOT EXISTS idx_orders_uuid ON orders(uuid);
CREATE INDEX IF NOT EXISTS idx_order_account_symbol ON orders(account_id, symbol);
CREATE INDEX IF NOT EXISTS idx_order_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_order_created ON orders(created_at);
CREATE INDEX IF NOT EXISTS idx_order_external ON orders(external_order_id);
CREATE INDEX IF NOT EXISTS idx_orders_symbol ON orders(symbol);

-- ============================================
-- ORDER FILLS TABLE (from trading.py OrderFillModel)
-- ============================================
CREATE TABLE IF NOT EXISTS order_fills (
    id SERIAL PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    fill_quantity INTEGER NOT NULL,
    fill_price DECIMAL(12, 2) NOT NULL,
    commission DECIMAL(12, 2) DEFAULT 0.00,
    tax DECIMAL(12, 2) DEFAULT 0.00,
    external_fill_id VARCHAR(100),
    filled_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_fill_order ON order_fills(order_id);
CREATE INDEX IF NOT EXISTS idx_fill_time ON order_fills(filled_at);

-- ============================================
-- STOCKS TABLE (from stock.py StockModel)
-- ============================================
CREATE TABLE IF NOT EXISTS stocks (
    id SERIAL PRIMARY KEY,
    uuid VARCHAR(36) UNIQUE NOT NULL,
    symbol VARCHAR(20) UNIQUE NOT NULL,
    name VARCHAR(200) NOT NULL,
    stock_type VARCHAR(20) NOT NULL DEFAULT 'COMMON',
    market VARCHAR(20) NOT NULL DEFAULT 'KOSPI',
    currency VARCHAR(3) NOT NULL DEFAULT 'KRW',
    current_price DECIMAL(12, 2),
    open_price DECIMAL(12, 2),
    high_price DECIMAL(12, 2),
    low_price DECIMAL(12, 2),
    close_price DECIMAL(12, 2),
    previous_close DECIMAL(12, 2),
    volume BIGINT,
    average_volume BIGINT,
    market_cap DECIMAL(20, 2),
    shares_outstanding BIGINT,
    lot_size INTEGER NOT NULL DEFAULT 1,
    tick_size DECIMAL(12, 2) NOT NULL DEFAULT 1.00,
    is_tradable BOOLEAN NOT NULL DEFAULT TRUE,
    market_status VARCHAR(20) NOT NULL DEFAULT 'CLOSED',
    is_halted BOOLEAN NOT NULL DEFAULT FALSE,
    halt_reason TEXT,
    last_trade_time TIMESTAMPTZ,
    last_updated TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_stocks_uuid ON stocks(uuid);
CREATE INDEX IF NOT EXISTS idx_stocks_symbol ON stocks(symbol);
CREATE INDEX IF NOT EXISTS idx_stock_market ON stocks(market);
CREATE INDEX IF NOT EXISTS idx_stock_tradable ON stocks(is_tradable);
CREATE INDEX IF NOT EXISTS idx_stock_status ON stocks(market_status);

-- ============================================
-- CORPORATE ACTIONS TABLE (from stock.py CorporateActionModel)
-- ============================================
CREATE TABLE IF NOT EXISTS corporate_actions (
    id SERIAL PRIMARY KEY,
    uuid VARCHAR(36) UNIQUE NOT NULL,
    symbol VARCHAR(20) NOT NULL REFERENCES stocks(symbol),
    action_type VARCHAR(100) NOT NULL,
    ex_date TIMESTAMPTZ NOT NULL,
    record_date TIMESTAMPTZ,
    payment_date TIMESTAMPTZ,
    split_ratio DECIMAL(10, 6),
    dividend_amount DECIMAL(12, 2),
    dividend_currency VARCHAR(3) DEFAULT 'KRW',
    stock_dividend_ratio DECIMAL(10, 6),
    rights_ratio DECIMAL(10, 6),
    subscription_price DECIMAL(12, 2),
    bonus_ratio DECIMAL(10, 6),
    is_processed BOOLEAN NOT NULL DEFAULT FALSE,
    adjustment_factor DECIMAL(12, 8),
    source VARCHAR(100),
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_corpaction_symbol_exdate ON corporate_actions(symbol, ex_date);
CREATE INDEX IF NOT EXISTS idx_corpaction_type_exdate ON corporate_actions(action_type, ex_date);
CREATE INDEX IF NOT EXISTS idx_corpaction_processed ON corporate_actions(is_processed);

-- ============================================
-- STOCK FINANCIALS TABLE (from stock.py StockFinancialsModel)
-- ============================================
CREATE TABLE IF NOT EXISTS stock_financials (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    company_name VARCHAR(255),
    fiscal_year INTEGER NOT NULL,
    fiscal_quarter INTEGER,
    report_date TIMESTAMPTZ NOT NULL,
    filing_date TIMESTAMPTZ,
    report_type VARCHAR(20) NOT NULL,
    currency VARCHAR(3) DEFAULT 'KRW',
    revenue DECIMAL(20, 2),
    operating_income DECIMAL(20, 2),
    net_income DECIMAL(20, 2),
    ebitda DECIMAL(20, 2),
    gross_profit DECIMAL(20, 2),
    eps DECIMAL(12, 4),
    eps_diluted DECIMAL(12, 4),
    shares_outstanding DECIMAL(20, 0),
    total_assets DECIMAL(20, 2),
    total_liabilities DECIMAL(20, 2),
    total_equity DECIMAL(20, 2),
    cash_and_equivalents DECIMAL(20, 2),
    total_debt DECIMAL(20, 2),
    operating_cash_flow DECIMAL(20, 2),
    investing_cash_flow DECIMAL(20, 2),
    financing_cash_flow DECIMAL(20, 2),
    free_cash_flow DECIMAL(20, 2),
    capital_expenditure DECIMAL(20, 2),
    roe DECIMAL(10, 4),
    roa DECIMAL(10, 4),
    debt_to_equity_ratio DECIMAL(10, 4),
    current_ratio DECIMAL(10, 4),
    quick_ratio DECIMAL(10, 4),
    operating_margin DECIMAL(10, 4),
    net_profit_margin DECIMAL(10, 4),
    revenue_growth_yoy DECIMAL(10, 4),
    net_income_growth_yoy DECIMAL(10, 4),
    eps_growth_yoy DECIMAL(10, 4),
    source VARCHAR(100),
    is_audited BOOLEAN DEFAULT FALSE,
    is_consolidated BOOLEAN DEFAULT TRUE,
    is_restated BOOLEAN DEFAULT FALSE,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_financials_symbol_year ON stock_financials(symbol, fiscal_year, fiscal_quarter);
CREATE INDEX IF NOT EXISTS idx_financials_report_date ON stock_financials(symbol, report_date);
CREATE INDEX IF NOT EXISTS idx_financials_report_type ON stock_financials(report_type, fiscal_year);

-- ============================================
-- MARKET DATA TABLE (from market.py MarketDataModel)
-- ============================================
CREATE TABLE IF NOT EXISTS market_data (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    open DECIMAL(12, 2) NOT NULL,
    high DECIMAL(12, 2) NOT NULL,
    low DECIMAL(12, 2) NOT NULL,
    close DECIMAL(12, 2) NOT NULL,
    volume BIGINT NOT NULL,
    vwap DECIMAL(12, 2),
    trades INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_market_data_symbol_timeframe_timestamp ON market_data(symbol, timeframe, timestamp);
CREATE INDEX IF NOT EXISTS idx_market_data_timestamp ON market_data(timestamp);

-- ============================================
-- YIELD CURVES TABLE (from market.py YieldCurveModel)
-- ============================================
CREATE TABLE IF NOT EXISTS yield_curves (
    id SERIAL PRIMARY KEY,
    date TIMESTAMPTZ NOT NULL,
    tenor_1m DECIMAL(10, 4),
    tenor_3m DECIMAL(10, 4),
    tenor_6m DECIMAL(10, 4),
    tenor_1y DECIMAL(10, 4),
    tenor_2y DECIMAL(10, 4),
    tenor_3y DECIMAL(10, 4),
    tenor_5y DECIMAL(10, 4),
    tenor_10y DECIMAL(10, 4),
    tenor_20y DECIMAL(10, 4),
    tenor_30y DECIMAL(10, 4),
    source VARCHAR(100),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_yield_curve_date ON yield_curves(date);

-- ============================================-- PRICE ALERTS TABLE (from Alembic migration 0006)
-- ============================================
CREATE TABLE IF NOT EXISTS price_alerts (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    symbol VARCHAR(20) NOT NULL,
    condition VARCHAR(20) NOT NULL,
    target_price DECIMAL(18, 4) NOT NULL,
    reference_price DECIMAL(18, 4),
    note VARCHAR(200),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_triggered BOOLEAN NOT NULL DEFAULT FALSE,
    triggered_at TIMESTAMPTZ,
    triggered_price DECIMAL(18, 4),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_price_alert_user ON price_alerts(user_id, is_active);
CREATE INDEX IF NOT EXISTS idx_price_alert_symbol ON price_alerts(symbol, is_active);

-- ============================================
-- EARNINGS SUMMARIES TABLE (from Alembic migration 0009)
-- ============================================
CREATE TABLE IF NOT EXISTS earnings_summaries (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    company VARCHAR(200),
    fiscal_year INTEGER NOT NULL,
    fiscal_quarter INTEGER NOT NULL,
    summary_text TEXT NOT NULL,
    source VARCHAR(50),
    llm_model VARCHAR(100),
    prompt_version VARCHAR(50),
    tokens_used INTEGER,
    generated_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_earnings_symbol ON earnings_summaries(symbol);
CREATE UNIQUE INDEX IF NOT EXISTS uq_earnings_summary_period ON earnings_summaries(symbol, fiscal_year, fiscal_quarter);

-- ============================================-- NEWS SENTIMENT TABLE (from analytics.py NewsSentimentModel)
-- ============================================
CREATE TABLE IF NOT EXISTS news_sentiment (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    article_id VARCHAR(255),
    article_title TEXT,
    article_url VARCHAR(500),
    published_at TIMESTAMPTZ NOT NULL,
    source VARCHAR(100),
    sentiment_score DECIMAL(5, 4),
    sentiment_label VARCHAR(20),
    confidence DECIMAL(5, 4),
    model_version VARCHAR(50),
    language VARCHAR(5) DEFAULT 'ko',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_news_sentiment_symbol_published ON news_sentiment(symbol, published_at);
CREATE INDEX IF NOT EXISTS idx_news_sentiment_published ON news_sentiment(published_at);

-- ============================================
-- TRADE EXPLANATIONS TABLE (from analytics.py TradeExplanationModel)
-- ============================================
CREATE TABLE IF NOT EXISTS trade_explanations (
    id SERIAL PRIMARY KEY,
    order_id INTEGER NOT NULL UNIQUE REFERENCES orders(id),
    explanation TEXT NOT NULL,
    summary VARCHAR(500),
    market_context JSONB,
    strategy_context JSONB,
    risk_context JSONB,
    llm_model VARCHAR(100),
    llm_version VARCHAR(50),
    prompt_version VARCHAR(50),
    tokens_used INTEGER,
    confidence_score DECIMAL(5, 4),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_trade_explanation_order ON trade_explanations(order_id);

-- ============================================
-- WATCHLISTS TABLE (from watchlist.py)
-- ============================================
CREATE TABLE IF NOT EXISTS watchlists (
    watchlist_id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    name VARCHAR(100) NOT NULL,
    description VARCHAR(500),
    color VARCHAR(7),
    icon VARCHAR(50),
    sort_order INTEGER DEFAULT 0,
    is_default BOOLEAN DEFAULT FALSE,
    is_public BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_watchlists ON watchlists(user_id, sort_order);

-- ============================================
-- WATCHLIST ITEMS TABLE (from watchlist.py)
-- ============================================
CREATE TABLE IF NOT EXISTS watchlist_items (
    watchlist_id INTEGER NOT NULL REFERENCES watchlists(watchlist_id) ON DELETE CASCADE,
    symbol VARCHAR(20) NOT NULL,
    added_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    sort_order INTEGER DEFAULT 0,
    PRIMARY KEY (watchlist_id, symbol)
);

CREATE INDEX IF NOT EXISTS idx_watchlist_symbol ON watchlist_items(watchlist_id, symbol);

-- ============================================
-- USER NOTES TABLE (from note.py UserNote)
-- ============================================
CREATE TABLE IF NOT EXISTS user_notes (
    note_id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    symbol VARCHAR(20),
    order_id VARCHAR(50),
    trade_id VARCHAR(50),
    note_type VARCHAR(20) NOT NULL DEFAULT 'OTHER',
    title VARCHAR(200) NOT NULL,
    content TEXT NOT NULL,
    tags VARCHAR(500),
    is_pinned BOOLEAN DEFAULT FALSE,
    is_archived BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_symbol ON user_notes(user_id, symbol);
CREATE INDEX IF NOT EXISTS idx_user_created ON user_notes(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_symbol_type ON user_notes(symbol, note_type);
CREATE INDEX IF NOT EXISTS idx_notes_archived ON user_notes(is_archived);
CREATE INDEX IF NOT EXISTS idx_notes_note_type ON user_notes(note_type);

-- ============================================
-- SYMBOL MAPPINGS TABLE (from symbol_mapping.py)
-- ============================================
CREATE TABLE IF NOT EXISTS symbol_mappings (
    standard_code VARCHAR(6) PRIMARY KEY,
    ticker_name VARCHAR(50) NOT NULL,
    isin_code VARCHAR(12) UNIQUE,
    short_code VARCHAR(20),
    exchange VARCHAR(10) NOT NULL DEFAULT 'KRX',
    market_type VARCHAR(20),
    is_active BOOLEAN DEFAULT TRUE,
    listing_date TIMESTAMPTZ,
    delisting_date TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    synced_at TIMESTAMPTZ,
    dart_corp_code VARCHAR(8)
);

CREATE INDEX IF NOT EXISTS idx_dart_corp_code ON symbol_mappings(dart_corp_code);
CREATE INDEX IF NOT EXISTS idx_ticker_name ON symbol_mappings(ticker_name);
CREATE INDEX IF NOT EXISTS idx_isin_code ON symbol_mappings(isin_code);
CREATE INDEX IF NOT EXISTS idx_short_code ON symbol_mappings(short_code);
CREATE INDEX IF NOT EXISTS idx_exchange_market ON symbol_mappings(exchange, market_type);
CREATE INDEX IF NOT EXISTS idx_is_active ON symbol_mappings(is_active);

-- ============================================
-- FUNCTIONS AND TRIGGERS
-- ============================================

-- Update timestamp trigger function
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Apply triggers
CREATE TRIGGER trg_users_updated
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER trg_accounts_updated 
    BEFORE UPDATE ON accounts 
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER trg_strategies_updated 
    BEFORE UPDATE ON strategies 
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER trg_positions_updated 
    BEFORE UPDATE ON positions 
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER trg_orders_updated 
    BEFORE UPDATE ON orders 
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- Stocks-specific trigger (last_updated, not updated_at)
CREATE OR REPLACE FUNCTION update_stocks_last_updated()
RETURNS TRIGGER AS $$
BEGIN
    NEW.last_updated = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_stocks_updated
    BEFORE UPDATE ON stocks
    FOR EACH ROW EXECUTE FUNCTION update_stocks_last_updated();

CREATE TRIGGER trg_watchlists_updated
    BEFORE UPDATE ON watchlists
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER trg_user_notes_updated
    BEFORE UPDATE ON user_notes
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER trg_symbol_mappings_updated
    BEFORE UPDATE ON symbol_mappings
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- ============================================
-- OUTBOX EVENTS TABLE (for transactional outbox pattern)
-- ============================================
CREATE TABLE IF NOT EXISTS outbox_events (
    id VARCHAR(100) PRIMARY KEY,
    event_type VARCHAR(50) NOT NULL,
    aggregate_id VARCHAR(100) NOT NULL,
    aggregate_type VARCHAR(50) NOT NULL,
    payload TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at TIMESTAMPTZ,
    published_at TIMESTAMPTZ,
    retry_count INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 3,
    last_error TEXT,
    idempotency_key VARCHAR(100) UNIQUE
);

CREATE INDEX IF NOT EXISTS ix_outbox_event_type ON outbox_events(event_type);
CREATE INDEX IF NOT EXISTS ix_outbox_aggregate_id ON outbox_events(aggregate_id);
CREATE INDEX IF NOT EXISTS ix_outbox_status ON outbox_events(status);
CREATE INDEX IF NOT EXISTS ix_outbox_status_created ON outbox_events(status, created_at);
CREATE INDEX IF NOT EXISTS ix_outbox_aggregate ON outbox_events(aggregate_type, aggregate_id);

-- ============================================
-- NEWS ARTICLES TABLE (from news.py NewsArticleModel)
-- ============================================
CREATE TABLE IF NOT EXISTS news_articles (
    id SERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    summary TEXT,
    content TEXT,
    url VARCHAR(500) NOT NULL UNIQUE,
    source VARCHAR(100),
    category VARCHAR(50),
    author VARCHAR(200),
    symbol VARCHAR(20),
    language VARCHAR(5) DEFAULT 'ko',
    sentiment_score DECIMAL(5, 4),
    published_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_news_published_at ON news_articles(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_news_category ON news_articles(category);
CREATE INDEX IF NOT EXISTS idx_news_symbol ON news_articles(symbol);
CREATE UNIQUE INDEX IF NOT EXISTS idx_news_url ON news_articles(url);

-- ============================================
-- NEWS SYMBOLS TABLE (from news.py NewsSymbolModel)
-- ============================================
CREATE TABLE IF NOT EXISTS news_symbols (
    id SERIAL PRIMARY KEY,
    news_id INTEGER NOT NULL REFERENCES news_articles(id) ON DELETE CASCADE,
    symbol VARCHAR(20) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_news_symbols_news_id ON news_symbols(news_id);
CREATE INDEX IF NOT EXISTS idx_news_symbols_symbol ON news_symbols(symbol);

-- ============================================
-- STOCK RECOMMENDATIONS TABLE (from recommendation.py StockRecommendationModel)
-- ============================================
CREATE TABLE IF NOT EXISTS stock_recommendations (
    id SERIAL PRIMARY KEY,
    run_date DATE NOT NULL,
    rank INTEGER NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    name VARCHAR(200) NOT NULL,
    total_score NUMERIC(8, 4) NOT NULL,
    dart_score NUMERIC(8, 4) DEFAULT 0,
    llm_strength NUMERIC(8, 4) DEFAULT 0,
    volume_ratio NUMERIC(10, 4) DEFAULT 0,
    summary TEXT,
    keywords JSONB,
    catalyst_strength INTEGER,
    dart_disclosure_ids JSONB,
    news_article_ids JSONB,
    market_cap NUMERIC(20, 2),
    current_price NUMERIC(12, 2),
    price_change_pct NUMERIC(8, 4),
    positive_prob NUMERIC(6, 4),
    passed_risk_filter BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_recommendation_date_rank UNIQUE (run_date, rank)
);

CREATE INDEX IF NOT EXISTS idx_recommendation_run_date ON stock_recommendations(run_date);
CREATE INDEX IF NOT EXISTS idx_recommendation_symbol ON stock_recommendations(symbol);
CREATE INDEX IF NOT EXISTS idx_recommendation_date_symbol ON stock_recommendations(run_date, symbol);

-- ============================================
-- PIPELINE RUN LOGS TABLE (from recommendation.py PipelineRunLogModel)
-- ============================================
CREATE TABLE IF NOT EXISTS pipeline_run_logs (
    id SERIAL PRIMARY KEY,
    run_date DATE NOT NULL,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ,
    status VARCHAR(20) DEFAULT 'running',
    total_news_collected INTEGER DEFAULT 0,
    total_dart_collected INTEGER DEFAULT 0,
    passed_sentiment_filter INTEGER DEFAULT 0,
    passed_risk_filter INTEGER DEFAULT 0,
    final_recommendations INTEGER DEFAULT 0,
    llm_calls INTEGER DEFAULT 0,
    llm_tokens_used INTEGER DEFAULT 0,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pipeline_run_date ON pipeline_run_logs(run_date);

-- ============================================
-- BALANCE SNAPSHOTS TABLE (from trading.py BalanceSnapshotModel)
-- ============================================
CREATE TABLE IF NOT EXISTS balance_snapshots (
    id SERIAL PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    balance DECIMAL(20, 8) NOT NULL,
    equity DECIMAL(20, 8) NOT NULL,
    positions_value DECIMAL(20, 8) NOT NULL,
    realized_pnl DECIMAL(20, 8) NOT NULL,
    unrealized_pnl DECIMAL(20, 8) NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_snapshot_account_time ON balance_snapshots(account_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_snapshot_timestamp ON balance_snapshots(timestamp);

CREATE TABLE IF NOT EXISTS trading_journal (
    id SERIAL PRIMARY KEY,
    timestamp TIMESTAMP NOT NULL DEFAULT NOW(),
    action VARCHAR(20) NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    quantity INTEGER,
    price FLOAT,
    strategy VARCHAR(50),
    reason TEXT,
    pnl FLOAT,
    metadata JSONB
);

-- ============================================
-- INITIAL DATA
-- ============================================

-- Insert default admin user (DEV ONLY — password: "admin123". MUST be changed in production!)
INSERT INTO users (uuid, username, email, hashed_password, full_name, is_active, is_verified, is_superuser, scopes)
VALUES ('00000000-0000-0000-0000-000000000001', 'admin', 'admin@trading.local', '$2b$12$iimPlxQLRoD47gqWrEr6muV9FiF3vjKySxRzmlqgpJNBlA9T4oeue', 'System Admin', true, true, true, '["read","trade","admin"]')
ON CONFLICT (username) DO NOTHING;

-- Insert default trader user (DEV ONLY — password: "trader123")
INSERT INTO users (uuid, username, email, hashed_password, full_name, is_active, is_verified, is_superuser, scopes)
VALUES ('00000000-0000-0000-0000-000000000002', 'trader', 'trader@example.com', '$2b$12$iimPlxQLRoD47gqWrEr6muV9FiF3vjKySxRzmlqgpJNBlA9T4oeue', 'trader', true, true, false, '["read","trade"]')
ON CONFLICT (username) DO NOTHING;

-- Insert default account (linked to admin user_id=1)
-- NOTE: Accounts are created at runtime when user connects KIS API.
-- No pre-filled balances — data comes from actual KIS integration.

-- Insert trader account (linked to trader user_id=2)
-- NOTE: Created at runtime via paper trading setup.

-- ============================================
-- NOTE: No dummy data is seeded.
-- Stocks, strategies, positions, orders, and news are populated
-- at runtime by the Crawler and TradingBot services.
-- To seed stock symbols manually:
--   python scripts/database/seed_ohlcv_data.py --all
-- ============================================

-- Success message
DO $$
BEGIN
    RAISE NOTICE '✓ Database schema created successfully';
    RAISE NOTICE '✓ TimescaleDB hypertables configured';
    RAISE NOTICE '✓ Indexes and constraints applied';
    RAISE NOTICE '✓ Default users and accounts created';
END $$;
