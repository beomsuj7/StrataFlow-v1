'use client'

import { useState } from 'react'
import { useRouter } from 'next/navigation'
import { cn, formatStockLabel } from '@/lib/utils'
import { Star, TrendingUp, TrendingDown, Plus, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { SparklineChart } from './sparkline-chart'
import { SparklineSkeleton } from '@/components/ui/skeletons'
import { useTradingStore } from '@/stores/trading-store'
import { useStockHistory, useStockNames, useAddToWatchlist, useRemoveFromWatchlist } from '@/lib/hooks/use-queries'
import { toast } from 'react-hot-toast'

interface WatchlistItemProps {
  symbol: string
  name?: string
  onRemove: (symbol: string) => void
}

function WatchlistItem({ symbol, name, onRemove }: WatchlistItemProps) {
  const { data, isLoading, isError, refetch } = useStockHistory(symbol)
  const setSelectedSymbol = useTradingStore((state) => state.setSelectedSymbol)
  const router = useRouter()

  const handleClick = () => {
    setSelectedSymbol(symbol)
    router.push('/terminal')
  }

  if (isLoading) {
    return (
      <div className="p-4 border-b last:border-b-0">
        <div className="flex items-center justify-between mb-2">
          <div className="animate-pulse">
            <div className="h-4 w-16 bg-muted rounded mb-1" />
            <div className="h-3 w-24 bg-muted rounded" />
          </div>
          <div className="h-6 w-16 bg-muted rounded animate-pulse" />
        </div>
        <SparklineSkeleton />
      </div>
    )
  }

  if (isError) {
    return (
      <div className="p-4 border-b last:border-b-0 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="font-semibold text-sm">{formatStockLabel(name, symbol)}</span>
          <span className="text-xs text-destructive">로딩 실패</span>
        </div>
        <div className="flex items-center gap-1">
          <Button variant="ghost" size="sm" className="h-6 px-2 text-xs" onClick={(e) => { e.stopPropagation(); refetch(); }}>
            다시 시도
          </Button>
          <Button variant="ghost" size="sm" className="h-6 w-6 p-0 opacity-0 group-hover:opacity-100 focus:opacity-100" onClick={(e) => { e.stopPropagation(); onRemove(symbol); }} aria-label={`${formatStockLabel(name, symbol)} 즐겨찾기 제거`}>
            <X className="h-3 w-3" />
          </Button>
        </div>
      </div>
    )
  }

  const latestPrice = data?.[data.length - 1]
  const prevPrice = data && data.length >= 2 ? data[data.length - 2] : null
  const change = latestPrice && prevPrice ? latestPrice.close - prevPrice.close : 0
  const changePercent = prevPrice && prevPrice.close !== 0 ? (change / prevPrice.close) * 100 : 0
  const isUp = change >= 0

  const chartData = data?.map((d) => ({ value: d.close })) || []

  return (
    <div className="group p-4 border-b last:border-b-0 hover:bg-accent/50 transition-colors cursor-pointer focus:outline-none focus:ring-2 focus:ring-ring"
         onClick={handleClick}
         onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') handleClick() }}
         tabIndex={0}
         role="button"
         aria-label={`${formatStockLabel(name, symbol)} 터미널에서 보기`}>
      <div className="flex items-center justify-between mb-2">
        <div>
          <div className="flex items-center space-x-2">
            <span className="font-semibold">{formatStockLabel(name, symbol)}</span>
            <Star className="h-3 w-3 fill-yellow-400 text-yellow-400" />
          </div>
          <span className="text-xs text-muted-foreground">
            ₩{Math.round(latestPrice?.close ?? 0).toLocaleString() || '---'}
          </span>
        </div>
        <div className="flex items-center space-x-2">
          <div className={cn('text-sm font-medium', isUp ? 'text-green-500 dark:text-green-400' : 'text-red-500 dark:text-red-400')}>
            {isUp ? <TrendingUp className="h-4 w-4 inline mr-1" /> : <TrendingDown className="h-4 w-4 inline mr-1" />}
            {changePercent >= 0 ? '+' : ''}{Number(changePercent).toFixed(2)}%
          </div>
          <Button
            variant="ghost"
            size="icon"
            className="h-6 w-6 opacity-0 group-hover:opacity-100 focus:opacity-100 transition-opacity"
            aria-label={`${formatStockLabel(name, symbol)} 즐겨찾기 제거`}
            onClick={(e) => {
              e.stopPropagation()
              onRemove(symbol)
            }}
          >
            <X className="h-4 w-4" />
          </Button>
        </div>
      </div>
      <SparklineChart data={chartData} />
    </div>
  )
}

interface FavoritesWidgetProps {
  className?: string
}

export function FavoritesWidget({ className }: FavoritesWidgetProps) {
  const [showAddInput, setShowAddInput] = useState(false)
  const [newSymbol, setNewSymbol] = useState('')
  
  const watchlist = useTradingStore((state) => state.watchlist)
  const addToWatchlist = useTradingStore((state) => state.addToWatchlist)
  const removeFromWatchlist = useTradingStore((state) => state.removeFromWatchlist)

  const { data: stockNames } = useStockNames(watchlist)
  
  const removeMutation = useRemoveFromWatchlist()
  const addMutation = useAddToWatchlist()

  const handleAdd = () => {
    const sym = newSymbol.trim().toUpperCase()
    if (!sym) return

    // Validate symbol format: 3-10 alphanumeric characters
    if (!/^[0-9A-Z]{3,10}$/.test(sym)) {
      toast.error('종목 코드는 3~10자리 영문/숫자만 입력 가능합니다')
      return
    }

    // Duplicate check
    if (watchlist.includes(sym)) {
      toast.error(`${sym}은(는) 이미 즐겨찾기에 있습니다`)
      return
    }

    addToWatchlist(sym)
    addMutation.mutate(sym)
    setNewSymbol('')
    setShowAddInput(false)
  }

  const handleRemove = (symbol: string) => {
    removeFromWatchlist(symbol)
    removeMutation.mutate(symbol)
  }

  return (
    <div className={cn('rounded-lg border bg-card', className)} data-testid="favorites-widget">
      <div className="p-4 border-b flex items-center justify-between">
        <div className="flex items-center space-x-2">
          <Star className="h-5 w-5 fill-yellow-400 text-yellow-400" />
          <h3 className="font-semibold">즐겨찾기</h3>
        </div>
        <Button
          variant="ghost"
          size="icon"
          onClick={() => setShowAddInput(!showAddInput)}
          aria-label={showAddInput ? '종목 추가 닫기' : '종목 추가'}
        >
          {showAddInput ? <X className="h-4 w-4" /> : <Plus className="h-4 w-4" />}
        </Button>
      </div>

      {showAddInput && (
        <div className="p-4 border-b bg-muted/50">
          <div className="flex space-x-2">
            <Input
              placeholder="종목 코드 입력 (예: 005930)"
              aria-label="즐겨찾기 종목 코드 입력"
              value={newSymbol}
              onChange={(e) => setNewSymbol(e.target.value.toUpperCase())}
              onKeyDown={(e) => e.key === 'Enter' && handleAdd()}
              className="text-sm"
            />
            <Button size="sm" onClick={handleAdd}>
              추가
            </Button>
          </div>
        </div>
      )}

      <div className="max-h-96 overflow-y-auto scrollbar-thin">
        {watchlist.length === 0 ? (
          <div className="p-8 text-center text-muted-foreground">
            <Star className="h-12 w-12 mx-auto mb-2 opacity-20" />
            <p className="text-sm">관심 종목이 없습니다</p>
            <p className="text-xs mt-1">+ 버튼을 눌러 종목을 추가하세요</p>
          </div>
        ) : (
          watchlist.map((symbol) => (
            <WatchlistItem key={symbol} symbol={symbol} name={stockNames?.[symbol]} onRemove={handleRemove} />
          ))
        )}
      </div>
    </div>
  )
}
