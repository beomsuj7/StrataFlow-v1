'use client'

import { useState, useEffect, useCallback } from 'react'
import { cn, formatStockLabel } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { X, TrendingUp, TrendingDown, AlertTriangle, Percent, Crosshair } from 'lucide-react'
import { useRealtimeStore } from '@/stores/realtime-store'
import { usePlaceOrder } from '@/lib/hooks/use-queries'
import toast from 'react-hot-toast'
import { OrderSide, OrderType } from '@/types/api-types'
import type { PositionResponse, OrderCreateRequest } from '@/types/api-types'

export interface PositionsTableProps {
  positions: PositionResponse[]
  onClose: (positionId: string) => void
  onCloseAll?: () => void
  onSymbolSelect?: (symbol: string) => void
  onLimitClose?: (symbol: string, side: 'BUY' | 'SELL', quantity: number) => void
  className?: string
}

// Flash animation hook — respects prefers-reduced-motion
function useFlash(value: number, duration: number = 500) {
  const [flash, setFlash] = useState<'up' | 'down' | null>(null)
  const [prevValue, setPrevValue] = useState(value)

  useEffect(() => {
    if (typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    if (value !== prevValue) {
      setFlash(value > prevValue ? 'up' : 'down')
      setPrevValue(value)
      const timer = setTimeout(() => setFlash(null), duration)
      return () => clearTimeout(timer)
    }
  }, [value, prevValue, duration])

  return flash
}

export function PositionsTable({ positions, onClose, onCloseAll, onSymbolSelect, onLimitClose, className }: PositionsTableProps) {
  const realtimePrices = useRealtimeStore((state) => state.prices)

  if (positions.length === 0) {
    return (
      <div className={cn('rounded-lg border bg-card p-12 text-center', className)} data-testid="positions-table">
        <p className="text-muted-foreground">보유 포지션이 없습니다</p>
      </div>
    )
  }

  // Calculate total unrealized P&L with real-time prices
  const totalPnL = positions.reduce((sum, position) => {
    const realtimePrice = realtimePrices[position.symbol]
    const currentPrice = realtimePrice?.price ?? position.current_price ?? position.average_price
    const priceDiff = currentPrice - position.average_price
    return sum + (priceDiff * position.quantity)
  }, 0)

  return (
    <div className={cn('rounded-lg border bg-card overflow-hidden', className)} data-testid="positions-table">
      <div className="overflow-x-auto">
        <table className="w-full" aria-label="포지션 목록">
          <thead className="bg-muted/50 border-b">
            <tr>
              <th className="text-left p-4 text-sm font-medium">종목</th>
              <th className="text-left p-4 text-sm font-medium">매매</th>
              <th className="text-right p-4 text-sm font-medium">수량</th>
              <th className="text-right p-4 text-sm font-medium">진입가</th>
              <th className="text-right p-4 text-sm font-medium">현재가</th>
              <th className="text-right p-4 text-sm font-medium">미실현 손익</th>
              <th className="text-right p-4 text-sm font-medium">작업</th>
            </tr>
          </thead>
          <tbody>
            {positions.map((position) => (
              <PositionRow 
                key={position.id} 
                position={position} 
                onClose={onClose}
                onSymbolSelect={onSymbolSelect}
                onLimitClose={onLimitClose}
                realtimePrice={realtimePrices[position.symbol]}
              />
            ))}
          </tbody>
        </table>
      </div>

      {/* Summary Footer */}
      <div className="border-t bg-muted/50 p-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-4">
            <span className="text-sm text-muted-foreground">
              {positions.length}개 열린 포지션
            </span>
            {onCloseAll && positions.length > 0 && (
              <Button
                variant="destructive"
                size="sm"
                onClick={onCloseAll}
                className="text-xs"
                aria-label="모든 포지션 전체 종료"
              >
                <AlertTriangle className="h-3 w-3 mr-1" />
                전체 종료
              </Button>
            )}
          </div>
          <div className="flex items-center space-x-6">
            <div className="text-right" aria-live="polite" aria-atomic="true">
              <p className="text-xs text-muted-foreground">총 미실현 손익</p>
              <p className={cn(
                'text-lg font-bold font-mono',
                totalPnL >= 0 ? 'text-green-500 dark:text-green-400' : 'text-red-500 dark:text-red-400'
              )}>
                {totalPnL >= 0 ? '+' : ''}W{Math.round(totalPnL).toLocaleString()}
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

// Individual position row with flash effects
function PositionRow({ 
  position, 
  onClose, 
  onSymbolSelect,
  onLimitClose,
  realtimePrice 
}: { 
  position: PositionResponse
  onClose: (id: string) => void
  onSymbolSelect?: (symbol: string) => void
  onLimitClose?: (symbol: string, side: 'BUY' | 'SELL', quantity: number) => void
  realtimePrice?: { price: number; change: number; changePercent: number }
}) {
  const currentPrice = realtimePrice?.price ?? position.current_price ?? position.average_price
  const priceDiff = currentPrice - position.average_price
  
  const unrealizedPnL = priceDiff * position.quantity
  const costBasis = position.average_price * Math.abs(position.quantity)
  const unrealizedPnLPercent = costBasis > 0 ? (unrealizedPnL / costBasis) * 100 : 0
  const isProfit = unrealizedPnL >= 0

  const flash = useFlash(unrealizedPnL)

  const placeOrder = usePlaceOrder()
  const absQty = Math.abs(position.quantity)

  const handleQuickSell = useCallback((qty: number) => {
    if (qty <= 0) return
    const order: OrderCreateRequest = {
      symbol: position.symbol,
      side: position.quantity >= 0 ? OrderSide.SELL : OrderSide.BUY,
      order_type: OrderType.MARKET,
      quantity: qty,
    }
    placeOrder.mutate(order, {
      onSuccess: () => toast.success(`${formatStockLabel(position.name, position.symbol)} ${qty}주 시장가 청산 접수`),
      onError: (err) => toast.error(`청산 실패: ${err instanceof Error ? err.message : '오류'}`),
    })
  }, [position.symbol, position.quantity, placeOrder])

  return (
    <tr 
      className={cn(
        'border-b last:border-b-0 hover:bg-muted/50 transition-all',
        isProfit ? 'border-l-[3px] border-l-green-500' : 'border-l-[3px] border-l-red-500',
        flash === 'up' && 'animate-flash-up bg-green-500/10',
        flash === 'down' && 'animate-flash-down bg-red-500/10'
      )}
    >
      <td className="p-4">
        <div
          className={cn('flex items-center space-x-2', onSymbolSelect && 'cursor-pointer hover:underline')}
          onClick={() => onSymbolSelect?.(position.symbol)}
          title="클릭하여 차트 보기"
        >
          <div>
            <span className="font-semibold">{formatStockLabel(position.name, position.symbol)}</span>
          </div>
        </div>
      </td>
      <td className="p-4">
        <Badge variant={position.quantity >= 0 ? 'default' : 'destructive'}>
          {position.quantity >= 0 ? '롱' : '숏'}
        </Badge>
      </td>
      <td className="p-4 text-right font-mono">{Math.abs(position.quantity).toLocaleString()}</td>
      <td className="p-4 text-right font-mono">W{Math.round(position.average_price).toLocaleString()}</td>
      <td className="p-4 text-right font-mono">
        <span className={cn(
          realtimePrice && 'font-bold',
          realtimePrice && realtimePrice.change >= 0 ? 'text-green-500 dark:text-green-400' : 'text-red-500 dark:text-red-400'
        )}>
          W{Math.round(currentPrice).toLocaleString()}
        </span>
      </td>
      <td className="p-4 text-right">
        <div className="flex flex-col items-end">
          <span className={cn(
            'font-bold font-mono text-lg',
            isProfit ? 'text-green-500 dark:text-green-400' : 'text-red-500 dark:text-red-400'
          )}>
            {isProfit ? '+' : ''}₩{Math.round(unrealizedPnL).toLocaleString()}
          </span>
          <span className={cn(
            'text-xs font-medium',
            isProfit ? 'text-green-500 dark:text-green-400' : 'text-red-500 dark:text-red-400'
          )}>
            {isProfit ? <TrendingUp className="h-3 w-3 inline mr-1" /> : <TrendingDown className="h-3 w-3 inline mr-1" />}
            {isProfit ? '+' : ''}{Number(unrealizedPnLPercent).toFixed(2)}%
          </span>
        </div>
      </td>
      <td className="p-4 text-right">
        <div className="flex items-center justify-end gap-1">
          {onLimitClose && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => onLimitClose(position.symbol, position.quantity >= 0 ? 'SELL' : 'BUY', absQty)}
              className="text-blue-500 hover:text-blue-600 hover:bg-blue-50 dark:hover:bg-blue-950 h-7 px-1.5 text-xs"
              aria-label={`${formatStockLabel(position.name, position.symbol)} 지정가 청산`}
              title="지정가 청산"
            >
              <Crosshair className="h-3 w-3 mr-0.5" />지정
            </Button>
          )}
          {absQty > 1 && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => handleQuickSell(Math.floor(absQty / 2))}
              className="text-orange-500 hover:text-orange-600 hover:bg-orange-50 dark:hover:bg-orange-950 h-7 px-1.5 text-xs"
              aria-label={`${formatStockLabel(position.name, position.symbol)} 50% 청산`}
              disabled={placeOrder.isPending}
            >
              <Percent className="h-3 w-3 mr-0.5" />50%
            </Button>
          )}
          <Button
            variant="ghost"
            size="sm"
            onClick={() => handleQuickSell(absQty)}
            className="text-red-500 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-950 h-7 px-1.5 text-xs"
            aria-label={`${formatStockLabel(position.name, position.symbol)} 전량 청산`}
            disabled={placeOrder.isPending}
          >
            <X className="h-3 w-3 mr-0.5" />전량
          </Button>
        </div>
      </td>
    </tr>
  )
}
