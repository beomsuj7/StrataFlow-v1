'use client'

import { useMemo, useState, useCallback } from 'react'
import { useRouter } from 'next/navigation'
import { useHotStocks, type HotStock } from '@/lib/hooks/use-hot-stocks'
import { useTradingStore } from '@/stores/trading-store'
import { formatStockLabel, cn } from '@/lib/utils'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeletons'
import {
  Target, Briefcase, TrendingUp, TrendingDown, Star, Sparkles,
} from 'lucide-react'

interface HotStocksPanelProps {
  /** Override onSelect to handle stock click differently per page */
  onSelect?: (symbol: string) => void
  /** Show condensed list (no price details) */
  compact?: boolean
  /** Max items to display (default: all) */
  limit?: number
  /** CSS class for the panel wrapper */
  className?: string
  /** Filter to show only positions or only recommendations */
  filter?: 'all' | 'positions' | 'recommendations'
}

export function HotStocksPanel({
  onSelect,
  compact = false,
  limit,
  className,
  filter = 'all',
}: HotStocksPanelProps) {
  const { hotStocks, isLoading, positionCount, recommendationCount } = useHotStocks()
  const setSelectedSymbol = useTradingStore((s) => s.setSelectedSymbol)
  const router = useRouter()
  const [activeFilter, setActiveFilter] = useState(filter)

  const filteredStocks = useMemo(() => {
    let list = hotStocks
    if (activeFilter === 'positions') {
      list = hotStocks.filter((s) => s.source === 'position' || s.source === 'both')
    } else if (activeFilter === 'recommendations') {
      list = hotStocks.filter((s) => s.source === 'recommendation' || s.source === 'both')
    }
    return limit ? list.slice(0, limit) : list
  }, [hotStocks, activeFilter, limit])

  const handleClick = useCallback(
    (symbol: string) => {
      if (onSelect) {
        onSelect(symbol)
      } else {
        setSelectedSymbol(symbol)
        router.push(`/terminal?symbol=${symbol}`)
      }
    },
    [onSelect, setSelectedSymbol, router],
  )

  if (isLoading) {
    return (
      <Card className={className}>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-medium flex items-center gap-1.5">
            <Target className="h-4 w-4" />
            주요 종목
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-10 w-full" />
          ))}
        </CardContent>
      </Card>
    )
  }

  return (
    <Card className={className}>
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-medium flex items-center gap-1.5">
            <Target className="h-4 w-4" />
            주요 종목
            <Badge variant="secondary" className="text-[10px] ml-1">
              {filteredStocks.length}
            </Badge>
          </CardTitle>
          {filter === 'all' && (
            <div className="flex gap-1">
              <FilterBadge
                active={activeFilter === 'all'}
                onClick={() => setActiveFilter('all')}
                label={`전체 ${positionCount + recommendationCount}`}
              />
              <FilterBadge
                active={activeFilter === 'positions'}
                onClick={() => setActiveFilter('positions')}
                icon={<Briefcase className="h-3 w-3" />}
                label={`보유 ${positionCount}`}
              />
              <FilterBadge
                active={activeFilter === 'recommendations'}
                onClick={() => setActiveFilter('recommendations')}
                icon={<Sparkles className="h-3 w-3" />}
                label={`추천 ${recommendationCount}`}
              />
            </div>
          )}
        </div>
      </CardHeader>
      <CardContent>
        {filteredStocks.length === 0 ? (
          <p className="text-xs text-muted-foreground text-center py-4">
            {activeFilter === 'positions' ? '보유 종목이 없습니다' : '추천 종목이 없습니다'}
          </p>
        ) : (
          <div className="space-y-0.5 max-h-[400px] overflow-y-auto">
            {filteredStocks.map((stock) => (
              <HotStockRow
                key={stock.symbol}
                stock={stock}
                compact={compact}
                onClick={() => handleClick(stock.symbol)}
              />
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function FilterBadge({
  active,
  onClick,
  icon,
  label,
}: {
  active: boolean
  onClick: () => void
  icon?: React.ReactNode
  label: string
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium transition-colors',
        active
          ? 'bg-primary text-primary-foreground'
          : 'bg-muted text-muted-foreground hover:bg-muted/80',
      )}
    >
      {icon}
      {label}
    </button>
  )
}

function HotStockRow({
  stock,
  compact,
  onClick,
}: {
  stock: HotStock
  compact: boolean
  onClick: () => void
}) {
  const pctValue = stock.positionPnlPct ?? stock.priceChangePct
  const isUp = (pctValue ?? 0) >= 0

  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'w-full flex items-center gap-2 rounded-md px-2 py-1.5 text-left transition-colors',
        'hover:bg-muted/60 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring',
      )}
      aria-label={`${formatStockLabel(stock.name, stock.symbol)} 선택`}
    >
      {/* Rank / source indicator */}
      <div className="w-6 shrink-0 text-center">
        {stock.source === 'position' || stock.source === 'both' ? (
          <Briefcase className="h-3.5 w-3.5 text-blue-500 mx-auto" />
        ) : stock.rank ? (
          <span className="text-[10px] font-bold text-muted-foreground">{stock.rank}</span>
        ) : (
          <Star className="h-3.5 w-3.5 text-amber-500 mx-auto" />
        )}
      </div>

      {/* Stock name + symbol */}
      <div className="flex-1 min-w-0">
        <span className="text-xs font-medium truncate block">
          {formatStockLabel(stock.name, stock.symbol)}
        </span>
        {!compact && stock.totalScore != null && (
          <span className="text-[10px] text-muted-foreground">
            AI {Number(stock.totalScore).toFixed(1)}점
            {stock.positionQuantity ? ` · ${stock.positionQuantity.toLocaleString('ko-KR')}주` : ''}
          </span>
        )}
      </div>

      {/* Price change */}
      {!compact && pctValue != null && (
        <div className={cn('flex items-center gap-0.5 text-xs font-mono shrink-0', isUp ? 'text-green-500' : 'text-red-500')}>
          {isUp ? <TrendingUp className="h-3 w-3" /> : <TrendingDown className="h-3 w-3" />}
          {isUp ? '+' : ''}{Number(pctValue).toFixed(2)}%
        </div>
      )}

      {/* Source badges */}
      {stock.source === 'both' && (
        <Badge variant="outline" className="text-[8px] px-1 py-0 shrink-0">
          보유+추천
        </Badge>
      )}
    </button>
  )
}
