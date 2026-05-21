'use client'

/**
 * MultiTimeframePanel — Compare signals across multiple timeframes.
 * Uses useMultiTimeframe hook for 1m/5m/15m/1h/D/W analysis.
 */

import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { CardSkeleton } from '@/components/ui/skeletons'
import { cn, formatStockLabel } from '@/lib/utils'
import { Layers } from 'lucide-react'
import { useStockNames } from '@/lib/hooks/use-queries'
import { useMultiTimeframe } from '@/lib/hooks/use-market-queries'

interface MultiTimeframePanelProps {
  symbol: string
}

const TIMEFRAMES = ['5m', '15m', '1h', 'D', 'W']
const TF_LABELS: Record<string, string> = { '5m': '5분', '15m': '15분', '1h': '1시간', 'D': '일봉', 'W': '주봉' }

function signalColor(signal?: string) {
  if (signal === 'buy' || signal === 'strong_buy') return 'text-green-500 bg-green-500/10'
  if (signal === 'sell' || signal === 'strong_sell') return 'text-red-500 bg-red-500/10'
  return 'text-gray-500 bg-gray-500/10'
}

function signalLabel(signal?: string) {
  const labels: Record<string, string> = { strong_buy: '강매수', buy: '매수', hold: '관망', sell: '매도', strong_sell: '강매도' }
  return labels[signal || ''] || '중립'
}

export default function MultiTimeframePanel({ symbol }: MultiTimeframePanelProps) {
  const valid = /^\d{6}$/.test(symbol)
  const { data: mtfData, isLoading } = useMultiTimeframe(symbol, TIMEFRAMES, {
    enabled: valid,
    staleTime: 30_000,
  })
  const { data: nameMap } = useStockNames(valid ? [symbol] : [])

  if (!valid) return null
  if (isLoading) return <CardSkeleton className="h-32" />
  if (!mtfData) return null

  const frames = mtfData.data || []

  // Derive signal from RSI for each timeframe
  function deriveSignal(indicators: { rsi?: number; macd_hist?: number }) {
    const rsi = indicators.rsi
    const macd = indicators.macd_hist
    if (rsi != null && rsi < 30) return 'strong_buy'
    if (rsi != null && rsi < 40) return 'buy'
    if (rsi != null && rsi > 70) return 'strong_sell'
    if (rsi != null && rsi > 60) return 'sell'
    if (macd != null && macd > 0) return 'buy'
    if (macd != null && macd < 0) return 'sell'
    return 'hold'
  }

  return (
    <Card>
      <CardHeader className="py-3 px-4">
        <CardTitle className="text-sm flex items-center gap-1.5">
          <Layers className="h-4 w-4 text-primary" /> 멀티 타임프레임 분석
        </CardTitle>
        <CardDescription className="text-xs">
          {formatStockLabel(nameMap?.[symbol], symbol)} — {TIMEFRAMES.length}개 타임프레임 신호 비교
        </CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-3">
        <div className="grid grid-cols-5 gap-2">
          {TIMEFRAMES.map(tf => {
            const frame = frames.find((f) => f.timeframe === tf)
            const indicators = frame?.indicators
            const signal = indicators ? deriveSignal(indicators) : 'hold'
            const rsi = indicators?.rsi

            return (
              <div key={tf} className={cn('rounded-lg p-2 text-center', signalColor(signal))}>
                <div className="text-[10px] text-muted-foreground mb-1">{TF_LABELS[tf] || tf}</div>
                <Badge variant={signal.includes('buy') ? 'default' : signal.includes('sell') ? 'destructive' : 'secondary'} className="text-[9px] mb-1">
                  {signalLabel(signal)}
                </Badge>
                {rsi != null && (
                  <div className="text-[10px] tabular-nums mt-1">
                    RSI <span className={cn(rsi < 40 ? 'text-green-500' : rsi > 60 ? 'text-red-500' : 'text-muted-foreground')}>
                      {Number(rsi).toFixed(1)}
                    </span>
                  </div>
                )}
                {indicators?.macd_hist != null && (
                  <div className="text-[9px] tabular-nums text-muted-foreground mt-0.5">
                    MACD {indicators.macd_hist >= 0 ? '+' : ''}{Number(indicators.macd_hist).toFixed(2)}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </CardContent>
    </Card>
  )
}
