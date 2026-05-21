'use client'

/**
 * Watchlist AI Summary — Shows AI scores for user's watchlist symbols.
 * Integrated into the intelligence page's "추천/예측" mega-tab group.
 */

import { useMemo } from 'react'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { CardSkeleton } from '@/components/ui/skeletons'
import { cn, formatStockLabel } from '@/lib/utils'
import { Eye, TrendingUp, TrendingDown, AlertTriangle } from 'lucide-react'
import { useStockNames } from '@/lib/hooks/use-queries'
import { useWatchlist } from '@/lib/hooks/use-social-queries'
import { usePredictionBatchScores } from '@/lib/hooks/use-prediction-queries'

interface WatchlistAISummaryProps {
  onSelectSymbol?: (symbol: string) => void
}

function actionLabel(action?: string) {
  if (action === 'buy' || action === 'strong_buy') return { text: '매수', variant: 'default' as const, icon: TrendingUp }
  if (action === 'sell' || action === 'strong_sell') return { text: '매도', variant: 'destructive' as const, icon: TrendingDown }
  return { text: '관망', variant: 'secondary' as const, icon: AlertTriangle }
}

export default function WatchlistAISummary({ onSelectSymbol }: WatchlistAISummaryProps) {
  const { data: watchlist, isLoading: wlLoading } = useWatchlist({ staleTime: 60_000 })
  const symbols = useMemo(() => watchlist?.symbols || [], [watchlist])
  const { data: nameMap } = useStockNames(symbols)
  const { data: scores, isLoading: scoresLoading } = usePredictionBatchScores(symbols, 30, {
    enabled: symbols.length > 0,
    staleTime: 300_000,
  })

  if (wlLoading || scoresLoading) return <CardSkeleton className="h-40" />
  if (!symbols.length) return (
    <Card>
      <CardContent className="py-8 text-center text-sm text-muted-foreground">
        <Eye className="h-6 w-6 mx-auto text-muted-foreground/40 mb-2" />
        워치리스트에 종목을 추가하면 AI 요약을 볼 수 있습니다
      </CardContent>
    </Card>
  )

  const items = (scores || []).map((s: {
    symbol: string
    total_score?: number
    action?: string
    confidence?: number
    risk_flags?: string[]
  }) => {
    const { text, variant, icon: Icon } = actionLabel(s.action)
    return { ...s, actionText: text, actionVariant: variant, ActionIcon: Icon }
  }).sort((a, b) => (b.total_score ?? 0) - (a.total_score ?? 0))

  return (
    <Card>
      <CardHeader className="py-3 px-4">
        <CardTitle className="text-sm flex items-center gap-1.5">
          <Eye className="h-4 w-4 text-primary" /> 워치리스트 AI 요약
        </CardTitle>
        <CardDescription className="text-xs">{symbols.length}종목의 AI 예측 점수 요약</CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-3">
        <div className="space-y-1.5">
          {items.map(item => (
            <button
              key={item.symbol}
              className="w-full flex items-center justify-between py-2 px-2 rounded hover:bg-muted/60 transition-colors text-left"
              onClick={() => onSelectSymbol?.(item.symbol)}
            >
              <div className="flex items-center gap-2 min-w-0">
                <item.ActionIcon className={cn('h-3.5 w-3.5 shrink-0', item.actionVariant === 'default' ? 'text-green-500' : item.actionVariant === 'destructive' ? 'text-red-500' : 'text-yellow-500')} />
                <span className="text-xs font-medium truncate">{formatStockLabel(nameMap?.[item.symbol], item.symbol)}</span>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <Badge variant={item.actionVariant} className="text-[9px] h-4 px-1">
                  {item.actionText}
                </Badge>
                <span className="text-[10px] tabular-nums font-medium w-8 text-right">
                  {Number(item.total_score ?? 0).toFixed(0)}점
                </span>
                <span className="text-[9px] text-muted-foreground tabular-nums">
                  신뢰 {Number((item.confidence ?? 0) * 100).toFixed(0)}%
                </span>
              </div>
            </button>
          ))}
        </div>
        {items.some(i => (i.risk_flags?.length ?? 0) > 0) && (
          <div className="mt-2 pt-2 border-t">
            <span className="text-[10px] text-muted-foreground flex items-center gap-1">
              <AlertTriangle className="h-3 w-3" /> 리스크 플래그 감지:
            </span>
            <div className="flex flex-wrap gap-1 mt-1">
              {items
                .filter(i => (i.risk_flags?.length ?? 0) > 0)
                .flatMap(i => (i.risk_flags ?? []).map(f => `${formatStockLabel(nameMap?.[i.symbol], i.symbol)}: ${f}`))
                .slice(0, 5)
                .map((flag, idx) => (
                  <Badge key={idx} variant="outline" className="text-[9px] text-orange-600">
                    {flag}
                  </Badge>
                ))
              }
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
