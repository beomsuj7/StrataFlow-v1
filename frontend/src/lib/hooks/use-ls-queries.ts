/**
 * LS Securities API React Query Hooks
 *
 * Domain-specific hooks for all LS Securities endpoints.
 * Uses the LS API client from @/lib/api/ls.
 */
import { useQuery } from '@tanstack/react-query'
import {
  lsMarketApi,
  lsChartApi,
  lsRankingApi,
  lsInvestApi,
  lsIndustryApi,
  lsEtcApi,
  lsOverseasApi,
  lsFuturesApi,
  lsOverseasFuturesApi,
} from '@/lib/api/ls'
import type { QueryOpts } from './query-keys'

// =====================================
// Query Keys
// =====================================

export const lsQueryKeys = {
  // Market
  orderbook: (symbol: string) => ['ls', 'market', 'orderbook', symbol] as const,
  price: (symbol: string) => ['ls', 'market', 'price', symbol] as const,
  pivot: (symbol: string) => ['ls', 'market', 'pivot', symbol] as const,
  afterHoursVolume: (symbol: string) => ['ls', 'market', 'after-hours-volume', symbol] as const,
  timeTrade: (symbol: string) => ['ls', 'market', 'time-trade', symbol] as const,
  minute: (symbol: string) => ['ls', 'market', 'minute', symbol] as const,
  tradeChart: (symbol: string) => ['ls', 'market', 'trade-chart', symbol] as const,
  managedStocks: () => ['ls', 'market', 'managed-stocks'] as const,
  warningStocks: () => ['ls', 'market', 'warning-stocks'] as const,
  lowLiquidity: () => ['ls', 'market', 'low-liquidity'] as const,
  volumeSurge: () => ['ls', 'market', 'volume-surge'] as const,
  afterHoursExpected: (symbol: string) => ['ls', 'market', 'after-hours-expected', symbol] as const,
  foreignInst: (symbol: string) => ['ls', 'market', 'foreign-inst', symbol] as const,
  expectedVolume: () => ['ls', 'market', 'expected-volume'] as const,
  tradeDetail: (symbol: string) => ['ls', 'market', 'trade-detail', symbol] as const,

  // Chart
  stockChart: (symbol: string, period?: string) => ['ls', 'chart', 'stock', symbol, period] as const,
  tickChart: (symbol: string) => ['ls', 'chart', 'tick', symbol] as const,
  minuteChart: (symbol: string, interval?: number) => ['ls', 'chart', 'minute', symbol, interval] as const,
  weeklyMonthlyChart: (symbol: string, period?: string) => ['ls', 'chart', 'wm', symbol, period] as const,

  // Ranking
  priceChange: (market?: string) => ['ls', 'ranking', 'price-change', market] as const,
  volumeRank: (market?: string) => ['ls', 'ranking', 'volume', market] as const,
  amountRank: (market?: string) => ['ls', 'ranking', 'amount', market] as const,
  priceSurge: () => ['ls', 'ranking', 'price-surge'] as const,
  priceDrop: () => ['ls', 'ranking', 'price-drop'] as const,
  tickCount: () => ['ls', 'ranking', 'tick-count'] as const,
  jiga: () => ['ls', 'ranking', 'jiga'] as const,
  themeGroup: () => ['ls', 'ranking', 'theme-group'] as const,
  themeSearch: (keyword: string) => ['ls', 'ranking', 'theme-search', keyword] as const,
  conditionList: () => ['ls', 'ranking', 'condition-list'] as const,
  conditionSearchV2: () => ['ls', 'ranking', 'condition-search-v2'] as const,

  // Invest
  financial: (symbol: string) => ['ls', 'invest', 'financial', symbol] as const,
  financialRatio: (symbol: string) => ['ls', 'invest', 'financial-ratio', symbol] as const,
  company: (symbol: string) => ['ls', 'invest', 'company', symbol] as const,
  theme: (symbol: string) => ['ls', 'invest', 'theme', symbol] as const,
  news: (symbol: string) => ['ls', 'invest', 'news', symbol] as const,
  consensus: (symbol: string) => ['ls', 'invest', 'consensus', symbol] as const,
  credit: (symbol: string) => ['ls', 'invest', 'credit', symbol] as const,

  // Industry
  industryList: () => ['ls', 'industry', 'list'] as const,
  industryMaster: () => ['ls', 'industry', 'master'] as const,
  industryPrice: (upcode: string) => ['ls', 'industry', 'price', upcode] as const,
  industryDailyChart: (upcode: string) => ['ls', 'industry', 'daily-chart', upcode] as const,
  industryCompare: () => ['ls', 'industry', 'compare'] as const,

  // Etc
  shortSell: (symbol: string) => ['ls', 'etc', 'short-sell', symbol] as const,
  brokerTrade: (symbol: string) => ['ls', 'etc', 'broker-trade', symbol] as const,
  lsNews: () => ['ls', 'etc', 'news'] as const,

  // ELW
  elwCurrent: (symbol: string) => ['ls', 'elw', 'current', symbol] as const,
  elwSensitivity: (symbol: string) => ['ls', 'elw', 'sensitivity', symbol] as const,
  elwSearch: () => ['ls', 'elw', 'search'] as const,
  elwVolumeRank: () => ['ls', 'elw', 'volume-rank'] as const,
  elwUnderlying: () => ['ls', 'elw', 'underlying'] as const,

  // ETF
  etfCurrent: (symbol: string) => ['ls', 'etf', 'current', symbol] as const,
  etfNav: (symbol: string) => ['ls', 'etf', 'nav', symbol] as const,
  etfComponents: (symbol: string) => ['ls', 'etf', 'components', symbol] as const,
  etfTrackingError: (symbol: string) => ['ls', 'etf', 'tracking-error', symbol] as const,

  // Sector
  sectorList: () => ['ls', 'sector', 'list'] as const,
  sectorStocks: (code: string) => ['ls', 'sector', 'stocks', code] as const,
  sectorPrice: (code: string) => ['ls', 'sector', 'price', code] as const,

  // Overseas
  overseasPrice: (symbol: string) => ['ls', 'overseas', 'price', symbol] as const,
  overseasDailyChart: (symbol: string) => ['ls', 'overseas', 'daily-chart', symbol] as const,

  // Futures
  futuresPrice: (symbol: string) => ['ls', 'futures', 'price', symbol] as const,
  futuresOrderbook: (symbol: string) => ['ls', 'futures', 'orderbook', symbol] as const,
  optionMatrix: () => ['ls', 'futures', 'option-matrix'] as const,
  optionGreeks: (symbol: string) => ['ls', 'futures', 'option-greeks', symbol] as const,
  optionOi: () => ['ls', 'futures', 'option-oi'] as const,
  futuresInvestor: () => ['ls', 'futures', 'investor'] as const,
  futuresMaster: () => ['ls', 'futures', 'master'] as const,

  // Overseas Futures
  overseasFuturesPrice: (symbol: string) => ['ls', 'overseas-futures', 'price', symbol] as const,
  overseasFuturesSummary: () => ['ls', 'overseas-futures', 'summary'] as const,
  overseasFuturesSearch: () => ['ls', 'overseas-futures', 'search'] as const,
}

// =====================================
// Market Hooks
// =====================================

export function useLsOrderbook(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.orderbook(symbol), queryFn: () => lsMarketApi.getOrderbook(symbol), enabled: !!symbol, ...opts })
}

export function useLsPrice(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.price(symbol), queryFn: () => lsMarketApi.getPrice(symbol), enabled: !!symbol, ...opts })
}

export function useLsPivot(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.pivot(symbol), queryFn: () => lsMarketApi.getPivot(symbol), enabled: !!symbol, ...opts })
}

export function useLsTimeTrade(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.timeTrade(symbol), queryFn: () => lsMarketApi.getTimeTrade(symbol), enabled: !!symbol, ...opts })
}

export function useLsTradeChart(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.tradeChart(symbol), queryFn: () => lsMarketApi.getTradeChart(symbol), enabled: !!symbol, ...opts })
}

export function useLsVolumeSurge(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.volumeSurge(), queryFn: () => lsMarketApi.getVolumeSurge(), ...opts })
}

export function useLsAfterHoursExpected(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.afterHoursExpected(symbol), queryFn: () => lsMarketApi.getAfterHoursExpected(symbol), enabled: !!symbol, ...opts })
}

export function useLsForeignInst(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.foreignInst(symbol), queryFn: () => lsMarketApi.getForeignInst(symbol), enabled: !!symbol, ...opts })
}

export function useLsTradeDetail(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.tradeDetail(symbol), queryFn: () => lsMarketApi.getTradeDetail(symbol), enabled: !!symbol, ...opts })
}

// Alias for trade strength (체결강도) — backed by tradeDetail API
export function useLsTradeStrength(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.tradeDetail(symbol), queryFn: () => lsMarketApi.getTradeDetail(symbol), enabled: !!symbol, ...opts })
}

export function useLsExpectedVolume(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.expectedVolume(), queryFn: () => lsMarketApi.getExpectedVolume(), ...opts })
}

export function useLsManagedStocks(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.managedStocks(), queryFn: () => lsMarketApi.getManagedStocks(), ...opts })
}

export function useLsWarningStocks(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.warningStocks(), queryFn: () => lsMarketApi.getWarningStocks(), ...opts })
}

// =====================================
// Chart Hooks
// =====================================

export function useLsStockChart(symbol: string, period?: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.stockChart(symbol, period), queryFn: () => lsChartApi.getStock(symbol, { period }), enabled: !!symbol, ...opts })
}

export function useLsTickChart(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.tickChart(symbol), queryFn: () => lsChartApi.getTick(symbol), enabled: !!symbol, ...opts })
}

export function useLsMinuteChart(symbol: string, interval?: number, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.minuteChart(symbol, interval), queryFn: () => lsChartApi.getMinute(symbol, { interval }), enabled: !!symbol, ...opts })
}

export function useLsWeeklyMonthlyChart(symbol: string, period?: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.weeklyMonthlyChart(symbol, period), queryFn: () => lsChartApi.getWeeklyMonthly(symbol, { period }), enabled: !!symbol, ...opts })
}

// =====================================
// Ranking Hooks
// =====================================

export function useLsPriceChange(market?: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.priceChange(market), queryFn: () => lsRankingApi.getPriceChange({ market }), ...opts })
}

export function useLsVolumeRank(market?: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.volumeRank(market), queryFn: () => lsRankingApi.getVolume({ market }), ...opts })
}

export function useLsAmountRank(market?: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.amountRank(market), queryFn: () => lsRankingApi.getAmount({ market }), ...opts })
}

export function useLsPriceSurge(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.priceSurge(), queryFn: () => lsRankingApi.getPriceSurge(), ...opts })
}

export function useLsPriceDrop(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.priceDrop(), queryFn: () => lsRankingApi.getPriceDrop(), ...opts })
}

export function useLsTickCount(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.tickCount(), queryFn: () => lsRankingApi.getTickCount(), ...opts })
}

export function useLsJiga(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.jiga(), queryFn: () => lsRankingApi.getJiga(), ...opts })
}

export function useLsThemeGroup(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.themeGroup(), queryFn: () => lsRankingApi.getThemeGroup(), ...opts })
}

export function useLsThemeSearch(keyword: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.themeSearch(keyword), queryFn: () => lsRankingApi.getThemeSearch(keyword), enabled: !!keyword, ...opts })
}

export function useLsConditionList(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.conditionList(), queryFn: () => lsRankingApi.getConditionList(), ...opts })
}

// =====================================
// Invest Hooks
// =====================================

export function useLsFinancial(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.financial(symbol), queryFn: () => lsInvestApi.getFinancial(symbol), enabled: !!symbol, ...opts })
}

export function useLsFinancialRatio(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.financialRatio(symbol), queryFn: () => lsInvestApi.getFinancialRatio(symbol), enabled: !!symbol, ...opts })
}

export function useLsCompany(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.company(symbol), queryFn: () => lsInvestApi.getCompany(symbol), enabled: !!symbol, ...opts })
}

export function useLsNewsStock(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.news(symbol), queryFn: () => lsInvestApi.getNews(symbol), enabled: !!symbol, ...opts })
}

export function useLsConsensus(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.consensus(symbol), queryFn: () => lsInvestApi.getConsensus(symbol), enabled: !!symbol, ...opts })
}

export function useLsCredit(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.credit(symbol), queryFn: () => lsInvestApi.getCredit(symbol), enabled: !!symbol, ...opts })
}

// =====================================
// Industry Hooks
// =====================================

export function useLsIndustryList(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.industryList(), queryFn: () => lsIndustryApi.getList(), ...opts })
}

export function useLsIndustryMaster(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.industryMaster(), queryFn: () => lsIndustryApi.getMaster(), ...opts })
}

export function useLsIndustryPrice(upcode: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.industryPrice(upcode), queryFn: () => lsIndustryApi.getPrice(upcode), enabled: !!upcode, ...opts })
}

export function useLsIndustryDailyChart(upcode: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.industryDailyChart(upcode), queryFn: () => lsIndustryApi.getDailyChart(upcode), enabled: !!upcode, ...opts })
}

export function useLsIndustryCompare(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.industryCompare(), queryFn: () => lsIndustryApi.getCompare(), ...opts })
}

// =====================================
// Etc Hooks (Short sell, Broker, News)
// =====================================

export function useLsShortSell(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.shortSell(symbol), queryFn: () => lsEtcApi.getShortSell(symbol), enabled: !!symbol, ...opts })
}

export function useLsBrokerTrade(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.brokerTrade(symbol), queryFn: () => lsEtcApi.getBrokerTrade(symbol), enabled: !!symbol, ...opts })
}

export function useLsNews(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.lsNews(), queryFn: () => lsEtcApi.getNews(), ...opts })
}

// =====================================
// ELW Hooks
// =====================================

export function useLsElwCurrent(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.elwCurrent(symbol), queryFn: () => lsEtcApi.elw.getCurrent(symbol), enabled: !!symbol, ...opts })
}

export function useLsElwSensitivity(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.elwSensitivity(symbol), queryFn: () => lsEtcApi.elw.getSensitivity(symbol), enabled: !!symbol, ...opts })
}

export function useLsElwSearch(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.elwSearch(), queryFn: () => lsEtcApi.elw.search(), ...opts })
}

export function useLsElwVolumeRank(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.elwVolumeRank(), queryFn: () => lsEtcApi.elw.getVolumeRank(), ...opts })
}

export function useLsElwUnderlying(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.elwUnderlying(), queryFn: () => lsEtcApi.elw.getUnderlying(), ...opts })
}

// =====================================
// ETF Hooks
// =====================================

export function useLsEtfCurrent(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.etfCurrent(symbol), queryFn: () => lsEtcApi.etf.getCurrent(symbol), enabled: !!symbol, ...opts })
}

export function useLsEtfNav(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.etfNav(symbol), queryFn: () => lsEtcApi.etf.getNav(symbol), enabled: !!symbol, ...opts })
}

export function useLsEtfComponents(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.etfComponents(symbol), queryFn: () => lsEtcApi.etf.getComponents(symbol), enabled: !!symbol, ...opts })
}

export function useLsEtfTrackingError(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.etfTrackingError(symbol), queryFn: () => lsEtcApi.etf.getTrackingError(symbol), enabled: !!symbol, ...opts })
}

// =====================================
// Sector Hooks
// =====================================

export function useLsSectorList(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.sectorList(), queryFn: () => lsEtcApi.sector.getList(), ...opts })
}

export function useLsSectorStocks(code: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.sectorStocks(code), queryFn: () => lsEtcApi.sector.getStocks(code), enabled: !!code, ...opts })
}

export function useLsSectorPrice(code: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.sectorPrice(code), queryFn: () => lsEtcApi.sector.getPrice(code), enabled: !!code, ...opts })
}

// =====================================
// Overseas Hooks
// =====================================

export function useLsOverseasPrice(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.overseasPrice(symbol), queryFn: () => lsOverseasApi.getPrice(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasDailyChart(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.overseasDailyChart(symbol), queryFn: () => lsOverseasApi.getDailyChart(symbol), enabled: !!symbol, ...opts })
}

// =====================================
// Futures Hooks
// =====================================

export function useLsFuturesPrice(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.futuresPrice(symbol), queryFn: () => lsFuturesApi.getPrice(symbol), enabled: !!symbol, ...opts })
}

export function useLsFuturesOrderbook(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.futuresOrderbook(symbol), queryFn: () => lsFuturesApi.getOrderbook(symbol), enabled: !!symbol, ...opts })
}

export function useLsOptionMatrix(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.optionMatrix(), queryFn: () => lsFuturesApi.getOptionMatrix(), ...opts })
}

export function useLsOptionGreeks(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.optionGreeks(symbol), queryFn: () => lsFuturesApi.getOptionGreeks(symbol), enabled: !!symbol, ...opts })
}

export function useLsOptionOi(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.optionOi(), queryFn: () => lsFuturesApi.getOptionOi(), ...opts })
}

export function useLsFuturesInvestor(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.futuresInvestor(), queryFn: () => lsFuturesApi.getInvestor(), ...opts })
}

export function useLsFuturesMaster(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.futuresMaster(), queryFn: () => lsFuturesApi.getMaster(), ...opts })
}

// =====================================
// Overseas Futures Hooks
// =====================================

export function useLsOverseasFuturesPrice(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.overseasFuturesPrice(symbol), queryFn: () => lsOverseasFuturesApi.getPrice(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasFuturesSummary(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.overseasFuturesSummary(), queryFn: () => lsOverseasFuturesApi.getSummary(), ...opts })
}

export function useLsOverseasFuturesSearch(opts?: QueryOpts) {
  return useQuery({ queryKey: lsQueryKeys.overseasFuturesSearch(), queryFn: () => lsOverseasFuturesApi.search(), ...opts })
}

// =====================================
// Supplementary Terminal Hooks
// =====================================

export function useLsMinutePrice(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'market', 'minute', symbol] as const, queryFn: () => lsMarketApi.getMinute(symbol), enabled: !!symbol, ...opts })
}

export function useLsDailyTick(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'market', 'daily-tick', symbol] as const, queryFn: () => lsMarketApi.getDailyTick(symbol), enabled: !!symbol, ...opts })
}

export function useLsPeriodPrice(symbol: string, period?: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'market', 'period', symbol, period] as const, queryFn: () => lsMarketApi.getPeriod(symbol, { period }), enabled: !!symbol, ...opts })
}

export function useLsPriceTimeseries(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'chart', 'timeseries', symbol] as const, queryFn: () => lsChartApi.getTimeseries(symbol), enabled: !!symbol, ...opts })
}

export function useLsAfterHoursSingle(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'market', 'after-hours-single', symbol] as const, queryFn: () => lsMarketApi.getAfterHoursSingle(symbol), enabled: !!symbol, ...opts })
}

export function useLsLimitPrices(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'market', 'limit-prices'] as const, queryFn: () => lsMarketApi.getLimitPrices(), ...opts })
}

export function useLsNearLimit(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'market', 'near-limit'] as const, queryFn: () => lsMarketApi.getNearLimit(), ...opts })
}

export function useLsPriceBand(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'market', 'price-band', symbol] as const, queryFn: () => lsMarketApi.getPriceBand(symbol), enabled: !!symbol, ...opts })
}

export function useLsCurrent(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'market', 'current', symbol] as const, queryFn: () => lsMarketApi.getCurrent(symbol), enabled: !!symbol, ...opts })
}

export function useLsAfterHoursVolume(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'market', 'after-hours-volume', symbol] as const, queryFn: () => lsMarketApi.getAfterHoursVolume(symbol), enabled: !!symbol, ...opts })
}

export function useLsMultiTime(symbols: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'market', 'multi-time', symbols] as const, queryFn: () => lsMarketApi.getMultiTime({ symbols }), enabled: !!symbols, ...opts })
}

// =====================================
// Supplementary Market / Ranking Hooks
// =====================================

export function useLsChangeRatioRank(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'ranking', 'change-ratio'] as const, queryFn: () => lsRankingApi.getChangeRatio(), ...opts })
}

export function useLsExpectedVolumeRank(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'ranking', 'expected-volume'] as const, queryFn: () => lsRankingApi.getExpectedVolume(), ...opts })
}

export function useLsLowLiquidity(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'market', 'low-liquidity'] as const, queryFn: () => lsMarketApi.getLowLiquidity(), ...opts })
}

export function useLsGroupList(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'ranking', 'group-list'] as const, queryFn: () => lsRankingApi.getGroupList(), ...opts })
}

export function useLsStockSearch(keyword: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'ranking', 'stock-search', keyword] as const, queryFn: () => lsRankingApi.getStockSearch(keyword), enabled: !!keyword, ...opts })
}

export function useLsConditionSearchV2(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'ranking', 'condition-search-v2'] as const, queryFn: () => lsRankingApi.getConditionSearchV2(), ...opts })
}

export function useLsStockMaster(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'etc', 'stock-master'] as const, queryFn: () => lsEtcApi.getStockMaster(), ...opts })
}

// =====================================
// Supplementary Industry Hooks
// =====================================

export function useLsIndustryTime(upcode: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'industry', 'time', upcode] as const, queryFn: () => lsIndustryApi.getTime(upcode), enabled: !!upcode, ...opts })
}

export function useLsIndustryTickChart(upcode: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'industry', 'tick-chart', upcode] as const, queryFn: () => lsIndustryApi.getTickChart(upcode), enabled: !!upcode, ...opts })
}

export function useLsIndustryMinuteChart(upcode: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'industry', 'minute-chart', upcode] as const, queryFn: () => lsIndustryApi.getMinuteChart(upcode), enabled: !!upcode, ...opts })
}

export function useLsIndustryChartInvest(upcode: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'industry', 'chart-invest', upcode] as const, queryFn: () => lsIndustryApi.getChartInvest(upcode), enabled: !!upcode, ...opts })
}

// =====================================
// Supplementary Intelligence Hooks
// =====================================

export function useLsMarketInvestor(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'chart', 'market-investor'] as const, queryFn: () => lsChartApi.getInvestorTrade(), ...opts })
}

export function useLsInvestorTradeChart(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'chart', 'investor-trade', symbol] as const, queryFn: () => lsChartApi.getInvestorTrade({ symbol }), enabled: !!symbol, ...opts })
}

export function useLsBrokerSummary(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'etc', 'broker-trade', symbol] as const, queryFn: () => lsEtcApi.getBrokerTrade(symbol), enabled: !!symbol, ...opts })
}

// =====================================
// Supplementary Chart Hooks
// =====================================

export function useLsAllStockChart(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'chart', 'all-stock'] as const, queryFn: () => lsChartApi.getAllStock(), ...opts })
}

export function useLsIntradayChart(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'chart', 'intraday', symbol] as const, queryFn: () => lsChartApi.getIntraday(symbol), enabled: !!symbol, ...opts })
}

// =====================================
// Supplementary Derivatives Hooks
// =====================================

export function useLsFuturesTimeTrade(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'time-trade', symbol] as const, queryFn: () => lsFuturesApi.getTimeTrade(symbol), enabled: !!symbol, ...opts })
}

export function useLsFuturesSpread(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'spread', symbol] as const, queryFn: () => lsFuturesApi.getSpread(symbol), enabled: !!symbol, ...opts })
}

export function useLsOptionVolumeRank(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'option-volume-rank'] as const, queryFn: () => lsFuturesApi.getOptionVolumeRank(), ...opts })
}

export function useLsOptionTheory(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'option-theory', symbol] as const, queryFn: () => lsFuturesApi.getOptionTheory(symbol), enabled: !!symbol, ...opts })
}

export function useLsOptionSpread(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'option-spread', symbol] as const, queryFn: () => lsFuturesApi.getOptionSpread(symbol), enabled: !!symbol, ...opts })
}

export function useLsOptionCallput(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'option-callput'] as const, queryFn: () => lsFuturesApi.getOptionCallput(), ...opts })
}

export function useLsFuturesMinute(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'minute', symbol] as const, queryFn: () => lsFuturesApi.getMinute(symbol), enabled: !!symbol, ...opts })
}

export function useLsOptionMaster(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'option-master'] as const, queryFn: () => lsFuturesApi.getOptionMaster(), ...opts })
}

export function useLsMiniFutureMaster(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'mini-future-master'] as const, queryFn: () => lsFuturesApi.getMiniFutureMaster(), ...opts })
}

export function useLsStockFutureMaster(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'stock-future-master'] as const, queryFn: () => lsFuturesApi.getStockFutureMaster(), ...opts })
}

export function useLsFuturesCodes(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'codes'] as const, queryFn: () => lsFuturesApi.getCodes(), ...opts })
}

export function useLsFuturesInvestorTime(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'investor-time'] as const, queryFn: () => lsFuturesApi.getInvestorTime(), ...opts })
}

export function useLsFuturesDailyChart(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'daily-chart', symbol] as const, queryFn: () => lsFuturesApi.getDailyChart(symbol), enabled: !!symbol, ...opts })
}

export function useLsFuturesTickChart(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'tick-chart', symbol] as const, queryFn: () => lsFuturesApi.getTickChart(symbol), enabled: !!symbol, ...opts })
}

export function useLsFuturesMinuteChart(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'minute-chart', symbol] as const, queryFn: () => lsFuturesApi.getMinuteChart(symbol), enabled: !!symbol, ...opts })
}

export function useLsOptionSensitivityChart(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'option-sensitivity-chart'] as const, queryFn: () => lsFuturesApi.getOptionSensitivityChart(), ...opts })
}

export function useLsOptionPrice(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'futures', 'option-price', symbol] as const, queryFn: () => lsFuturesApi.getOptionPrice(symbol), enabled: !!symbol, ...opts })
}

// =====================================
// Supplementary Overseas Hooks (LS)
// =====================================

export function useLsOverseasMaster(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas', 'master', symbol] as const, queryFn: () => lsOverseasApi.getMaster(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasTickChart(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas', 'tick-chart', symbol] as const, queryFn: () => lsOverseasApi.getTickChart(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasMinuteChart(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas', 'minute-chart', symbol] as const, queryFn: () => lsOverseasApi.getMinuteChart(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasAdjustedChart(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas', 'adjusted-chart', symbol] as const, queryFn: () => lsOverseasApi.getAdjustedChart(symbol), enabled: !!symbol, ...opts })
}

// =====================================
// Supplementary Overseas Futures Hooks (LS)
// =====================================

export function useLsOverseasFuturesMaster(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas-futures', 'master', symbol] as const, queryFn: () => lsOverseasFuturesApi.getMaster(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasFuturesOrderbook(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas-futures', 'orderbook', symbol] as const, queryFn: () => lsOverseasFuturesApi.getOrderbook(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasFuturesTrade(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas-futures', 'trade', symbol] as const, queryFn: () => lsOverseasFuturesApi.getTrade(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasFuturesDaily(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas-futures', 'daily', symbol] as const, queryFn: () => lsOverseasFuturesApi.getDaily(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasFuturesTimeTrade(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas-futures', 'time-trade', symbol] as const, queryFn: () => lsOverseasFuturesApi.getTimeTrade(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasFuturesOi(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas-futures', 'oi', symbol] as const, queryFn: () => lsOverseasFuturesApi.getOi(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasFuturesInvestor(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas-futures', 'investor'] as const, queryFn: () => lsOverseasFuturesApi.getInvestor(), ...opts })
}

export function useLsOverseasOptionPrice(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas-futures', 'option-price', symbol] as const, queryFn: () => lsOverseasFuturesApi.getOptionPrice(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasOptionDaily(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas-futures', 'option-daily', symbol] as const, queryFn: () => lsOverseasFuturesApi.getOptionDaily(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasOptionMaster(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas-futures', 'option-master', symbol] as const, queryFn: () => lsOverseasFuturesApi.getOptionMaster(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasFuturesTickChart(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas-futures', 'tick-chart', symbol] as const, queryFn: () => lsOverseasFuturesApi.getTickChart(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasFuturesMinuteChart(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas-futures', 'minute-chart', symbol] as const, queryFn: () => lsOverseasFuturesApi.getMinuteChart(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasFuturesDayweekChart(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas-futures', 'dayweek-chart', symbol] as const, queryFn: () => lsOverseasFuturesApi.getDayweekChart(symbol), enabled: !!symbol, ...opts })
}

export function useLsOverseasFuturesSpreadChart(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'overseas-futures', 'spread-chart', symbol] as const, queryFn: () => lsOverseasFuturesApi.getSpreadChart(symbol), enabled: !!symbol, ...opts })
}

// =====================================
// Supplementary ELW Hooks (LS)
// =====================================

export function useLsElwOrderbook(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'elw', 'orderbook', symbol] as const, queryFn: () => lsEtcApi.elw.getOrderbook(symbol), enabled: !!symbol, ...opts })
}

export function useLsElwTimeTrade(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'elw', 'time-trade', symbol] as const, queryFn: () => lsEtcApi.elw.getTimeTrade(symbol), enabled: !!symbol, ...opts })
}

export function useLsElwInvestInfo(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'elw', 'invest-info', symbol] as const, queryFn: () => lsEtcApi.elw.getInvestInfo(symbol), enabled: !!symbol, ...opts })
}

export function useLsElwLpOrderbook(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'elw', 'lp-orderbook', symbol] as const, queryFn: () => lsEtcApi.elw.getLpOrderbook(symbol), enabled: !!symbol, ...opts })
}

export function useLsElwCompare(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'elw', 'compare', symbol] as const, queryFn: () => lsEtcApi.elw.getCompare(symbol), enabled: !!symbol, ...opts })
}

export function useLsElwPortfolioLp(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'elw', 'portfolio-lp', symbol] as const, queryFn: () => lsEtcApi.elw.getPortfolioLp(symbol), enabled: !!symbol, ...opts })
}

export function useLsElwMaster(opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'elw', 'master'] as const, queryFn: () => lsEtcApi.elw.getMaster(), ...opts })
}

// =====================================
// Supplementary ETF Hooks (LS)
// =====================================

export function useLsEtfTimeTrade(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['ls', 'etf', 'time-trade', symbol] as const, queryFn: () => lsEtcApi.etf.getTimeTrade(symbol), enabled: !!symbol, ...opts })
}
