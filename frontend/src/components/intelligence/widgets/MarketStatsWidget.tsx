'use client'

/**
 * Market Stats Widget (ES)
 * Shows aggregated OHLCV statistics per symbol from Elasticsearch.
 */

import { useQuery } from '@tanstack/react-query'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { CardSkeleton } from '@/components/ui/skeletons'
import { BarChart3, Activity } from 'lucide-react'
import { esAlertsApi } from '@/lib/api/client'
import { useStockNames } from '@/lib/hooks/use-queries'
import { formatStockLabel } from '@/lib/utils'

interface MarketStatsWidgetProps {
  symbols: string[]
  days?: number
}

export default function MarketStatsWidget({ symbols, days = 30 }: MarketStatsWidgetProps) {
  const symbolStr = symbols.join(',')

  const { data, isLoading } = useQuery({
    queryKey: ['es', 'market-stats', symbolStr, days],
    queryFn: () => esAlertsApi.getMarketStats(symbolStr, days),
    enabled: symbols.length > 0,
    staleTime: 300_000,
  })

  const { data: nameMap } = useStockNames(symbols)

  if (isLoading) return <CardSkeleton className="h-48" />
  if (!data || data.stats.length === 0) return null

  return (
    <Card>
      <CardHeader className="py-3 px-4">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm flex items-center gap-1.5">
            <BarChart3 className="h-4 w-4" />
            시장 통계 (ES)
          </CardTitle>
          <Badge variant="secondary" className="text-[10px]">
            {days}일
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="px-4 pb-3">
        <div className="space-y-2">
          {data.stats.map((stat) => (
            <div key={stat.symbol} className="flex items-center gap-3 p-2 rounded-md border text-xs">
              <div className="flex-1 min-w-0">
                <span className="font-medium">
                  {formatStockLabel(nameMap?.[stat.symbol], stat.symbol)}
                </span>
              </div>
              <div className="text-right shrink-0 space-y-0.5">
                <div className="flex items-center gap-2">
                  <span className="text-muted-foreground">평균:</span>
                  <span className="font-mono">{Math.round(stat.avg_close).toLocaleString()}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-muted-foreground">변동성:</span>
                  <span className="font-mono">{(stat.volatility * 100).toFixed(1)}%</span>
                </div>
              </div>
              <div className="text-right shrink-0 space-y-0.5">
                <div className="flex items-center gap-2">
                  <span className="text-muted-foreground">거래량:</span>
                  <span className="font-mono">{(stat.total_volume / 1_000_000).toFixed(1)}M</span>
                </div>
                <div className="flex items-center gap-2">
                  <Activity className="h-3 w-3 text-muted-foreground" />
                  <span className="font-mono">{stat.data_points}건</span>
                </div>
              </div>
            </div>
          ))}
        </div>
        <p className="text-[9px] text-muted-foreground mt-2">
          응답: {data.took_ms}ms
        </p>
      </CardContent>
    </Card>
  )
}
