/**
 * Portfolio & Reporting Hooks (Portfolio Analytics, Equity Curve, PnL, Balance)
 */
import { useQuery } from '@tanstack/react-query';
import { portfolioApi, reportingApi } from '@/lib/api/client';
import { queryKeys, type QueryOpts } from './query-keys';
import type {
  EquityCurvePoint,
  BalanceHistoryPoint,
  InvestmentPnLCalendar,
} from '@/types/api-types';

// Portfolio Analytics

export function usePortfolioRisk(
  lookbackDays: number = 30,
  options?: QueryOpts<Awaited<ReturnType<typeof portfolioApi.getRisk>>>,
) {
  return useQuery({
    queryKey: queryKeys.portfolioRisk(lookbackDays),
    queryFn: () => portfolioApi.getRisk({ lookback_days: lookbackDays }),
    staleTime: 60_000,
    ...options,
  });
}

export function usePortfolioSummary(
  options?: QueryOpts<Awaited<ReturnType<typeof portfolioApi.getPortfolio>>>,
) {
  return useQuery({
    queryKey: queryKeys.portfolio(),
    queryFn: () => portfolioApi.getPortfolio(),
    staleTime: 30_000,
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
    ...options,
  });
}

export function useTradeMarkers(
  symbol: string,
  params?: { start_date?: string; end_date?: string; limit?: number },
  options?: QueryOpts<Awaited<ReturnType<typeof portfolioApi.getTradeMarkers>>>,
) {
  return useQuery({
    queryKey: queryKeys.tradeMarkers(symbol),
    queryFn: () => portfolioApi.getTradeMarkers({ symbol, ...params }),
    enabled: !!symbol,
    staleTime: 60_000,
    ...options,
  });
}

// Equity Curve & Balance

export function useEquityCurve(
  days: number = 90,
  options?: QueryOpts<EquityCurvePoint[]>,
) {
  return useQuery({
    queryKey: queryKeys.equityCurve(days),
    queryFn: () => reportingApi.getEquityCurve({ days }),
    staleTime: 60_000,
    ...options,
  });
}

export function usePnLReport(
  params?: { start_date?: string; end_date?: string; account?: string },
  options?: QueryOpts<Awaited<ReturnType<typeof reportingApi.getPnLData>>>,
) {
  return useQuery({
    queryKey: queryKeys.pnlReport(params?.start_date, params?.end_date),
    queryFn: () => reportingApi.getPnLData(params ?? {}),
    staleTime: 60_000,
    ...options,
  });
}

export function useFeeReport(
  params?: { start_date?: string; end_date?: string; account?: string },
  options?: QueryOpts<Awaited<ReturnType<typeof reportingApi.getFeeData>>>,
) {
  return useQuery({
    queryKey: queryKeys.feeReport(params?.start_date, params?.end_date),
    queryFn: () => reportingApi.getFeeData(params),
    staleTime: 60_000,
    ...options,
  });
}

export function useBalanceHistory(
  params?: { days?: number; account?: string; limit?: number },
  options?: QueryOpts<BalanceHistoryPoint[]>,
) {
  return useQuery({
    queryKey: queryKeys.balanceHistory(params?.days),
    queryFn: () => reportingApi.getBalanceHistory(params),
    staleTime: 60_000,
    ...options,
  });
}

export function usePnLCalendar(year: number, options?: QueryOpts<Awaited<ReturnType<typeof reportingApi.getPnLData>>>) {
  const startDate = `${year}-01-01`;
  const endDate = `${year}-12-31`;
  return useQuery({
    queryKey: queryKeys.pnlReport(startDate, endDate),
    queryFn: () => reportingApi.getPnLData({ start_date: startDate, end_date: endDate }),
    staleTime: 300_000,
    ...options,
  });
}

export function useInvestmentPnLCalendar(
  params?: { start_date?: string; end_date?: string; account?: string },
  options?: QueryOpts<InvestmentPnLCalendar>,
) {
  return useQuery({
    queryKey: queryKeys.investmentPnLCalendar(params?.start_date, params?.end_date),
    queryFn: () => reportingApi.getInvestmentPnLCalendar(params),
    staleTime: 300_000,
    ...options,
  });
}
