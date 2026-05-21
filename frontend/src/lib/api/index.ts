/**
 * API Module Index - Central export point for all API clients
 * 
 * Import all APIs from a single location:
 * ```
 * import { authApi, stockApi, marketApi, tradingApi } from '@/lib/api';
 * ```
 */

// Re-export commonly used functions
export { tokenStorage, authApi, AuthError } from './auth';
export {
  stockApi,
  accountApi,
  tradingApi,
  marketApi,
  strategyApi,
  calculatorApi,
  adminApi,
  circuitBreakerApi,
  systemApi,
  healthCheck,
  botApi,
  botApi as backendBotApi,
  botGatewayApi,
  newsSearchApi,
  marketDataApi,
  reportingApi,
  portfolioApi,
  exportApi,
  logsApi,
  userApi,
  watchlistApi,
  alertsApi,
  esAlertsApi,
  ApiError,
} from './client';
export { aiApi } from './ai';
export { crawlerApi, crawlerAdminApi, CrawlerApiError } from './crawler';
export { botApi as tradingBotApi, BotApiError } from './bot';
export { kisDomesticApi, kisBondApi, kisFuturesApi, kisOverseasApi, kisElwApi, kisEtfApi, KisApiError } from './kis';
