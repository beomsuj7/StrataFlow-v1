'use client'

import React, { useState } from 'react'
import { useRouter } from 'next/navigation'
import { useMarketGainers, useMarketLosers } from '@/lib/hooks/use-queries'
import { Card, CardContent, CardHeader, CardTitle } from '../ui/card'
import { TrendingUp, TrendingDown, AlertCircle, BarChart3 } from 'lucide-react'
import { formatCurrency, formatPercent, cn, formatStockLabel } from '../../lib/utils'
import Link from 'next/link'
import { useTradingStore } from '@/stores/trading-store'

export function TopMovers() {
  const router = useRouter()
  const setSelectedSymbol = useTradingStore((s) => s.setSelectedSymbol)
  const [tab, setTab] = useState<'gainers' | 'losers'>('gainers')

  const { data: topGainers, isLoading: gainersLoading, isError: gainersError, error: gainersErr } = useMarketGainers(10, '1d', {
    refetchInterval: 60000,
    refetchOnWindowFocus: false,
    refetchIntervalInBackground: false,
  })
  const { data: topLosers, isLoading: losersLoading, isError: losersError, error: losersErr } = useMarketLosers(10, '1d', {
    refetchInterval: 60000,
    refetchOnWindowFocus: false,
    refetchIntervalInBackground: false,
  })

  const stocks = tab === 'gainers' ? topGainers : topLosers
  const isLoading = tab === 'gainers' ? gainersLoading : losersLoading
  const isError = tab === 'gainers' ? gainersError : losersError
  const error = tab === 'gainers' ? gainersErr : losersErr

  return (
    <Card data-testid="top-movers">
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="flex items-center gap-2">
          <BarChart3 className="h-4 w-4 text-muted-foreground" />
          급등락 종목
        </CardTitle>
        <Link href="/market" className="text-xs text-primary hover:underline">모두 보기</Link>
      </CardHeader>
      <CardContent>
        {/* Tab Switcher */}
        <div className="flex gap-1 mb-3 p-0.5 bg-muted rounded-md">
          <button
            type="button"
            onClick={() => setTab('gainers')}
            className={cn(
              'flex-1 text-xs font-medium py-1.5 rounded transition-colors',
              tab === 'gainers'
                ? 'bg-background text-green-600 dark:text-green-400 shadow-sm'
                : 'text-muted-foreground hover:text-foreground'
            )}
          >
            <TrendingUp className="h-3 w-3 inline mr-1" />급등
          </button>
          <button
            type="button"
            onClick={() => setTab('losers')}
            className={cn(
              'flex-1 text-xs font-medium py-1.5 rounded transition-colors',
              tab === 'losers'
                ? 'bg-background text-red-600 dark:text-red-400 shadow-sm'
                : 'text-muted-foreground hover:text-foreground'
            )}
          >
            <TrendingDown className="h-3 w-3 inline mr-1" />급락
          </button>
        </div>

        {/* Loading State */}
        {isLoading && (
          <div className="space-y-3">
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="flex items-center justify-between rounded-lg border p-3 animate-pulse">
                <div className="flex items-center gap-3">
                  <div className="h-8 w-8 rounded-full bg-muted" />
                  <div className="space-y-1.5">
                    <div className="h-4 w-16 rounded bg-muted" />
                    <div className="h-3 w-24 rounded bg-muted" />
                  </div>
                </div>
                <div className="space-y-1.5 text-right">
                  <div className="h-4 w-20 rounded bg-muted" />
                  <div className="h-3 w-14 rounded bg-muted" />
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Error State */}
        {isError && (
          <div className="flex flex-col items-center justify-center py-8 text-center">
            <AlertCircle className="h-8 w-8 text-destructive mb-2" />
            <p className="text-sm text-destructive font-medium">데이터 로드 실패</p>
            <p className="text-xs text-muted-foreground mt-1">
              {error instanceof Error ? error.message : '네트워크 오류'}
            </p>
          </div>
        )}

        {/* Empty State */}
        {!isLoading && !isError && (!stocks || stocks.length === 0) && (
          <div className="flex flex-col items-center justify-center py-8 text-center">
            <BarChart3 className="h-8 w-8 text-muted-foreground mb-2" />
            <p className="text-sm text-muted-foreground">
              {tab === 'gainers' ? '급등 종목이 없습니다' : '급락 종목이 없습니다'}
            </p>
            <p className="text-xs text-muted-foreground mt-1">시장 데이터가 준비되면 여기에 표시됩니다</p>
          </div>
        )}

        {/* Success State */}
        {!isLoading && !isError && stocks && stocks.length > 0 && (
          <div className="space-y-3">
            {stocks.slice(0, 5).map((stock, index) => {
              const change = stock.changePercent ?? 0
              const isPositive = change >= 0

              const handleClick = () => {
                setSelectedSymbol(stock.symbol)
                router.push('/terminal')
              }

              return (
                <button
                  key={stock.symbol}
                  onClick={handleClick}
                  type="button"
                  className="flex w-full items-center justify-between rounded-lg border p-3 hover:bg-muted/50 transition-colors cursor-pointer text-left"
                >
                  <div className="flex items-center gap-3">
                    <div className="flex h-8 w-8 items-center justify-center rounded-full bg-primary/10 text-sm font-semibold text-primary">
                      {index + 1}
                    </div>
                    <div>
                      <div className="font-medium text-foreground flex items-center gap-1.5">
                        {formatStockLabel(stock.name, stock.symbol)}
                        {stock.market && (
                          <span className={`inline-flex items-center rounded px-1 py-0.5 text-[10px] font-semibold leading-none ${stock.market === 'KOSPI' ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300' : 'bg-purple-100 text-purple-700 dark:bg-purple-900/40 dark:text-purple-300'}`}>
                            {stock.market}
                          </span>
                        )}
                        {stock.stockType && stock.stockType !== 'COMMON' && (
                          <span className="inline-flex items-center rounded bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300 px-1 py-0.5 text-[10px] font-semibold leading-none">
                            {stock.stockType}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="font-semibold text-foreground">
                      {formatCurrency(stock.price ?? 0)}
                    </div>
                    <div className={`flex items-center justify-end gap-1 text-xs ${
                      isPositive ? 'text-green-500 dark:text-green-400' : 'text-red-500 dark:text-red-400'
                    }`}>
                      {isPositive ? (
                        <TrendingUp className="h-3 w-3" />
                      ) : (
                        <TrendingDown className="h-3 w-3" />
                      )}
                      {formatPercent(change)}
                    </div>
                  </div>
                </button>
              )
            })}
          </div>
        )}
      </CardContent>
    </Card>
  )
}