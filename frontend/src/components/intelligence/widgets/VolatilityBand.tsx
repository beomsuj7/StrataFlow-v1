'use client'

/**
 * VolatilityBand — Shows volatility metrics for a stock.
 * Uses useVolatility hook from market-queries.
 */

import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { CardSkeleton } from '@/components/ui/skeletons'
import { cn, formatStockLabel } from '@/lib/utils'
import { Activity } from 'lucide-react'
import { useStockNames } from '@/lib/hooks/use-queries'
import { useVolatility } from '@/lib/hooks/use-market-queries'

interface VolatilityBandProps {
  symbol: string
}

function riskLevel(vol: number) {
  if (vol >= 40) return { label: '매우 높음', variant: 'destructive' as const, color: 'text-red-500' }
  if (vol >= 25) return { label: '높음', variant: 'destructive' as const, color: 'text-orange-500' }
  if (vol >= 15) return { label: '보통', variant: 'secondary' as const, color: 'text-yellow-500' }
  return { label: '낮음', variant: 'default' as const, color: 'text-green-500' }
}

export default function VolatilityBand({ symbol }: VolatilityBandProps) {
  const valid = /^\d{6}$/.test(symbol)
  const { data: volData, isLoading } = useVolatility(symbol, {
    enabled: valid,
    staleTime: 30_000,
  })
  const { data: nameMap } = useStockNames(valid ? [symbol] : [])

  if (!valid) return null
  if (isLoading) return <CardSkeleton className="h-20" />
  if (!volData) return null

  const vol = Number(volData.annualized_volatility ?? volData.historical_volatility ?? 0) * 100
  const { label, variant, color } = riskLevel(vol)
  const atr = Number(volData.return_std_dev ?? 0) * 100
  const priceRangePct = Number(volData.price_range_percent ?? 0)
  const interpretation = volData.volatility_interpretation ?? ''

  return (
    <Card>
      <CardHeader className="py-3 px-4">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm flex items-center gap-1.5">
            <Activity className="h-4 w-4 text-primary" /> 변동성 분석
          </CardTitle>
          <Badge variant={variant} className="text-[10px]">{label}</Badge>
        </div>
        <CardDescription className="text-xs">
          {formatStockLabel(nameMap?.[symbol], symbol)}
        </CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-3">
        <div className="grid grid-cols-3 gap-3">
          <div className="text-center">
            <span className="text-[10px] text-muted-foreground">연간 변동성</span>
            <p className={cn('text-sm font-bold tabular-nums', color)}>
              {Number(vol).toFixed(1)}%
            </p>
          </div>
          {atr > 0 && (
            <div className="text-center">
              <span className="text-[10px] text-muted-foreground">일일 표준편차</span>
              <p className="text-sm font-bold tabular-nums text-foreground">
                {Number(atr).toFixed(2)}%
              </p>
            </div>
          )}
          {priceRangePct > 0 && (
            <div className="text-center">
              <span className="text-[10px] text-muted-foreground">가격 범위</span>
              <p className="text-sm font-bold tabular-nums text-foreground">
                {Number(priceRangePct).toFixed(1)}%
              </p>
            </div>
          )}
        </div>

        {/* Volatility bar */}
        <div className="mt-2 pt-2 border-t">
          <div className="flex items-center gap-2 text-[10px]">
            <span className="text-green-500">낮음</span>
            <div className="flex-1 bg-muted rounded-full h-2.5 overflow-hidden relative">
              <div
                className="h-full bg-gradient-to-r from-green-500 via-yellow-500 to-red-500 rounded-full"
                style={{ width: `${Math.min(vol / 50 * 100, 100)}%` }}
              />
            </div>
            <span className="text-red-500">높음</span>
          </div>
          {interpretation && (
            <p className="text-[9px] text-muted-foreground mt-1 text-center">{interpretation}</p>
          )}
        </div>
      </CardContent>
    </Card>
  )
}
