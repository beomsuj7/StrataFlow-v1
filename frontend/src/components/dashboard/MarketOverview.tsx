'use client'

import React from 'react'
import { useMarketOverview } from '@/lib/hooks/use-queries'
import { useKisMarketTime } from '@/lib/hooks/use-kis-queries'
import { Card, CardContent, CardHeader, CardTitle } from '../ui/card'
import { TrendingUp, TrendingDown, AlertCircle, Globe } from 'lucide-react'
import { Badge } from '../ui/badge'
import { cn, formatStockLabel } from '../../lib/utils'
import Link from 'next/link'

export function MarketOverview() {
  const { data: overview, isLoading, isError, error } = useMarketOverview({
    refetchInterval: 60000,
    refetchOnWindowFocus: false,
    refetchIntervalInBackground: false,
  })
  const { data: kisMarketTime } = useKisMarketTime({ staleTime: 60_000 }) as { data: Record<string, unknown> | undefined }

  return (
    <Card data-testid="market-overview">
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="flex items-center gap-2">
          <Globe className="h-4 w-4 text-muted-foreground" />
          시장 개요
          {kisMarketTime && (
            <Badge variant={kisMarketTime.is_open ? 'default' : 'secondary'} className="text-[10px] h-4 px-1.5">
              {kisMarketTime.is_open ? '장중' : '장마감'}
            </Badge>
          )}
        </CardTitle>
        <Link href="/market" className="text-xs text-primary hover:underline">모두 보기</Link>
      </CardHeader>
      <CardContent>
        {/* Loading State */}
        {isLoading && (
          <div className="space-y-3 animate-pulse">
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-lg border p-3">
                <div className="h-3 w-12 rounded bg-muted mb-2" />
                <div className="h-5 w-20 rounded bg-muted" />
              </div>
              <div className="rounded-lg border p-3">
                <div className="h-3 w-12 rounded bg-muted mb-2" />
                <div className="h-5 w-20 rounded bg-muted" />
              </div>
            </div>
            {Array.from({ length: 3 }).map((_, i) => (
              <div key={i} className="flex items-center justify-between p-2">
                <div className="h-4 w-24 rounded bg-muted" />
                <div className="h-4 w-16 rounded bg-muted" />
              </div>
            ))}
          </div>
        )}

        {/* Error State */}
        {isError && (
          <div className="flex flex-col items-center justify-center py-8 text-center">
            <AlertCircle className="h-8 w-8 text-destructive mb-2" />
            <p className="text-sm text-destructive font-medium">시장 데이터 로드 실패</p>
            <p className="text-xs text-muted-foreground mt-1">
              {error instanceof Error ? error.message : '네트워크 오류'}
            </p>
          </div>
        )}

        {/* Empty State */}
        {!isLoading && !isError && !overview && (
          <div className="flex flex-col items-center justify-center py-8 text-center">
            <Globe className="h-8 w-8 text-muted-foreground mb-2" />
            <p className="text-sm text-muted-foreground">시장 데이터가 없습니다</p>
          </div>
        )}

        {/* Success State */}
        {!isLoading && !isError && overview && (
          <div className="space-y-4">
            {/* Market Indices */}
            {overview.indices && overview.indices.length > 0 && (
              <div className="grid grid-cols-2 gap-3">
                {overview.indices.slice(0, 4).map((index) => (
                  <div key={index.code} className="rounded-lg border p-3">
                    <div className="text-xs text-muted-foreground">{index.name}</div>
                    <div className="text-lg font-semibold text-foreground">
                      {index.value?.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                    </div>
                    <div className={cn(
                      'flex items-center gap-1 text-xs mt-0.5',
                      (index.changePercent ?? 0) >= 0 ? 'text-green-500 dark:text-green-400' : 'text-red-500 dark:text-red-400'
                    )}>
                      {(index.changePercent ?? 0) >= 0 ? (
                        <TrendingUp className="h-3 w-3" />
                      ) : (
                        <TrendingDown className="h-3 w-3" />
                      )}
                      <span>{(index.change ?? 0) >= 0 ? '+' : ''}{(index.change ?? 0).toLocaleString(undefined, { maximumFractionDigits: 2 })}</span>
                      <span>({(index.changePercent ?? 0) >= 0 ? '+' : ''}{Number(index.changePercent ?? 0).toFixed(2)}%)</span>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Sentiment Badge */}
            {overview.sentiment && (
              <div className="flex items-center justify-between rounded-lg bg-muted/50 p-3">
                <span className="text-sm text-muted-foreground">시장 감성</span>
                <Badge variant={
                  overview.sentiment.overall === 'bullish' ? 'default' :
                  overview.sentiment.overall === 'bearish' ? 'destructive' : 'secondary'
                }>
                  {overview.sentiment.overall === 'bullish' ? '🐂 강세' :
                   overview.sentiment.overall === 'bearish' ? '🐻 약세' : '⚖️ 중립'}
                </Badge>
              </div>
            )}

            {/* Top Gainers Preview */}
            {overview.topGainers && overview.topGainers.length > 0 && (
              <div>
                <p className="text-xs font-semibold text-muted-foreground mb-2">상승 상위</p>
                <div className="space-y-1.5">
                  {overview.topGainers.slice(0, 3).map((stock) => (
                    <div key={stock.symbol} className="flex items-center justify-between text-sm">
                      <div className="flex flex-col">
                        <span className="font-medium text-foreground">{formatStockLabel(stock.name, stock.symbol)}</span>
                      </div>
                      <span className="text-green-500 font-mono text-xs">
                        +{Number(stock.changePercent ?? 0).toFixed(2)}%
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  )
}