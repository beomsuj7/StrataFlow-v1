/**
 * Unified Positions Hook
 *
 * Single source of truth for position data across the entire app.
 * Priority: KIS Balance (real-time from broker) → DB Positions (fallback).
 *
 * Also fetches KIS account summary (cash, total eval) so that
 * every page shows the same numbers.
 */
import { useMemo } from 'react';
import { useKisBalance, useKisAccountSummary } from './use-kis-queries';
import { usePositions } from './use-trading-queries';
import { kisNum } from '@/lib/utils';
import type { PositionResponse, PortfolioPosition, PortfolioSummary } from '@/types/api-types';

export type DataSource = 'kis' | 'db' | 'none';

export interface UnifiedPositionResult {
  /** PortfolioSummary-compatible (drop-in for usePortfolioSummary) */
  summary: PortfolioSummary;
  /** KIS account summary row (cash, total eval, PnL, etc.) */
  accountSummary: {
    cashBalance: number;
    availableCash: number;
    totalEvaluation: number;
    securitiesValue: number;
    totalPurchase: number;
    totalPnL: number;
    totalPnLPercent: number;
    dayPL: number;
    dayPLPercent: number;
  };
  /** The source that provided the data */
  source: DataSource;
  isLoading: boolean;
  isError: boolean;
  refetch: () => void;
}

/**
 * Normalize a raw KIS balance record into PortfolioPosition.
 */
function kisRecordToPosition(row: Record<string, string>): PortfolioPosition | null {
  const qty = kisNum(row.hldg_qty);
  if (qty <= 0) return null;

  const avgPrice = kisNum(row.pchs_avg_pric);
  const currentPrice = kisNum(row.prpr || row.stck_prpr) || avgPrice;
  const profitLoss = kisNum(row.evlu_pfls_amt);
  const profitLossPercent = kisNum(row.evlu_pfls_rt || row.evlu_erng_rt);

  return {
    symbol: row.pdno || row.stck_shrn_iscd || '',
    symbolName: row.prdt_name || row.hts_kor_isnm || '',
    quantity: qty,
    avgPrice,
    currentPrice,
    profitLoss,
    profitLossPercent,
    unrealizedPL: profitLoss,
    realizedPL: 0,
  };
}

/**
 * Normalize a DB PositionResponse into PortfolioPosition.
 */
function dbRecordToPosition(pos: PositionResponse): PortfolioPosition {
  return {
    symbol: pos.symbol,
    symbolName: pos.name || '',
    quantity: kisNum(pos.quantity),
    avgPrice: kisNum(pos.average_price),
    currentPrice: kisNum(pos.current_price),
    profitLoss: kisNum(pos.unrealized_pnl),
    profitLossPercent: kisNum(pos.unrealized_pnl_pct),
    unrealizedPL: kisNum(pos.unrealized_pnl),
    realizedPL: kisNum(pos.realized_pnl),
  };
}

/**
 * Single hook that merges KIS Balance + DB Positions into one unified list.
 * Also fetches KIS account summary for cash/total evaluation numbers.
 * KIS data takes priority when available.
 */
export function useUnifiedPositions(): UnifiedPositionResult {
  const {
    data: kisBalance,
    isLoading: kisLoading,
    isError: kisError,
    refetch: kisRefetch,
  } = useKisBalance({ staleTime: 10_000 }) as {
    data: Record<string, string>[] | undefined;
    isLoading: boolean;
    isError: boolean;
    refetch: () => void;
  };

  const {
    data: kisSummary,
    refetch: summaryRefetch,
  } = useKisAccountSummary({ staleTime: 10_000 }) as {
    data: Record<string, string>[] | undefined;
    refetch: () => void;
  };

  const {
    data: dbPositions,
    isLoading: dbLoading,
    isError: dbError,
    refetch: dbRefetch,
  } = usePositions({ staleTime: 10_000 });

  return useMemo(() => {
    // Prefer KIS data if available
    const kisPositions =
      kisBalance && Array.isArray(kisBalance) && kisBalance.length > 0
        ? (kisBalance.map(kisRecordToPosition).filter(Boolean) as PortfolioPosition[])
        : null;

    // Fallback to DB positions
    const dbPos =
      dbPositions && Array.isArray(dbPositions) && dbPositions.length > 0
        ? dbPositions.map(dbRecordToPosition)
        : null;

    const positions = kisPositions ?? dbPos ?? [];
    const source: DataSource = kisPositions ? 'kis' : dbPos ? 'db' : 'none';

    // Parse KIS account summary
    const rawSummary = kisSummary && Array.isArray(kisSummary) && kisSummary.length > 0 ? kisSummary[0] : null;
    const cashBalance = kisNum(rawSummary?.dnca_tot_amt);
    const availableCash = kisNum(rawSummary?.nxdy_excc_amt || rawSummary?.dnca_tot_amt);
    const totalEvaluation = kisNum(rawSummary?.tot_evlu_amt);
    const securitiesValue = kisNum(rawSummary?.scts_evlu_amt);
    const totalPurchase = kisNum(rawSummary?.pchs_amt_smtl_amt);
    const summaryTotalPnL = kisNum(rawSummary?.evlu_pfls_smtl_amt);
    const dayPL = kisNum(rawSummary?.asst_icdc_amt);
    const dayPLPercent = kisNum(rawSummary?.asst_icdc_erng_rt);

    // Position-level totals — kisNum() ensures every operand is a finite number,
    // preventing string concatenation ("0-5400.0069000.00…") when API returns strings.
    const positionsTotalValue = positions.reduce((s, p) => s + kisNum(p.currentPrice) * kisNum(p.quantity), 0);
    const positionTotalCost = positions.reduce((s, p) => s + kisNum(p.avgPrice) * kisNum(p.quantity), 0);
    // Prefer KIS summary purchase amount over position-level sum (more accurate)
    const totalCost = totalPurchase > 0 ? totalPurchase : positionTotalCost;
    const totalPL = rawSummary ? summaryTotalPnL : positions.reduce((s, p) => s + kisNum(p.profitLoss), 0);
    const totalPLPercent = totalCost > 0 ? kisNum((totalPL / totalCost) * 100) : 0;

    // totalValue: VTS 모의투자에서 tot_evlu_amt는 순자산(초기자본+수익)이므로
    // 실제 보유 증권 가치(evlu_amt_smtl_amt 또는 scts_evlu_amt)를 우선 사용
    const actualSecuritiesValue = securitiesValue > 0 ? securitiesValue : kisNum(rawSummary?.evlu_amt_smtl_amt);

    const summary: PortfolioSummary = {
      totalValue: rawSummary
        ? (actualSecuritiesValue > 0 ? actualSecuritiesValue : totalEvaluation)
        : positionsTotalValue,
      totalCost,
      totalPL,
      totalPLPercent,
      dayPL,
      dayPLPercent,
      positions,
      timestamp: Math.floor(Date.now() / 1000),
    };

    const accountSummary = {
      cashBalance,
      availableCash,
      totalEvaluation,
      securitiesValue,
      totalPurchase,
      totalPnL: totalPL,
      totalPnLPercent: totalPLPercent,
      dayPL,
      dayPLPercent,
    };

    const refetch = () => {
      kisRefetch();
      summaryRefetch();
      dbRefetch();
    };

    return {
      summary,
      accountSummary,
      source,
      isLoading: kisLoading && dbLoading,
      isError: kisError && dbError,
      refetch,
    };
  }, [kisBalance, kisSummary, dbPositions, kisLoading, dbLoading, kisError, dbError, kisRefetch, summaryRefetch, dbRefetch]);
}
