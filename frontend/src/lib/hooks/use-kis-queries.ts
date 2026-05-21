/**
 * KIS API React Query Hooks
 *
 * Domain-specific hooks for all KIS OpenAPI endpoints.
 * Uses the KIS API client from @/lib/api/kis.
 */
import { useQuery, useMutation } from '@tanstack/react-query';
import {
  kisDomesticApi,
  kisBondApi,
  kisFuturesApi,
  kisOverseasApi,
  kisElwApi,
  kisEtfApi,
  kisWsApi,
  type KisWsTypesResponse,
} from '@/lib/api/kis';
import type { QueryOpts } from './query-keys';

// =====================================
// Query Keys
// =====================================

export const kisQueryKeys = {
  // Domestic stock
  quote: (symbol: string) => ['kis', 'quote', symbol] as const,
  quoteV2: (symbol: string) => ['kis', 'quote-v2', symbol] as const,
  asking: (symbol: string) => ['kis', 'asking', symbol] as const,
  daily: (symbol: string) => ['kis', 'daily', symbol] as const,
  timeChart: (symbol: string) => ['kis', 'time-chart', symbol] as const,
  dailyChart: (symbol: string) => ['kis', 'daily-chart', symbol] as const,
  conclusion: (symbol: string) => ['kis', 'conclusion', symbol] as const,
  conclusionTime: (symbol: string) => ['kis', 'conclusion-time', symbol] as const,
  volumePower: (symbol: string) => ['kis', 'volume-power', symbol] as const,
  quoteBalance: (symbol: string) => ['kis', 'quote-balance', symbol] as const,
  investor: (symbol: string) => ['kis', 'investor', symbol] as const,
  member: (symbol: string) => ['kis', 'member', symbol] as const,
  memberDaily: (symbol: string) => ['kis', 'member-daily', symbol] as const,

  // Rankings
  fluctuationDetail: () => ['kis', 'ranking', 'fluctuation-detail'] as const,
  volumeSurge: () => ['kis', 'ranking', 'volume-surge'] as const,
  newHighlow: () => ['kis', 'ranking', 'new-highlow'] as const,
  bulkTrans: () => ['kis', 'ranking', 'bulk-trans'] as const,
  captureUplow: () => ['kis', 'ranking', 'capture-uplow'] as const,
  tradeTurnover: () => ['kis', 'ranking', 'trade-turnover'] as const,
  tradeVolume: () => ['kis', 'ranking', 'trade-volume'] as const,
  topInterest: () => ['kis', 'ranking', 'top-interest'] as const,
  tradedByCompany: () => ['kis', 'ranking', 'traded-by-company'] as const,

  // Expected
  expClosing: (symbol: string) => ['kis', 'expected', 'closing', symbol] as const,
  expPriceTrend: () => ['kis', 'expected', 'price-trend'] as const,
  expTransUpdown: () => ['kis', 'expected', 'trans-updown'] as const,

  // Investor / Program
  investorDaily: () => ['kis', 'investor', 'daily'] as const,
  investorTime: () => ['kis', 'investor', 'time'] as const,
  investorByStock: (symbol: string) => ['kis', 'investor', 'by-stock', symbol] as const,
  frgnPchsTrend: (symbol: string) => ['kis', 'frgn', 'pchs-trend', symbol] as const,
  programByStock: (symbol: string) => ['kis', 'program', 'by-stock', symbol] as const,
  programToday: () => ['kis', 'program', 'comp-today'] as const,

  // Financial
  financeRatio: (symbol: string) => ['kis', 'finance', 'ratio', symbol] as const,
  dividendRate: (symbol: string) => ['kis', 'finance', 'dividend', symbol] as const,

  // Credit / Short
  dailyCreditBalance: (symbol: string) => ['kis', 'credit', 'daily', symbol] as const,

  // KSD Corporate
  ksdDividend: (symbol: string) => ['kis', 'ksd', 'dividend', symbol] as const,

  // Index
  indexCategory: (code: string) => ['kis', 'index', 'category', code] as const,
  indexTick: (symbol: string) => ['kis', 'index', 'tick', symbol] as const,

  // Market info
  marketTime: () => ['kis', 'market', 'time'] as const,
  holiday: () => ['kis', 'market', 'holiday'] as const,

  // Condition Search
  psearchTitle: () => ['kis', 'psearch', 'title'] as const,
  psearchResult: (seq: string) => ['kis', 'psearch', 'result', seq] as const,

  // Interest group
  interestGroups: () => ['kis', 'interest', 'groups'] as const,
  interestStocks: (group: string) => ['kis', 'interest', 'stocks', group] as const,

  // Account
  kisBalance: () => ['kis', 'account', 'balance'] as const,
  kisAccountFull: () => ['kis', 'account', 'balance-full'] as const,
  kisAccountSummary: () => ['kis', 'account', 'summary'] as const,
  kisCcnl: () => ['kis', 'account', 'ccnl'] as const,
  kisDailyCcld: () => ['kis', 'account', 'daily-ccld'] as const,
  kisIntgrMargin: () => ['kis', 'account', 'intgr-margin'] as const,
  kisBalanceRlzPl: () => ['kis', 'account', 'balance-rlz-pl'] as const,
  kisCreditPsamount: () => ['kis', 'account', 'credit-psamount'] as const,
  kisAfterHourBalance: () => ['kis', 'account', 'after-hour-balance'] as const,
  kisPeriodTradeProfit: () => ['kis', 'account', 'period-trade-profit'] as const,

  // Risk / VI
  viStatus: (symbol: string) => ['kis', 'vi', 'status', symbol] as const,
  preferDisparity: () => ['kis', 'ranking', 'prefer-disparity'] as const,
  marketValue: (symbol: string) => ['kis', 'market', 'value', symbol] as const,

  // Overtime
  overtimePrice: (symbol: string) => ['kis', 'overtime', 'price', symbol] as const,
  overtimeFluctuation: () => ['kis', 'overtime', 'fluctuation'] as const,
  overtimeVolume: () => ['kis', 'overtime', 'volume'] as const,

  // Bond
  bondPrice: (symbol: string) => ['kis', 'bond', 'price', symbol] as const,
  bondDaily: (symbol: string) => ['kis', 'bond', 'daily', symbol] as const,
  bondBalance: () => ['kis', 'bond', 'balance'] as const,

  // Futures
  futuresPrice: (symbol: string) => ['kis', 'futures', 'price', symbol] as const,
  futuresBalance: () => ['kis', 'futures', 'balance'] as const,
  futuresDisplay: (type: string) => ['kis', 'futures', 'display', type] as const,

  // Overseas
  overseasPrice: (exchange: string, symbol: string) => ['kis', 'overseas', 'price', exchange, symbol] as const,
  overseasDaily: (exchange: string, symbol: string) => ['kis', 'overseas', 'daily', exchange, symbol] as const,
  overseasBalance: () => ['kis', 'overseas', 'balance'] as const,
  overseasSearch: (keyword: string) => ['kis', 'overseas', 'search', keyword] as const,
  overseasMarketTime: () => ['kis', 'overseas', 'market-time'] as const,
  overseasHoliday: () => ['kis', 'overseas', 'holiday'] as const,

  // ELW
  elwIndicatorRank: (params: Record<string, string>) => ['kis', 'elw', 'indicator-rank', params] as const,
  elwSensitivityRank: (params: Record<string, string>) => ['kis', 'elw', 'sensitivity-rank', params] as const,
  elwVolumeRank: (params: Record<string, string>) => ['kis', 'elw', 'volume-rank', params] as const,
  elwUdrlAssetList: () => ['kis', 'elw', 'udrl-asset-list'] as const,

  // ETF
  etfPrice: (symbol: string) => ['kis', 'etf', 'price', symbol] as const,
  etfComponents: (symbol: string) => ['kis', 'etf', 'components', symbol] as const,
  etfNavDaily: (symbol: string, start: string, end: string) => ['kis', 'etf', 'nav-daily', symbol, start, end] as const,
  etfNavTrend: (symbol: string) => ['kis', 'etf', 'nav-trend', symbol] as const,

  // WebSocket Types
  wsTypes: (category?: string) => ['kis', 'ws-types', category ?? 'all'] as const,
};

// =====================================
// Domestic Stock Hooks
// =====================================

export function useKisQuote(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.quote(symbol),
    queryFn: () => kisDomesticApi.getPrice(symbol),
    enabled: !!symbol,
    staleTime: 5_000,
    ...opts,
  });
}

export function useKisQuoteV2(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.quoteV2(symbol),
    queryFn: () => kisDomesticApi.getQuoteV2(symbol),
    enabled: !!symbol,
    staleTime: 5_000,
    ...opts,
  });
}

export function useKisAsking(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.asking(symbol),
    queryFn: () => kisDomesticApi.getAsking(symbol),
    enabled: !!symbol,
    staleTime: 3_000,
    ...opts,
  });
}

export function useKisDaily(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.daily(symbol),
    queryFn: () => kisDomesticApi.getDaily(symbol),
    enabled: !!symbol,
    staleTime: 30_000,
    ...opts,
  });
}

export function useKisTimeChart(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.timeChart(symbol),
    queryFn: () => kisDomesticApi.getTimeChart(symbol),
    enabled: !!symbol,
    staleTime: 30_000,
    ...opts,
  });
}

export function useKisDailyChart(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.dailyChart(symbol),
    queryFn: () => kisDomesticApi.getDailyChart(symbol),
    enabled: !!symbol,
    staleTime: 60_000,
    ...opts,
  });
}

export function useKisVolumePower(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.volumePower(symbol),
    queryFn: () => kisDomesticApi.getVolumePower(symbol),
    enabled: !!symbol,
    staleTime: 15_000,
    ...opts,
  });
}

export function useKisInvestor(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.investor(symbol),
    queryFn: () => kisDomesticApi.getInvestor(symbol),
    enabled: !!symbol,
    staleTime: 60_000,
    ...opts,
  });
}

export function useKisMember(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.member(symbol),
    queryFn: () => kisDomesticApi.getMember(symbol),
    enabled: !!symbol,
    staleTime: 60_000,
    ...opts,
  });
}

export function useKisInvestorByStock(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.investorByStock(symbol),
    queryFn: () => kisDomesticApi.getInvestorTradeByStock(symbol),
    enabled: !!symbol,
    staleTime: 30_000,
    ...opts,
  });
}

export function useKisProgramByStock(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.programByStock(symbol),
    queryFn: () => kisDomesticApi.getProgramTradeByStock(symbol),
    enabled: !!symbol,
    staleTime: 30_000,
    ...opts,
  });
}

export function useKisConclusionTime(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.conclusionTime(symbol),
    queryFn: () => kisDomesticApi.getConclusionTime(symbol),
    enabled: !!symbol,
    staleTime: 10_000,
    ...opts,
  });
}

export function useKisQuoteBalance(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.quoteBalance(symbol),
    queryFn: () => kisDomesticApi.getQuoteBalance(symbol),
    enabled: !!symbol,
    staleTime: 5_000,
    ...opts,
  });
}

// =====================================
// Rankings
// =====================================

export function useKisFluctuationDetail(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.fluctuationDetail(),
    queryFn: () => kisDomesticApi.getFluctuationDetail(),
    staleTime: 60_000,
    ...opts,
  });
}

export function useKisVolumeSurge(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.volumeSurge(),
    queryFn: () => kisDomesticApi.getVolumeSurge(),
    staleTime: 60_000,
    ...opts,
  });
}

export function useKisNewHighlow(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.newHighlow(),
    queryFn: () => kisDomesticApi.getNewHighlow(),
    staleTime: 30_000,
    ...opts,
  });
}

export function useKisTopInterest(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.topInterest(),
    queryFn: () => kisDomesticApi.getTopInterest(),
    staleTime: 30_000,
    ...opts,
  });
}

export function useKisTradedByCompany(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.tradedByCompany(),
    queryFn: () => kisDomesticApi.getTradedByCompany(),
    staleTime: 30_000,
    ...opts,
  });
}

export function useKisBulkTrans(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.bulkTrans(),
    queryFn: () => kisDomesticApi.getBulkTrans(),
    staleTime: 30_000,
    ...opts,
  });
}

export function useKisCaptureUplow(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.captureUplow(),
    queryFn: () => kisDomesticApi.getCaptureUplow(),
    staleTime: 30_000,
    ...opts,
  });
}

// =====================================
// Expected
// =====================================

export function useKisExpClosing(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.expClosing(symbol),
    queryFn: () => kisDomesticApi.getExpClosingPrice(symbol),
    enabled: !!symbol,
    staleTime: 5_000,
    ...opts,
  });
}

export function useKisExpPriceTrend(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.expPriceTrend(),
    queryFn: () => kisDomesticApi.getExpPriceTrend(),
    staleTime: 10_000,
    ...opts,
  });
}

// =====================================
// Investor / Program (market-wide)
// =====================================

export function useKisInvestorDailyMarket(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.investorDaily(),
    queryFn: () => kisDomesticApi.getInvestorDaily(),
    staleTime: 30_000,
    ...opts,
  });
}

export function useKisProgramToday(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.programToday(),
    queryFn: () => kisDomesticApi.getCompProgramTradeToday(),
    staleTime: 30_000,
    ...opts,
  });
}

// =====================================
// Financial
// =====================================

export function useKisFinanceRatio(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.financeRatio(symbol),
    queryFn: () => kisDomesticApi.getFinanceRatio(symbol),
    enabled: !!symbol,
    staleTime: 300_000,
    ...opts,
  });
}

export function useKisDividendRate(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.dividendRate(symbol),
    queryFn: () => kisDomesticApi.getDividendRate(symbol),
    enabled: !!symbol,
    staleTime: 300_000,
    ...opts,
  });
}

// =====================================
// Credit / Short
// =====================================

export function useKisDailyCreditBalance(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.dailyCreditBalance(symbol),
    queryFn: () => kisDomesticApi.getDailyCreditBalance(symbol),
    enabled: !!symbol,
    staleTime: 60_000,
    ...opts,
  });
}

// =====================================
// KSD Corporate Actions
// =====================================

export function useKisKsdDividend(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.ksdDividend(symbol),
    queryFn: () => kisDomesticApi.getKsdDividend(symbol),
    enabled: !!symbol,
    staleTime: 300_000,
    ...opts,
  });
}

// =====================================
// Index
// =====================================

export function useKisIndexCategory(code = '0001', opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.indexCategory(code),
    queryFn: () => kisDomesticApi.getIndexCategory(code),
    staleTime: 60_000,
    ...opts,
  });
}

// =====================================
// Market Info
// =====================================

export function useKisMarketTime(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.marketTime(),
    queryFn: () => kisDomesticApi.getMarketTime(),
    staleTime: 60_000,
    ...opts,
  });
}

export function useKisHoliday(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.holiday(),
    queryFn: () => kisDomesticApi.getHoliday(),
    staleTime: 86_400_000, // 24h cache
    ...opts,
  });
}

// =====================================
// Condition Search
// =====================================

export function useKisPsearchTitle(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.psearchTitle(),
    queryFn: () => kisDomesticApi.getPsearchTitle(),
    staleTime: 60_000,
    ...opts,
  });
}

export function useKisPsearchResult(seqNo: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.psearchResult(seqNo),
    queryFn: () => kisDomesticApi.getPsearchResult(seqNo),
    enabled: !!seqNo,
    staleTime: 10_000,
    ...opts,
  });
}

// =====================================
// Interest Group (Watchlist)
// =====================================

export function useKisInterestGroups(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.interestGroups(),
    queryFn: () => kisDomesticApi.getInterestGroupList(),
    staleTime: 60_000,
    ...opts,
  });
}

export function useKisInterestStocks(group: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.interestStocks(group),
    queryFn: () => kisDomesticApi.getInterestStockList(group),
    enabled: !!group,
    staleTime: 30_000,
    ...opts,
  });
}

// =====================================
// Account
// =====================================

export function useKisBalance(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.kisBalance(),
    queryFn: () => kisDomesticApi.getBalance(),
    staleTime: 10_000,
    ...opts,
  });
}

export function useKisAccountFull(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.kisAccountFull(),
    queryFn: () => kisDomesticApi.getAccountBalance(),
    staleTime: 10_000,
    ...opts,
  });
}

export function useKisAccountSummary(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.kisAccountSummary(),
    queryFn: () => kisDomesticApi.getAccountSummary(),
    staleTime: 10_000,
    ...opts,
  });
}

export function useKisCcnl(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.kisCcnl(),
    queryFn: () => kisDomesticApi.getCcnl(),
    staleTime: 5_000,
    ...opts,
  });
}

export function useKisDailyCcld(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.kisDailyCcld(),
    queryFn: () => kisDomesticApi.getDailyCcld(),
    staleTime: 30_000,
    ...opts,
  });
}

// =====================================
// Overtime
// =====================================

export function useKisOvertimePrice(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.overtimePrice(symbol),
    queryFn: () => kisDomesticApi.getOvertimePrice(symbol),
    enabled: !!symbol,
    staleTime: 5_000,
    ...opts,
  });
}

export function useKisOvertimeFluctuation(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.overtimeFluctuation(),
    queryFn: () => kisDomesticApi.getOvertimeFluctuation(),
    staleTime: 10_000,
    ...opts,
  });
}

export function useKisOvertimeVolume(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.overtimeVolume(),
    queryFn: () => kisDomesticApi.getOvertimeVolume(),
    staleTime: 10_000,
    ...opts,
  });
}

// =====================================
// Bond
// =====================================

export function useKisBondPrice(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.bondPrice(symbol),
    queryFn: () => kisBondApi.getPrice(symbol),
    enabled: !!symbol,
    staleTime: 10_000,
    ...opts,
  });
}

export function useKisBondBalance(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.bondBalance(),
    queryFn: () => kisBondApi.getBalance(),
    staleTime: 30_000,
    ...opts,
  });
}

export function useKisBondAsking(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: ['kis', 'bond', 'asking', symbol] as const,
    queryFn: () => kisBondApi.getAsking(symbol),
    enabled: !!symbol,
    staleTime: 10_000,
    ...opts,
  });
}

export function useKisBondDailyChart(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: ['kis', 'bond', 'daily-chart', symbol] as const,
    queryFn: () => kisBondApi.getDailyChart(symbol),
    enabled: !!symbol,
    staleTime: 60_000,
    ...opts,
  });
}

export function useKisBondIssueInfo(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: ['kis', 'bond', 'issue-info', symbol] as const,
    queryFn: () => kisBondApi.getIssueInfo(symbol),
    enabled: !!symbol,
    staleTime: 300_000,
    ...opts,
  });
}

// =====================================
// Futures / Options
// =====================================

export function useKisFuturesPrice(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.futuresPrice(symbol),
    queryFn: () => kisFuturesApi.getPrice(symbol),
    enabled: !!symbol,
    staleTime: 5_000,
    ...opts,
  });
}

export function useKisFuturesBalance(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.futuresBalance(),
    queryFn: () => kisFuturesApi.getBalance(),
    staleTime: 10_000,
    ...opts,
  });
}

export function useKisFuturesDisplay(type: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.futuresDisplay(type),
    queryFn: () => {
      switch (type) {
        case 'futures': return kisFuturesApi.getDisplayBoardFutures();
        case 'options': return kisFuturesApi.getDisplayBoardOptions();
        case 'futures-put': return kisFuturesApi.getDisplayBoardFuturesPut();
        case 'options-put': return kisFuturesApi.getDisplayBoardOptionsPut();
        default: return kisFuturesApi.getDisplayBoardFutures();
      }
    },
    staleTime: 5_000,
    ...opts,
  });
}

// =====================================
// Overseas Stock
// =====================================

export function useKisOverseasPrice(exchange: string, symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.overseasPrice(exchange, symbol),
    queryFn: () => kisOverseasApi.getPrice(exchange, symbol),
    enabled: !!exchange && !!symbol,
    staleTime: 5_000,
    ...opts,
  });
}

export function useKisOverseasDaily(exchange: string, symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.overseasDaily(exchange, symbol),
    queryFn: () => kisOverseasApi.getDaily(exchange, symbol),
    enabled: !!exchange && !!symbol,
    staleTime: 30_000,
    ...opts,
  });
}

export function useKisOverseasBalance(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.overseasBalance(),
    queryFn: () => kisOverseasApi.getBalance(),
    staleTime: 10_000,
    ...opts,
  });
}

export function useKisOverseasSearch(keyword: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.overseasSearch(keyword),
    queryFn: () => kisOverseasApi.search(keyword),
    enabled: keyword.length >= 2,
    staleTime: 60_000,
    ...opts,
  });
}

export function useKisOverseasMarketTime(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.overseasMarketTime(),
    queryFn: () => kisOverseasApi.getMarketTime(),
    staleTime: 3_600_000,
    ...opts,
  });
}

// =====================================
// ELW
// =====================================

export function useKisElwIndicatorRank(params: Record<string, string> = {}, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.elwIndicatorRank(params),
    queryFn: () => kisElwApi.getIndicatorRank(params),
    staleTime: 30_000,
    ...opts,
  });
}

export function useKisElwVolumeRank(params: Record<string, string> = {}, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.elwVolumeRank(params),
    queryFn: () => kisElwApi.getVolumeRank(params),
    staleTime: 30_000,
    ...opts,
  });
}

export function useKisElwUdrlAssetList(opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.elwUdrlAssetList(),
    queryFn: () => kisElwApi.getUdrlAssetList({}),
    staleTime: 60_000,
    ...opts,
  });
}

// =====================================
// ETF
// =====================================

export function useKisEtfPrice(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.etfPrice(symbol),
    queryFn: () => kisEtfApi.getPrice(symbol),
    enabled: !!symbol,
    staleTime: 5_000,
    ...opts,
  });
}

export function useKisEtfComponents(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.etfComponents(symbol),
    queryFn: () => kisEtfApi.getComponentStocks(symbol),
    enabled: !!symbol,
    staleTime: 60_000,
    ...opts,
  });
}

export function useKisEtfNavDaily(symbol: string, start: string, end: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.etfNavDaily(symbol, start, end),
    queryFn: () => kisEtfApi.getNavDaily(symbol, start, end),
    enabled: !!symbol && !!start && !!end,
    staleTime: 60_000,
    ...opts,
  });
}

export function useKisEtfNavTrend(symbol: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.etfNavTrend(symbol),
    queryFn: () => kisEtfApi.getNavTrend(symbol),
    enabled: !!symbol,
    staleTime: 60_000,
    ...opts,
  });
}

// =====================================
// Mutations (Orders)
// =====================================

export function useKisOrderCash() {
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => kisDomesticApi.orderCash(body),
  });
}

export function useKisOrderCancel() {
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => kisDomesticApi.orderCancel(body),
  });
}

export function useKisOverseasOrder() {
  return useMutation({
    mutationFn: (params: { exchange: string; symbol: string; side: string; qty: number; price?: string }) =>
      kisOverseasApi.order(params.exchange, params.symbol, params.side, params.qty, params.price),
  });
}

export function useKisFuturesOrder() {
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => kisFuturesApi.order(body),
  });
}

export function useKisBondBuy() {
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => kisBondApi.buy(body),
  });
}

export function useKisBondSell() {
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => kisBondApi.sell(body),
  });
}

// =====================================
// Additional Account / Portfolio Hooks
// =====================================

export function useKisBalanceRlzPl(opts?: QueryOpts) {
  return useQuery({ queryKey: kisQueryKeys.kisBalanceRlzPl(), queryFn: () => kisDomesticApi.getBalanceRlzPl(), staleTime: 300_000, retry: 2, ...opts })
}

export function useKisCreditPsamount(opts?: QueryOpts) {
  return useQuery({ queryKey: kisQueryKeys.kisCreditPsamount(), queryFn: () => kisDomesticApi.getCreditPsamount(), staleTime: 300_000, retry: 2, ...opts })
}

export function useKisAfterHourBalance(opts?: QueryOpts) {
  return useQuery({ queryKey: kisQueryKeys.kisAfterHourBalance(), queryFn: () => kisDomesticApi.getAfterHourBalance(), staleTime: 300_000, retry: 2, ...opts })
}

export function useKisPeriodTradeProfit(opts?: QueryOpts) {
  return useQuery({ queryKey: kisQueryKeys.kisPeriodTradeProfit(), queryFn: () => kisDomesticApi.getPeriodTradeProfit(), staleTime: 300_000, retry: 2, ...opts })
}

export function useKisViStatus(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: kisQueryKeys.viStatus(symbol), queryFn: () => kisDomesticApi.getViStatus(symbol), enabled: !!symbol, ...opts })
}

export function useKisPreferDisparity(opts?: QueryOpts) {
  return useQuery({ queryKey: kisQueryKeys.preferDisparity(), queryFn: () => kisDomesticApi.getPreferDisparity(), staleTime: 300_000, retry: 2, ...opts })
}

export function useKisMarketValue(symbol = '0001', opts?: QueryOpts) {
  return useQuery({ queryKey: kisQueryKeys.marketValue(symbol), queryFn: () => kisDomesticApi.getMarketValue(symbol), staleTime: 300_000, retry: 2, ...opts })
}

// =====================================
// Supplementary Market Hooks
// =====================================

export function useKisExpIndexTrend(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'expected', 'index-trend'] as const, queryFn: () => kisDomesticApi.getExpIndexTrend(), ...opts })
}

export function useKisExpTotalIndex(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'expected', 'total-index'] as const, queryFn: () => kisDomesticApi.getExpTotalIndex(), ...opts })
}

export function useKisExpTransUpdown(opts?: QueryOpts) {
  return useQuery({ queryKey: kisQueryKeys.expTransUpdown(), queryFn: () => kisDomesticApi.getExpTransUpdown(), ...opts })
}

export function useKisTradeTurnover(opts?: QueryOpts) {
  return useQuery({ queryKey: kisQueryKeys.tradeTurnover(), queryFn: () => kisDomesticApi.getTradeTurnover(), ...opts })
}

export function useKisTradeVolume(opts?: QueryOpts) {
  return useQuery({ queryKey: kisQueryKeys.tradeVolume(), queryFn: () => kisDomesticApi.getTradeVolume(), ...opts })
}

export function useKisTradeByAmount(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'ranking', 'trade-by-amount'] as const, queryFn: () => kisDomesticApi.getTradeByAmount(), ...opts })
}

export function useKisTradePbmn(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'ranking', 'trade-pbmn'] as const, queryFn: () => kisDomesticApi.getTradePbmn(), ...opts })
}

export function useKisCompProgramDaily(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'program', 'comp-daily'] as const, queryFn: () => kisDomesticApi.getCompProgramTradeDaily(), ...opts })
}

export function useKisInvestorProgramToday(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'program', 'investor-today'] as const, queryFn: () => kisDomesticApi.getInvestorProgramTradeToday(), ...opts })
}

export function useKisProgramByStockDaily(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'program', 'by-stock-daily', symbol] as const, queryFn: () => kisDomesticApi.getProgramTradeByStockDaily(symbol), enabled: !!symbol, ...opts })
}

export function useKisPbarTratio(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'ranking', 'pbar-tratio'] as const, queryFn: () => kisDomesticApi.getPbarTratio(), ...opts })
}

export function useKisDailyTradeVolume(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'trade-volume', symbol] as const, queryFn: () => kisDomesticApi.getDailyTradeVolume(symbol), enabled: !!symbol, ...opts })
}

// =====================================
// Supplementary Intelligence Hooks
// =====================================

export function useKisFrgnmemPchsTrend(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: kisQueryKeys.frgnPchsTrend(symbol), queryFn: () => kisDomesticApi.getFrgnmemPchsTrend(symbol), enabled: !!symbol, ...opts })
}

export function useKisFrgnmemTradeEstimate(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'frgn', 'trade-estimate'] as const, queryFn: () => kisDomesticApi.getFrgnmemTradeEstimate(), ...opts })
}

export function useKisFrgnmemTradeTrend(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'frgn', 'trade-trend', symbol] as const, queryFn: () => kisDomesticApi.getFrgnmemTradeTrend(symbol), enabled: !!symbol, ...opts })
}

export function useKisInvestorTradeByStockDaily(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'investor', 'by-stock-daily', symbol] as const, queryFn: () => kisDomesticApi.getInvestorTradeByStock(symbol), enabled: !!symbol, ...opts })
}

export function useKisInvestorTrendEstimate(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'investor', 'trend-estimate', symbol] as const, queryFn: () => kisDomesticApi.getInvestorTrendEstimate(symbol), enabled: !!symbol, ...opts })
}

export function useKisHtsTopView(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'hts', 'top-view'] as const, queryFn: () => kisDomesticApi.getHtsTopView(), ...opts })
}

// =====================================
// Supplementary Portfolio Hooks
// =====================================

export function useKisSellAvailable(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'account', 'sell-available'] as const, queryFn: () => kisDomesticApi.getPsblCancel(), ...opts })
}

export function useKisCreditByCompany(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'credit', 'by-company', symbol] as const, queryFn: () => kisDomesticApi.getCreditByCompany(symbol), enabled: !!symbol, ...opts })
}

export function useKisDailyLoanTrans(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'credit', 'daily-loan', symbol] as const, queryFn: () => kisDomesticApi.getDailyLoanTrans(symbol), enabled: !!symbol, ...opts })
}

export function useKisLendableByCompany(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'credit', 'lendable', symbol] as const, queryFn: () => kisDomesticApi.getLendableByCompany(symbol), enabled: !!symbol, ...opts })
}

export function useKisProfitAssetIndex(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'account', 'profit-index'] as const, queryFn: () => kisDomesticApi.getProfitAssetIndex(), ...opts })
}

export function useKisFuturesDeposit(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'futures', 'deposit'] as const, queryFn: () => kisFuturesApi.getDeposit(), ...opts })
}

// =====================================
// Supplementary Recommendations Hooks
// =====================================

export function useKisInvestOpbysec(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'invest', 'opbysec', symbol] as const, queryFn: () => kisDomesticApi.getInvestOpbysec(symbol), enabled: !!symbol, ...opts })
}

export function useKisIndicatorTrendDaily(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'indicator', 'daily', symbol] as const, queryFn: () => kisElwApi.getIndicatorTrendDaily(symbol), enabled: !!symbol, ...opts })
}

export function useKisIndicatorTrendMinute(symbol: string, interval = '60', opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'indicator', 'minute', symbol, interval] as const, queryFn: () => kisElwApi.getIndicatorTrendMinute(symbol, interval), enabled: !!symbol, ...opts })
}

export function useKisCompareStocks(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'compare', symbol] as const, queryFn: () => kisElwApi.getCompareStocks(symbol), enabled: !!symbol, ...opts })
}

export function useKisNewlyListed(params: Record<string, string> = {}, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'newly-listed', params] as const, queryFn: () => kisElwApi.getNewlyListed(params), ...opts })
}

export function useKisExpirationStocks(params: Record<string, string> = {}, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'expiration', params] as const, queryFn: () => kisElwApi.getExpirationStocks(params), ...opts })
}

// =====================================
// Supplementary Overseas Hooks
// =====================================

export function useKisOverseasPriceDetail(exchange: string, symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas', 'price-detail', exchange, symbol] as const, queryFn: () => kisOverseasApi.getPriceDetail(exchange, symbol), enabled: !!symbol, ...opts })
}

export function useKisOverseasAsking(exchange: string, symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas', 'asking', exchange, symbol] as const, queryFn: () => kisOverseasApi.getAsking(exchange, symbol), enabled: !!symbol, ...opts })
}

export function useKisOverseasCcnl(exchange: string, symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas', 'ccnl', exchange, symbol] as const, queryFn: () => kisOverseasApi.getCcnl(exchange, symbol), enabled: !!symbol, ...opts })
}

export function useKisOverseasDetailBalance(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas', 'present-balance'] as const, queryFn: () => kisOverseasApi.getPresentBalance(), ...opts })
}

export function useKisOverseasOpenOrders(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas', 'open-orders'] as const, queryFn: () => kisOverseasApi.getOpenOrders(), ...opts })
}

export function useKisOverseasDailyCcld(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas', 'daily-ccld'] as const, queryFn: () => kisOverseasApi.getDailyCcld(), ...opts })
}

export function useKisOverseasDailyOrder(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas', 'daily-order'] as const, queryFn: () => kisOverseasApi.getDailyOrder(), ...opts })
}

export function useKisOverseasUnsettled(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas', 'unsettled'] as const, queryFn: () => kisOverseasApi.getUnsettled(), ...opts })
}

export function useKisOverseasStockDetail(exchange: string, symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas', 'stock-detail', exchange, symbol] as const, queryFn: () => kisOverseasApi.getStockDetail(exchange, symbol), enabled: !!symbol, ...opts })
}

export function useKisOverseasNews(exchange: string, symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas', 'news', exchange, symbol] as const, queryFn: () => kisOverseasApi.getNews(exchange, symbol), enabled: !!symbol, ...opts })
}

export function useKisOverseasMarketCap(exchange: string, symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas', 'market-cap', exchange, symbol] as const, queryFn: () => kisOverseasApi.getMarketCap(exchange, symbol), enabled: !!symbol, ...opts })
}

export function useKisOverseasVolumePower(exchange: string, symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas', 'volume-power', exchange, symbol] as const, queryFn: () => kisOverseasApi.getVolumePower(exchange, symbol), enabled: !!symbol, ...opts })
}

export function useKisOverseasReserveList(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas', 'reserve-list'] as const, queryFn: () => kisOverseasApi.getReserveList(), ...opts })
}

// =====================================
// Supplementary Overseas Futures Hooks
// =====================================

export function useKisOverseasFuturesPrice(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas-futures', 'price', symbol] as const, queryFn: () => kisOverseasApi.getFuturesPrice(symbol), enabled: !!symbol, ...opts })
}

export function useKisOverseasFuturesBalance(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas-futures', 'balance'] as const, queryFn: () => kisOverseasApi.getFuturesBalance(), ...opts })
}

export function useKisOverseasFuturesCcnl(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas-futures', 'ccnl'] as const, queryFn: () => kisOverseasApi.getFuturesCcnl(), ...opts })
}

export function useKisOverseasFuturesDeposit(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas-futures', 'deposit'] as const, queryFn: () => kisOverseasApi.getFuturesDeposit(), ...opts })
}

export function useKisOverseasFuturesMargin(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'overseas-futures', 'margin'] as const, queryFn: () => kisOverseasApi.getFuturesMargin(), ...opts })
}

// =====================================
// Supplementary Derivatives (KIS) Hooks
// =====================================

export function useKisFuturesSettlementPl(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'futures', 'settlement-pl'] as const, queryFn: () => kisFuturesApi.getSettlementPl(), ...opts })
}

export function useKisFuturesValuationPl(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'futures', 'valuation-pl'] as const, queryFn: () => kisFuturesApi.getValuationPl(), ...opts })
}

export function useKisFuturesCcnl(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'futures', 'ccnl'] as const, queryFn: () => kisFuturesApi.getCcnl(), ...opts })
}

export function useKisFuturesCcnlBstime(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'futures', 'ccnl-bstime'] as const, queryFn: () => kisFuturesApi.getCcnlBstime(), ...opts })
}

export function useKisFuturesDailyFee(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'futures', 'daily-fee'] as const, queryFn: () => kisFuturesApi.getDailyFee(), ...opts })
}

export function useKisFuturesAsking(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'futures', 'asking', symbol] as const, queryFn: () => kisFuturesApi.getAsking(symbol), enabled: !!symbol, ...opts })
}

export function useKisFuturesExpPrice(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'futures', 'exp-price', symbol] as const, queryFn: () => kisFuturesApi.getExpPrice(symbol), enabled: !!symbol, ...opts })
}

export function useKisFuturesNgtBalance(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'futures', 'ngt-balance'] as const, queryFn: () => kisFuturesApi.getNgtBalance(), ...opts })
}

export function useKisFuturesNgtCcnl(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'futures', 'ngt-ccnl'] as const, queryFn: () => kisFuturesApi.getNgtCcnl(), ...opts })
}

export function useKisFuturesDisplayBoardFutures(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'futures', 'display-board-futures'] as const, queryFn: () => kisFuturesApi.getDisplayBoardFutures(), ...opts })
}

export function useKisFuturesDisplayBoardOptions(opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'futures', 'display-board-options'] as const, queryFn: () => kisFuturesApi.getDisplayBoardOptions(), ...opts })
}

// =====================================
// Supplementary ELW (KIS) Hooks
// =====================================

export function useKisElwSensitivityRank(params: Record<string, string> = {}, opts?: QueryOpts) {
  return useQuery({ queryKey: kisQueryKeys.elwSensitivityRank(params), queryFn: () => kisElwApi.getSensitivityRank(params), ...opts })
}

export function useKisElwSensitivityTrendDaily(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'elw', 'sensitivity-daily', symbol] as const, queryFn: () => kisElwApi.getSensitivityTrendDaily(symbol), enabled: !!symbol, ...opts })
}

export function useKisElwVolatilityTrendDaily(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'elw', 'volatility-daily', symbol] as const, queryFn: () => kisElwApi.getVolatilityTrendDaily(symbol), enabled: !!symbol, ...opts })
}

export function useKisElwLpTradeTrend(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'elw', 'lp-trade', symbol] as const, queryFn: () => kisElwApi.getLpTradeTrend(symbol), enabled: !!symbol, ...opts })
}

export function useKisElwUdrlAssetPrice(udrlSymbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'elw', 'udrl-asset-price', udrlSymbol] as const, queryFn: () => kisElwApi.getUdrlAssetPrice(udrlSymbol), enabled: !!udrlSymbol, ...opts })
}

// =====================================
// Supplementary ETF (KIS) Hooks
// =====================================

export function useKisEtfDailyChart(symbol: string, start = '', end = '', opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'etf', 'daily-chart', symbol, start, end] as const, queryFn: () => kisEtfApi.getNavDaily(symbol, start, end), enabled: !!symbol, ...opts })
}

export function useKisEtfTimeChart(symbol: string, interval = '60', opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'etf', 'time-chart', symbol, interval] as const, queryFn: () => kisEtfApi.getNavTime(symbol, interval), enabled: !!symbol, ...opts })
}

// =====================================
// Supplementary Strategy (KIS) Hooks
// =====================================

export function useKisVolatilityTrendDaily(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'volatility', 'daily', symbol] as const, queryFn: () => kisElwApi.getVolatilityTrendDaily(symbol), enabled: !!symbol, ...opts })
}

export function useKisVolatilityTrendMinute(symbol: string, interval = '60', opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'volatility', 'minute', symbol, interval] as const, queryFn: () => kisElwApi.getVolatilityTrendMinute(symbol, interval), enabled: !!symbol, ...opts })
}

export function useKisSensitivityTrendDaily(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'sensitivity', 'daily', symbol] as const, queryFn: () => kisElwApi.getSensitivityTrendDaily(symbol), enabled: !!symbol, ...opts })
}

// =====================================
// KSD Corporate Event Hooks
// =====================================

export function useKisKsdListInfo(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'ksd', 'list-info', symbol] as const, queryFn: () => kisDomesticApi.getKsdListInfo(symbol), enabled: !!symbol, ...opts })
}

export function useKisKsdMandDeposit(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'ksd', 'mand-deposit', symbol] as const, queryFn: () => kisDomesticApi.getKsdMandDeposit(symbol), enabled: !!symbol, ...opts })
}

export function useKisKsdPubOffer(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'ksd', 'pub-offer', symbol] as const, queryFn: () => kisDomesticApi.getKsdPubOffer(symbol), enabled: !!symbol, ...opts })
}

// =====================================
// Multi-price / Search Hooks
// =====================================

export function useKisMultiPrice(symbols: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'interest', 'multi-price', symbols] as const, queryFn: () => kisDomesticApi.getInterestMultiPrice(symbols), enabled: !!symbols, ...opts })
}

export function useKisSearchStockInfo(symbol: string, opts?: QueryOpts) {
  return useQuery({ queryKey: ['kis', 'search', 'stock-info', symbol] as const, queryFn: () => kisOverseasApi.getSearchInfo('', symbol), enabled: !!symbol, ...opts })
}
// =====================================
// WebSocket Types Hook
// =====================================

export function useKisWsTypes(category?: string, opts?: QueryOpts) {
  return useQuery({
    queryKey: kisQueryKeys.wsTypes(category),
    queryFn: () => kisWsApi.getWsTypes(category),
    staleTime: 300_000,
    ...opts,
  }) as ReturnType<typeof useQuery> & { data: KisWsTypesResponse | undefined };
}