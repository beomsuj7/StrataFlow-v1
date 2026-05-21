/**
 * Stock & Search Hooks
 */
import { useQuery } from '@tanstack/react-query';
import { stockApi } from '@/lib/api/client';
import { queryKeys, type QueryOpts } from './query-keys';
import type {
  CandleResponse,
  SearchResult,
  SymbolMappingListResponse,
} from '@/types/api-types';

export function useStockNames(symbols: string[], options?: QueryOpts<Record<string, string>>) {
  const stableKey = symbols.slice().sort().join(',');
  return useQuery({
    queryKey: ['stock-names', stableKey],
    queryFn: async () => {
      if (!symbols.length) return {};
      const summaries = await stockApi.getStockSummaries(symbols);
      const map: Record<string, string> = {};
      for (const s of summaries) {
        map[s.symbol] = s.name || s.symbol;
      }
      return map;
    },
    enabled: symbols.length > 0,
    staleTime: 5 * 60 * 1000,
    ...options,
  });
}

const CHART_LIMITS: Record<string, number> = { '1m': 500, '5m': 500, '15m': 400, '30m': 300, '1h': 300, D: 10000, W: 5000, M: 2000 }

export function useStockHistory(symbol: string, timeframe: string = 'D', options?: QueryOpts<CandleResponse[]>) {
  const limit = CHART_LIMITS[timeframe] ?? 365
  return useQuery({
    queryKey: queryKeys.stockHistory(symbol, timeframe),
    queryFn: () => stockApi.getStockPrices(symbol, limit, timeframe),
    enabled: !!symbol,
    staleTime: 10000,
    ...options,
  });
}

export function useSearchSymbolMappings(
  query: string,
  options?: QueryOpts<SymbolMappingListResponse>,
) {
  return useQuery({
    queryKey: queryKeys.symbolMappings(query),
    queryFn: () => stockApi.searchSymbolMappings(query),
    enabled: query.length >= 1,
    staleTime: 600_000,
    ...options,
  });
}

export function useSearchStocks(query: string, limit: number = 10, options?: QueryOpts<SearchResult[]>) {
  return useQuery({
    queryKey: queryKeys.searchStocks(query, limit),
    queryFn: () => stockApi.search(query, limit),
    enabled: query.length > 0,
    staleTime: 60000,
    ...options,
  });
}

// Fundamentals

export function useFinancials(
  symbol: string,
  period: 'QUARTERLY' | 'ANNUAL' = 'QUARTERLY',
  limit: number = 8,
  options?: QueryOpts<Awaited<ReturnType<typeof stockApi.getFinancials>>>,
) {
  return useQuery({
    queryKey: queryKeys.stockFinancials(symbol, period),
    queryFn: () => stockApi.getFinancials(symbol, period, limit),
    enabled: !!symbol,
    staleTime: 300_000,
    ...options,
  });
}

export function useDisclosures(
  symbol: string,
  days: number = 30,
  options?: QueryOpts<Awaited<ReturnType<typeof stockApi.getDisclosures>>>,
) {
  return useQuery({
    queryKey: queryKeys.disclosures(symbol),
    queryFn: () => stockApi.getDisclosures(symbol, days),
    enabled: !!symbol,
    staleTime: 300_000,
    ...options,
  });
}

export function useCorporateActions(
  symbol: string,
  options?: QueryOpts<Awaited<ReturnType<typeof stockApi.getCorporateActions>>>,
) {
  return useQuery({
    queryKey: queryKeys.stockCorporateActions(symbol),
    queryFn: () => stockApi.getCorporateActions(symbol),
    enabled: !!symbol,
    staleTime: 300_000,
    ...options,
  });
}

export function useEarningsSummary(
  symbol: string,
  year: number,
  quarter: number,
  options?: QueryOpts<Awaited<ReturnType<typeof stockApi.getEarningsSummary>>>,
) {
  return useQuery({
    queryKey: queryKeys.earningsSummary(symbol, year, quarter),
    queryFn: () => stockApi.getEarningsSummary(symbol, year, quarter),
    enabled: !!symbol,
    staleTime: 300_000,
    ...options,
  });
}
