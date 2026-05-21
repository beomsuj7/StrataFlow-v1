/**
 * Shared Query Keys & Type Utilities
 *
 * Central registry of cache keys used by all React Query hooks.
 * Import this from domain‐specific hook files.
 */
import type { UseQueryOptions } from '@tanstack/react-query';
import type {
  HistoricalDataRequest,
  ScannerRequest,
} from '@/types/api-types';

// =====================================
// Query Keys (for cache management)
// =====================================

export const queryKeys = {
  // Stock queries
  stockSummaries: (limit?: number) => ['stocks', 'summaries', limit] as const,
  stockPrices: (symbol: string, limit?: number) => ['stocks', symbol, 'prices', limit] as const,
  stockIndicators: (symbol: string, limit?: number) => ['stocks', symbol, 'indicators', limit] as const,
  stockFinancials: (symbol: string, reportType?: string) => ['stocks', symbol, 'financials', reportType] as const,
  stockCorporateActions: (symbol: string, actionType?: string) => ['stocks', symbol, 'corporate-actions', actionType] as const,
  earningsSummary: (symbol: string, year: number, quarter: number) => ['stocks', symbol, 'earnings-summary', year, quarter] as const,
  disclosures: (symbol: string) => ['stocks', symbol, 'disclosures'] as const,
  symbolMappings: (query: string) => ['stocks', 'mappings', query] as const,
  stockQuote: (symbol: string) => ['stocks', symbol, 'quote'] as const,
  historicalData: (request: HistoricalDataRequest) => ['stocks', 'historical', request] as const,
  stockHistory: (symbol: string, timeframe?: string) => ['stocks', symbol, 'history', timeframe ?? 'D'] as const,
  
  // Search queries
  searchStocks: (query: string, limit?: number) => ['search', 'stocks', query, limit] as const,
  topMovers: (limit?: number) => ['search', 'movers', limit] as const,
  
  // Trading queries
  accountBalance: () => ['trading', 'balance'] as const,
  openOrders: () => ['trading', 'orders', 'open'] as const,
  orderHistory: (limit?: number) => ['trading', 'orders', 'history', limit] as const,
  positions: () => ['trading', 'positions'] as const,
  journal: (symbol?: string, strategy?: string) => ['trading', 'journal', symbol, strategy] as const,
  portfolio: () => ['portfolio'] as const,
  
  // Market queries
  marketOverview: () => ['market', 'overview'] as const,
  topGainers: (limit?: number) => ['market', 'gainers', limit] as const,
  topLosers: (limit?: number) => ['market', 'losers', limit] as const,
  mostActive: (limit?: number) => ['market', 'active', limit] as const,
  scanStocks: (filters: ScannerRequest, limit?: number) => ['market', 'scanner', filters, limit] as const,
  economicCalendar: (startDate?: string, endDate?: string, category?: string) => ['market', 'calendar', startDate, endDate, category] as const,
  institutionalFlow: (symbol?: string, days?: number) => ['market', 'institutional-flow', symbol, days] as const,
  marketStatus: () => ['market', 'status'] as const,
  volatility: (symbol: string) => ['market', 'volatility', symbol] as const,
  marketSentiment: () => ['market', 'sentiment'] as const,
  sectors: () => ['market', 'sectors'] as const,
  sectorRotation: () => ['market', 'sector-rotation'] as const,
  multiTimeframe: (symbol: string, timeframes: string[]) => ['market', 'multi-timeframe', symbol, timeframes] as const,
  
  // Strategy queries
  strategies: () => ['strategies'] as const,
  strategy: (id: string) => ['strategies', id] as const,
  strategyPerformance: (id: string) => ['strategies', id, 'performance'] as const,
  backtestResults: (backtestId: string) => ['backtest', backtestId] as const,
  systemLogs: (limit?: number) => ['system', 'logs', limit] as const,
  
  // System queries
  health: () => ['system', 'health'] as const,
  crawlerLogs: (limit?: number) => ['system', 'crawler', 'logs', limit] as const,
  systemMetrics: () => ['system', 'metrics'] as const,

  // Alert queries
  alertSummary: () => ['alerts', 'summary'] as const,
  alerts: (filter?: string) => ['alerts', 'list', filter] as const,
  alert: (id: number) => ['alerts', id] as const,

  // Note / Journal queries
  noteSummary: () => ['notes', 'summary'] as const,
  notes: (search?: string, noteType?: string | null) => ['notes', 'list', search, noteType] as const,
  note: (id: number) => ['notes', id] as const,

  // Portfolio analytics queries
  portfolioRisk: (lookbackDays?: number) => ['portfolio', 'risk', lookbackDays] as const,
  tradeMarkers: (symbol: string) => ['portfolio', 'trade-markers', symbol] as const,

  // Market data queries (extended)
  orderBook: (symbol: string) => ['market', 'orderbook', symbol] as const,
  backtestHistory: (limit?: number) => ['backtest', 'history', limit] as const,

  // News queries (crawler)
  latestNews: (page: number, hours: number) => ['news', 'latest', page, hours] as const,
  trendingNews: (hours: number) => ['news', 'trending', hours] as const,
  searchNews: (keyword?: string, symbol?: string, page?: number, hours?: number) =>
    ['news', 'search', keyword, symbol, page, hours] as const,
  sentimentSummary: (symbol: string, days?: number) =>
    ['sentiment', 'summary', symbol, days] as const,
  sentimentTimeseries: (symbol: string, days?: number, interval?: string) =>
    ['sentiment', 'timeseries', symbol, days, interval] as const,
  equityCurve: (days?: number) => ['reports', 'equity-curve', days] as const,

  // Admin DLQ queries
  dlqTasks: () => ['admin', 'dlq', 'tasks'] as const,

  // User / Settings queries
  userProfile: () => ['user', 'profile'] as const,
  userPreferences: () => ['user', 'preferences'] as const,

  // Reporting queries
  pnlReport: (startDate?: string, endDate?: string) => ['reports', 'pnl', startDate, endDate] as const,
  feeReport: (startDate?: string, endDate?: string) => ['reports', 'fees', startDate, endDate] as const,
  balanceHistory: (days?: number) => ['reports', 'balance-history', days] as const,
  investmentPnLCalendar: (startDate?: string, endDate?: string) => ['reports', 'investment-pnl-calendar', startDate, endDate] as const,

  // System extended queries
  detailedHealth: () => ['system', 'health', 'detailed'] as const,
  systemConnections: () => ['system', 'connections'] as const,
  systemAlerts: (level?: string) => ['system', 'alerts', level] as const,
  metricsSummary: () => ['system', 'metrics', 'summary'] as const,

  // Circuit breaker queries
  circuitBreakerStatus: () => ['circuit-breaker', 'status'] as const,
  circuitBreakerHealth: () => ['circuit-breaker', 'health'] as const,
  circuitBreakerEvents: (limit?: number) => ['circuit-breaker', 'events', limit] as const,
  tradingLockStatus: () => ['circuit-breaker', 'trading-lock'] as const,

  // Bot queries
  botStatus: () => ['bot', 'status'] as const,
  botMode: () => ['bot', 'mode'] as const,
  botPositions: () => ['bot', 'positions'] as const,
  botJournal: (limit?: number, offset?: number) => ['bot', 'journal', limit, offset] as const,
  botSentiment: () => ['bot', 'sentiment'] as const,
  botRiskStatus: () => ['bot', 'risk-status'] as const,
  botAlgorithms: () => ['bot', 'algorithms'] as const,

  // Calculator queries
  feeSchedule: () => ['calculator', 'fee-schedule'] as const,

  // Notification queries
  notificationSettings: () => ['notifications', 'settings'] as const,

  // Prediction queries (AI ensemble scoring, forecasting, anomaly detection)
  predictionScore: (symbol: string) => ['prediction', 'score', symbol] as const,
  predictionBatchScores: (symbols: string[]) => ['prediction', 'batch', ...symbols] as const,
  predictionForecast: (symbol: string, days?: number) => ['prediction', 'forecast', symbol, days ?? 5] as const,
  predictionAnomalies: (symbol: string) => ['prediction', 'anomalies', symbol] as const,
};

/**
 * Partial query options that omit queryKey and queryFn
 * (those are provided by each hook internally).
 */
export type QueryOpts<T = unknown> = Omit<UseQueryOptions<T>, 'queryKey' | 'queryFn'>;
