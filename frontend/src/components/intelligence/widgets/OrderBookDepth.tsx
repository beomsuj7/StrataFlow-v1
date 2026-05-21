'use client'

/**
 * OrderBookDepth — Visualizes bid/ask order book depth.
 * Uses useOrderBook hook for real-time depth chart.
 */

import { useMemo } from 'react'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { CardSkeleton } from '@/components/ui/skeletons'
import { cn, formatStockLabel } from '@/lib/utils'
import { Activity } from 'lucide-react'
import { useStockNames } from '@/lib/hooks/use-queries'
import { useOrderBook } from '@/lib/hooks/use-market-queries'

interface OrderBookDepthProps {
  symbol: string
}

export default function OrderBookDepth({ symbol }: OrderBookDepthProps) {
  const valid = /^\d{6}$/.test(symbol)
  const { data: orderBook, isLoading } = useOrderBook(symbol, {
    enabled: valid,
    staleTime: 5_000,
    refetchInterval: 10_000,
    refetchIntervalInBackground: false,
  })
  const { data: nameMap } = useStockNames(valid ? [symbol] : [])

  const depthData = useMemo(() => {
    if (!orderBook) return null
    const bids = (orderBook.bids || []).slice(0, 10)
    const asks = (orderBook.asks || []).slice(0, 10)
    const maxQty = Math.max(
      ...bids.map(b => b.volume),
      ...asks.map(a => a.volume),
      1,
    )
    return { bids, asks, maxQty }
  }, [orderBook])

  if (!valid) return null
  if (isLoading) return <CardSkeleton className="h-48" />
  if (!depthData) return null

  const { bids, asks, maxQty } = depthData

  return (
    <Card>
      <CardHeader className="py-3 px-4">
        <CardTitle className="text-sm flex items-center gap-1.5">
          <Activity className="h-4 w-4 text-primary" /> 호가 분석
        </CardTitle>
        <CardDescription className="text-xs">
          {formatStockLabel(nameMap?.[symbol], symbol)} — 매수/매도 호가 깊이
        </CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-3">
        <div className="grid grid-cols-2 gap-1">
          {/* Asks (reversed so lowest ask is at bottom) */}
          <div className="space-y-0.5">
            <div className="text-[9px] text-muted-foreground text-center mb-1">매도 (Ask)</div>
            {asks.slice().reverse().map((ask, i) => (
              <div key={`ask-${i}`} className="flex items-center gap-1 relative h-5">
                <div
                  className="absolute right-0 top-0 h-full bg-red-500/15 rounded-l"
                  style={{ width: `${(ask.volume / maxQty) * 100}%` }}
                />
                <span className="text-[10px] text-red-500 tabular-nums z-10 flex-1 text-right pr-1">
                  {ask.price.toLocaleString()}
                </span>
                <span className="text-[9px] text-muted-foreground tabular-nums z-10 w-16 text-right">
                  {ask.volume.toLocaleString()}
                </span>
              </div>
            ))}
          </div>

          {/* Bids */}
          <div className="space-y-0.5">
            <div className="text-[9px] text-muted-foreground text-center mb-1">매수 (Bid)</div>
            {bids.map((bid, i) => (
              <div key={`bid-${i}`} className="flex items-center gap-1 relative h-5">
                <div
                  className="absolute left-0 top-0 h-full bg-green-500/15 rounded-r"
                  style={{ width: `${(bid.volume / maxQty) * 100}%` }}
                />
                <span className="text-[9px] text-muted-foreground tabular-nums z-10 w-16">
                  {bid.volume.toLocaleString()}
                </span>
                <span className="text-[10px] text-green-500 tabular-nums z-10 flex-1 pl-1">
                  {bid.price.toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Bid/Ask ratio */}
        {bids.length > 0 && asks.length > 0 && (
          <div className="mt-2 pt-2 border-t">
            {(() => {
              const bidTotal = bids.reduce((s, b) => s + b.volume, 0)
              const askTotal = asks.reduce((s, a) => s + a.volume, 0)
              const ratio = bidTotal / Math.max(askTotal, 1)
              return (
                <div className="flex items-center gap-2 text-[10px]">
                  <span className="text-muted-foreground">매수/매도 비율</span>
                  <div className="flex-1 bg-muted rounded-full h-2 overflow-hidden">
                    <div
                      className="h-full bg-green-500 rounded-full"
                      style={{ width: `${(ratio / (ratio + 1)) * 100}%` }}
                    />
                  </div>
                  <span className={cn('font-medium tabular-nums', ratio >= 1 ? 'text-green-500' : 'text-red-500')}>
                    {Number(ratio).toFixed(2)}
                  </span>
                </div>
              )
            })()}
          </div>
        )}
      </CardContent>
    </Card>
  )
}
