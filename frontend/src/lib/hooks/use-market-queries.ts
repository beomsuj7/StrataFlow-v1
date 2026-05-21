/**
 * Market Data Hooks (Overview, Sectors, Scanner, Yield Curve, etc.)
 */
import { useQuery, useMutation, UseMutationOptions } from '@tanstack/react-query';
import { marketApi, marketDataApi } from '@/lib/api/client';
import { queryKeys, type QueryOpts } from './query-keys';
import type {
  ScannerRequest,
  ScannerResult,
  CalendarResult,
  InstitutionalFlowResult,
  SentimentSummaryResponse,
  SentimentTimeseriesResponse,
} from '@/types/api-types';

export function useMarketOverview(options?: QueryOpts<Awaited<ReturnType<typeof marketApi.getOverview>>>) {
  return useQuery({
    queryKey: queryKeys.marketOverview(),
    queryFn: () => marketApi.getOverview(),
    staleTime: 30_000,
    ...options,
  });
}

export function useMarketGainers(limit: number = 10, period: '1d' | '1w' | '1m' = '1d', options?: QueryOpts<Awaited<ReturnType<typeof marketApi.getGainers>>>) {
  return useQuery({
    queryKey: [...queryKeys.topGainers(limit), period],
    queryFn: () => marketApi.getGainers(limit, period),
    staleTime: 30_000,
    ...options,
  });
}

export function useMarketLosers(limit: number = 10, period: '1d' | '1w' | '1m' = '1d', options?: QueryOpts<Awaited<ReturnType<typeof marketApi.getLosers>>>) {
  return useQuery({
    queryKey: [...queryKeys.topLosers(limit), period],
    queryFn: () => marketApi.getLosers(limit, period),
    staleTime: 30_000,
    ...options,
  });
}

export function useMarketActive(limit: number = 10, period: '1d' | '1w' | '1m' = '1d', options?: QueryOpts<Awaited<ReturnType<typeof marketApi.getActive>>>) {
  return useQuery({
    queryKey: [...queryKeys.mostActive(limit), period],
    queryFn: () => marketApi.getActive(limit, period),
    staleTime: 30_000,
    ...options,
  });
}

export function useMarketStatus(options?: QueryOpts<Awaited<ReturnType<typeof marketApi.getStatus>>>) {
  return useQuery({
    queryKey: queryKeys.marketStatus(),
    queryFn: () => marketApi.getStatus(),
    staleTime: 30_000,
    ...options,
  });
}

export function useMarketSentiment(options?: QueryOpts<Awaited<ReturnType<typeof marketApi.getSentiment>>>) {
  return useQuery({
    queryKey: queryKeys.marketSentiment(),
    queryFn: () => marketApi.getSentiment(),
    staleTime: 60_000,
    ...options,
  });
}

export function useMarketSectors(options?: QueryOpts<Awaited<ReturnType<typeof marketApi.getSectors>>>) {
  return useQuery({
    queryKey: queryKeys.sectors(),
    queryFn: () => marketApi.getSectors(),
    staleTime: 60_000,
    ...options,
  });
}

export function useSectorRotation(options?: QueryOpts<Awaited<ReturnType<typeof marketApi.getSectorRotation>>>) {
  return useQuery({
    queryKey: queryKeys.sectorRotation(),
    queryFn: () => marketApi.getSectorRotation(),
    staleTime: 60_000,
    ...options,
  });
}

export function useVolatility(symbol: string, options?: QueryOpts<Awaited<ReturnType<typeof marketApi.getVolatility>>>) {
  return useQuery({
    queryKey: queryKeys.volatility(symbol),
    queryFn: () => marketApi.getVolatility(symbol),
    enabled: !!symbol,
    staleTime: 30_000,
    ...options,
  });
}

export function useMultiTimeframe(
  symbol: string,
  timeframes: string[],
  options?: QueryOpts<Awaited<ReturnType<typeof marketApi.getMultiTimeframe>>>,
) {
  return useQuery({
    queryKey: queryKeys.multiTimeframe(symbol, timeframes),
    queryFn: () => marketApi.getMultiTimeframe({ symbol, timeframes }),
    enabled: !!symbol && timeframes.length > 0,
    staleTime: 30_000,
    ...options,
  });
}

export function useOrderBook(symbol: string, options?: QueryOpts<Awaited<ReturnType<typeof marketDataApi.getOrderBook>>>) {
  return useQuery({
    queryKey: queryKeys.orderBook(symbol),
    queryFn: () => marketDataApi.getOrderBook(symbol),
    enabled: !!symbol,
    staleTime: 5_000,
    ...options,
  });
}

export function useCorrelationMatrix(
  symbols: string[],
  options?: QueryOpts<Awaited<ReturnType<typeof marketApi.getCorrelationMatrix>>>,
) {
  return useQuery({
    queryKey: ['market', 'correlation', symbols] as const,
    queryFn: () => marketApi.getCorrelationMatrix(symbols),
    enabled: symbols.length >= 2,
    staleTime: 300_000,
    ...options,
  });
}

// Scanner

export function useScanStocks(
  filters: ScannerRequest,
  limit: number = 20,
  options?: QueryOpts<ScannerResult>,
) {
  return useQuery({
    queryKey: queryKeys.scanStocks(filters, limit),
    queryFn: () => marketApi.scanStocks(filters, limit),
    staleTime: 30_000,
    ...options,
  });
}

export function useEconomicCalendar(
  startDate?: string,
  endDate?: string,
  category?: string,
  options?: QueryOpts<CalendarResult>,
) {
  return useQuery({
    queryKey: queryKeys.economicCalendar(startDate, endDate, category),
    queryFn: () => marketApi.getCalendar(startDate, endDate, category),
    staleTime: 5 * 60_000,
    ...options,
  });
}

export function useInstitutionalFlow(
  symbol?: string,
  days: number = 30,
  options?: QueryOpts<InstitutionalFlowResult>,
) {
  return useQuery({
    queryKey: queryKeys.institutionalFlow(symbol, days),
    queryFn: () => marketApi.getInstitutionalFlow(symbol, days),
    staleTime: 5 * 60_000,
    ...options,
  });
}

// Sentiment

export function useSentimentSummary(
  symbol: string,
  days: number = 7,
  options?: QueryOpts<SentimentSummaryResponse>,
) {
  return useQuery({
    queryKey: queryKeys.sentimentSummary(symbol, days),
    queryFn: () => marketApi.getSentimentSummary(symbol, days),
    enabled: !!symbol,
    staleTime: 60_000,
    ...options,
  });
}

export function useSentimentTimeseries(
  symbol: string,
  days: number = 30,
  interval: string = '1 day',
  options?: QueryOpts<SentimentTimeseriesResponse>,
) {
  return useQuery({
    queryKey: queryKeys.sentimentTimeseries(symbol, days, interval),
    queryFn: () => marketApi.getSentimentTimeseries(symbol, days, interval),
    enabled: !!symbol,
    staleTime: 5 * 60_000,
    ...options,
  });
}

// Market Extended

export function useYieldCurve(options?: QueryOpts<Awaited<ReturnType<typeof marketApi.getYieldCurve>>>) {
  return useQuery({
    queryKey: ['market', 'yield-curve'] as const,
    queryFn: () => marketApi.getYieldCurve(),
    staleTime: 300_000,
    ...options,
  });
}

export function useHistoricalSpread(days: number = 30, options?: QueryOpts<Awaited<ReturnType<typeof marketApi.getHistoricalSpread>>>) {
  return useQuery({
    queryKey: ['market', 'yield-spread', days] as const,
    queryFn: () => marketApi.getHistoricalSpread(days),
    staleTime: 300_000,
    ...options,
  });
}

export function useMarketHeatmap(options?: QueryOpts<Awaited<ReturnType<typeof marketApi.getHeatmap>>>) {
  return useQuery({
    queryKey: ['market', 'heatmap'] as const,
    queryFn: () => marketApi.getHeatmap(),
    staleTime: 60_000,
    ...options,
  });
}

export function useAnalyzeCointegration(
  options?: UseMutationOptions<Awaited<ReturnType<typeof marketApi.analyzeCointegration>>, Error, Parameters<typeof marketApi.analyzeCointegration>[0]>,
) {
  return useMutation({
    mutationFn: (params: Parameters<typeof marketApi.analyzeCointegration>[0]) => marketApi.analyzeCointegration(params),
    ...options,
  });
}

export function useCompareVolatility(
  options?: UseMutationOptions<Awaited<ReturnType<typeof marketApi.compareVolatility>>, Error, { symbols: string[]; periodDays?: number }>,
) {
  return useMutation({
    mutationFn: ({ symbols, periodDays }: { symbols: string[]; periodDays?: number }) => marketApi.compareVolatility(symbols, periodDays),
    ...options,
  });
}
