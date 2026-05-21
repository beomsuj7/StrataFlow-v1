/**
 * Hot Stocks Hook
 *
 * Combines AI recommendation Top 30 + current positions into a unified
 * "hot stocks" list. Used across all pages that need a curated stock panel.
 */
import { useMemo } from 'react'
import { useCrawlerRecommendations } from './use-intelligence-queries'
import { useUnifiedPositions } from './use-unified-positions'
import { useStockNames } from './use-stock-queries'
import type { CrawlerRecommendation } from '@/lib/api/ai'

export interface HotStock {
  symbol: string
  name: string
  source: 'recommendation' | 'position' | 'both'
  /** AI recommendation rank (1-30), undefined for position-only entries */
  rank?: number
  /** Total AI score from crawler pipeline */
  totalScore?: number
  /** Current price from recommendation or position */
  currentPrice?: number | null
  /** Price change percentage */
  priceChangePct?: number | null
  /** Sentiment positive probability */
  positiveProbability?: number | null
  /** Position quantity (if holding) */
  positionQuantity?: number
  /** Position P&L percentage */
  positionPnlPct?: number
}

export function useHotStocks() {
  const { data: recommendations, isLoading: recsLoading } = useCrawlerRecommendations(30)
  const unified = useUnifiedPositions()
  const positions = unified.summary.positions

  // Collect all unique symbols
  const allSymbols = useMemo(() => {
    const set = new Set<string>()
    if (recommendations) {
      for (const rec of recommendations) {
        set.add(rec.symbol)
      }
    }
    if (positions) {
      for (const pos of positions) {
        if (pos.symbol) set.add(pos.symbol)
      }
    }
    return Array.from(set)
  }, [recommendations, positions])

  const { data: stockNames } = useStockNames(allSymbols)

  const hotStocks = useMemo<HotStock[]>(() => {
    const recMap = new Map<string, CrawlerRecommendation>()
    if (recommendations) {
      for (const rec of recommendations) {
        recMap.set(rec.symbol, rec)
      }
    }

    const posMap = new Map<string, { quantity: number; pnlPct: number; price?: number }>()
    if (positions) {
      for (const pos of positions) {
        if (pos.symbol) {
          posMap.set(pos.symbol, {
            quantity: pos.quantity ?? 0,
            pnlPct: pos.profitLossPercent ?? 0,
            price: pos.currentPrice ?? pos.avgPrice,
          })
        }
      }
    }

    const result: HotStock[] = []
    const seen = new Set<string>()

    // 1. Add positions first (must monitor)
    if (positions) {
      for (const pos of positions) {
        if (!pos.symbol || seen.has(pos.symbol)) continue
        seen.add(pos.symbol)
        const rec = recMap.get(pos.symbol)
        result.push({
          symbol: pos.symbol,
          name: rec?.name || stockNames?.[pos.symbol] || pos.symbolName || pos.symbol,
          source: rec ? 'both' : 'position',
          rank: rec?.rank,
          totalScore: rec?.total_score,
          currentPrice: pos.currentPrice ?? rec?.current_price,
          priceChangePct: pos.profitLossPercent ?? rec?.price_change_pct,
          positiveProbability: rec?.positive_prob,
          positionQuantity: pos.quantity ?? 0,
          positionPnlPct: pos.profitLossPercent ?? 0,
        })
      }
    }

    // 2. Add recommendations (ordered by rank)
    if (recommendations) {
      for (const rec of recommendations) {
        if (seen.has(rec.symbol)) continue
        seen.add(rec.symbol)
        result.push({
          symbol: rec.symbol,
          name: rec.name || stockNames?.[rec.symbol] || rec.symbol,
          source: 'recommendation',
          rank: rec.rank,
          totalScore: rec.total_score,
          currentPrice: rec.current_price,
          priceChangePct: rec.price_change_pct,
          positiveProbability: rec.positive_prob,
        })
      }
    }

    return result
  }, [recommendations, positions, stockNames])

  return {
    hotStocks,
    symbols: allSymbols,
    isLoading: recsLoading || unified.isLoading,
    /** Number of position-holding stocks */
    positionCount: positions?.length ?? 0,
    /** Number of recommendation stocks */
    recommendationCount: recommendations?.length ?? 0,
  }
}
