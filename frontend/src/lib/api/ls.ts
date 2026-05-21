/**
 * LS Securities API Client - Direct API client for all LS endpoints
 *
 * Provides access to all LS Securities endpoints:
 * - Market (주식 시세/호가)
 * - Chart (차트 데이터)
 * - Ranking (순위/검색)
 * - Invest (재무/기업정보)
 * - Industry (업종)
 * - ELW/ETF/Sector
 * - Overseas (해외주식)
 * - Futures (선물/옵션)
 * - Overseas Futures (해외선물)
 */

import { tokenStorage } from './auth'
import { API_BASE_URL } from './config'

class LsApiError extends Error {
  constructor(
    message: string,
    public status?: number,
    public code?: string
  ) {
    super(message)
    this.name = 'LsApiError'
  }
}

async function fetchLs<T = unknown>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`
  const token = tokenStorage.getAccessToken()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`
  }
  const response = await fetch(url, { ...options, headers, credentials: 'include' })
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}))
    throw new LsApiError(
      errorData.detail || `LS API error: HTTP ${response.status}`,
      response.status,
      errorData.code
    )
  }
  return response.json()
}

function qs(params: Record<string, string | number | undefined>): string {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined && v !== '')
  if (entries.length === 0) return ''
  return '?' + entries.map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`).join('&')
}

/* ─── Market: 주식 시세/호가 ─── */
export const lsMarketApi = {
  getOrderbook: (symbol: string) => fetchLs(`/api/v1/ls/market/orderbook/${symbol}`),
  getPrice: (symbol: string) => fetchLs(`/api/v1/ls/market/price/${symbol}`),
  getMemo: (symbol: string) => fetchLs(`/api/v1/ls/market/memo/${symbol}`),
  getPivot: (symbol: string) => fetchLs(`/api/v1/ls/market/pivot/${symbol}`),
  getAfterHoursVolume: (symbol: string) => fetchLs(`/api/v1/ls/market/after-hours-volume/${symbol}`),
  getTimeTrade: (symbol: string, p?: { count?: number }) => fetchLs(`/api/v1/ls/market/time-trade/${symbol}${qs({ count: p?.count })}`),
  getMinute: (symbol: string) => fetchLs(`/api/v1/ls/market/minute/${symbol}`),
  getPeriod: (symbol: string, p?: { period?: string }) => fetchLs(`/api/v1/ls/market/period/${symbol}${qs({ period: p?.period })}`),
  getTradeChart: (symbol: string) => fetchLs(`/api/v1/ls/market/trade-chart/${symbol}`),
  getDailyTick: (symbol: string) => fetchLs(`/api/v1/ls/market/daily-tick/${symbol}`),
  getManagedStocks: () => fetchLs('/api/v1/ls/market/managed-stocks'),
  getWarningStocks: () => fetchLs('/api/v1/ls/market/warning-stocks'),
  getLowLiquidity: () => fetchLs('/api/v1/ls/market/low-liquidity'),
  getLimitPrices: () => fetchLs('/api/v1/ls/market/limit-prices'),
  getNearLimit: () => fetchLs('/api/v1/ls/market/near-limit'),
  getVolumeSurge: () => fetchLs('/api/v1/ls/market/volume-surge'),
  getPriceBand: (symbol: string) => fetchLs(`/api/v1/ls/market/price-band/${symbol}`),
  getAfterHoursSingle: (symbol: string) => fetchLs(`/api/v1/ls/market/after-hours-single/${symbol}`),
  getAfterHoursExpected: (symbol: string) => fetchLs(`/api/v1/ls/market/after-hours-expected/${symbol}`),
  getForeignInst: (symbol: string) => fetchLs(`/api/v1/ls/market/foreign-inst/${symbol}`),
  getExpectedVolume: () => fetchLs('/api/v1/ls/market/expected-volume'),
  getMultiTime: (p?: { symbols?: string }) => fetchLs(`/api/v1/ls/market/multi-time${qs({ symbols: p?.symbols })}`),
  getCurrent: (symbol: string) => fetchLs(`/api/v1/ls/market/current/${symbol}`),
  getTradeDetail: (symbol: string) => fetchLs(`/api/v1/ls/market/trade-detail/${symbol}`),
  getIndexStocks: (indexCode: string) => fetchLs(`/api/v1/ls/market/index-stocks/${indexCode}`),
}

/* ─── Chart: 주식 차트 ─── */
export const lsChartApi = {
  getInvestorTrade: (p?: { symbol?: string }) => fetchLs(`/api/v1/ls/chart/investor-trade${qs({ symbol: p?.symbol })}`),
  getStock: (symbol: string, p?: { period?: string; count?: number }) => fetchLs(`/api/v1/ls/chart/stock/${symbol}${qs({ period: p?.period, count: p?.count })}`),
  getTick: (symbol: string, p?: { count?: number }) => fetchLs(`/api/v1/ls/chart/tick/${symbol}${qs({ count: p?.count })}`),
  getMinute: (symbol: string, p?: { interval?: number; count?: number }) => fetchLs(`/api/v1/ls/chart/minute/${symbol}${qs({ interval: p?.interval, count: p?.count })}`),
  getWeeklyMonthly: (symbol: string, p?: { period?: string }) => fetchLs(`/api/v1/ls/chart/wm/${symbol}${qs({ period: p?.period })}`),
  getTimeseries: (symbol: string) => fetchLs(`/api/v1/ls/chart/timeseries/${symbol}`),
  getIntraday: (symbol: string) => fetchLs(`/api/v1/ls/chart/intraday/${symbol}`),
  getAllStock: () => fetchLs('/api/v1/ls/chart/all-stock'),
}

/* ─── Ranking: 순위/검색 ─── */
export const lsRankingApi = {
  getPriceChange: (p?: { market?: string }) => fetchLs(`/api/v1/ls/ranking/price-change${qs({ market: p?.market })}`),
  getVolume: (p?: { market?: string }) => fetchLs(`/api/v1/ls/ranking/volume${qs({ market: p?.market })}`),
  getAmount: (p?: { market?: string }) => fetchLs(`/api/v1/ls/ranking/amount${qs({ market: p?.market })}`),
  getChangeRatio: () => fetchLs('/api/v1/ls/ranking/change-ratio'),
  getPriceSurge: () => fetchLs('/api/v1/ls/ranking/price-surge'),
  getPriceDrop: () => fetchLs('/api/v1/ls/ranking/price-drop'),
  getExpectedVolume: () => fetchLs('/api/v1/ls/ranking/expected-volume'),
  getTickCount: () => fetchLs('/api/v1/ls/ranking/tick-count'),
  getJiga: () => fetchLs('/api/v1/ls/ranking/jiga'),
  getThemeGroup: () => fetchLs('/api/v1/ls/ranking/theme-group'),
  getThemeSearch: (keyword: string) => fetchLs(`/api/v1/ls/ranking/theme-search/${encodeURIComponent(keyword)}`),
  getGroupList: () => fetchLs('/api/v1/ls/ranking/group-list'),
  getStockSearch: (keyword: string) => fetchLs(`/api/v1/ls/ranking/stock-search/${encodeURIComponent(keyword)}`),
  getConditionSearch: () => fetchLs('/api/v1/ls/ranking/condition-search'),
  getConditionSearchV2: () => fetchLs('/api/v1/ls/ranking/condition-search-v2'),
  getConditionList: () => fetchLs('/api/v1/ls/ranking/condition-list'),
}

/* ─── Invest: 재무/기업정보 ─── */
export const lsInvestApi = {
  getFinancial: (symbol: string) => fetchLs(`/api/v1/ls/invest/financial/${symbol}`),
  getFinancialRatio: (symbol: string) => fetchLs(`/api/v1/ls/invest/financial-ratio/${symbol}`),
  getCompany: (symbol: string) => fetchLs(`/api/v1/ls/invest/company/${symbol}`),
  getTheme: (symbol: string) => fetchLs(`/api/v1/ls/invest/theme/${symbol}`),
  getNews: (symbol: string) => fetchLs(`/api/v1/ls/invest/news/${symbol}`),
  getConsensus: (symbol: string) => fetchLs(`/api/v1/ls/invest/consensus/${symbol}`),
  getCredit: (symbol: string) => fetchLs(`/api/v1/ls/invest/credit/${symbol}`),
}

/* ─── Industry: 업종 ─── */
export const lsIndustryApi = {
  getPrice: (upcode: string) => fetchLs(`/api/v1/ls/industry/price/${upcode}`),
  getMaster: () => fetchLs('/api/v1/ls/industry/master'),
  getTime: (upcode: string) => fetchLs(`/api/v1/ls/industry/time/${upcode}`),
  getList: () => fetchLs('/api/v1/ls/industry/list'),
  getCompare: () => fetchLs('/api/v1/ls/industry/compare'),
  getChartInvest: (upcode: string) => fetchLs(`/api/v1/ls/industry/chart-invest/${upcode}`),
  getTickChart: (upcode: string) => fetchLs(`/api/v1/ls/industry/tick-chart/${upcode}`),
  getMinuteChart: (upcode: string) => fetchLs(`/api/v1/ls/industry/minute-chart/${upcode}`),
  getDailyChart: (upcode: string) => fetchLs(`/api/v1/ls/industry/daily-chart/${upcode}`),
}

/* ─── Etc: 공매도, 증권사, 뉴스, ELW, ETF, 섹터 ─── */
export const lsEtcApi = {
  getShortSell: (symbol: string) => fetchLs(`/api/v1/ls/etc/short-sell/${symbol}`),
  getBrokerTrade: (symbol: string) => fetchLs(`/api/v1/ls/etc/broker-trade/${symbol}`),
  getNews: () => fetchLs('/api/v1/ls/etc/news'),
  getStockMaster: () => fetchLs('/api/v1/ls/etc/stock-master'),
  // ELW
  elw: {
    getCurrent: (symbol: string) => fetchLs(`/api/v1/ls/etc/elw/current/${symbol}`),
    getOrderbook: (symbol: string) => fetchLs(`/api/v1/ls/etc/elw/orderbook/${symbol}`),
    getTimeTrade: (symbol: string) => fetchLs(`/api/v1/ls/etc/elw/time-trade/${symbol}`),
    getInvestInfo: (symbol: string) => fetchLs(`/api/v1/ls/etc/elw/invest-info/${symbol}`),
    getLpOrderbook: (symbol: string) => fetchLs(`/api/v1/ls/etc/elw/lp-orderbook/${symbol}`),
    getSensitivity: (symbol: string) => fetchLs(`/api/v1/ls/etc/elw/sensitivity/${symbol}`),
    getCompare: (symbol: string) => fetchLs(`/api/v1/ls/etc/elw/compare/${symbol}`),
    search: () => fetchLs('/api/v1/ls/etc/elw/search'),
    getVolumeRank: () => fetchLs('/api/v1/ls/etc/elw/volume-rank'),
    getPortfolioLp: (symbol: string) => fetchLs(`/api/v1/ls/etc/elw/portfolio-lp/${symbol}`),
    getMaster: () => fetchLs('/api/v1/ls/etc/elw/master'),
    getUnderlying: () => fetchLs('/api/v1/ls/etc/elw/underlying'),
  },
  // ETF
  etf: {
    getCurrent: (symbol: string) => fetchLs(`/api/v1/ls/etc/etf/current/${symbol}`),
    getTimeTrade: (symbol: string) => fetchLs(`/api/v1/ls/etc/etf/time-trade/${symbol}`),
    getNav: (symbol: string) => fetchLs(`/api/v1/ls/etc/etf/nav/${symbol}`),
    getComponents: (symbol: string) => fetchLs(`/api/v1/ls/etc/etf/components/${symbol}`),
    getTrackingError: (symbol: string) => fetchLs(`/api/v1/ls/etc/etf/tracking-error/${symbol}`),
  },
  // Sector
  sector: {
    getList: () => fetchLs('/api/v1/ls/etc/sector/list'),
    getStocks: (sectorCode: string) => fetchLs(`/api/v1/ls/etc/sector/stocks/${sectorCode}`),
    getPrice: (sectorCode: string) => fetchLs(`/api/v1/ls/etc/sector/price/${sectorCode}`),
    getMaster: () => fetchLs('/api/v1/ls/etc/sector/master'),
  },
}

/* ─── Overseas: 해외주식 ─── */
export const lsOverseasApi = {
  getPrice: (symbol: string) => fetchLs(`/api/v1/ls/overseas/price/${symbol}`),
  search: (p?: { keyword?: string }) => fetchLs(`/api/v1/ls/overseas/search${qs({ keyword: p?.keyword })}`),
  getMaster: (symbol: string) => fetchLs(`/api/v1/ls/overseas/master/${symbol}`),
  getTickChart: (symbol: string) => fetchLs(`/api/v1/ls/overseas/tick-chart/${symbol}`),
  getMinuteChart: (symbol: string) => fetchLs(`/api/v1/ls/overseas/minute-chart/${symbol}`),
  getDailyChart: (symbol: string) => fetchLs(`/api/v1/ls/overseas/daily-chart/${symbol}`),
  getAdjustedChart: (symbol: string) => fetchLs(`/api/v1/ls/overseas/adjusted-chart/${symbol}`),
}

/* ─── Futures: 국내 선물/옵션 ─── */
export const lsFuturesApi = {
  getPrice: (symbol: string) => fetchLs(`/api/v1/ls/futures/price/${symbol}`),
  getOrderbook: (symbol: string) => fetchLs(`/api/v1/ls/futures/orderbook/${symbol}`),
  getOptionPrice: (symbol: string) => fetchLs(`/api/v1/ls/futures/option-price/${symbol}`),
  getTimeTrade: (symbol: string) => fetchLs(`/api/v1/ls/futures/time-trade/${symbol}`),
  getSpread: (symbol: string) => fetchLs(`/api/v1/ls/futures/spread/${symbol}`),
  getOptionVolumeRank: () => fetchLs('/api/v1/ls/futures/option-volume-rank'),
  getOptionTheory: (symbol: string) => fetchLs(`/api/v1/ls/futures/option-theory/${symbol}`),
  getOptionSpread: (symbol: string) => fetchLs(`/api/v1/ls/futures/option-spread/${symbol}`),
  getOptionOi: () => fetchLs('/api/v1/ls/futures/option-oi'),
  getOptionGreeks: (symbol: string) => fetchLs(`/api/v1/ls/futures/option-greeks/${symbol}`),
  getOptionMatrix: () => fetchLs('/api/v1/ls/futures/option-matrix'),
  getOptionCallput: () => fetchLs('/api/v1/ls/futures/option-callput'),
  getMinute: (symbol: string) => fetchLs(`/api/v1/ls/futures/minute/${symbol}`),
  getMaster: () => fetchLs('/api/v1/ls/futures/master'),
  getOptionMaster: () => fetchLs('/api/v1/ls/futures/option-master'),
  getMiniFutureMaster: () => fetchLs('/api/v1/ls/futures/mini-future-master'),
  getStockFutureMaster: () => fetchLs('/api/v1/ls/futures/stock-future-master'),
  getCodes: () => fetchLs('/api/v1/ls/futures/codes'),
  getCommodityCodes: () => fetchLs('/api/v1/ls/futures/commodity-codes'),
  getInvestor: () => fetchLs('/api/v1/ls/futures/investor'),
  getInvestorTime: () => fetchLs('/api/v1/ls/futures/investor-time'),
  getDailyChart: (symbol: string) => fetchLs(`/api/v1/ls/futures/daily-chart/${symbol}`),
  getTickChart: (symbol: string) => fetchLs(`/api/v1/ls/futures/tick-chart/${symbol}`),
  getMinuteChart: (symbol: string) => fetchLs(`/api/v1/ls/futures/minute-chart/${symbol}`),
  getDailyChartV2: (symbol: string) => fetchLs(`/api/v1/ls/futures/daily-chart-v2/${symbol}`),
  getOptionSensitivityChart: () => fetchLs('/api/v1/ls/futures/option-sensitivity-chart'),
  getMarketTime: () => fetchLs('/api/v1/ls/futures/market-time'),
}

/* ─── Overseas Futures: 해외선물/옵션 ─── */
export const lsOverseasFuturesApi = {
  getMaster: (symbol: string) => fetchLs(`/api/v1/ls/overseas-futures/master/${symbol}`),
  getPrice: (symbol: string) => fetchLs(`/api/v1/ls/overseas-futures/price/${symbol}`),
  getOrderbook: (symbol: string) => fetchLs(`/api/v1/ls/overseas-futures/orderbook/${symbol}`),
  getTrade: (symbol: string) => fetchLs(`/api/v1/ls/overseas-futures/trade/${symbol}`),
  getDaily: (symbol: string) => fetchLs(`/api/v1/ls/overseas-futures/daily/${symbol}`),
  getTimeTrade: (symbol: string) => fetchLs(`/api/v1/ls/overseas-futures/time-trade/${symbol}`),
  getOptionPrice: (symbol: string) => fetchLs(`/api/v1/ls/overseas-futures/option-price/${symbol}`),
  getOptionDaily: (symbol: string) => fetchLs(`/api/v1/ls/overseas-futures/option-daily/${symbol}`),
  getSummary: () => fetchLs('/api/v1/ls/overseas-futures/summary'),
  search: () => fetchLs('/api/v1/ls/overseas-futures/search'),
  getOptionMaster: (symbol: string) => fetchLs(`/api/v1/ls/overseas-futures/option-master/${symbol}`),
  getInvestor: () => fetchLs('/api/v1/ls/overseas-futures/investor'),
  getOi: (symbol: string) => fetchLs(`/api/v1/ls/overseas-futures/oi/${symbol}`),
  getPriceV2: (symbol: string) => fetchLs(`/api/v1/ls/overseas-futures/price-v2/${symbol}`),
  getTickChart: (symbol: string) => fetchLs(`/api/v1/ls/overseas-futures/tick-chart/${symbol}`),
  getMinuteChart: (symbol: string) => fetchLs(`/api/v1/ls/overseas-futures/minute-chart/${symbol}`),
  getDayweekChart: (symbol: string) => fetchLs(`/api/v1/ls/overseas-futures/dayweek-chart/${symbol}`),
  getSpreadChart: (symbol: string) => fetchLs(`/api/v1/ls/overseas-futures/spread-chart/${symbol}`),
}

/* ─── Investor/Flow (from multiple categories) ─── */
export const lsInvestorApi = {
  getMarketInvestor: () => fetchLs('/api/v1/ls/chart/investor-trade'),
  getForeignInst: (symbol: string) => fetchLs(`/api/v1/ls/market/foreign-inst/${symbol}`),
}
