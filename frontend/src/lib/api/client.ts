/**
 * API Client - Type-safe API wrapper for all backend endpoints
 * 
 * Provides centralized API communication with automatic error handling,
 * request/response typing, retry logic, and automatic JWT token injection.
 */
import type {
  StockSummary,
  CandleResponse,
  StockIndicators,
  HistoricalDataRequest,
  AccountBalanceResponse,
  OrderResponse,
  OrderCreateRequest,
  PositionResponse,
  MarketOverview,
  StrategyConfig,
  BacktestRequest,
  BacktestResponse,
  BacktestResult,
  SuccessResponse,
  HealthCheckResponse,
  SearchResult,
  CrawlerLog,
  SystemMetrics,
  AccountSyncRequest,
  AccountSyncResponse,
  OrderValidationRequest,
  OrderValidationResponse,
  RebalanceRequest,
  RebalanceResponse,
  MarketStatusResponse,
  VolatilityRequest,
  VolatilityResponse,
  VolatilityDetail,
  YieldCurveResponse,
  CorrelationMatrixResponse,
  MultiTimeframeRequest,
  MultiTimeframeResponse,
  FeeCalculationRequest,
  FeeCalculationResponse,
  ProfitLossCalculationRequest,
  ProfitLossCalculationResponse,
  BalanceHistoryPoint,
  AdminHealthResponse,
  CacheFlushResponse,
  ConfigUpdateRequest,
  ConfigUpdateResponse,
  SystemInfoResponse,
  CircuitBreakerStatusResponse,
  CircuitBreakerResetResponse,
  StrategyPerformanceResponse,
  MarketIndex,
  MarketSentiment,
  OptimizeRequest,
  OptimizeResponse,
  OptimizationTaskStatus,
  PriceAlert,
  CreateAlertRequest,
  UpdateAlertRequest,
  AlertListResponse,
  AlertSummaryResponse,
  StockFinancial,
  ScannerRequest,
  ScannerResult,
  CalendarResult,
  InstitutionalFlowResult,
  MarketHeatmapResult,
  SentimentSummaryResponse,
  SentimentTimeseriesResponse,
  EquityCurvePoint,
  CorporateActionsListResponse,
  DLQTaskListResponse,
  DLQReplayResponse,
  EarningsSummary,
  DisclosureListResponse,
  SymbolMappingItem,
  SymbolMappingListResponse,
  JournalEntry,
  JournalListResponse,
  JournalEntryCreate,
  JournalEntryUpdate,
  PortfolioSummary,
  StrategySchemaResponse,
  InvestmentPnLCalendar,
} from '@/types/api-types';
import { tokenStorage } from './auth';
import { API_BASE_URL, WS_BASE_URL } from './config';

// =====================================
// HTTP Client with Error Handling
// =====================================

class ApiError extends Error {
  constructor(
    message: string,
    public status?: number,
    public code?: string
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

/**
 * Shared token refresh to prevent thundering herd on concurrent 401s
 */
let refreshPromise: Promise<boolean> | null = null;

async function refreshTokenOnce(): Promise<boolean> {
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    try {
      const refreshToken = tokenStorage.getRefreshToken();
      if (!refreshToken) return false;
      const res = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (res.ok) {
        const data = await res.json();
        tokenStorage.setAccessToken(data.access_token);
        if (data.refresh_token) {
          tokenStorage.setRefreshToken(data.refresh_token);
        }
        if (typeof document !== 'undefined') {
          document.cookie = `auth_session=1; path=/; max-age=${data.expires_in || 1800}; SameSite=Lax`;
        }
        return true;
      }
      return false;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

/**
 * Enhanced fetch wrapper with automatic JWT token injection
 * Adds Authorization header if token exists in storage
 */
async function fetchJson<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`;

  // Auto-inject JWT token if available
  const token = tokenStorage.getAccessToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const config: RequestInit = {
    ...options,
    headers,
    credentials: 'include',  // Send HttpOnly cookies; localStorage token is fallback only
  };

  try {
    const response = await fetch(url, config);

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));

      // Extract error message (backend sends { error_code, message, details } format)
      // Also support FastAPI's default { detail } format as fallback
      const errorMessage = errorData.message || errorData.detail || `HTTP ${response.status}`;
      const errorCode = errorData.error_code || errorData.code;

      // Handle 401 Unauthorized - attempt token refresh (shared promise prevents thundering herd)
      if (response.status === 401) {
        const refreshToken = tokenStorage.getRefreshToken();
        if (refreshToken && !endpoint.includes('/auth/refresh')) {
          const refreshed = await refreshTokenOnce();
          if (refreshed) {
            // Retry original request with new token
            const newToken = tokenStorage.getAccessToken();
            headers['Authorization'] = `Bearer ${newToken}`;
            const retryResponse = await fetch(url, { ...config, headers });
            if (retryResponse.ok) {
              if (retryResponse.status === 204 || retryResponse.headers.get('content-length') === '0') {
                return undefined as T;
              }
              return await retryResponse.json();
            }
            // Retry failed -- throw the retry error, not the original 401
            const retryError = await retryResponse.json().catch(() => ({}));
            throw new ApiError(
              retryError.message || retryError.detail || `HTTP ${retryResponse.status}`,
              retryResponse.status,
              retryError.error_code || retryError.code
            );
          } else {
            tokenStorage.clearTokens();
            if (typeof window !== 'undefined') {
              const AUTH_PATHS = ['/login', '/register', '/forgot-password', '/reset-password', '/verify-email'];
              const isOnAuthPage = AUTH_PATHS.some(p => window.location.pathname.startsWith(p));
              if (!isOnAuthPage) {
                window.location.href = '/login';
              }
            }
            throw new ApiError('Session expired', 401, 'AUTH_SESSION_EXPIRED');
          }
        } else {
          tokenStorage.clearTokens();
          if (typeof window !== 'undefined') {
            const AUTH_PATHS = ['/login', '/register', '/forgot-password', '/reset-password', '/verify-email'];
            const isOnAuthPage = AUTH_PATHS.some(p => window.location.pathname.startsWith(p));
            if (!isOnAuthPage) {
              window.location.href = '/login';
            }
          }
          throw new ApiError('Session expired', 401, 'AUTH_SESSION_EXPIRED');
        }
      }

      // Handle 403 Forbidden - insufficient permissions
      if (response.status === 403) {
        throw new ApiError(
          errorMessage || '권한이 부족합니다. 관리자에게 문의하세요.',
          403,
          errorCode || 'INSUFFICIENT_PERMISSIONS'
        );
      }

      throw new ApiError(errorMessage, response.status, errorCode);
    }

    // Handle 204 No Content and empty responses (e.g., DELETE endpoints)
    if (response.status === 204 || response.headers.get('content-length') === '0') {
      return undefined as T;
    }

    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError(
      error instanceof Error ? error.message : 'Network error',
      undefined,
      'NETWORK_ERROR'
    );
  }
}

/**
 * Fetch wrapper for binary/file download endpoints
 * Returns Blob instead of JSON, used for export/download APIs
 */
async function fetchBlob(
  endpoint: string,
  options: RequestInit = {}
): Promise<{ blob: Blob; filename: string }> {
  const url = `${API_BASE_URL}${endpoint}`;
  const token = tokenStorage.getAccessToken();
  const headers: Record<string, string> = { ...(options.headers as Record<string, string>) };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const response = await fetch(url, { ...options, headers, credentials: 'include' });
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new ApiError(
      errorData.detail || `Export failed: HTTP ${response.status}`,
      response.status,
      'EXPORT_ERROR'
    );
  }

  const blob = await response.blob();
  // Extract filename from Content-Disposition header
  const disposition = response.headers.get('Content-Disposition');
  const match = disposition?.match(/filename=(.+?)(?:;|$)/);
  const filename = match?.[1]?.replace(/"/g, '') || 'export_data';

  return { blob, filename };
}

// =====================================
// Stock API
// =====================================

export const stockApi = {
  /**
   * Get detailed quote for a specific stock
   */
  getQuote: (symbol: string): Promise<StockSummary & { open: number; high: number; low: number; close: number; previousClose: number; week52High: number; week52Low: number; avgVolume: number; timestamp: string }> => {
    return fetchJson(`/api/v1/stocks/${symbol}/quote`);
  },

  /**
   * Get technical indicators for a stock
   */
  getIndicators: (symbol: string): Promise<StockIndicators> => {
    return fetchJson(`/api/v1/stocks/${symbol}/indicators`);
  },

  /**
   * Search stocks by symbol or name
   */
  search: (query: string, limit: number = 10): Promise<SearchResult[]> => {
    return fetchJson(`/api/v1/stocks/search?query=${encodeURIComponent(query)}&limit=${limit}`);
  },

  /**
   * Get financial statements (quarterly/annual) for a stock
   */
  getFinancials: (symbol: string, reportType?: 'QUARTERLY' | 'ANNUAL', limit: number = 8): Promise<StockFinancial[]> => {
    const params = new URLSearchParams();
    if (reportType) params.set('report_type', reportType);
    params.set('limit', String(limit));
    return fetchJson(`/api/v1/stocks/${symbol}/financials?${params}`);
  },

  /**
   * Get corporate actions (dividends, splits, etc.) for a stock
   */
  getCorporateActions: (symbol: string, actionType?: string, limit: number = 50): Promise<CorporateActionsListResponse> => {
    const params = new URLSearchParams();
    if (actionType) params.set('action_type', actionType);
    params.set('limit', String(limit));
    return fetchJson(`/api/v1/stocks/${symbol}/corporate-actions?${params}`);
  },

  /**
   * Get earnings summary (AI or structured) for a stock in a given quarter
   */
  getEarningsSummary: (symbol: string, year: number, quarter: number): Promise<EarningsSummary> => {
    const params = new URLSearchParams();
    params.set('year', String(year));
    params.set('quarter', String(quarter));
    return fetchJson(`/api/v1/stocks/${symbol}/earnings-summary?${params}`);
  },

  /**
   * Get DART disclosures for a stock
   */
  getDisclosures: (symbol: string, limit: number = 50): Promise<DisclosureListResponse> => {
    return fetchJson(`/api/v1/stocks/${symbol}/disclosures?limit=${limit}`);
  },

  /**
   * Search symbol mappings by name, code, or ISIN
   */
  searchSymbolMappings: (query: string, limit: number = 20): Promise<SymbolMappingListResponse> => {
    const params = new URLSearchParams();
    params.set('q', query);
    params.set('limit', String(limit));
    return fetchJson(`/api/v1/stocks/mappings/search?${params}`);
  },

  /**
   * Get summary info for multiple stocks
   */
  getStockSummaries: (symbols: string[]): Promise<StockSummary[]> => {
    const params = symbols.map(s => `symbols=${s}`).join('&');
    return fetchJson(`/api/v1/stocks/summary?${params}`);
  },

  /**
   * Get historical price data (OHLCV) for a stock
   */
  getStockPrices: (symbol: string, limit: number = 100, timeframe: string = 'D'): Promise<CandleResponse[]> => {
    return fetchJson('/api/v1/market-data/historical', {
      method: 'POST',
      body: JSON.stringify({ symbol, timeframe, limit }),
    });
  },

  /**
   * Get historical data with custom date range
   */
  getHistoricalData: (request: HistoricalDataRequest): Promise<CandleResponse[]> => {
    return fetchJson('/api/v1/market-data/historical', {
      method: 'POST',
      body: JSON.stringify(request),
    });
  },
};

// =====================================
// Account API
// =====================================

export const accountApi = {
  /**
   * Sync account balance and positions with KIS API
   */
  sync: (request: AccountSyncRequest): Promise<AccountSyncResponse> => {
    return fetchJson('/api/v1/account/sync', {
      method: 'POST',
      body: JSON.stringify(request),
    });
  },

  /**
   * Get account balance (from local DB cache)
   */
  getBalance: (accountNumber: string): Promise<AccountBalanceResponse> => {
    return fetchJson(`/api/v1/account/${accountNumber}/balance`);
  },

  /**
   * Get account positions
   */
  getPositions: (accountNumber: string): Promise<PositionResponse[]> => {
    return fetchJson(`/api/v1/account/${accountNumber}/positions`);
  },
};

// =====================================
// News Search API (Elasticsearch / Nori NLP)
// =====================================

export const newsSearchApi = {
  /**
   * Search news articles via Elasticsearch (Nori NLP)
   */
  searchNews: (query: string, options?: { sentiment?: string; symbol?: string; limit?: number }): Promise<{
    total: number;
    results: Array<{
      article_id: string;
      title: string;
      summary?: string;
      source?: string;
      url?: string;
      published_at?: string;
      symbols: string[];
      sentiment?: string;
      sentiment_score?: number;
      highlight: Record<string, string[]>;
      score: number;
    }>;
    query: string;
    took_ms: number;
  }> => {
    const params = new URLSearchParams({ q: query });
    if (options?.sentiment) params.append('sentiment', options.sentiment);
    if (options?.symbol) params.append('symbol', options.symbol);
    if (options?.limit) params.append('size', String(options.limit));
    return fetchJson(`/api/v1/search/news?${params}`);
  },

  /**
   * Lightweight news search autocomplete suggestions
   */
  suggestNews: (query: string): Promise<{
    suggestions: string[];
    query: string;
  }> => {
    return fetchJson(`/api/v1/search/news/suggest?q=${encodeURIComponent(query)}`);
  },

  /**
   * Global search across all Elasticsearch indices (Cmd+K)
   */
  globalSearch: (query: string, options?: { docTypes?: string; size?: number }): Promise<{
    query: string;
    total: number;
    results: Array<{
      doc_type: string;
      id: string;
      title: string;
      snippet: string;
      symbol?: string;
      timestamp?: string;
      score: number;
      url?: string;
    }>;
    took_ms: number;
  }> => {
    const params = new URLSearchParams({ q: query });
    if (options?.docTypes) params.append('doc_types', options.docTypes);
    if (options?.size) params.append('size', String(options.size));
    return fetchJson(`/api/v1/search/global?${params}`);
  },

  /**
   * Search trading journal entries
   */
  searchJournal: (query: string, options?: { symbol?: string; side?: string; strategy?: string; days?: number; size?: number }): Promise<{
    query: string;
    total: number;
    results: Array<{
      entry_id: string;
      timestamp?: string;
      symbol: string;
      side: string;
      quantity: number;
      price: number;
      trigger_strategy_name?: string;
      trigger_condition?: string;
      status?: string;
      realized_pnl?: number;
      pnl_percentage?: number;
      notes?: string;
      highlight?: Record<string, string[]>;
    }>;
    took_ms: number;
  }> => {
    const params = new URLSearchParams();
    if (query) params.append('q', query);
    if (options?.symbol) params.append('symbol', options.symbol);
    if (options?.side) params.append('side', options.side);
    if (options?.strategy) params.append('strategy', options.strategy);
    if (options?.days) params.append('days', String(options.days));
    if (options?.size) params.append('size', String(options.size));
    return fetchJson(`/api/v1/search/journal?${params}`);
  },

  /**
   * Get sentiment trend over time
   */
  getSentimentTrend: (options?: { symbol?: string; days?: number; interval?: string }): Promise<{
    symbol?: string;
    interval: string;
    buckets: Array<{
      date: string;
      avg_positive: number;
      avg_negative: number;
      avg_neutral: number;
      article_count: number;
    }>;
    total_articles: number;
    took_ms: number;
  }> => {
    const params = new URLSearchParams();
    if (options?.symbol) params.append('symbol', options.symbol);
    if (options?.days) params.append('days', String(options.days));
    if (options?.interval) params.append('interval', options.interval);
    return fetchJson(`/api/v1/search/news/sentiment-trend?${params}`);
  },
};

// =====================================
// Trading API
// =====================================

export const tradingApi = {
  /**
   * Validate order before submission
   */
  validateOrder: (request: OrderValidationRequest): Promise<OrderValidationResponse> => {
    return fetchJson('/api/v1/trading/orders/validate', {
      method: 'POST',
      body: JSON.stringify(request),
    });
  },

  /**
   * Create a new order
   */
  createOrder: (order: OrderCreateRequest): Promise<OrderResponse> => {
    return fetchJson('/api/v1/trading/orders', {
      method: 'POST',
      body: JSON.stringify(order),
    });
  },

  /**
   * Cancel an order
   */
  cancelOrder: (orderId: string): Promise<SuccessResponse> => {
    return fetchJson(`/api/v1/trading/orders/${orderId}`, {
      method: 'DELETE',
    });
  },

  /**
   * Modify an existing order
   */
  modifyOrder: (orderId: string, updates: Record<string, unknown>): Promise<OrderResponse> => {
    return fetchJson(`/api/v1/trading/orders/${orderId}`, {
      method: 'PATCH',
      body: JSON.stringify(updates),
    });
  },

  /**
   * Get order list with filters
   */
  getOrders: (params?: {
    symbol?: string;
    status?: string;
    limit?: number;
  }): Promise<OrderResponse[]> => {
    const query = new URLSearchParams();
    if (params?.symbol) query.append('symbol', params.symbol);
    if (params?.status) query.append('status', params.status);
    if (params?.limit) query.append('limit', String(params.limit));

    const queryString = query.toString();
    return fetchJson(`/api/v1/trading/orders${queryString ? `?${queryString}` : ''}`);
  },

  /**
   * Calculate portfolio rebalancing orders
   */
  rebalance: (request: RebalanceRequest): Promise<RebalanceResponse> => {
    return fetchJson('/api/v1/trading/rebalance', {
      method: 'POST',
      body: JSON.stringify(request),
    });
  },

  // -- Trading Journal ------------------------------------------

  /**
   * List journal entries
   */
  getJournalEntries: (params?: {
    symbol?: string;
    strategy?: string;
    limit?: number;
  }): Promise<JournalListResponse> => {
    const query = new URLSearchParams();
    if (params?.symbol) query.set('symbol', params.symbol);
    if (params?.strategy) query.set('strategy', params.strategy);
    if (params?.limit) query.set('limit', String(params.limit));
    const qs = query.toString();
    return fetchJson(`/api/v1/trading/journal${qs ? `?${qs}` : ''}`);
  },

  /**
   * Create a journal entry
   */
  createJournalEntry: (entry: JournalEntryCreate): Promise<JournalEntry> => {
    return fetchJson('/api/v1/trading/journal', {
      method: 'POST',
      body: JSON.stringify(entry),
    });
  },

  /**
   * Delete a journal entry
   */
  deleteJournalEntry: (entryId: string): Promise<{ status: string; entry_id: string }> => {
    return fetchJson(`/api/v1/trading/journal/${entryId}`, {
      method: 'DELETE',
    });
  },

  /**
   * Update a journal entry (partial)
   */
  updateJournalEntry: (entryId: string, data: JournalEntryUpdate): Promise<JournalEntry> => {
    return fetchJson(`/api/v1/trading/journal/${entryId}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  },
};

// =====================================
// Market API
// =====================================

export const marketApi = {
  /**
   * Get market overview (indices, sentiment, etc.)
   */
  getOverview: (): Promise<MarketOverview> => {
    return fetchJson('/api/v1/market/overview');
  },

  /**
   * Get major market indices (KOSPI, KOSDAQ, KRX 100)
   */
  getIndices: (): Promise<MarketIndex[]> => {
    return fetchJson('/api/v1/market/indices');
  },

  /**
   * Get top gainers
   */
  getGainers: (limit: number = 10, period: '1d' | '1w' | '1m' = '1d'): Promise<StockSummary[]> => {
    return fetchJson(`/api/v1/market/gainers?limit=${limit}&period=${period}`);
  },

  /**
   * Get top losers
   */
  getLosers: (limit: number = 10, period: '1d' | '1w' | '1m' = '1d'): Promise<StockSummary[]> => {
    return fetchJson(`/api/v1/market/losers?limit=${limit}&period=${period}`);
  },

  /**
   * Get most active stocks by volume
   */
  getActive: (limit: number = 10, period: '1d' | '1w' | '1m' = '1d'): Promise<StockSummary[]> => {
    return fetchJson(`/api/v1/market/active?limit=${limit}&period=${period}`);
  },

  /**
   * Get market sentiment analysis
   */
  getSentiment: (): Promise<MarketSentiment> => {
    return fetchJson('/api/v1/market/sentiment');
  },

  /**
   * Get per-symbol sentiment summary (aggregated)
   */
  getSentimentSummary: (symbol: string, days: number = 7): Promise<SentimentSummaryResponse> => {
    return fetchJson(`/api/v1/market/sentiment/summary/${encodeURIComponent(symbol)}?days=${days}`);
  },

  /**
   * Get sentiment time-series data for charting (TimescaleDB aggregated)
   */
  getSentimentTimeseries: (
    symbol: string,
    days: number = 30,
    interval: string = '1 day',
  ): Promise<SentimentTimeseriesResponse> => {
    const params = new URLSearchParams({ days: String(days), interval });
    return fetchJson(`/api/v1/market/sentiment/timeseries/${encodeURIComponent(symbol)}?${params}`);
  },

  /**
   * Get recent sentiment analysis records for a symbol
   */
  getSentimentRecent: (symbol: string, limit: number = 20): Promise<{
    records: Array<{
      id: string;
      symbol: string;
      sentiment: string;
      score: number;
      source: string;
      created_at: string;
    }>;
    total: number;
  }> => {
    return fetchJson(`/api/v1/market/sentiment/recent/${encodeURIComponent(symbol)}?limit=${limit}`);
  },

  /**
   * Get market status (open/closed, trading hours)
   */
  getStatus: (): Promise<MarketStatusResponse> => {
    return fetchJson('/api/v1/market/status');
  },

  /**
   * Calculate volatility for symbols
   */
  calculateVolatility: (request: VolatilityRequest): Promise<VolatilityResponse[]> => {
    return fetchJson('/api/v1/market/volatility', {
      method: 'POST',
      body: JSON.stringify(request),
    });
  },

  /**
   * Get single-symbol volatility detail
   */
  getVolatility: (symbol: string, periodDays = 30): Promise<VolatilityDetail> => {
    return fetchJson(`/api/v1/market/volatility/${symbol}?period_days=${periodDays}`);
  },

  /**
   * Get volatility percentile ranking for a symbol
   */
  getVolatilityPercentile: (symbol: string, periodDays = 30): Promise<{
    symbol: string;
    percentile: number;
    current_volatility: number;
    period_days: number;
  }> => {
    return fetchJson(`/api/v1/market/volatility/${symbol}/percentile?period_days=${periodDays}`);
  },

  /**
   * Compare volatility across multiple symbols
   */
  compareVolatility: (symbols: string[], periodDays = 30): Promise<{
    results: Array<{
      symbol: string;
      volatility: number;
      percentile: number;
    }>;
    period_days: number;
  }> => {
    return fetchJson('/api/v1/market/volatility/compare', {
      method: 'POST',
      body: JSON.stringify({ symbols, period_days: periodDays }),
    });
  },

  /**
   * Get sector performance data
   */
  getSectors: (): Promise<{
    sectors: Array<{
      name: string;
      performance_1d: number;
      performance_1w: number;
      performance_1m: number;
      market_cap: number;
      top_stocks: string[];
    }>;
    timestamp: string;
  }> => {
    return fetchJson('/api/v1/market/sectors/performance');
  },

  /**
   * Get sector rotation analysis
   */
  getSectorRotation: (): Promise<{
    rotations: Array<{
      sector: string;
      momentum: number;
      relative_strength: number;
      phase: string;
    }>;
  }> => {
    return fetchJson('/api/v1/market/sectors/rotation');
  },

  /**
   * Get yield curve data
   */
  getYieldCurve: (): Promise<YieldCurveResponse> => {
    return fetchJson('/api/v1/market/yield-curve');
  },

  /**
   * Get historical 10Y-2Y spread for inversion tracking
   */
  getHistoricalSpread: (days = 30): Promise<Array<{ date: string; spread: number }>> => {
    return fetchJson(`/api/v1/market/yield-curve/historical-spread?days=${days}`);
  },

  /**
   * Get market heatmap with per-stock data
   */
  getHeatmap: (): Promise<MarketHeatmapResult> => {
    return fetchJson('/api/v1/market/heatmap');
  },

  /**
   * Get correlation matrix for symbols
   */
  getCorrelationMatrix: (symbols: string[]): Promise<CorrelationMatrixResponse> => {
    const params = new URLSearchParams({ symbols: symbols.join(',') });
    return fetchJson(`/api/v1/market/correlation-matrix?${params}`);
  },

  /**
   * Get multi-timeframe analysis
   */
  getMultiTimeframe: (request: MultiTimeframeRequest): Promise<MultiTimeframeResponse> => {
    return fetchJson('/api/v1/market/multi-timeframe', {
      method: 'POST',
      body: JSON.stringify(request),
    });
  },

  /**
   * Scan/screen stocks by filters (change %, volume surge, trend)
   */
  scanStocks: (filters: ScannerRequest, limit: number = 20): Promise<ScannerResult> => {
    return fetchJson(`/api/v1/market/scanner?limit=${limit}`, {
      method: 'POST',
      body: JSON.stringify(filters),
    });
  },

  /**
   * Get economic calendar events
   */
  getCalendar: (startDate?: string, endDate?: string, category?: string): Promise<CalendarResult> => {
    const params = new URLSearchParams();
    if (startDate) params.set('start_date', startDate);
    if (endDate) params.set('end_date', endDate);
    if (category) params.set('category', category);
    const qs = params.toString();
    return fetchJson(`/api/v1/market/calendar${qs ? `?${qs}` : ''}`);
  },

  /**
   * Get institutional/foreign investor flow data
   */
  getInstitutionalFlow: (symbol?: string, days: number = 30): Promise<InstitutionalFlowResult> => {
    const params = new URLSearchParams();
    if (symbol) params.set('symbol', symbol);
    params.set('days', String(days));
    return fetchJson(`/api/v1/market/institutional-flow?${params.toString()}`);
  },

  /**
   * Analyze cointegration between symbols for pair trading
   */
  analyzeCointegration: (params: {
    symbols: string[];
    period_days?: number;
    significance_level?: number;
  }): Promise<{
    is_cointegrated: boolean;
    p_value: number;
    test_statistic: number;
    critical_values: Record<string, number>;
    hedge_ratio: number;
    half_life: number;
    spread_mean: number;
    spread_std: number;
    symbols: string[];
  }> => {
    return fetchJson('/api/v1/market/cointegration', {
      method: 'POST',
      body: JSON.stringify(params),
    });
  },
};

// =====================================
// Strategy API
// =====================================

export const strategyApi = {
  /**
   * Get all configured strategies
   */
  getStrategies: (status?: string): Promise<StrategyConfig[]> => {
    const params = status ? `?status_filter=${status}` : '';
    return fetchJson(`/api/v1/strategies${params}`);
  },

  /**
   * Get specific strategy details
   */
  getStrategy: (id: string): Promise<StrategyConfig> => {
    return fetchJson(`/api/v1/strategies/${id}`);
  },

  /**
   * Create a new strategy
   */
  createStrategy: (strategy: Partial<StrategyConfig>): Promise<StrategyConfig> => {
    return fetchJson('/api/v1/strategies', {
      method: 'POST',
      body: JSON.stringify(strategy),
    });
  },

  /**
   * Update an existing strategy
   */
  updateStrategy: (id: string, strategy: Partial<StrategyConfig>): Promise<StrategyConfig> => {
    return fetchJson(`/api/v1/strategies/${id}`, {
      method: 'PUT',
      body: JSON.stringify(strategy),
    });
  },

  /**
   * Delete a strategy
   */
  deleteStrategy: (id: string): Promise<SuccessResponse> => {
    return fetchJson(`/api/v1/strategies/${id}`, {
      method: 'DELETE',
    });
  },

  /**
   * Start a strategy
   */
  startStrategy: (id: string): Promise<SuccessResponse> => {
    return fetchJson(`/api/v1/strategies/${id}/start`, {
      method: 'POST',
    });
  },

  /**
   * Stop a strategy
   */
  stopStrategy: (id: string): Promise<SuccessResponse> => {
    return fetchJson(`/api/v1/strategies/${id}/stop`, {
      method: 'POST',
    });
  },

  /**
   * Pause a strategy
   */
  pauseStrategy: (id: string): Promise<SuccessResponse> => {
    return fetchJson(`/api/v1/strategies/${id}/pause`, {
      method: 'POST',
    });
  },

  /**
   * Get strategy performance metrics
   */
  getPerformance: (id: string): Promise<StrategyPerformanceResponse> => {
    return fetchJson(`/api/v1/strategies/${id}/performance`);
  },

  /**
   * Run a backtest for a strategy
   */
  runBacktest: (request: BacktestRequest): Promise<BacktestResponse> => {
    const { strategy_id, ...body } = request;
    return fetchJson(`/api/v1/strategies/${strategy_id}/backtest`, {
      method: 'POST',
      body: JSON.stringify(body),
    });
  },

  /**
   * Get backtest results
   */
  getBacktestResults: (backtestId: string): Promise<BacktestResult> => {
    return fetchJson(`/api/v1/strategies/backtest/${backtestId}`);
  },

  /**
   * List all backtest results (history)
   * GET /api/v1/strategies/backtest/results
   */
  listBacktestResults: (params?: { limit?: number; strategy?: string }): Promise<BacktestResult[]> => {
    const query = new URLSearchParams();
    if (params?.limit) query.set('limit', String(params.limit));
    if (params?.strategy) query.set('strategy', params.strategy);
    const qs = query.toString();
    return fetchJson(`/api/v1/strategies/backtest/results${qs ? `?${qs}` : ''}`);
  },

  /**
   * Optimize strategy parameters
   * POST /api/v1/strategies/optimize
   */
  optimize: (request: OptimizeRequest): Promise<OptimizeResponse> => {
    return fetchJson('/api/v1/strategies/optimize', {
      method: 'POST',
      body: JSON.stringify(request),
    });
  },

  /**
   * Get optimization task status
   * GET /api/v1/strategies/optimize/{task_id}/status
   */
  getOptimizationStatus: (taskId: string): Promise<OptimizationTaskStatus> => {
    return fetchJson(`/api/v1/strategies/optimize/${taskId}/status`);
  },

  /**
   * Cancel an optimization task
   * DELETE /api/v1/strategies/optimize/{task_id}
   */
  cancelOptimization: (taskId: string): Promise<unknown> => {
    return fetchJson(`/api/v1/strategies/optimize/${taskId}`, {
      method: 'DELETE',
    });
  },

  /**
   * Run ad-hoc backtest (no pre-existing strategy required)
   * POST /api/v1/strategies/backtest
   */
  runAdhocBacktest: (request: {
    symbol: string;
    strategy_type: string;
    start_date: string;
    end_date: string;
    initial_capital?: number;
    parameters?: Record<string, unknown>;
  }): Promise<BacktestResponse> => {
    return fetchJson('/api/v1/strategies/backtest', {
      method: 'POST',
      body: JSON.stringify(request),
    });
  },

  /**
   * Get all strategy parameter schemas
   * GET /api/v1/strategies/schemas
   */
  getStrategySchemas: (): Promise<StrategySchemaResponse[]> => {
    return fetchJson('/api/v1/strategies/schemas');
  },

  /**
   * Get parameter schema for a specific strategy type
   * GET /api/v1/strategies/schemas/{type}
   */
  getStrategySchema: (strategyType: string): Promise<StrategySchemaResponse> => {
    return fetchJson(`/api/v1/strategies/schemas/${strategyType}`);
  },

};

// =====================================
// Calculator API
// =====================================

export const calculatorApi = {
  /**
   * Calculate trading fees and taxes
   */
  calculateFees: (request: FeeCalculationRequest): Promise<FeeCalculationResponse> => {
    return fetchJson('/api/v1/trading/calculator/fees', {
      method: 'POST',
      body: JSON.stringify(request),
    });
  },

  /**
   * Calculate profit/loss with all fees and potential taxes
   */
  calculateProfitLoss: (request: ProfitLossCalculationRequest): Promise<ProfitLossCalculationResponse> => {
    return fetchJson('/api/v1/trading/calculator/profit-loss', {
      method: 'POST',
      body: JSON.stringify(request),
    });
  },

  /**
   * Get current fee and tax schedule for all instruments/markets
   */
  getFeeSchedule: (): Promise<Record<string, unknown>> => {
    return fetchJson('/api/v1/trading/calculator/fee-schedule');
  },

};

// =====================================
// Admin API
// =====================================

const ADMIN_API_KEY = typeof process !== 'undefined' ? process.env.NEXT_PUBLIC_ADMIN_API_KEY : undefined;

function adminFetchJson<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  };
  if (ADMIN_API_KEY) {
    headers['X-Admin-API-Key'] = ADMIN_API_KEY;
  }
  return fetchJson<T>(endpoint, { ...options, headers });
}

export const adminApi = {
  /**
   * Get detailed health check (admin only)
   */
  getHealth: (): Promise<AdminHealthResponse> => {
    return adminFetchJson('/api/v1/admin/health');
  },

  /**
   * Flush all Redis cache (admin only)
   */
  flushCache: (): Promise<CacheFlushResponse> => {
    return adminFetchJson('/api/v1/admin/cache/flush', {
      method: 'POST',
    });
  },

  /**
   * Update runtime configuration (admin only)
   */
  updateConfig: (request: ConfigUpdateRequest): Promise<ConfigUpdateResponse> => {
    return adminFetchJson('/api/v1/admin/config/update', {
      method: 'POST',
      body: JSON.stringify(request),
    });
  },

  /**
   * Get system information (admin only)
   */
  getSystemInfo: (): Promise<SystemInfoResponse> => {
    return adminFetchJson('/api/v1/admin/system/info');
  },

  /**
   * List all users (admin only)
   */
  getUsers: (params?: {
    page?: number;
    page_size?: number;
    search?: string;
    is_active?: boolean;
  }): Promise<{
    users: Array<{
      id: number;
      username: string;
      email: string;
      full_name: string | null;
      is_active: boolean;
      is_verified: boolean;
      is_superuser: boolean;
      scopes: string;
      last_login_at: string | null;
      created_at: string;
    }>;
    total: number;
    page: number;
    page_size: number;
  }> => {
    const query = new URLSearchParams();
    if (params?.page) query.append('page', String(params.page));
    if (params?.page_size) query.append('page_size', String(params.page_size));
    if (params?.search) query.append('search', params.search);
    if (params?.is_active !== undefined) query.append('is_active', String(params.is_active));
    const qs = query.toString();
    return adminFetchJson(`/api/v1/admin/users${qs ? `?${qs}` : ''}`);
  },

  /**
   * Update user role / status (admin only)
   */
  updateUserRole: (userId: number, data: {
    is_active?: boolean;
    is_superuser?: boolean;
    scopes?: string;
  }): Promise<unknown> => {
    return adminFetchJson(`/api/v1/admin/users/${userId}/role`, {
      method: 'PUT',
      body: JSON.stringify(data),
    });
  },

  /**
   * List DLQ tasks -- pending + abandoned (admin only)
   */
  getDLQTasks: (limit: number = 100): Promise<DLQTaskListResponse> => {
    return adminFetchJson(`/api/v1/admin/dlq/tasks?limit=${limit}`);
  },

  /**
   * Replay selected DLQ tasks (admin only)
   */
  replayDLQTasks: (taskIds: string[]): Promise<DLQReplayResponse> => {
    return adminFetchJson('/api/v1/admin/dlq/replay', {
      method: 'POST',
      body: JSON.stringify({ task_ids: taskIds }),
    });
  },

  /**
   * Trigger Elasticsearch incremental sync (admin only)
   */
  triggerESSync: (): Promise<{ success: boolean; news: Record<string, unknown>; sentiment: Record<string, unknown>; message: string }> => {
    return adminFetchJson('/api/v1/admin/es-sync', { method: 'POST' });
  },

  /**
   * Get single user detail (admin only)
   */
  getUser: (userId: number): Promise<{
    id: number;
    username: string;
    email: string;
    full_name: string | null;
    is_active: boolean;
    is_verified: boolean;
    is_superuser: boolean;
    scopes: string;
    last_login_at: string | null;
    created_at: string;
  }> => {
    return adminFetchJson(`/api/v1/admin/users/${userId}`);
  },

  /**
   * Deactivate user account (admin only)
   */
  deactivateUser: (userId: number): Promise<unknown> => {
    return adminFetchJson(`/api/v1/admin/users/${userId}/deactivate`, {
      method: 'POST',
    });
  },
};

// =====================================
// Circuit Breaker API
// =====================================

export const circuitBreakerApi = {
  /**
   * Get all circuit breaker statuses
   */
  getStatus: (): Promise<{ count: number; circuit_breakers: CircuitBreakerStatusResponse[] }> => {
    return fetchJson('/api/v1/circuit-breaker/status');
  },

  /**
   * Get specific circuit breaker status
   */
  getBreakerStatus: (name: string): Promise<CircuitBreakerStatusResponse> => {
    return fetchJson(`/api/v1/circuit-breaker/status/${name}`);
  },

  /**
   * Reset specific circuit breaker (admin only)
   */
  resetBreaker: (name: string): Promise<CircuitBreakerResetResponse> => {
    return fetchJson(`/api/v1/circuit-breaker/reset/${name}`, {
      method: 'POST',
    });
  },

  /**
   * Reset all circuit breakers (admin only)
   */
  resetAll: (): Promise<SuccessResponse> => {
    return fetchJson('/api/v1/circuit-breaker/reset-all', {
      method: 'POST',
    });
  },

  /**
   * Get circuit breaker health check
   */
  getHealthCheck: (): Promise<{
    status: string;
    open_breakers: string[];
    total_breakers: number;
  }> => {
    return fetchJson('/api/v1/circuit-breaker/health-check');
  },

  /**
   * Force-open a circuit breaker (blocks all requests to the service)
   */
  forceOpen: (name: string): Promise<CircuitBreakerResetResponse> => {
    return fetchJson(`/api/v1/circuit-breaker/${name}/force-open`, {
      method: 'POST',
    });
  },

  /**
   * Get circuit breaker event log
   */
  getEvents: (params?: {
    limit?: number;
    breaker_name?: string;
  }): Promise<{
    count: number;
    events: Array<{
      breaker_name: string;
      action: string;
      previous_state: string;
      new_state: string;
      timestamp: number;
    }>;
  }> => {
    const query = new URLSearchParams();
    if (params?.limit) query.append('limit', String(params.limit));
    if (params?.breaker_name) query.append('breaker_name', params.breaker_name);
    const qs = query.toString();
    return fetchJson(`/api/v1/circuit-breaker/events${qs ? `?${qs}` : ''}`);
  },

  /**
   * Get global trading lock status
   */
  getTradingLockStatus: (): Promise<{
    is_locked: boolean;
    reason: string | null;
    locked_at: string | null;
    locked_by: string | null;
  }> => {
    return fetchJson('/api/v1/circuit-breaker/trading-lock');
  },

  /**
   * Set global trading lock (admin only)
   */
  setTradingLock: (params: {
    action: 'lock' | 'unlock';
    reason?: string;
  }): Promise<{
    success: boolean;
    action: string;
    message: string;
    timestamp: string;
  }> => {
    return fetchJson('/api/v1/circuit-breaker/trading-lock', {
      method: 'POST',
      body: JSON.stringify(params),
    });
  },
};

// =====================================
// Health Check API
// =====================================

export const healthCheck = (): Promise<HealthCheckResponse> => {
  return fetchJson('/health');
};

// =====================================
// Bot Control API
// =====================================

export const botApi = {
  /**
   * Start trading bot
   */
  start: (): Promise<SuccessResponse> => {
    return fetchJson('/api/v1/bot/start', { method: 'POST' });
  },

  /**
   * Stop trading bot
   */
  stop: (): Promise<SuccessResponse> => {
    return fetchJson('/api/v1/bot/stop', { method: 'POST' });
  },

  /**
   * Get bot status
   */
  getStatus: (): Promise<{ status: string; uptime: number; active_strategies: number; mode: string }> => {
    return fetchJson('/api/v1/bot/status');
  },

  /**
   * Get current trading mode (paper or live)
   */
  getMode: (): Promise<{ mode: string; message: string }> => {
    return fetchJson('/api/v1/bot/mode');
  },

  /**
   * Set trading mode
   * @param mode - "paper" or "live"
   */
  setMode: (mode: 'paper' | 'live'): Promise<{ mode: string; message: string }> => {
    return fetchJson('/api/v1/bot/mode', {
      method: 'PUT',
      body: JSON.stringify({ mode }),
    });
  },
};

// =====================================
// System APIs
// =====================================

export const systemApi = {
  /**
   * Get detailed health check
   */
  getDetailedHealth: (): Promise<HealthCheckResponse> => {
    return fetchJson('/api/v1/system/health/detailed');
  },

  /**
   * Get simple health check (public, no auth)
   */
  getHealth: (): Promise<{ status: string; timestamp: string; kis_mode?: string }> => {
    return fetchJson('/api/v1/system/health');
  },

  /**
   * Get application version and environment info (public)
   */
  getVersion: (): Promise<{ app_name: string; version: string; environment: string }> => {
    return fetchJson('/api/v1/system/version');
  },

  /**
   * Get system metrics summary
   */
  getMetricsSummary: (): Promise<SystemMetrics> => {
    return fetchJson('/api/v1/system/metrics/summary');
  },

  /**
   * Get crawler logs (legacy -> redirected to system logs)
   */
  getCrawlerLogs: (limit: number = 50): Promise<CrawlerLog[]> => {
    return fetchJson<{ logs: any[] }>(`/api/v1/system/logs/recent?limit=${limit}`).then(res =>
      (res.logs ?? []).map((log, idx) => ({
        id: log.id ?? `log-${idx}-${log.timestamp ?? Date.now()}`,
        timestamp: log.timestamp ?? '',
        level: log.level ?? 'INFO',
        message: log.message ?? log.event ?? '',
        source: log.source ?? log.module ?? 'unknown',
        module: log.module,
        line_number: log.line_number,
        metadata: log.metadata ?? log.extra,
      } as CrawlerLog))
    );
  },

  /**
   * Get system metrics (legacy -> redirected to metrics/summary)
   */
  getSystemMetrics: (): Promise<SystemMetrics> => {
    return fetchJson('/api/v1/system/metrics/summary');
  },

  /**
   * Get active service connections (database, Redis, WebSocket, etc.)
   */
  getConnections: (): Promise<{
    timestamp: string;
    connections: {
      database: { status: string; pool_size?: number; checked_in?: number; checked_out?: number };
      redis: { status: string; connected_clients?: number };
      websocket: { active: number };
      system: { tcp_established?: number; tcp_listen?: number };
    };
  }> => {
    return fetchJson('/api/v1/system/connections');
  },

  /**
   * Get system alerts and warnings
   */
  getAlerts: (params?: {
    level?: string;
    limit?: number;
    acknowledged?: boolean;
  }): Promise<{
    count: number;
    total: number;
    alerts: Array<{
      id: number;
      level: string;
      message: string;
      source: string;
      details: Record<string, unknown>;
      timestamp: string;
      acknowledged: boolean;
    }>;
  }> => {
    const query = new URLSearchParams();
    if (params?.level) query.append('level', params.level);
    if (params?.limit) query.append('limit', String(params.limit));
    if (params?.acknowledged !== undefined) query.append('acknowledged', String(params.acknowledged));
    const qs = query.toString();
    return fetchJson(`/api/v1/system/alerts${qs ? `?${qs}` : ''}`);
  },

  /**
   * Report a client-side error to the backend for monitoring
   */
  reportClientError: (report: {
    message: string;
    stack?: string;
    component_name?: string;
    url?: string;
    user_agent?: string;
    timestamp?: string;
  }): Promise<{ success: boolean; message: string }> => {
    return fetchJson('/api/v1/system/client-errors', {
      method: 'POST',
      body: JSON.stringify(report),
    });
  },

  /**
   * Get notification settings (Telegram, etc.)
   */
  getNotificationSettings: (): Promise<{
    notification_enabled: boolean;
    telegram_configured: boolean;
    telegram_chat_id: string | null;
    email_enabled: boolean;
  }> => {
    return fetchJson('/api/v1/system/notification-settings');
  },

  /**
   * Send a Telegram test message
   */
  sendTelegramTest: (message?: string): Promise<{
    success: boolean;
    status_code?: number;
    error?: string;
  }> => {
    return fetchJson('/api/v1/system/telegram-test', {
      method: 'POST',
      body: JSON.stringify({ message: message ?? '🔔 KIS Trading Platform 텔레그램 알림 테스트입니다!' }),
    });
  },
};

// =====================================
// Reporting API
// =====================================

export const reportingApi = {
  /**
   * Get daily P&L data for a date range
   */
  getPnLData: (params: {
    start_date?: string;
    end_date?: string;
    account?: string;
  }): Promise<Array<{
    date: string;
    realized_pnl: number;
    unrealized_pnl: number;
    total_pnl: number;
    trade_count: number;
  }>> => {
    const query = new URLSearchParams();
    if (params.start_date) query.append('start_date', params.start_date);
    if (params.end_date) query.append('end_date', params.end_date);
    if (params.account) query.append('account', params.account);

    const queryString = query.toString();
    return fetchJson(`/api/v1/reports/pnl${queryString ? `?${queryString}` : ''}`);
  },

  /**
   * Get fee data for tax/commission analysis
   */
  getFeeData: (params?: {
    start_date?: string;
    end_date?: string;
    account?: string;
  }): Promise<Array<{
    month: string;
    commission: number;
    tax: number;
  }>> => {
    const query = new URLSearchParams();
    if (params?.start_date) query.append('start_date', params.start_date);
    if (params?.end_date) query.append('end_date', params.end_date);
    if (params?.account) query.append('account', params.account);

    const queryString = query.toString();
    return fetchJson(`/api/v1/reports/fees${queryString ? `?${queryString}` : ''}`);
  },

  /**
   * Get daily equity curve from balance history
   */
  getEquityCurve: (params?: {
    days?: number;
    account?: string;
  }): Promise<EquityCurvePoint[]> => {
    const query = new URLSearchParams();
    if (params?.days) query.append('days', String(params.days));
    if (params?.account) query.append('account', params.account);

    const queryString = query.toString();
    return fetchJson(`/api/v1/reports/equity-curve${queryString ? `?${queryString}` : ''}`);
  },

  /**
   * Get balance history records for an account
   */
  getBalanceHistory: (params?: {
    days?: number;
    account?: string;
    limit?: number;
  }): Promise<BalanceHistoryPoint[]> => {
    const query = new URLSearchParams();
    if (params?.days) query.append('days', String(params.days));
    if (params?.account) query.append('account', params.account);
    if (params?.limit) query.append('limit', String(params.limit));

    const queryString = query.toString();
    return fetchJson(`/api/v1/reports/balance-history${queryString ? `?${queryString}` : ''}`);
  },

  /**
   * Get investment P&L calendar with FIFO-based trade matching
   */
  getInvestmentPnLCalendar: (params?: {
    start_date?: string;
    end_date?: string;
    account?: string;
  }): Promise<InvestmentPnLCalendar> => {
    const query = new URLSearchParams();
    if (params?.start_date) query.append('start_date', params.start_date);
    if (params?.end_date) query.append('end_date', params.end_date);
    if (params?.account) query.append('account', params.account);

    const queryString = query.toString();
    return fetchJson(`/api/v1/reports/investment-pnl-calendar${queryString ? `?${queryString}` : ''}`);
  },
};

// =====================================
// Export API (Individual file downloads)
// =====================================

export const exportApi = {
  /**
   * Export order history as file download
   */
  exportOrders: (params: {
    start_date: string;
    end_date: string;
    format?: 'csv' | 'excel' | 'json';
    symbol?: string;
    status?: string;
  }): Promise<{ blob: Blob; filename: string }> => {
    const query = new URLSearchParams({
      format: params.format || 'csv',
      start_date: params.start_date,
      end_date: params.end_date,
    });
    if (params.symbol) query.append('symbol', params.symbol);
    if (params.status) query.append('status', params.status);
    return fetchBlob(`/api/v1/export/orders?${query}`);
  },

  /**
   * Export executed trades as file download
   */
  exportTrades: (params: {
    start_date: string;
    end_date: string;
    format?: 'csv' | 'excel' | 'json';
    symbol?: string;
  }): Promise<{ blob: Blob; filename: string }> => {
    const query = new URLSearchParams({
      format: params.format || 'csv',
      start_date: params.start_date,
      end_date: params.end_date,
    });
    if (params.symbol) query.append('symbol', params.symbol);
    return fetchBlob(`/api/v1/export/trades?${query}`);
  },

  /**
   * Export current positions as file download
   */
  exportPositions: (params?: {
    format?: 'csv' | 'excel' | 'json';
  }): Promise<{ blob: Blob; filename: string }> => {
    const query = new URLSearchParams({
      format: params?.format || 'csv',
    });
    return fetchBlob(`/api/v1/export/positions?${query}`);
  },

  /**
   * Export portfolio summary as file download
   */
  exportPortfolio: (params?: {
    format?: 'csv' | 'excel' | 'json';
  }): Promise<{ blob: Blob; filename: string }> => {
    const query = new URLSearchParams({
      format: params?.format || 'csv',
    });
    return fetchBlob(`/api/v1/export/portfolio?${query}`);
  },

  /**
   * Export P&L report as file download
   */
  exportPnL: (params: {
    start_date: string;
    end_date: string;
    format?: 'csv' | 'excel' | 'json';
  }): Promise<{ blob: Blob; filename: string }> => {
    const query = new URLSearchParams({
      format: params.format || 'csv',
      start_date: params.start_date,
      end_date: params.end_date,
    });
    return fetchBlob(`/api/v1/export/pnl?${query}`);
  },
};

// =====================================
// Portfolio API
// =====================================

export const portfolioApi = {
  /**
   * Get current portfolio with P&L
   */
  getPortfolio: (account?: string): Promise<PortfolioSummary> => {
    const params = account ? `?account=${account}` : '';
    return fetchJson(`/api/v1/portfolio${params}`);
  },

  /**
   * Get trade markers (bot buy/sell signals)
   */
  getTradeMarkers: (params: {
    symbol: string;
    start_date?: string;
    end_date?: string;
    limit?: number;
  }): Promise<Array<{
    time: number;
    price: number;
    type: 'buy' | 'sell';
    size: number;
    profit?: number;
  }>> => {
    const query = new URLSearchParams({ symbol: params.symbol });
    if (params.start_date) query.append('start_date', params.start_date);
    if (params.end_date) query.append('end_date', params.end_date);
    if (params.limit) query.append('limit', String(params.limit));

    return fetchJson(`/api/v1/portfolio/trades/markers?${query}`);
  },

  /**
   * Get portfolio risk metrics (VaR, Beta, Sharpe, etc.)
   */
  getRisk: (params?: {
    account?: string;
    lookback_days?: number;
  }): Promise<{
    var_95: number;
    var_99: number;
    beta: number;
    sharpe_ratio: number;
    sortino_ratio: number;
    max_drawdown: number;
    volatility: number;
    concentration_risk: number;
    correlation_avg: number;
    position_count: number;
    total_exposure: number;
    largest_position_pct: number;
    timestamp: number;
  }> => {
    const query = new URLSearchParams();
    if (params?.account) query.append('account', params.account);
    if (params?.lookback_days) query.append('lookback_days', String(params.lookback_days));
    const qs = query.toString();
    return fetchJson(`/api/v1/portfolio/risk${qs ? `?${qs}` : ''}`);
  },
};

// =====================================
// User API (Profile & Preferences)
// =====================================

export const userApi = {
  /**
   * Get current user profile
   */
  getProfile: (): Promise<{
    id: number;
    username: string;
    email: string;
    full_name: string | null;
    phone: string | null;
    is_active: boolean;
    is_verified: boolean;
    created_at: string | null;
  }> => {
    return fetchJson('/api/v1/users/profile');
  },

  /**
   * Update current user profile
   */
  updateProfile: (data: {
    email?: string;
    full_name?: string;
    phone?: string;
  }): Promise<{
    id: number;
    username: string;
    email: string;
    full_name: string | null;
    phone: string | null;
    is_active: boolean;
    is_verified: boolean;
    created_at: string | null;
  }> => {
    return fetchJson('/api/v1/users/profile', {
      method: 'PUT',
      body: JSON.stringify(data),
    });
  },

  /**
   * Get user preferences
   */
  getPreferences: (): Promise<Record<string, unknown>> => {
    return fetchJson('/api/v1/users/preferences');
  },

  /**
   * Update user preferences (partial)
   */
  updatePreferences: (data: Record<string, unknown>): Promise<Record<string, unknown>> => {
    return fetchJson('/api/v1/users/preferences', {
      method: 'PUT',
      body: JSON.stringify(data),
    });
  },
};

// =====================================
// Market Data API (Extended)
// =====================================

export const marketDataApi = {
  /**
   * Get order book for a symbol
   */
  getOrderBook: (symbol: string): Promise<{
    symbol: string;
    timestamp: number;
    bids: Array<{ price: number; volume: number; total: number }>;
    asks: Array<{ price: number; volume: number; total: number }>;
  }> => {
    return fetchJson(`/api/v1/market/orderbook/${symbol}`);
  },

  /**
   * Get L1 quote (bid/ask/last) for a single symbol
   */
  getQuote: (symbol: string, useCache = true): Promise<{
    symbol: string;
    timestamp: string;
    bid_price: number;
    bid_size: number;
    ask_price: number;
    ask_size: number;
    last_price: number;
    last_size: number;
  }> => {
    const params = useCache ? '' : '?use_cache=false';
    return fetchJson(`/api/v1/market-data/quote/${symbol}${params}`);
  },

  /**
   * Get L1 quotes for multiple symbols (batch)
   */
  getQuotes: (symbols: string[], useCache = true): Promise<Record<string, {
    symbol: string;
    timestamp: string;
    bid_price: number;
    bid_size: number;
    ask_price: number;
    ask_size: number;
    last_price: number;
    last_size: number;
  }>> => {
    const params = new URLSearchParams();
    symbols.forEach(s => params.append('symbols', s));
    if (!useCache) params.append('use_cache', 'false');
    return fetchJson(`/api/v1/market-data/quotes?${params}`);
  },
};

// =====================================
// Bot Gateway API (via Backend proxy at /api/v1/bot/)
// Use this instead of direct botApi for production deployments
// =====================================

export const botGatewayApi = {
  getPositions: (): Promise<any> => fetchJson('/api/v1/bot/positions'),
  getJournal: (): Promise<any> => fetchJson('/api/v1/bot/journal'),
  getRiskStatus: (): Promise<any> => fetchJson('/api/v1/bot/risk/status'),
  getSentiment: (): Promise<any> => fetchJson('/api/v1/bot/sentiment'),
  calculatePositionSize: (params: { symbol: string; side?: string; strategy?: string; risk_percent?: number }): Promise<any> =>
    fetchJson('/api/v1/bot/position-sizing/calculate', { method: 'POST', body: JSON.stringify(params) }),
  getAlgorithms: (): Promise<any> => fetchJson('/api/v1/bot/execution/algorithms'),
  simulateExecution: (params: Record<string, any>): Promise<any> =>
    fetchJson('/api/v1/bot/execution/simulate', { method: 'POST', body: JSON.stringify(params) }),
};

// =====================================
// System Logs API
// =====================================

export const logsApi = {
  /**
   * Get recent system logs (admin only)
   */
  getRecentLogs: (params?: {
    level?: 'INFO' | 'WARNING' | 'ERROR' | 'CRITICAL';
    limit?: number;
    search?: string;
  }): Promise<{
    total_lines: number;
    filtered_lines: number;
    logs: Array<{
      timestamp: string;
      level: string;
      message: string;
      module?: string;
      line_number?: number;
    }>;
    log_file?: string;
    message?: string;
    filters: {
      level?: string;
      limit: number;
      search?: string;
    };
  }> => {
    const query = new URLSearchParams();
    if (params?.level) query.append('level', params.level);
    if (params?.limit) query.append('limit', String(params.limit));
    if (params?.search) query.append('search', params.search);

    const queryString = query.toString();
    return fetchJson(`/api/v1/system/logs/recent${queryString ? `?${queryString}` : ''}`);
  },
};

// =====================================
// Price Alerts API
// =====================================

export const alertsApi = {
  /**
   * Get alert summary counts (active/triggered/inactive)
   */
  getSummary: (): Promise<AlertSummaryResponse> =>
    fetchJson('/api/v1/alerts/summary'),

  /**
   * List user's price alerts with optional filters
   */
  getAlerts: (params?: {
    filter_status?: 'active' | 'triggered' | 'inactive' | 'all';
    symbol?: string;
  }): Promise<AlertListResponse> => {
    const query = new URLSearchParams();
    if (params?.filter_status) query.append('filter_status', params.filter_status);
    if (params?.symbol) query.append('symbol', params.symbol);
    const qs = query.toString();
    return fetchJson(`/api/v1/alerts${qs ? `?${qs}` : ''}`);
  },

  /**
   * Get a specific alert by ID
   */
  getAlert: (id: number): Promise<PriceAlert> =>
    fetchJson(`/api/v1/alerts/${id}`),

  /**
   * Create a new price alert
   */
  createAlert: (data: CreateAlertRequest): Promise<PriceAlert> =>
    fetchJson('/api/v1/alerts', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  /**
   * Update an existing alert
   */
  updateAlert: (id: number, data: UpdateAlertRequest): Promise<PriceAlert> =>
    fetchJson(`/api/v1/alerts/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  /**
   * Delete an alert permanently
   */
  deleteAlert: (id: number): Promise<void> =>
    fetchJson(`/api/v1/alerts/${id}`, { method: 'DELETE' }),

  /**
   * Deactivate an alert (soft disable)
   */
  deactivateAlert: (id: number): Promise<PriceAlert> =>
    fetchJson(`/api/v1/alerts/${id}/deactivate`, { method: 'POST' }),
};

// =====================================
// Notes / Journal API
// =====================================

export interface NoteItem {
  note_id: number;
  user_id: number;
  symbol: string | null;
  order_id: string | null;
  trade_id: string | null;
  note_type: string;
  title: string;
  content: string;
  tags: string[];
  is_pinned: boolean;
  is_archived: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface NoteListResponse {
  items: NoteItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface NoteSummaryResponse {
  total: number;
  by_type: Record<string, number>;
  pinned: number;
  archived: number;
}

export const notesApi = {
  getSummary: (): Promise<NoteSummaryResponse> =>
    fetchJson('/api/v1/notes/summary'),

  list: (params?: {
    page?: number;
    page_size?: number;
    note_type?: string;
    symbol?: string;
    search?: string;
    pinned_only?: boolean;
    include_archived?: boolean;
  }): Promise<NoteListResponse> => {
    const q = new URLSearchParams();
    if (params?.page) q.append('page', String(params.page));
    if (params?.page_size) q.append('page_size', String(params.page_size));
    if (params?.note_type) q.append('note_type', params.note_type);
    if (params?.symbol) q.append('symbol', params.symbol);
    if (params?.search) q.append('search', params.search);
    if (params?.pinned_only) q.append('pinned_only', 'true');
    if (params?.include_archived) q.append('include_archived', 'true');
    const qs = q.toString();
    return fetchJson(`/api/v1/notes${qs ? `?${qs}` : ''}`);
  },

  get: (noteId: number): Promise<NoteItem> =>
    fetchJson(`/api/v1/notes/${noteId}`),

  create: (data: {
    title: string;
    content: string;
    note_type?: string;
    symbol?: string;
    tags?: string[];
  }): Promise<NoteItem> =>
    fetchJson('/api/v1/notes', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  update: (noteId: number, data: {
    title?: string;
    content?: string;
    note_type?: string;
    symbol?: string;
    tags?: string[];
    is_archived?: boolean;
  }): Promise<NoteItem> =>
    fetchJson(`/api/v1/notes/${noteId}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  delete: (noteId: number): Promise<void> =>
    fetchJson(`/api/v1/notes/${noteId}`, { method: 'DELETE' }),

  togglePin: (noteId: number): Promise<NoteItem> =>
    fetchJson(`/api/v1/notes/${noteId}/pin`, { method: 'POST' }),
};

// =====================================
// Watchlist API
// =====================================

interface WatchlistResponse {
  symbols: string[];
  count: number;
}

interface WatchlistListCreate {
  name: string;
  description?: string;
  color?: string;
  icon?: string;
}

interface WatchlistListResponse {
  list_id: string;
  name: string;
  description?: string;
  color: string;
  icon?: string;
  symbols: string[];
  count: number;
}

export const watchlistApi = {
  /** Get user's default watchlist (favorites) */
  getWatchlist: (): Promise<WatchlistResponse> =>
    fetchJson('/api/v1/watchlist'),

  /** Add symbol to default watchlist */
  addSymbol: (symbol: string): Promise<SuccessResponse> =>
    fetchJson('/api/v1/watchlist', {
      method: 'POST',
      body: JSON.stringify({ symbol }),
    }),

  /** Remove symbol from default watchlist */
  removeSymbol: (symbol: string): Promise<SuccessResponse> =>
    fetchJson(`/api/v1/watchlist/${symbol}`, { method: 'DELETE' }),

  /** Get all watchlist groups for the current user */
  getWatchlistLists: (): Promise<WatchlistListResponse[]> =>
    fetchJson('/api/v1/watchlist/lists'),

  /** Create a new watchlist group */
  createWatchlistList: (data: WatchlistListCreate): Promise<WatchlistListResponse> =>
    fetchJson('/api/v1/watchlist/lists', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  /** Delete a watchlist group */
  deleteWatchlistList: (listId: string): Promise<SuccessResponse> =>
    fetchJson(`/api/v1/watchlist/lists/${listId}`, { method: 'DELETE' }),

  /** Add symbol to a specific watchlist group */
  addSymbolToList: (listId: string, symbol: string): Promise<SuccessResponse> =>
    fetchJson(`/api/v1/watchlist/lists/${listId}/symbols`, {
      method: 'POST',
      body: JSON.stringify({ symbol }),
    }),

  /** Remove symbol from a specific watchlist group */
  removeSymbolFromList: (listId: string, symbol: string): Promise<SuccessResponse> =>
    fetchJson(`/api/v1/watchlist/lists/${listId}/symbols/${symbol}`, { method: 'DELETE' }),
};

// =====================================
// Dashboard BFF API
// =====================================

export interface DashboardSummaryResponse {
  balance: any | null;
  positions: any[];
  recent_orders: any[];
  filled_orders: any[];
  strategies: any[];
  bot_status: any | null;
  win_rate: { rate: number; wins: number; losses: number; total: number; total_profit: number } | null;
  errors: Record<string, string>;
}

export const dashboardApi = {
  getSummary: (accountNumber: string, params?: { orders_limit?: number; filled_limit?: number }): Promise<DashboardSummaryResponse> => {
    const query = new URLSearchParams({ account_number: accountNumber });
    if (params?.orders_limit) query.append('orders_limit', String(params.orders_limit));
    if (params?.filled_limit) query.append('filled_limit', String(params.filled_limit));
    return fetchJson(`/api/v1/dashboard/summary?${query.toString()}`);
  },
};

// =====================================
// ES Anomaly Alerts API
// =====================================

export const esAlertsApi = {
  /**
   * List recent ML anomalies from Elasticsearch
   */
  getAnomalies: (options?: { hours?: number; minScore?: number; jobId?: string; size?: number }): Promise<{
    total: number;
    anomalies: Array<{
      job_id: string;
      timestamp: string;
      anomaly_score: number;
      record_score: number;
      detector_index: number;
      function?: string;
      function_description?: string;
      field_name?: string;
      partition_field_value?: string;
      typical?: number[];
      actual?: number[];
      is_interim: boolean;
    }>;
    took_ms: number;
  }> => {
    const params = new URLSearchParams();
    if (options?.hours) params.append('hours', String(options.hours));
    if (options?.minScore) params.append('min_score', String(options.minScore));
    if (options?.jobId) params.append('job_id', options.jobId);
    if (options?.size) params.append('size', String(options.size));
    return fetchJson(`/api/v1/alerts/anomalies?${params}`);
  },

  /**
   * Get anomaly summary stats
   */
  getAnomalyStats: (hours?: number): Promise<{
    total_anomalies_24h: number;
    critical_count: number;
    warning_count: number;
    info_count: number;
    top_services: Array<{ service: string; count: number }>;
    took_ms: number;
  }> => {
    const params = hours ? `?hours=${hours}` : '';
    return fetchJson(`/api/v1/alerts/anomalies/stats${params}`);
  },

  /**
   * Acknowledge an anomaly alert
   */
  acknowledgeAlert: (anomalyId: string, notes?: string): Promise<{ success: boolean; message: string }> => {
    return fetchJson('/api/v1/alerts/acknowledge', {
      method: 'POST',
      body: JSON.stringify({ anomaly_id: anomalyId, notes }),
    });
  },

  /**
   * Search backtest results from ES
   */
  searchBacktests: (options?: { strategyType?: string; symbol?: string; minReturn?: number; minSharpe?: number; size?: number; sortBy?: string }): Promise<{
    total: number;
    results: Array<{
      backtest_id: string;
      strategy_id?: string;
      strategy_name?: string;
      strategy_type?: string;
      symbols: string[];
      completed_at?: string;
      total_return_pct: number;
      sharpe_ratio: number;
      max_drawdown_pct: number;
      win_rate: number;
      total_trades: number;
    }>;
    took_ms: number;
  }> => {
    const params = new URLSearchParams();
    if (options?.strategyType) params.append('strategy_type', options.strategyType);
    if (options?.symbol) params.append('symbol', options.symbol);
    if (options?.minReturn != null) params.append('min_return', String(options.minReturn));
    if (options?.minSharpe != null) params.append('min_sharpe', String(options.minSharpe));
    if (options?.size) params.append('size', String(options.size));
    if (options?.sortBy) params.append('sort_by', options.sortBy);
    return fetchJson(`/api/v1/search/backtests?${params}`);
  },

  /**
   * Get market aggregation stats
   */
  getMarketStats: (symbols: string, days?: number): Promise<{
    symbols: string[];
    days: number;
    stats: Array<{
      symbol: string;
      avg_close: number;
      max_high: number;
      min_low: number;
      total_volume: number;
      data_points: number;
      volatility: number;
    }>;
    took_ms: number;
  }> => {
    const params = new URLSearchParams({ symbols });
    if (days) params.append('days', String(days));
    return fetchJson(`/api/v1/search/market/stats?${params}`);
  },

  /**
   * Search application logs (ELK stack)
   */
  searchLogs: (options?: { q?: string; service?: string; level?: string; hours?: number; size?: number; offset?: number; traceId?: string }): Promise<{
    total: number;
    logs: Array<{
      timestamp: string;
      service: string;
      level: string;
      logger_name?: string;
      message: string;
      trace_id?: string;
      http_method?: string;
      http_path?: string;
      http_status?: number;
      duration_ms?: number;
      error_type?: string;
      error_traceback?: string;
    }>;
    took_ms: number;
  }> => {
    const params = new URLSearchParams();
    if (options?.q) params.append('q', options.q);
    if (options?.service) params.append('service', options.service);
    if (options?.level) params.append('level', options.level);
    if (options?.hours) params.append('hours', String(options.hours));
    if (options?.size) params.append('size', String(options.size));
    if (options?.offset) params.append('offset', String(options.offset));
    if (options?.traceId) params.append('trace_id', options.traceId);
    return fetchJson(`/api/v1/search/logs?${params}`);
  },

  /**
   * Get log level stats
   */
  getLogStats: (hours?: number): Promise<{
    total_logs: number;
    levels: Array<{ level: string; count: number }>;
    services: Array<{ service: string; count: number }>;
    error_rate_percent: number;
    took_ms: number;
  }> => {
    const params = hours ? `?hours=${hours}` : '';
    return fetchJson(`/api/v1/search/logs/stats${params}`);
  },

  /**
   * Get grouped error summary
   */
  getErrorSummary: (hours?: number): Promise<{
    total_errors: number;
    errors: Array<{
      message: string;
      count: number;
      service: string;
      last_seen: string;
    }>;
    took_ms: number;
  }> => {
    const params = hours ? `?hours=${hours}` : '';
    return fetchJson(`/api/v1/search/logs/errors${params}`);
  },
};

// =====================================
// WebSocket URL Helper
// =====================================

export const getWebSocketUrl = (path: string): string => {
  // In the browser, derive WS URL from window.location + backend port
  if (typeof window !== 'undefined') {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    // Extract backend port from WS_BASE_URL config, default to 28001
    try {
      const configured = new URL(WS_BASE_URL);
      const port = configured.port || '28001';
      return `${protocol}//${window.location.hostname}:${port}${path}`;
    } catch {
      return `${protocol}//${window.location.hostname}:28001${path}`;
    }
  }
  // Server-side: use API_BASE_URL
  const wsProtocol = API_BASE_URL.startsWith('https') ? 'wss' : 'ws';
  const wsBase = API_BASE_URL.replace(/^https?/, wsProtocol);
  return `${wsBase}${path}`;
};

export { ApiError };
