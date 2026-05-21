/**
 * API Types - Direct 1:1 mapping to Backend schemas.py
 * 
 * This file provides type-safe TypeScript definitions that exactly match
 * the Pydantic models defined in backend/app/api/schemas.py
 * 
 * DO NOT modify this file manually - regenerate from backend schemas
 * whenever the API contract changes.
 */

// =====================================
// Enums (matching shared/core/config.py)
// =====================================

export enum OrderType {
  MARKET = 'MARKET',
  LIMIT = 'LIMIT',
  STOP = 'STOP',
  STOP_LIMIT = 'STOP_LIMIT',
}

export enum OrderSide {
  BUY = 'BUY',
  SELL = 'SELL',
}

// =====================================
// Order Schemas
// =====================================

export interface OrderCreateRequest {
  symbol: string; // 6-digit stock code
  side: OrderSide;
  quantity: number;
  price?: number | null; // Optional for market orders
  order_type: OrderType;
  strategy_id?: string | null;
  stop_price?: number | null; // Trigger price for STOP / STOP_LIMIT orders
  stop_loss?: number | null;
  take_profit?: number | null;
}

export interface OrderResponse {
  id: string;
  account_id: string;
  symbol: string;
  side: string;
  order_type: string;
  quantity: number;
  filled_quantity: number;
  price: number | null;
  average_fill_price: number | null;
  status: string;
  broker_order_id: string | null;
  rejection_reason: string | null;
  strategy_id: string | null;
  trade_rationale: string | null; // AI-generated trade explanation
  stop_loss: number | null;
  take_profit: number | null;
  fee: number | null;
  stock_name: string | null;
  created_at: string; // ISO datetime
  updated_at: string | null; // ISO datetime
}

export interface OrderCancelRequest {
  order_id: string;
  quantity?: number | null; // Optional - cancel partial or all
}

// =====================================
// Market Data Schemas
// =====================================

export interface CandleResponse {
  symbol: string;
  timestamp: string; // ISO datetime
  timeframe: string; // D, W, M
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface HistoricalDataRequest {
  symbol: string; // 6-digit stock code
  start_date?: string | null; // YYYYMMDD format
  end_date?: string | null; // YYYYMMDD format
  timeframe: string; // D, W, M
}

// =====================================
// Account Schemas
// =====================================

export interface AccountBalanceResponse {
  account_number: string;
  account_name: string;
  cash_balance: number;
  available_cash: number;
  initial_balance: number;
  is_active: boolean;
  updated_at: string;
  // Computed fields (may not be present from raw API)
  total_value?: number;
  positions_value?: number;
  total_pnl?: number;
  total_pnl_pct?: number;
  reserved_cash?: number;
  margin_usage_pct?: number;
  max_drawdown_pct?: number;
  position_count?: number;
}

// =====================================
// Position Schemas
// =====================================

export interface PositionResponse {
  id: string;
  account_id: string;
  account_number?: string;
  symbol: string;
  name: string;
  quantity: number;
  average_price: number;
  current_price: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number;
  realized_pnl: number;
  total_pnl: number;
  total_pnl_pct: number;
  market_value: number;
  cost_basis: number;
  status?: 'OPEN' | 'CLOSED';
  strategy_name?: string;
  created_at: string; // ISO datetime
  updated_at: string; // ISO datetime
}

// =====================================
// Strategy Schemas
// =====================================

export interface StrategyParameterSchema {
  name: string;
  label: string;
  type: 'number' | 'text' | 'select' | 'boolean';
  default: any;
  group: string;
  description?: string;
  min?: number;
  max?: number;
  step?: number;
  options?: Array<{ value: string; label: string }>;
}

export interface StrategySchemaResponse {
  type: string;
  label: string;
  description: string;
  parameters: StrategyParameterSchema[];
}

export interface StrategyConfig {
  id: string;
  name: string;
  type: string;
  description?: string;
  status: string; // active, paused, stopped, testing
  symbols: string[];
  parameters: Record<string, any>;
  riskLimits: Record<string, any>;
  createdAt: string;
  updatedAt: string;
}

export interface BacktestRequest {
  strategy_id: string;
  symbols: string[];
  start_date: string; // YYYYMMDD
  end_date: string; // YYYYMMDD
  initial_capital: number;
  parameters: Record<string, any>;
}

export interface BacktestResponse {
  backtest_id: string;
  strategy_id: string;
  status: 'pending' | 'running' | 'completed' | 'failed';
  progress: number; // 0-100
  started_at: string;
  completed_at: string | null;
  result: BacktestResult | null;
}

export interface BacktestResult {
  initial_capital: number;
  final_capital: number;
  start_date: string;
  end_date: string;
  total_return: number;
  total_return_pct: number;
  sharpe_ratio: number;
  max_drawdown: number;
  max_drawdown_pct: number;
  win_rate: number;
  profit_factor: number;
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  avg_win: number;
  avg_loss: number;
  largest_win: number;
  largest_loss: number;
  trades: BacktestTrade[];
  equity_curve: EquityPoint[];
}

export interface BacktestTrade {
  entry_date: string;
  exit_date: string;
  symbol: string;
  side: string;
  entry_price: number;
  exit_price: number;
  quantity: number;
  pnl: number;
  pnl_pct: number;
  duration_days: number;
}

export interface EquityPoint {
  date: string;
  equity: number;
  drawdown: number;
}

// =====================================
// Generic Response Schemas
// =====================================

export interface SuccessResponse<T = any> {
  success: boolean;
  message: string;
  data?: T | null;
}

export interface HealthCheckResponse {
  status: string; // "healthy", "degraded", "unhealthy"
  timestamp: string; // ISO datetime
  services: Record<string, string>; // service_name: status
}

// =====================================
// Search & Analytics Types
// =====================================

export interface SearchResult {
  symbol: string;
  name: string;
  market: string;
  type?: string;
  score: number; // Elasticsearch relevance score
}

export interface StockIndicators {
  symbol: string;
  timestamp: string;
  sma_5?: number;
  sma_20?: number;
  sma_60?: number;
  ema_12?: number;
  ema_26?: number;
  rsi?: number;
  macd?: number;
  macd_signal?: number;
  macd_hist?: number;
  bb_upper?: number;
  bb_middle?: number;
  bb_lower?: number;
  volume_sma?: number;
  atr?: number;
}

/** Financial statement data returned by GET /stocks/{symbol}/financials */
export interface StockFinancial {
  symbol: string;
  company_name?: string;
  fiscal_year: number;
  fiscal_quarter?: number;
  report_date?: string;
  filing_date?: string;
  report_type: 'QUARTERLY' | 'ANNUAL';
  currency: string;

  // Income Statement
  revenue?: number;
  operating_income?: number;
  net_income?: number;
  ebitda?: number;
  gross_profit?: number;
  eps?: number;
  eps_diluted?: number;
  shares_outstanding?: number;

  // Balance Sheet
  total_assets?: number;
  total_liabilities?: number;
  total_equity?: number;
  cash_and_equivalents?: number;
  total_debt?: number;

  // Cash Flow
  operating_cash_flow?: number;
  investing_cash_flow?: number;
  financing_cash_flow?: number;
  free_cash_flow?: number;
  capital_expenditure?: number;

  // Key Ratios
  roe?: number;
  roa?: number;
  debt_to_equity_ratio?: number;
  current_ratio?: number;
  quick_ratio?: number;
  operating_margin?: number;
  net_profit_margin?: number;

  // Growth
  revenue_growth_yoy?: number;
  net_income_growth_yoy?: number;
  eps_growth_yoy?: number;

  // Meta
  source?: string;
  is_audited?: boolean;
  is_consolidated?: boolean;
  is_restated?: boolean;
  notes?: string;
}

/** Scanner request body for POST /market/scanner */
export interface ScannerRequest {
  min_change_pct?: number;
  max_change_pct?: number;
  min_volume_surge?: number;
  trend?: 'up' | 'down';
}

/** Individual stock match from scanner */
export interface ScannerHit {
  symbol: string;
  price: number;
  change_5d_pct: number;
  sma_10: number;
  above_sma: boolean;
  data_points: number;
}

/** Scanner response from POST /market/scanner */
export interface ScannerResult {
  matches: ScannerHit[];
  total: number;
  filters_applied: ScannerRequest;
  timestamp: string;
  note?: string;
}

/** Individual economic calendar event from GET /market/calendar */
export interface CalendarEvent {
  date: string;
  time: string;
  event: string;
  category: 'monetary_policy' | 'economic_indicator';
  impact: 'critical' | 'high' | 'medium';
  previous: string;
  forecast: string;
  country: string;
  source: string;
}

/** Calendar response from GET /market/calendar */
export interface CalendarResult {
  events: CalendarEvent[];
  period: string;
  count: number;
  timestamp: string;
}

/** Daily investor flow record from GET /market/institutional-flow */
export interface InvestorFlowRecord {
  date: string;
  foreigners: number;
  institutions: number;
  individuals: number;
  net_buy: number;
}

/** Institutional flow response from GET /market/institutional-flow */
export interface InstitutionalFlowResult {
  symbol: string | null;
  flows: InvestorFlowRecord[];
  net_flow: number;
  period_days: number;
  timestamp: string;
  data_source: string;
}

/** Single stock entry in heatmap from GET /market/heatmap */
export interface HeatmapStockEntry {
  symbol: string;
  price: number | null;
  change_pct: number;
}

/** Sector entry in heatmap response */
export interface SectorHeatmapEntry {
  sector_name: string;
  stocks: HeatmapStockEntry[];
  avg_change_pct: number;
}

/** Market heatmap response from GET /market/heatmap */
export interface MarketHeatmapResult {
  sectors: SectorHeatmapEntry[];
  timestamp: string;
  market_status: string;
}

export interface MarketOverview {
  indices: MarketIndex[];
  topGainers: StockSummary[];
  topLosers: StockSummary[];
  mostActive: StockSummary[];
  sentiment: MarketSentiment;
  updatedAt: string;
}

export interface MarketIndex {
  name: string;
  code: string;
  value: number;
  change: number;
  changePercent: number;
  timestamp: string;
}

export interface StockSummary {
  symbol: string;
  name: string;
  price: number;
  change: number;
  changePercent: number;
  volume: number;
  marketCap?: number;
  stockType?: string;
  market?: string;
}

export interface MarketSentiment {
  overall: 'bullish' | 'bearish' | 'neutral';
  bullishPercent: number;
  bearishPercent: number;
  neutralPercent: number;
  fearGreedIndex?: number;
  vix?: number;
  updatedAt: string;
}

export interface SentimentSummaryResponse {
  symbol: string;
  period_days: number;
  total_news: number;
  avg_sentiment: number;
  sentiment_volatility: number;
  positive_count: number;
  negative_count: number;
  neutral_count: number;
  high_impact_count: number;
  sentiment_ratio: number;
}

// Sentiment Time-Series (TimescaleDB aggregated)
export interface SentimentTimeseriesBucket {
  bucket: string;
  avg_sentiment: number;
  sentiment_volatility: number;
  news_count: number;
  positive_count: number;
  negative_count: number;
  neutral_count: number;
}

export interface SentimentTimeseriesResponse {
  symbol: string;
  days: number;
  interval: string;
  buckets: SentimentTimeseriesBucket[];
  total_buckets: number;
}

// --- DLQ (Dead Letter Queue) ----------------------------------------

export interface DLQTaskItem {
  task_id: string;
  task_type: string;
  error_message: string;
  error_category: 'transient' | 'retriable' | 'permanent' | 'unknown';
  retry_count: number;
  max_retries: number;
  created_at: string;
  failed_at: string;
  status: 'pending' | 'abandoned';
}

export interface DLQStats {
  pending_count: number;
  abandoned_count: number;
  scheduled_count: number;
  total: number;
}

export interface DLQTaskListResponse {
  pending: DLQTaskItem[];
  abandoned: DLQTaskItem[];
  stats: DLQStats;
}

export interface DLQReplayResponse {
  success: boolean;
  replayed_count: number;
  total_requested: number;
  message: string;
}

// ---------- Earnings Summary ----------

export interface EarningsSummary {
  symbol: string;
  company: string | null;
  year: number;
  quarter: number;
  summary: string | null;
  highlights: string[] | null;
  outlook: string | null;
  source: string | null;
  generated_at: string | null;
  error: string | null;
}

export interface Disclosure {
  id: number;
  title: string;
  url: string | null;
  source: string | null;
  author: string | null;
  published_at: string | null;
}

export interface DisclosureListResponse {
  symbol: string;
  total: number;
  disclosures: Disclosure[];
}

export interface SymbolMappingItem {
  standard_code: string;
  ticker_name: string;
  isin_code: string | null;
  short_code: string | null;
  exchange: string;
  market_type: string | null;
  dart_corp_code: string | null;
  is_active: boolean;
}

export interface SymbolMappingListResponse {
  total: number;
  mappings: SymbolMappingItem[];
}

export interface JournalEntry {
  id: number;
  entry_id: string;
  timestamp: string;
  symbol: string;
  side: string;
  quantity: number;
  price: number;
  strategy: string;
  status: string;
  notes: string | null;
  realized_pnl: number | null;
  pnl_percentage: number | null;
  executed_price: number | null;
  commission: number | null;
  tax: number | null;
  trigger_condition: string | null;
  trigger_indicator_values: Record<string, number> | null;
  market_conditions: Record<string, unknown> | null;
}

export interface JournalListResponse {
  total: number;
  entries: JournalEntry[];
}

export interface JournalEntryCreate {
  symbol: string;
  side: 'BUY' | 'SELL';
  quantity: number;
  price: number;
  strategy: string;
  notes?: string;
  trigger_condition?: string;
  trigger_indicator_values?: Record<string, number>;
  market_conditions?: Record<string, unknown>;
}

export interface JournalEntryUpdate {
  notes?: string;
  realized_pnl?: number;
  pnl_percentage?: number;
  status?: string;
  executed_price?: number;
  commission?: number;
  tax?: number;
}

export interface EquityCurvePoint {
  date: string;
  cash_balance: number;
  equity: number;
  new_balance: number;
}

// =====================================
// Investment PnL Calendar Types
// =====================================

export interface TradeDetailItem {
  symbol: string;
  symbol_name: string;
  buy_date: string;
  sell_date: string | null;
  avg_buy_price: number;
  sell_price: number | null;
  current_price: number;
  quantity: number;
  realized_pnl: number;
  unrealized_pnl: number;
  commission: number;
  tax: number;
  return_pct: number;
  currency: string;
  exchange_rate: number;
  is_closed: boolean;
}

export interface DailyPnLCalendarItem {
  date: string;
  realized_pnl: number;
  unrealized_pnl: number;
  net_pnl: number;
  cumulative_pnl: number;
  cumulative_return_pct: number;
  trade_count: number;
  win_trades: number;
  loss_trades: number;
}

export interface MonthlySummaryItem {
  month: string;
  realized_pnl: number;
  unrealized_pnl: number;
  total_pnl: number;
  return_pct: number;
  trade_count: number;
  win_trades: number;
  loss_trades: number;
  best_stock: string;
  best_stock_name: string;
  best_stock_pnl: number;
  worst_stock: string;
  worst_stock_name: string;
  worst_stock_pnl: number;
}

export interface PortfolioPnLSummary {
  total_investment: number;
  total_evaluation: number;
  total_realized_pnl: number;
  total_unrealized_pnl: number;
  total_pnl: number;
  total_return_pct: number;
  total_commission: number;
  total_tax: number;
  position_count: number;
  holdings: TradeDetailItem[];
}

export interface InvestmentPnLCalendar {
  trade_details: TradeDetailItem[];
  daily_calendar: DailyPnLCalendarItem[];
  monthly_summary: MonthlySummaryItem[];
  portfolio_summary: PortfolioPnLSummary;
}

// =====================================
// Portfolio Summary Types
// =====================================

export interface PortfolioPosition {
  symbol: string;
  symbolName: string;
  quantity: number;
  avgPrice: number;
  currentPrice: number;
  profitLoss: number;
  profitLossPercent: number;
  unrealizedPL: number;
  realizedPL: number;
}

export interface PortfolioSummary {
  totalValue: number;
  totalCost: number;
  totalPL: number;
  totalPLPercent: number;
  dayPL: number;
  dayPLPercent: number;
  positions: PortfolioPosition[];
  timestamp: number;
}

// =====================================
// Corporate Actions Types
// =====================================

export type CorporateActionType = 'SPLIT' | 'REVERSE_SPLIT' | 'DIVIDEND' | 'STOCK_DIVIDEND' | 'RIGHTS_ISSUE' | 'BONUS_ISSUE';

export interface CorporateAction {
  id: number;
  symbol: string;
  action_type: CorporateActionType;
  ex_date: string | null;
  record_date: string | null;
  payment_date: string | null;
  split_ratio: number | null;
  dividend_amount: number | null;
  dividend_currency: string | null;
  stock_dividend_ratio: number | null;
  rights_ratio: number | null;
  subscription_price: number | null;
  bonus_ratio: number | null;
  adjustment_factor: number | null;
  is_processed: boolean;
  source: string | null;
  notes: string | null;
}

export interface CorporateActionsListResponse {
  symbol: string;
  total: number;
  actions: CorporateAction[];
}

// =====================================
// System & Monitoring Types
// =====================================

export interface SystemMetrics {
  cpu_usage: number;
  memory_usage: number;
  disk_usage: number;
  active_connections: number;
  uptime_seconds: number;
  timestamp: string;
}

export interface CrawlerLog {
  id: string;
  timestamp: string;
  level: 'DEBUG' | 'INFO' | 'WARNING' | 'ERROR' | 'CRITICAL';
  message: string;
  source: string;
  module?: string;
  line_number?: number;
  metadata?: Record<string, any>;
}

// =====================================
// Auth Schemas (NEW)
// =====================================

export interface LoginRequest {
  username: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface UserResponse {
  id: string;
  username: string;
  email?: string;
  full_name?: string;
  scopes: string[];
  created_at: string;
}

export interface RefreshTokenRequest {
  refresh_token: string;
}

// =====================================
// Market Data Extended (NEW)
// =====================================

export interface MarketStatusResponse {
  kospi_status: string;
  kosdaq_status: string;
  konex_status: string;
  is_trading_day: boolean;
  market_open_time: string;
  market_close_time: string;
  current_phase: string;
}

export interface VolatilityRequest {
  symbols: string[];
  period_days?: number;
}

export interface VolatilityResponse {
  symbol: string;
  volatility: number;
  annualized_volatility: number;
  period_days: number;
  timestamp: string;
}

/** Detailed single-symbol volatility (GET /market/volatility/{symbol}) */
export interface VolatilityDetail {
  symbol: string;
  historical_volatility: number;
  annualized_volatility: number;
  period_days: number;
  average_daily_return: number;
  return_std_dev: number;
  min_price: number;
  max_price: number;
  current_price: number;
  price_range_percent: number;
  volatility_interpretation: string;
  timestamp: string;
}

export interface YieldCurvePoint {
  maturity: string; // 1M, 3M, 6M, 1Y, 2Y, 3Y, 5Y, 10Y, 30Y
  yieldRate: number;
  changeFromPrevDay?: number;
}

export interface YieldCurveResponse {
  country: string;
  instrumentType: string;
  timestamp: string;
  curve: YieldCurvePoint[];
  spread_10y_2y?: number;
  isInverted: boolean;
}

export interface CorrelationMatrixResponse {
  symbols: string[];
  matrix: number[][];
  timestamp: string;
}

export interface MultiTimeframeRequest {
  symbol: string;
  timeframes: string[];
}

export interface MultiTimeframeResponse {
  symbol: string;
  data: {
    timeframe: string;
    indicators: StockIndicators;
  }[];
}

// =====================================
// Account Extended (NEW)
// =====================================

export interface AccountSyncRequest {
  account_number: string;
  force_sync?: boolean;
  sync_positions?: boolean;
}

export interface BalanceDifference {
  previous_cash: number;
  current_cash: number;
  difference: number;
  difference_pct: number;
}

export interface PositionSyncDetail {
  symbol: string;
  local_quantity: number;
  external_quantity: number;
  synced: boolean;
  updated: boolean;
}

export interface AccountSyncResponse {
  success: boolean;
  account_number: string;
  timestamp: string;
  balance_updated: boolean;
  balance_diff: BalanceDifference | null;
  positions_synced: number;
  positions_updated: number;
  position_details: PositionSyncDetail[];
  warnings: string[];
  errors: string[];
}

// =====================================
// Trading Extended (NEW)
// =====================================

export interface OrderValidationRequest {
  symbol: string;
  side: OrderSide;
  quantity: number;
  price?: number;
  order_type: OrderType;
}

export interface OrderValidationResponse {
  is_valid: boolean;
  errors: string[];
  warnings: string[];
  estimated_cost: number;
  estimated_fees: number;
  available_cash: number;
}

export interface RebalanceRequest {
  target_allocations: {
    symbol: string;
    target_weight: number;
  }[];
  account_number: string;
}

export interface RebalanceResponse {
  orders_to_execute: {
    symbol: string;
    action: 'BUY' | 'SELL';
    quantity: number;
    current_weight: number;
    target_weight: number;
  }[];
  total_estimated_cost: number;
  total_estimated_fees: number;
}

// =====================================
// Calculator (NEW)
// =====================================

export interface FeeCalculationRequest {
  symbol: string;
  quantity: number;
  price: number;
  side: 'BUY' | 'SELL';
}

export interface FeeCalculationResponse {
  commission: number;
  transaction_tax: number;
  agricultural_tax: number;
  exchange_fee: number;
  total_fees: number;
  total_cost: number;
  net_amount: number;
  effective_fee_rate?: number;
  order_side?: string;
  market_code?: string;
  instrument_type?: string;
}

export interface ProfitLossCalculationRequest {
  buy_price: number;
  buy_quantity: number;
  sell_price: number;
  sell_quantity: number;
  market_code?: string;
  instrument_type?: string;
}

export interface ProfitLossCalculationResponse {
  buy_amount: number;
  sell_amount: number;
  gross_profit: number;
  gross_profit_percent: number;
  buy_fees: number;
  sell_fees: number;
  total_fees: number;
  net_profit: number;
  net_profit_percent: number;
  income_tax_applicable: boolean;
  potential_income_tax: number;
}

export interface BalanceHistoryPoint {
  id: number;
  account_id: number;
  timestamp: string;
  cash_balance: number;
  available_cash: number;
  equity: number | null;
  old_balance: number;
  new_balance: number;
  delta: number;
  reason: string;
}

// =====================================
// Admin (NEW)
// =====================================

export interface AdminHealthResponse {
  status: string;
  database: {
    status: string;
    pool_size: number;
    active_connections: number;
  };
  redis: {
    status: string;
    used_memory: number;
    connected_clients: number;
  };
  uptime_seconds: number;
  timestamp: string;
}

export interface CacheFlushResponse {
  success: boolean;
  keys_deleted: number;
  message: string;
}

export interface ConfigUpdateRequest {
  key: string;
  value: string | boolean | number;
}

export interface ConfigUpdateResponse {
  success: boolean;
  key: string;
  old_value: string | boolean | number | null;
  new_value: string | boolean | number;
  message: string;
}

export interface SystemInfoResponse {
  service_name: string;
  version: string;
  environment: string;
  uptime_seconds: number;
  start_time: string;
}

// =====================================
// Circuit Breaker (NEW)
// =====================================

export interface CircuitBreakerStatusResponse {
  name: string;
  state: 'OPEN' | 'CLOSED' | 'HALF_OPEN';
  failure_count: number;
  success_count: number;
  last_failure_time: number | null;
  is_open: boolean;
  is_closed: boolean;
}

export interface CircuitBreakerResetResponse {
  name: string;
  previous_state: string;
  current_state: string;
  message: string;
}

// =====================================
// Crawler Service (NEW)
// =====================================

export interface NewsArticleResponse {
  id: number;
  title: string;
  content?: string | null;
  summary?: string | null;
  url: string;
  source: string;
  published_at: string;
  symbols: string[];
  sentiment?: string | null;
  sentiment_score?: number | null;
}

export interface NewsListResponse {
  articles: NewsArticleResponse[];
  total: number;
  page: number;
  page_size: number;
}

export interface TrendingNewsResponse {
  articles: NewsArticleResponse[];
  trending_symbols: string[];
  total: number;
}

// =====================================
// Strategy Extended (NEW)
// =====================================

export interface StrategyPerformanceResponse {
  strategyId: string;
  totalTrades: number;
  winRate: number;
  profitLoss: number;
  profitLossPercent: number;
  sharpeRatio: number;
  maxDrawdown: number;
  avgWin: number;
  avgLoss: number;
  updatedAt: string;
}

// =====================================
// Strategy Optimization (NEW)
// =====================================

export interface ParameterRange {
  min: number;
  max: number;
  step: number;
}

export interface OptimizeRequest {
  strategy_id: number;
  parameters: Record<string, ParameterRange>;
  metric: 'sharpe_ratio' | 'total_return' | 'win_rate';
  start_date?: string; // YYYY-MM-DD format
  end_date?: string; // YYYY-MM-DD format
  initial_capital?: number;
}

export interface OptimizationResultMetrics {
  sharpe_ratio: number;
  total_return: number;
  max_drawdown: number;
  win_rate: number;
  profit_factor: number;
  total_trades: number;
}

export interface OptimizationResult {
  parameters: Record<string, number>;
  metrics: OptimizationResultMetrics;
  equity_curve?: Array<{ date: string; value: number }>;
}

export interface OptimizeResponse {
  task_id: string;
  status: 'pending' | 'running' | 'completed' | 'failed';
  total_combinations: number;
  results?: OptimizationResult[];
  best_result?: OptimizationResult;
  message?: string;
}

export interface OptimizationTaskStatus {
  task_id: string;
  status: 'pending' | 'running' | 'completed' | 'failed';
  progress: number; // 0-100
  total_combinations: number;
  completed_combinations: number;
  started_at: string;
  completed_at?: string;
  results?: OptimizationResult[];
  best_result?: OptimizationResult;
  error?: string;
}

// =====================================
// Price Alerts
// =====================================

export type AlertCondition = 'ABOVE' | 'BELOW' | 'PERCENT_UP' | 'PERCENT_DOWN';

export interface PriceAlert {
  id: number;
  symbol: string;
  condition: AlertCondition;
  target_price: number;
  note?: string | null;
  is_active: boolean;
  is_triggered: boolean;
  triggered_at?: string | null;
  triggered_price?: number | null;
  created_at: string;
  updated_at?: string | null;
}

export interface CreateAlertRequest {
  symbol: string;
  condition: AlertCondition;
  target_price: number;
  note?: string;
}

export interface UpdateAlertRequest {
  target_price?: number;
  note?: string;
  is_active?: boolean;
}

export interface AlertListResponse {
  alerts: PriceAlert[];
  total: number;
}

export interface AlertSummaryResponse {
  total: number;
  active: number;
  triggered: number;
  inactive: number;
}


