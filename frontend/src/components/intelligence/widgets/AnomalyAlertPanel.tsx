'use client'

/**
 * AnomalyAlertPanel — Shows anomaly detection alerts (news spikes, sentiment shifts).
 * Uses usePredictionAnomalies hook.
 */

import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { CardSkeleton } from '@/components/ui/skeletons'
import { cn, formatStockLabel } from '@/lib/utils'
import { AlertTriangle, Zap, TrendingUp, TrendingDown } from 'lucide-react'
import { useStockNames } from '@/lib/hooks/use-queries'
import { usePredictionAnomalies } from '@/lib/hooks/use-prediction-queries'

interface AnomalyAlertPanelProps {
  symbol: string
}

function severityColor(sev: number) {
  if (sev >= 0.8) return 'text-red-500 bg-red-500/10'
  if (sev >= 0.5) return 'text-orange-500 bg-orange-500/10'
  return 'text-yellow-500 bg-yellow-500/10'
}

function sentimentIcon(s?: string) {
  if (s === 'bullish') return <TrendingUp className="h-3.5 w-3.5 text-green-500" />
  if (s === 'bearish') return <TrendingDown className="h-3.5 w-3.5 text-red-500" />
  return <AlertTriangle className="h-3.5 w-3.5 text-yellow-500" />
}

export default function AnomalyAlertPanel({ symbol }: AnomalyAlertPanelProps) {
  const valid = /^\d{6}$/.test(symbol)
  const { data: anomalies, isLoading } = usePredictionAnomalies(symbol, {
    enabled: valid,
    staleTime: 300_000,
  })
  const { data: nameMap } = useStockNames(valid ? [symbol] : [])

  if (!valid) return null
  if (isLoading) return <CardSkeleton className="h-32" />
  if (!anomalies || anomalies.length === 0) return null

  return (
    <Card className="border-orange-500/30">
      <CardHeader className="py-3 px-4">
        <CardTitle className="text-sm flex items-center gap-1.5">
          <Zap className="h-4 w-4 text-orange-500" />
          이상 탐지 알림
        </CardTitle>
        <CardDescription className="text-xs">
          {formatStockLabel(nameMap?.[symbol], symbol)} — {anomalies.length}건의 이상 신호
        </CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-3 space-y-2">
        {anomalies.slice(0, 5).map((alert, i) => (
          <div key={`${alert.anomaly_type}-${i}`} className={cn('flex items-start gap-2 p-2 rounded-md', severityColor(alert.severity))}>
            {sentimentIcon(alert.event_sentiment)}
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-1.5 mb-0.5">
                <Badge variant="outline" className="text-[9px] px-1">
                  {alert.anomaly_type}
                </Badge>
                <span className="text-[9px] text-muted-foreground">
                  심각도: {Number(alert.severity * 100).toFixed(0)}%
                </span>
                <span className="text-[9px] text-muted-foreground">
                  {new Date(alert.detected_at).toLocaleString('ko-KR', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                </span>
              </div>
              <p className="text-[11px] line-clamp-2">{alert.description}</p>
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  )
}
