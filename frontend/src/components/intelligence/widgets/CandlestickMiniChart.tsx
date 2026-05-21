'use client'

/**
 * CandlestickMiniChart — Mini OHLC chart using recharts ComposedChart.
 * Uses useStockHistory hook for daily candle data.
 */

import { useMemo } from 'react'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { CardSkeleton } from '@/components/ui/skeletons'
import { cn, formatStockLabel } from '@/lib/utils'
import { CandlestickChart } from 'lucide-react'
import { useStockHistory } from '@/lib/hooks/use-stock-queries'
import { useStockNames } from '@/lib/hooks/use-queries'
import type { CandleResponse } from '@/types/api-types'

interface CandlestickMiniChartProps {
  symbol: string
  days?: number
}

export default function CandlestickMiniChart({ symbol, days = 30 }: CandlestickMiniChartProps) {
  const valid = /^\d{6}$/.test(symbol)
  const { data: candles, isLoading } = useStockHistory(symbol, 'D', {
    enabled: valid,
    staleTime: 60_000,
  })
  const { data: nameMap } = useStockNames(valid ? [symbol] : [])

  const chartData = useMemo(() => {
    if (!candles?.length) return null
    return candles
      .slice(-days)
      .map((c: CandleResponse) => ({
        date: c.timestamp.slice(5, 10),
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
        volume: c.volume,
        isUp: c.close >= c.open,
      }))
  }, [candles, days])

  if (!valid) return null
  if (isLoading) return <CardSkeleton className="h-48" />
  if (!chartData || chartData.length === 0) return null

  const maxPrice = Math.max(...chartData.map(d => d.high))
  const minPrice = Math.min(...chartData.map(d => d.low))
  const priceRange = maxPrice - minPrice || 1

  const chartWidth = chartData.length * 10
  const chartHeight = 120
  const paddingY = 8

  const priceToY = (price: number) => {
    return paddingY + (1 - (price - minPrice) / priceRange) * (chartHeight - paddingY * 2)
  }

  const latest = chartData[chartData.length - 1]
  const first = chartData[0]
  const change = latest.close - first.open
  const changePct = first.open > 0 ? (change / first.open) * 100 : 0

  return (
    <Card>
      <CardHeader className="py-3 px-4">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm flex items-center gap-1.5">
            <CandlestickChart className="h-4 w-4 text-primary" /> 캔들스틱 차트
          </CardTitle>
          <Badge
            variant={change >= 0 ? 'default' : 'destructive'}
            className="text-[10px] tabular-nums"
          >
            {change >= 0 ? '+' : ''}{Number(changePct).toFixed(2)}%
          </Badge>
        </div>
        <CardDescription className="text-xs">
          {formatStockLabel(nameMap?.[symbol], symbol)} · 최근 {chartData.length}일
        </CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-3">
        <div className="w-full overflow-x-auto scrollbar-thin">
          <svg
            viewBox={`0 0 ${chartWidth} ${chartHeight}`}
            className="w-full h-32"
            preserveAspectRatio="none"
          >
            {/* Grid lines */}
            {[0.25, 0.5, 0.75].map(pct => {
              const y = priceToY(minPrice + priceRange * pct)
              return (
                <line
                  key={pct}
                  x1={0}
                  y1={y}
                  x2={chartWidth}
                  y2={y}
                  stroke="currentColor"
                  strokeOpacity={0.06}
                />
              )
            })}

            {/* Candles */}
            {chartData.map((d, i) => {
              const x = i * 10 + 5
              const bodyTop = priceToY(Math.max(d.open, d.close))
              const bodyBottom = priceToY(Math.min(d.open, d.close))
              const bodyHeight = Math.max(bodyBottom - bodyTop, 0.5)
              const wickTop = priceToY(d.high)
              const wickBottom = priceToY(d.low)
              const color = d.isUp ? '#22c55e' : '#ef4444'

              return (
                <g key={i}>
                  {/* Wick */}
                  <line
                    x1={x}
                    y1={wickTop}
                    x2={x}
                    y2={wickBottom}
                    stroke={color}
                    strokeWidth={0.8}
                  />
                  {/* Body */}
                  <rect
                    x={x - 3}
                    y={bodyTop}
                    width={6}
                    height={bodyHeight}
                    fill={d.isUp ? color : color}
                    rx={0.5}
                  >
                    <title>{d.date} O:{d.open.toLocaleString()} H:{d.high.toLocaleString()} L:{d.low.toLocaleString()} C:{d.close.toLocaleString()}</title>
                  </rect>
                </g>
              )
            })}
          </svg>
        </div>

        {/* Summary row */}
        <div className="flex items-center justify-between mt-2 pt-2 border-t text-[10px] text-muted-foreground">
          <span>시가 {first.open.toLocaleString('ko-KR')}원</span>
          <span>현재 <span className={cn('font-medium', change >= 0 ? 'text-green-500' : 'text-red-500')}>
            {latest.close.toLocaleString('ko-KR')}원
          </span></span>
          <span>고가 {maxPrice.toLocaleString('ko-KR')}원</span>
          <span>저가 {minPrice.toLocaleString('ko-KR')}원</span>
        </div>
      </CardContent>
    </Card>
  )
}
