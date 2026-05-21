'use client'

import { useState, useCallback, useMemo } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import { useTradingStore } from '@/stores/trading-store'
import { useRealtimeStore } from '@/stores/realtime-store'
import { useUnifiedPositions, useOrderExecution } from '@/lib/hooks/use-queries'
import { TrendingUp, TrendingDown, Zap, ShieldCheck, ShieldOff } from 'lucide-react'
import toast from 'react-hot-toast'
import type { OrderCreateRequest, OrderSide } from '@/types/api-types'
import { OrderType } from '@/types/api-types'

/**
 * Compact quick-order bar that sits above the chart.
 * Allows 1-2 click market/limit orders without switching tabs.
 */
export function QuickOrderBar() {
  const selectedSymbol = useTradingStore((s) => s.selectedSymbol)
  const realtimePrice = useRealtimeStore((s) => s.prices[selectedSymbol])
  const tradingMode = useTradingStore((s) => s.tradingMode)
  const { summary: { positions: unifiedPositions }, accountSummary } = useUnifiedPositions()

  // 공통 주문 실행 훅
  const symbolList = useMemo(() => selectedSymbol ? [selectedSymbol] : [], [selectedSymbol])
  const { execute: executeOrderAction, isPending } = useOrderExecution(symbolList)

  const [qty, setQty] = useState('10')
  const [mode, setMode] = useState<'market' | 'limit'>('market')
  const [limitPrice, setLimitPrice] = useState('')
  const [confirmEnabled, setConfirmEnabled] = useState(true)
  const [pendingOrder, setPendingOrder] = useState<{ side: 'BUY' | 'SELL' } | null>(null)

  const currentPrice = realtimePrice?.price || 0
  const availableCash = accountSummary.availableCash
  const holding = unifiedPositions?.find(p => p.symbol === selectedSymbol)
  const holdingQty = holding?.quantity ?? 0

  const numQty = parseInt(qty, 10) || 0
  const effectivePrice = mode === 'limit' ? (parseFloat(limitPrice) || currentPrice) : currentPrice
  const orderValue = numQty * effectivePrice

  const executeOrder = useCallback((side: 'BUY' | 'SELL') => {
    const order: OrderCreateRequest = {
      symbol: selectedSymbol,
      side: side as OrderSide,
      order_type: mode === 'market' ? OrderType.MARKET : OrderType.LIMIT,
      quantity: numQty,
      price: mode === 'limit' ? parseFloat(limitPrice) || undefined : undefined,
    }

    executeOrderAction(order).then((success) => {
      if (success) setPendingOrder(null)
    })
  }, [numQty, selectedSymbol, mode, limitPrice, executeOrderAction])

  const handleQuickOrder = useCallback((side: 'BUY' | 'SELL') => {
    if (numQty <= 0) { toast.error('수량을 입력하세요'); return }
    if (side === 'SELL' && numQty > Math.abs(holdingQty)) {
      toast.error(`보유 ${Math.abs(holdingQty)}주 초과`); return
    }
    if (side === 'BUY' && orderValue > availableCash && availableCash > 0) {
      toast.error('잔고 부족'); return
    }

    if (confirmEnabled) {
      setPendingOrder({ side })
    } else {
      executeOrder(side)
    }
  }, [numQty, holdingQty, availableCash, orderValue, confirmEnabled, executeOrder])

  const qtyPresets = [1, 5, 10, 50, 100]

  return (
    <div className="flex items-center gap-1.5 px-2 py-1.5 bg-muted/30 border rounded-md shrink-0">
      {/* Mode toggle */}
      <div className="flex items-center border rounded-md overflow-hidden shrink-0">
        <button
          onClick={() => setMode('market')}
          className={cn('px-2 py-1 text-[11px] font-medium transition-colors', mode === 'market' ? 'bg-primary text-primary-foreground' : 'hover:bg-muted')}
        >
          시장가
        </button>
        <button
          onClick={() => setMode('limit')}
          className={cn('px-2 py-1 text-[11px] font-medium transition-colors', mode === 'limit' ? 'bg-primary text-primary-foreground' : 'hover:bg-muted')}
        >
          지정가
        </button>
      </div>

      {/* Limit price input */}
      {mode === 'limit' && (
        <Input
          type="number"
          placeholder={currentPrice > 0 ? currentPrice.toLocaleString() : '가격'}
          value={limitPrice}
          onChange={(e) => setLimitPrice(e.target.value)}
          className="h-7 w-24 text-xs text-center"
        />
      )}

      {/* Quantity presets */}
      <div className="flex items-center gap-0.5 shrink-0">
        {qtyPresets.map(q => (
          <button
            key={q}
            onClick={() => setQty(q.toString())}
            className={cn('px-1.5 py-0.5 text-[10px] rounded transition-colors', qty === q.toString() ? 'bg-primary text-primary-foreground' : 'hover:bg-muted text-muted-foreground')}
          >
            {q}
          </button>
        ))}
      </div>

      {/* Custom qty */}
      <Input
        type="number"
        value={qty}
        onChange={(e) => setQty(e.target.value.replace(/[^0-9]/g, ''))}
        className="h-7 w-16 text-xs text-center"
        min="1"
      />
      <span className="text-[10px] text-muted-foreground shrink-0">주</span>

      {/* Buy / Sell buttons */}
      {/* Current holding indicator */}
      {holdingQty !== 0 && (
        <span className={cn('text-[10px] font-medium shrink-0 hidden sm:inline', holdingQty > 0 ? 'text-green-500' : 'text-red-500')}>
          보유 {Math.abs(holdingQty)}주
        </span>
      )}

      <Button
        size="sm"
        className="h-7 px-3 text-xs bg-green-500 hover:bg-green-600 text-white shrink-0"
        disabled={isPending || numQty <= 0}
        onClick={() => handleQuickOrder('BUY')}
      >
        <TrendingUp className="h-3 w-3 mr-1" />매수
      </Button>
      <Button
        size="sm"
        className="h-7 px-3 text-xs bg-red-500 hover:bg-red-600 text-white shrink-0"
        disabled={isPending || numQty <= 0}
        onClick={() => handleQuickOrder('SELL')}
      >
        <TrendingDown className="h-3 w-3 mr-1" />매도
      </Button>

      {/* Sell all shortcut */}
      {holdingQty > 0 && (
        <Button
          size="sm"
          variant="outline"
          className="h-7 px-2 text-[10px] text-red-500 border-red-500/30 shrink-0"
          disabled={isPending}
          onClick={() => {
            setQty(Math.abs(holdingQty).toString())
            handleQuickOrder('SELL')
          }}
        >
          전량매도 ({Math.abs(holdingQty)})
        </Button>
      )}

      {/* Confirm toggle */}
      <button
        onClick={() => { setConfirmEnabled(v => !v); setPendingOrder(null) }}
        className={cn('shrink-0 p-1 rounded transition-colors', confirmEnabled ? 'text-green-500 hover:bg-green-50 dark:hover:bg-green-950' : 'text-muted-foreground hover:bg-muted')}
        title={confirmEnabled ? '주문 확인 ON' : '주문 확인 OFF (원클릭)'}
        aria-label={confirmEnabled ? '주문 확인 활성화됨' : '주문 확인 비활성화됨'}
      >
        {confirmEnabled ? <ShieldCheck className="h-4 w-4" /> : <ShieldOff className="h-4 w-4" />}
      </button>

      {/* Inline confirmation */}
      {pendingOrder && (
        <div className="flex items-center gap-1 shrink-0 animate-in fade-in slide-in-from-right-2 duration-150">
          <span className={cn('text-[10px] font-medium', pendingOrder.side === 'BUY' ? 'text-green-500' : 'text-red-500')}>
            {pendingOrder.side === 'BUY' ? '매수' : '매도'} {numQty}주 확인?
          </span>
          <Button size="sm" className="h-6 px-2 text-[10px]" onClick={() => executeOrder(pendingOrder.side)} disabled={isPending}>확인</Button>
          <Button size="sm" variant="ghost" className="h-6 px-1.5 text-[10px]" onClick={() => setPendingOrder(null)}>취소</Button>
        </div>
      )}

      {/* Order value preview */}
      <span className="text-[10px] text-muted-foreground ml-auto shrink-0 hidden lg:inline">
        {orderValue > 0 ? `≈ ₩${orderValue.toLocaleString()}` : ''}
        {tradingMode === 'paper' && ' (모의)'}
        {tradingMode === 'local' && ' (로컬)'}
      </span>
    </div>
  )
}
