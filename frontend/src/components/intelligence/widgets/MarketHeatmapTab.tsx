'use client'

import { useMemo } from 'react'
import { useMarketHeatmap, useStockNames } from '@/lib/hooks/use-queries'
import { cn, formatStockLabel } from '@/lib/utils'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { CardSkeleton } from '@/components/ui/skeletons'
import { AlertCircle, RefreshCw, Sparkles } from 'lucide-react'
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from '@/components/ui/popover'

export default function MarketHeatmapTab({ onSelectSymbol }: { onSelectSymbol?: (symbol: string) => void }) {
  const { data: heatmap, isLoading, isError, refetch } = useMarketHeatmap({
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
  })

  const sectors = heatmap?.sectors ?? []

  const allSymbols = useMemo(() => {
    const syms = new Set<string>()
    sectors.forEach((s) => s.stocks?.forEach((st) => syms.add(st.symbol)))
    return Array.from(syms)
  }, [sectors])
  const { data: stockNames } = useStockNames(allSymbols)

  if (isLoading) return <CardSkeleton className="h-64" />

  if (isError) return (
    <div className="flex flex-col items-center justify-center gap-3 py-12">
      <AlertCircle className="h-8 w-8 text-destructive" />
      <p className="text-sm text-muted-foreground">히트맵 데이터를 불러오는데 실패했습니다</p>
      <Button size="sm" variant="outline" onClick={() => refetch()}>
        <RefreshCw className="h-3 w-3 mr-1" /> 다시 시도
      </Button>
    </div>
  )

  const getColor = (pct: number) => {
    if (pct >= 3) return 'bg-green-600 text-white'
    if (pct >= 1) return 'bg-green-500/80 text-white'
    if (pct >= 0) return 'bg-green-400/40 text-green-900 dark:text-green-100'
    if (pct >= -1) return 'bg-red-400/40 text-red-900 dark:text-red-100'
    if (pct >= -3) return 'bg-red-500/80 text-white'
    return 'bg-red-600 text-white'
  }

  return (
    <div className="p-3 space-y-3">
      {/* Market Status Badge */}
      {heatmap && (
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="text-xs">{heatmap.market_status || '장중'}</Badge>
          <span className="text-xs text-muted-foreground">{heatmap.timestamp ? new Date(heatmap.timestamp).toLocaleTimeString('ko-KR') : ''}</span>
        </div>
      )}

      {sectors.length === 0 ? (
        <Card><CardContent className="py-8 text-center text-sm text-muted-foreground">히트맵 데이터가 없습니다</CardContent></Card>
      ) : (
        <div className="space-y-4">
          {sectors.map((sector) => (
            <Card key={sector.sector_name}>
              <CardHeader className="py-2 px-4">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-sm font-medium">{sector.sector_name}</CardTitle>
                  <Badge className={cn('text-xs font-mono', getColor(sector.avg_change_pct))}>
                    {sector.avg_change_pct >= 0 ? '+' : ''}{Number(sector.avg_change_pct).toFixed(2)}%
                  </Badge>
                </div>
              </CardHeader>
              <CardContent className="px-4 pb-3">
                <div className="flex flex-wrap gap-1.5">
                  {sector.stocks.map((stock) => (
                    <Popover key={stock.symbol}>
                      <PopoverTrigger asChild>
                        <button
                          className={cn(
                            'rounded px-3 py-2 sm:px-2 sm:py-1 text-xs font-mono transition-all hover:scale-105 cursor-pointer hover:ring-1 hover:ring-primary/50',
                            getColor(stock.change_pct),
                          )}
                        >
                          <span className="font-medium">{formatStockLabel(stockNames?.[stock.symbol], stock.symbol)}</span>
                          <span className="ml-1 opacity-80">
                            {stock.change_pct >= 0 ? '+' : ''}{Number(stock.change_pct).toFixed(1)}%
                          </span>
                        </button>
                      </PopoverTrigger>
                      <PopoverContent className="w-52 p-3">
                        <div className="space-y-1.5">
                          <p className="text-sm font-semibold">{formatStockLabel(stockNames?.[stock.symbol], stock.symbol)}</p>
                          {stock.price != null && (
                            <p className="text-sm tabular-nums">₩{stock.price.toLocaleString()}</p>
                          )}
                          <Badge className={cn('text-xs', getColor(stock.change_pct))}>
                            {stock.change_pct >= 0 ? '+' : ''}{Number(stock.change_pct).toFixed(2)}%
                          </Badge>
                          {(stock as any).volume != null && (
                            <p className="text-[10px] text-muted-foreground">
                              거래량: {((stock as any).volume).toLocaleString()}
                            </p>
                          )}
                          {onSelectSymbol && (
                            <Button size="sm" className="h-7 text-xs w-full gap-1 mt-2" onClick={(e) => { e.stopPropagation(); onSelectSymbol(stock.symbol) }}>
                              <Sparkles className="h-3 w-3" /> AI 분석
                            </Button>
                          )}
                        </div>
                      </PopoverContent>
                    </Popover>
                  ))}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
