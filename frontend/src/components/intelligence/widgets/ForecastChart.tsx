'use client'

/**
 * ForecastChart — Displays AI price forecast with confidence bands.
 * Uses usePredictionForecast (Prophet/ARIMA) for 5-day ahead prediction.
 */

import { useMemo } from 'react'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { CardSkeleton } from '@/components/ui/skeletons'
import { cn, formatStockLabel } from '@/lib/utils'
import { TrendingUp, TrendingDown, Minus } from 'lucide-react'
import { useStockNames } from '@/lib/hooks/use-queries'
import { usePredictionForecast } from '@/lib/hooks/use-prediction-queries'
import type { ForecastPoint } from '@/lib/api/prediction'

interface ForecastChartProps {
  symbol: string
  days?: number
}

function trendIcon(dir?: string) {
  if (dir === 'strong_up' || dir === 'up') return <TrendingUp className="h-4 w-4 text-green-500" />
  if (dir === 'strong_down' || dir === 'down') return <TrendingDown className="h-4 w-4 text-red-500" />
  return <Minus className="h-4 w-4 text-gray-500" />
}

function trendLabel(dir?: string) {
  const labels: Record<string, string> = { strong_up: '강한 상승', up: '상승', sideways: '횡보', down: '하락', strong_down: '강한 하락' }
  return labels[dir || ''] || '알 수 없음'
}

export default function ForecastChart({ symbol, days = 5 }: ForecastChartProps) {
  const valid = /^\d{6}$/.test(symbol)
  const { data: forecast, isLoading } = usePredictionForecast(symbol, days, {
    enabled: valid,
    staleTime: 600_000,
  })
  const { data: nameMap } = useStockNames(valid ? [symbol] : [])

  const chartData = useMemo(() => {
    if (!forecast?.forecast_points?.length) return null
    const pts = forecast.forecast_points
    const prices = pts.map(p => p.predicted_price)
    const lowers = pts.map(p => p.lower_bound)
    const uppers = pts.map(p => p.upper_bound)
    const allValues = [...prices, ...lowers, ...uppers]
    const min = Math.min(...allValues)
    const max = Math.max(...allValues)
    const range = Math.max(max - min, 1)
    return { pts, min, max, range }
  }, [forecast])

  if (!valid) return null
  if (isLoading) return <CardSkeleton className="h-48" />
  if (!forecast || !chartData) return null

  const { pts, min, range } = chartData
  const W = pts.length * 50
  const H = 120

  const toY = (v: number) => H - ((v - min) / range) * (H - 10) - 5

  return (
    <Card>
      <CardHeader className="py-3 px-4">
        <div className="flex items-center justify-between">
          <div>
            <CardTitle className="text-sm flex items-center gap-1.5">
              {trendIcon(forecast.trend_direction)}
              AI 주가 예측
            </CardTitle>
            <CardDescription className="text-xs">
              {formatStockLabel(nameMap?.[symbol], symbol)} — {days}일 예측 ({forecast.model_type})
            </CardDescription>
          </div>
          <div className="flex items-center gap-1.5">
            <Badge variant={forecast.trend_direction?.includes('up') ? 'default' : forecast.trend_direction?.includes('down') ? 'destructive' : 'secondary'} className="text-[10px]">
              {trendLabel(forecast.trend_direction)}
            </Badge>
            <span className={cn('text-xs font-medium tabular-nums', forecast.predicted_return_pct >= 0 ? 'text-green-500' : 'text-red-500')}>
              {forecast.predicted_return_pct >= 0 ? '+' : ''}{Number(forecast.predicted_return_pct).toFixed(2)}%
            </span>
          </div>
        </div>
      </CardHeader>
      <CardContent className="px-4 pb-4">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-32" preserveAspectRatio="none">
          {/* Confidence band */}
          <path
            d={`M${pts.map((p, i) => `${i * 50},${toY(p.upper_bound)}`).join(' L')} L${pts.map((p, i) => `${(pts.length - 1 - i) * 50},${toY(pts[pts.length - 1 - i].lower_bound)}`).join(' L')} Z`}
            fill="hsl(var(--primary))"
            fillOpacity="0.1"
          />

          {/* Upper bound */}
          <polyline
            points={pts.map((p, i) => `${i * 50},${toY(p.upper_bound)}`).join(' ')}
            fill="none"
            stroke="hsl(var(--primary))"
            strokeOpacity="0.3"
            strokeWidth="1"
            strokeDasharray="4 2"
          />

          {/* Lower bound */}
          <polyline
            points={pts.map((p, i) => `${i * 50},${toY(p.lower_bound)}`).join(' ')}
            fill="none"
            stroke="hsl(var(--primary))"
            strokeOpacity="0.3"
            strokeWidth="1"
            strokeDasharray="4 2"
          />

          {/* Predicted line */}
          <polyline
            points={pts.map((p, i) => `${i * 50},${toY(p.predicted_price)}`).join(' ')}
            fill="none"
            stroke="hsl(var(--primary))"
            strokeWidth="2.5"
            strokeLinejoin="round"
          />

          {/* Data points */}
          {pts.map((p, i) => (
            <circle key={i} cx={i * 50} cy={toY(p.predicted_price)} r="3" fill="hsl(var(--primary))">
              <title>{p.date}: {p.predicted_price.toLocaleString()}원 ({p.lower_bound.toLocaleString()} ~ {p.upper_bound.toLocaleString()})</title>
            </circle>
          ))}
        </svg>

        {/* X-axis dates */}
        <div className="flex justify-between mt-1">
          {pts.map((p, i) => (
            <span key={i} className="text-[9px] text-muted-foreground">{p.date.slice(5)}</span>
          ))}
        </div>

        {/* Stats */}
        <div className="flex items-center gap-3 mt-2 pt-2 border-t text-[10px] text-muted-foreground">
          <span>신뢰도: <strong className="text-foreground">{Number(forecast.confidence_score * 100).toFixed(0)}%</strong></span>
          {forecast.mape != null && <span>MAPE: <strong className="text-foreground">{Number(forecast.mape).toFixed(1)}%</strong></span>}
        </div>
      </CardContent>
    </Card>
  )
}
