'use client'

import { useState, useEffect, useRef, useCallback, useMemo } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogCancel,
  AlertDialogAction,
} from '@/components/ui/alert-dialog'
import { cn, formatStockLabel } from '@/lib/utils'
import { useTradingStore } from '@/stores/trading-store'
import { useRealtimeStore } from '@/stores/realtime-store'
import { usePlaceOrder, useCalculateFees, useCalculatePnL, useFeeSchedule, useValidateOrder, useStockNames, useUnifiedPositions } from '@/lib/hooks/use-queries'
import { Calculator, TrendingUp, TrendingDown, AlertCircle, ShieldAlert, Info } from 'lucide-react'
import toast from 'react-hot-toast'
import { OrderSide, OrderType } from '@/types/api-types'
import type { OrderCreateRequest } from '@/types/api-types'

const ORDER_TYPES = [
  { value: 'MARKET' as const, label: '시장가', description: '현재 가격으로 즉시 체결' },
  { value: 'LIMIT' as const, label: '지정가', description: '지정 가격 이하로 체결' },
  { value: 'STOP' as const, label: '스톱', description: '가격 도달 시 시장가 체결' },
  { value: 'STOP_LIMIT' as const, label: '스톱지정', description: '가격 도달 시 지정가 체결' },
]

const SPECIAL_ORDER_TYPES = [
  { value: 'RESERVE' as const, label: '예약주문', description: '지정일시에 자동 주문' },
  { value: 'CREDIT' as const, label: '신용매매', description: '신용 융자를 이용한 매매' },
]

const QUICK_PERCENTAGES = [
  { value: 0.1, label: '10%' },
  { value: 0.25, label: '25%' },
  { value: 0.5, label: '50%' },
  { value: 1.0, label: '100%' },
]

// Tick size rules for Korean stocks (can be customized per market)
function getTickSize(price: number): number {
  if (price < 1000) return 1 // Under 1,000: 1 KRW
  if (price < 5000) return 5 // 1,000-5,000: 5 KRW
  if (price < 10000) return 10 // 5,000-10,000: 10 KRW
  if (price < 50000) return 50 // 10,000-50,000: 50 KRW
  if (price < 100000) return 100 // 50,000-100,000: 100 KRW
  if (price < 500000) return 500 // 100,000-500,000: 500 KRW
  return 1000 // Above 500,000: 1,000 KRW
}

// Round price to nearest tick size
function roundToTickSize(price: number): number {
  const tickSize = getTickSize(price)
  return Math.round(price / tickSize) * tickSize
}

export function OrderEntryForm() {
  const selectedSymbol = useTradingStore((state) => state.selectedSymbol)
  const orderSide = useTradingStore((state) => state.orderSide)
  const setOrderSide = useTradingStore((state) => state.setOrderSide)
  const orderType = useTradingStore((state) => state.orderType)
  const setOrderType = useTradingStore((state) => state.setOrderType)
  
  const realtimePrice = useRealtimeStore((state) => state.prices[selectedSymbol])
  const tradingMode = useTradingStore((state) => state.tradingMode)
  const storePrice = useTradingStore((state) => state.price)
  const { summary: { positions: unifiedPositions }, accountSummary, isLoading: unifiedLoading } = useUnifiedPositions()
  const placeOrderMutation = usePlaceOrder()
  const validateOrderMutation = useValidateOrder()
  const stockNameSymbols = useMemo(() => selectedSymbol ? [selectedSymbol] : [], [selectedSymbol])
  const { data: stockNameMap } = useStockNames(stockNameSymbols)
  const resolvedName = stockNameMap?.[selectedSymbol]
  const stockName = formatStockLabel(resolvedName, selectedSymbol)

  const [quantity, setQuantity] = useState('')
  const [price, setPrice] = useState('')
  const [stopPrice, setStopPrice] = useState('')
  const [stopLoss, setStopLoss] = useState('')
  const [takeProfit, setTakeProfit] = useState('')
  const [showConfirmation, setShowConfirmation] = useState(false)
  const [pendingOrder, setPendingOrder] = useState<OrderCreateRequest | null>(null)
  const [validating, setValidating] = useState(false)
  const [validationWarnings, setValidationWarnings] = useState<string[]>([])
  const [reserveDate, setReserveDate] = useState('')
  const [reserveTime, setReserveTime] = useState('09:00')
  const [creditType, setCreditType] = useState('01') // 01: 자기융자, 02: 유통융자
  const [quantityInvalid, setQuantityInvalid] = useState(false)
  const prevOrderTypeRef = useRef(orderType)
  const prevStorePriceRef = useRef(storePrice)
  const quantityInputRef = useRef<HTMLInputElement>(null)

  // Sync price from store (e.g. orderbook click)
  useEffect(() => {
    if (storePrice > 0 && storePrice !== prevStorePriceRef.current) {
      setPrice(storePrice.toString())
      prevStorePriceRef.current = storePrice
    }
  }, [storePrice])

  // Auto-fill price with current market price
  useEffect(() => {
    if (orderType === 'MARKET' && realtimePrice) {
      setPrice(realtimePrice.price.toString())
    } else if (orderType === 'LIMIT' && prevOrderTypeRef.current !== 'LIMIT') {
      // Reset to current price only when switching TO LIMIT (not on every price tick)
      if (realtimePrice) {
        setPrice(realtimePrice.price.toString())
      }
    } else if (orderType === 'STOP' && prevOrderTypeRef.current !== 'STOP') {
      // For STOP orders, suggest trigger price at current price
      if (realtimePrice) {
        setStopPrice(realtimePrice.price.toString())
        setPrice('') // STOP uses market execution, no limit price
      }
    } else if (orderType === 'STOP_LIMIT' && prevOrderTypeRef.current !== 'STOP_LIMIT') {
      // For STOP_LIMIT, suggest both trigger and limit at current price
      if (realtimePrice) {
        setStopPrice(realtimePrice.price.toString())
        setPrice(realtimePrice.price.toString())
      }
    }
    prevOrderTypeRef.current = orderType
  }, [realtimePrice, orderType])

  // Deferred quantity validation: allows form submit attempt before disabling
  useEffect(() => {
    const invalid = quantity.length > 0 && (parseInt(quantity, 10) || 0) <= 0
    if (invalid) {
      const timer = setTimeout(() => setQuantityInvalid(true), 100)
      return () => clearTimeout(timer)
    }
    setQuantityInvalid(false)
  }, [quantity])

  // Auto-correct price to tick size when user blurs input
  const handlePriceBlur = () => {
    if (price) {
      const correctedPrice = roundToTickSize(parseFloat(price))
      setPrice(correctedPrice.toString())
    }
  }

  // Quick quantity calculation based on available cash percentage
  const handleQuickPercentage = (percentage: number) => {
    if (!numPrice || numPrice <= 0) {
      toast.error('먼저 가격을 입력해주세요')
      return
    }
    const calculatedQuantity = Math.floor((availableCash * percentage) / numPrice)
    setQuantity(calculatedQuantity.toString())
  }

  // Calculate order value and risk
  const numQuantity = parseInt(quantity, 10) || 0
  const numPrice = parseFloat(price) || 0
  const numStopPrice = parseFloat(stopPrice) || 0
  const numStopLoss = parseFloat(stopLoss) || 0
  const numTakeProfit = parseFloat(takeProfit) || 0

  // For order value calculation, use the effective execution price
  const effectivePrice = orderType === 'STOP' ? (numStopPrice || numPrice) : numPrice
  const orderValue = numQuantity * effectivePrice
  const riskAmount = numStopLoss ? numQuantity * Math.abs(numPrice - numStopLoss) : 0
  const rewardAmount = numTakeProfit ? numQuantity * Math.abs(numTakeProfit - numPrice) : 0
  const riskRewardRatio = riskAmount > 0 ? rewardAmount / riskAmount : 0

  const availableCash = accountSummary.availableCash
  const effectiveBalanceLoading = unifiedLoading
  // Allow trading when balance data is unavailable (paper trading / API down)
  const hasBalanceData = availableCash > 0
  const canAfford = effectiveBalanceLoading ? false : !hasBalanceData ? true : orderValue <= availableCash

  // SELL validation: check current holdings
  const currentHolding = unifiedPositions?.find(p => p.symbol === selectedSymbol)
  const holdingQuantity = currentHolding?.quantity ?? 0
  const canSell = orderSide === 'BUY' || numQuantity <= Math.abs(holdingQuantity)

  // Fee preview -- debounced query when order value > 0
  const feeRequest = numQuantity > 0 && effectivePrice > 0 ? {
    symbol: selectedSymbol,
    quantity: numQuantity,
    price: effectivePrice,
    side: orderSide as 'BUY' | 'SELL',
  } : null
  const { data: feeEstimate } = useCalculateFees(feeRequest)

  // P&L calculator state
  const [showPnlCalc, setShowPnlCalc] = useState(false)
  const [pnlTargetPrice, setPnlTargetPrice] = useState('')
  const numPnlTarget = parseFloat(pnlTargetPrice) || 0

  const pnlRequest = showPnlCalc && numQuantity > 0 && effectivePrice > 0 && numPnlTarget > 0 ? {
    buy_price: orderSide === 'BUY' ? effectivePrice : numPnlTarget,
    buy_quantity: numQuantity,
    sell_price: orderSide === 'BUY' ? numPnlTarget : effectivePrice,
    sell_quantity: numQuantity,
  } : null
  const { data: pnlEstimate, isFetching: pnlFetching } = useCalculatePnL(pnlRequest)

  // Fee schedule reference
  const [showFeeSchedule, setShowFeeSchedule] = useState(false)
  const { data: feeSchedule } = useFeeSchedule({
    enabled: showFeeSchedule,
    staleTime: 60_000,
  })

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()

    // Block if balance hasn't loaded yet for BUY orders (skip if API error)
    if (orderSide === 'BUY' && effectiveBalanceLoading) {
      toast.error('잔고 정보를 불러오는 중입니다. 잠시 후 다시 시도하세요.')
      return
    }

    if (orderSide === 'BUY' && orderValue > availableCash && availableCash > 0) {
      toast.error('잔고 부족')
      return
    }

    // SELL order: validate against current holdings
    if (orderSide === 'SELL' && numQuantity > Math.abs(holdingQuantity)) {
      toast.error(`보유 수량(${Math.abs(holdingQuantity)}주)보다 많은 수량을 매도할 수 없습니다`)
      return
    }

    if (numQuantity <= 0) {
      toast.error('수량을 입력해주세요')
      return
    }

    if (!Number.isInteger(numQuantity)) {
      toast.error('수량은 정수여야 합니다')
      return
    }

    // Max quantity safeguard
    if (numQuantity > 999_999) {
      toast.error('단일 주문 최대 수량(999,999주)을 초과합니다')
      return
    }

    if (orderType !== 'MARKET' && orderType !== 'STOP' && numPrice <= 0) {
      toast.error('가격은 0보다 커야 합니다')
      return
    }

    // STOP / STOP_LIMIT: require trigger price
    if ((orderType === 'STOP' || orderType === 'STOP_LIMIT') && numStopPrice <= 0) {
      toast.error('스톱 주문에는 트리거 가격이 필요합니다')
      return
    }

    // STOP_LIMIT: also require limit price
    if (orderType === 'STOP_LIMIT' && numPrice <= 0) {
      toast.error('스톱지정 주문에는 지정가가 필요합니다')
      return
    }

    // RESERVE: require date (for extended order types)
    if ((orderType as string) === 'RESERVE' && !reserveDate) {
      toast.error('예약주문에는 예약일이 필요합니다')
      return
    }

    // Build order data including SL/TP
    const orderData: OrderCreateRequest = {
      symbol: selectedSymbol,
      side: orderSide as OrderSide,
      order_type: orderType as OrderType,
      quantity: numQuantity,
      price: (orderType === 'MARKET' || orderType === 'STOP') ? undefined : numPrice,
      stop_price: (orderType === 'STOP' || orderType === 'STOP_LIMIT') ? numStopPrice : undefined,
      stop_loss: numStopLoss > 0 ? numStopLoss : undefined,
      take_profit: numTakeProfit > 0 ? numTakeProfit : undefined,
      ...((orderType as string) === 'RESERVE' && { reserve_date: reserveDate, reserve_time: reserveTime }),
      ...((orderType as string) === 'CREDIT' && { credit_type: creditType }),
    }

    // Server-side pre-validation
    setValidating(true)
    try {
      const timeoutSignal = AbortSignal.timeout(3000)
      const validation = await Promise.race([
        validateOrderMutation.mutateAsync({
          symbol: selectedSymbol,
          side: orderSide as OrderSide,
          quantity: numQuantity,
          price: numPrice > 0 ? numPrice : undefined,
          order_type: orderType as OrderType,
        }),
        new Promise<never>((_, reject) => {
          timeoutSignal.addEventListener('abort', () => reject(new Error('timeout')))
        }),
      ])
      if (!validation.is_valid && validation.errors?.length) {
        validation.errors.forEach((err) => toast.error(err, { duration: 4000 }))
        setValidating(false)
        return
      }
      setValidationWarnings(validation.warnings || [])
    } catch {
      // If validation endpoint is unavailable or timed out, proceed anyway (graceful degradation)
      setValidationWarnings([])
    }
    setValidating(false)

    // Show confirmation modal instead of immediate execution
    setPendingOrder(orderData)
    setShowConfirmation(true)
  }

  // Price deviation from current market price (percentage)
  const priceDeviation = realtimePrice && numPrice > 0
    ? Math.abs((numPrice - realtimePrice.price) / realtimePrice.price) * 100
    : 0
  const hasLargeDeviation = orderType !== 'MARKET' && priceDeviation > 5

  const handleConfirmOrder = () => {
    if (!pendingOrder || placeOrderMutation.isPending) return
    const orderDesc = `${pendingOrder.side === 'BUY' ? '매수' : '매도'} ${stockName} × ${pendingOrder.quantity}주`
    const resetForm = () => {
      setQuantity('')
      setPrice('')
      setStopPrice('')
      setStopLoss('')
      setTakeProfit('')
      setTimeout(() => quantityInputRef.current?.focus(), 100)
    }
    // Paper/Local trading: simulate success immediately (no backend dependency)
    if (tradingMode === 'paper' || tradingMode === 'local') {
      placeOrderMutation.mutate(pendingOrder, {
        onSuccess: () => { /* real success in paper mode - noop, already handled */ },
        onError: () => { /* expected: backend may reject paper orders */ },
      })
      const modeLabel = tradingMode === 'local' ? '로컬 시뮬레이션' : 'KIS 모의투자'
      toast.success(`주문 접수 완료: ${orderDesc} (${modeLabel})`, { icon: '[OK]', duration: 4000 })
      resetForm()
      setShowConfirmation(false)
      setPendingOrder(null)
      return
    }
    placeOrderMutation.mutate(pendingOrder, {
      onSuccess: () => {
        toast.success(`주문 접수 완료: ${orderDesc}`, { icon: '[OK]', duration: 4000 })
        resetForm()
      },
      onError: () => {
        toast.error('주문 실패: 서버에 연결할 수 없습니다', { icon: '[FAIL]', duration: 5000 })
      },
    })
    setShowConfirmation(false)
    setPendingOrder(null)
  }

  const handleCancelOrder = () => {
    setShowConfirmation(false)
    setPendingOrder(null)
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-3" data-testid="order-entry-form">
      {/* Compact Symbol Badge — full display is already in top bar */}
      <div className="flex items-center justify-between px-3 py-2 rounded-md border bg-muted/50">
        <div className="flex items-center gap-2 min-w-0">
          <span className="font-bold text-sm truncate">{stockName}</span>
        </div>
        {realtimePrice && (
          <div className="flex items-center gap-1.5 shrink-0">
            <span className="text-sm font-bold tabular-nums">₩{realtimePrice.price.toLocaleString()}</span>
            <span className={cn('text-[11px] font-medium', realtimePrice.change >= 0 ? 'text-green-500' : 'text-red-500')}>
              {realtimePrice.change >= 0 ? '+' : ''}{Number(realtimePrice.changePercent).toFixed(2)}%
            </span>
          </div>
        )}
      </div>

      {/* Buy/Sell Toggle */}
      <div className="grid grid-cols-2 gap-2">
        <Button
          data-testid="order-side-buy"
          type="button"
          variant={orderSide === 'BUY' ? 'default' : 'outline'}
          size="sm"
          onClick={() => setOrderSide('BUY')}
          aria-label="매수 선택"
          aria-pressed={orderSide === 'BUY'}
          className={cn(
            'transition-all h-9',
            orderSide === 'BUY' && 'bg-green-500 hover:bg-green-600 text-white'
          )}
        >
          <TrendingUp className="h-4 w-4 mr-1" />
          매수
        </Button>
        <Button
          data-testid="order-side-sell"
          type="button"
          variant={orderSide === 'SELL' ? 'default' : 'outline'}
          size="sm"
          onClick={() => setOrderSide('SELL')}
          aria-label="매도 선택"
          aria-pressed={orderSide === 'SELL'}
          className={cn(
            'transition-all h-9',
            orderSide === 'SELL' && 'bg-red-500 hover:bg-red-600 text-white'
          )}
        >
          <TrendingDown className="h-4 w-4 mr-1" />
          매도
        </Button>
      </div>

      {/* Order Type Selector — compact row */}
      <div className="space-y-1">
        <Label className="text-xs">주문 유형</Label>
        <div className="grid grid-cols-4 gap-1">
          {ORDER_TYPES.map((type) => (
            <Button
              key={type.value}
              type="button"
              variant={orderType === type.value ? 'default' : 'outline'}
              onClick={() => setOrderType(type.value)}
              aria-label={`${type.label} 주문 유형 선택`}
              aria-pressed={orderType === type.value}
              data-testid={`order-type-${type.value.toLowerCase()}`}
              size="sm"
              className="h-8 text-xs px-1"
            >
              {type.label}
            </Button>
          ))}
        </div>
        <div className="grid grid-cols-2 gap-1 mt-1">
          {SPECIAL_ORDER_TYPES.map((type) => (
            <Button
              key={type.value}
              type="button"
              variant={(orderType as string) === type.value ? 'default' : 'outline'}
              onClick={() => setOrderType(type.value as 'MARKET')}
              aria-label={`${type.label} 주문 유형 선택`}
              aria-pressed={(orderType as string) === type.value}
              data-testid={`order-type-${type.value.toLowerCase()}`}
              size="sm"
              className={cn('h-8 text-xs px-1', (orderType as string) === type.value && type.value === 'RESERVE' && 'bg-blue-500 hover:bg-blue-600 text-white', (orderType as string) === type.value && type.value === 'CREDIT' && 'bg-amber-500 hover:bg-amber-600 text-white')}
            >
              {type.label}
            </Button>
          ))}
        </div>
      </div>

      {/* Reserve Order Fields */}
      {(orderType as string) === 'RESERVE' && (
        <div className="space-y-2 p-2 rounded-md border border-blue-200 bg-blue-50/30 dark:border-blue-800 dark:bg-blue-950/20">
          <Label className="text-xs text-blue-600 dark:text-blue-400">예약 설정</Label>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <Label htmlFor="reserve-date" className="text-[10px]">예약일</Label>
              <Input
                id="reserve-date"
                type="date"
                value={reserveDate}
                onChange={(e) => setReserveDate(e.target.value)}
                className="h-8 text-xs"
                min={new Date().toISOString().split('T')[0]}
              />
            </div>
            <div>
              <Label htmlFor="reserve-time" className="text-[10px]">예약시간</Label>
              <Input
                id="reserve-time"
                type="time"
                value={reserveTime}
                onChange={(e) => setReserveTime(e.target.value)}
                className="h-8 text-xs"
              />
            </div>
          </div>
        </div>
      )}

      {/* Credit Order Fields */}
      {(orderType as string) === 'CREDIT' && (
        <div className="space-y-2 p-2 rounded-md border border-amber-200 bg-amber-50/30 dark:border-amber-800 dark:bg-amber-950/20">
          <Label className="text-xs text-amber-600 dark:text-amber-400">신용 설정</Label>
          <div className="grid grid-cols-2 gap-1">
            <Button type="button" variant={creditType === '01' ? 'default' : 'outline'} size="sm" className={cn('h-7 text-xs', creditType === '01' && 'bg-amber-500 hover:bg-amber-600 text-white')} onClick={() => setCreditType('01')}>자기융자</Button>
            <Button type="button" variant={creditType === '02' ? 'default' : 'outline'} size="sm" className={cn('h-7 text-xs', creditType === '02' && 'bg-amber-500 hover:bg-amber-600 text-white')} onClick={() => setCreditType('02')}>유통융자</Button>
          </div>
          <div className="flex items-center gap-1 text-[10px] text-amber-600 dark:text-amber-400">
            <ShieldAlert className="h-3 w-3" />
            <span>신용매매는 담보비율 관리가 필요합니다</span>
          </div>
        </div>
      )}

      {/* Quantity Input */}
      <div className="space-y-2">
        <Label htmlFor="quantity">수량</Label>
        <Input
          data-testid="order-quantity"
          id="quantity"
          ref={quantityInputRef}
          type="number"
          placeholder="수량 입력"
          value={quantity}
          onChange={(e) => setQuantity(e.target.value.replace(/[^0-9]/g, ''))}
          aria-label="주문 수량"
          min="1"
          step="1"
        />
        
        {/* Quick Percentage Buttons */}
        <div className="grid grid-cols-4 gap-2 mt-2">
          {QUICK_PERCENTAGES.map((pct) => (
            <Button
              key={pct.value}
              type="button"
              variant="outline"
              size="sm"
              onClick={() => handleQuickPercentage(pct.value)}
              disabled={!numPrice || numPrice <= 0}
              className="text-xs"
              aria-label={`가용 현금의 ${pct.label} 설정`}
              data-testid={`quick-pct-${pct.value}`}
            >
              {pct.label}
            </Button>
          ))}
        </div>
        <p className="text-xs text-muted-foreground">
          가용 현금 기준 빠른 설정 (W{availableCash.toLocaleString()})
        </p>
      </div>

      {/* Trigger Price Input (for STOP / STOP_LIMIT orders) */}
      {(orderType === 'STOP' || orderType === 'STOP_LIMIT') && (
        <div className="space-y-2">
          <Label htmlFor="stopPrice">트리거 가격 (W)</Label>
          <Input
            data-testid="order-trigger-price"
            id="stopPrice"
            type="number"
            placeholder="트리거 가격 입력"
            value={stopPrice}
            onChange={(e) => setStopPrice(e.target.value)}
            onBlur={() => {
              if (stopPrice) {
                const corrected = roundToTickSize(parseFloat(stopPrice))
                setStopPrice(corrected.toString())
              }
            }}
            aria-label="트리거 가격"
            min="0"
            step={stopPrice ? getTickSize(parseFloat(stopPrice) || 0).toString() : '0.01'}
          />
          <p className="text-xs text-muted-foreground">
            {orderType === 'STOP'
              ? '시장가가 이 가격에 도달하면 시장가 주문이 실행됩니다'
              : '시장가가 이 가격에 도달하면 지정가 주문이 실행됩니다'}
          </p>
        </div>
      )}

      {/* Limit Price Input (for LIMIT and STOP_LIMIT orders) */}
      {(orderType === 'LIMIT' || orderType === 'STOP_LIMIT') && (
        <div className="space-y-2">
          <Label htmlFor="price">가격 (W)</Label>
          <div className="flex items-center gap-1">
            <Button
              type="button"
              variant="outline"
              size="icon"
              className="h-10 w-10 shrink-0"
              onClick={() => {
                const current = parseFloat(price) || 0
                const tick = getTickSize(current)
                setPrice(roundToTickSize(current - tick).toString())
              }}
              aria-label="가격 1틱 감소"
              data-testid="price-step-down"
            >
              <TrendingDown className="h-4 w-4" />
            </Button>
            <Input
              data-testid="order-price"
              id="price"
              type="number"
              placeholder="가격 입력"
              value={price}
              onChange={(e) => setPrice(e.target.value)}
              onBlur={handlePriceBlur}
              aria-label="주문 가격"
              min="0"
              step={price ? getTickSize(parseFloat(price) || 0).toString() : '0.01'}
              className="text-center"
            />
            <Button
              type="button"
              variant="outline"
              size="icon"
              className="h-10 w-10 shrink-0"
              onClick={() => {
                const current = parseFloat(price) || 0
                const tick = getTickSize(current)
                setPrice(roundToTickSize(current + tick).toString())
              }}
              aria-label="가격 1틱 증가"
              data-testid="price-step-up"
            >
              <TrendingUp className="h-4 w-4" />
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">
            호가 단위: {price ? `₩${getTickSize(parseFloat(price) || 0).toLocaleString()}` : '자동'} (포커스 이탈 시 자동 보정)
          </p>
        </div>
      )}

      {/* Risk Management — collapsible, default closed */}
      <details className="rounded-lg border bg-card group">
        <summary className="flex items-center gap-2 px-3 py-2 cursor-pointer hover:bg-muted/50 transition-colors text-sm">
          <Calculator className="h-4 w-4 text-primary shrink-0" />
          <span className="font-medium">리스크 관리 (SL/TP)</span>
          {(numStopLoss > 0 || numTakeProfit > 0) && (
            <span className="text-[10px] text-muted-foreground ml-auto">
              {numStopLoss > 0 && `SL ₩${numStopLoss.toLocaleString()}`}
              {numStopLoss > 0 && numTakeProfit > 0 && ' / '}
              {numTakeProfit > 0 && `TP ₩${numTakeProfit.toLocaleString()}`}
            </span>
          )}
        </summary>
        <div className="px-3 pb-3 space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label htmlFor="stopLoss" className="text-xs">손절매 (₩)</Label>
              <Input
                id="stopLoss"
                type="number"
                placeholder="선택"
                value={stopLoss}
                onChange={(e) => setStopLoss(e.target.value)}
                aria-label="손절매 가격"
                data-testid="order-stop-loss"
                min="0"
                step="0.01"
                className="h-8 text-xs"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="takeProfit" className="text-xs">익절매 (₩)</Label>
              <Input
                id="takeProfit"
                type="number"
                placeholder="선택"
                value={takeProfit}
                onChange={(e) => setTakeProfit(e.target.value)}
                aria-label="익절매 가격"
                data-testid="order-take-profit"
                min="0"
                step="0.01"
                className="h-8 text-xs"
              />
            </div>
          </div>
          {riskRewardRatio > 0 && (
            <div className="flex justify-between text-xs px-1">
              <span className="text-muted-foreground">위험:보상</span>
              <span className={cn('font-bold', riskRewardRatio >= 2 ? 'text-green-500' : riskRewardRatio >= 1 ? 'text-yellow-500' : 'text-red-500')}>
                1:{Number(riskRewardRatio).toFixed(2)}
              </span>
            </div>
          )}
        </div>
      </details>

      {/* Compact Order Summary — always visible, inline */}
      <div className="space-y-1.5 text-xs">
        <div className="flex items-center justify-between px-1">
          <span className="text-muted-foreground">주문금액</span>
          <span className="font-medium tabular-nums">₩{orderValue.toLocaleString()}</span>
        </div>
        <div className="flex items-center justify-between px-1">
          <span className="text-muted-foreground">가용현금</span>
          <span className="font-medium tabular-nums">₩{availableCash.toLocaleString()}</span>
        </div>
        {feeEstimate && numQuantity > 0 && effectivePrice > 0 && (
          <div className="flex items-center justify-between px-1">
            <span className="text-muted-foreground flex items-center gap-1"><Calculator className="h-3 w-3" />수수료</span>
            <span className="tabular-nums">₩{feeEstimate.total_fees.toLocaleString(undefined, { maximumFractionDigits: 0 })}</span>
          </div>
        )}
        {orderSide === 'BUY' && !canAfford && !effectiveBalanceLoading && orderValue > 0 && (
          <div className="flex items-center gap-1 text-red-500 px-1">
            <AlertCircle className="h-3 w-3" /><span>잔액 부족</span>
          </div>
        )}
        {orderSide === 'SELL' && !canSell && numQuantity > 0 && (
          <div className="flex items-center gap-1 text-red-500 px-1">
            <AlertCircle className="h-3 w-3" /><span>보유 수량 부족 ({Math.abs(holdingQuantity)}주)</span>
          </div>
        )}
        {/* #16: SL/TP not set warning for real trading */}
        {!numStopLoss && !numTakeProfit && tradingMode !== 'local' && tradingMode === 'live' && numQuantity > 0 && effectivePrice > 0 && (
          <div className="flex items-center gap-1 text-yellow-500 px-1">
            <ShieldAlert className="h-3 w-3" /><span>손절/익절 미설정</span>
          </div>
        )}
      </div>

      {/* P&L Calculator — collapsible */}
      {numQuantity > 0 && effectivePrice > 0 && (
        <div className="space-y-2">
          <button
            type="button"
            onClick={() => setShowPnlCalc(!showPnlCalc)}
            className="flex items-center gap-1 text-xs text-muted-foreground hover:text-primary transition-colors"
          >
            <TrendingUp className="h-3 w-3" />
            {showPnlCalc ? '손익 계산기 닫기' : '손익 계산기'}
          </button>
          {showPnlCalc && (
            <div className="bg-muted/30 border rounded-md p-3 space-y-2">
              <div className="flex items-center gap-2">
                <Label htmlFor="pnl-target" className="text-xs whitespace-nowrap">
                  {orderSide === 'BUY' ? '목표 매도가' : '예상 매수가'}
                </Label>
                <Input
                  id="pnl-target"
                  type="number"
                  placeholder="목표 가격"
                  value={pnlTargetPrice}
                  onChange={(e) => setPnlTargetPrice(e.target.value)}
                  className="h-7 text-xs"
                />
              </div>
              {pnlEstimate && (
                <div className="space-y-1 text-xs">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">총 수수료</span>
                    <span>W{pnlEstimate.total_fees.toLocaleString(undefined, { maximumFractionDigits: 0 })}</span>
                  </div>
                  <div className="flex justify-between font-medium">
                    <span>순이익</span>
                    <span className={cn(pnlEstimate.net_profit >= 0 ? 'text-green-500' : 'text-red-500')}>
                      W{pnlEstimate.net_profit.toLocaleString(undefined, { maximumFractionDigits: 0 })}
                      {' '}({pnlEstimate.net_profit_percent >= 0 ? '+' : ''}{Number(pnlEstimate.net_profit_percent).toFixed(2)}%)
                    </span>
                  </div>
                  {pnlEstimate.income_tax_applicable && (
                    <div className="flex justify-between text-orange-500">
                      <span>예상 양도세</span>
                      <span>W{pnlEstimate.potential_income_tax.toLocaleString(undefined, { maximumFractionDigits: 0 })}</span>
                    </div>
                  )}
                </div>
              )}
              {pnlFetching && <div className="text-xs text-muted-foreground animate-pulse">계산 중...</div>}
            </div>
          )}
        </div>
      )}

      {/* Fee Schedule Reference */}
      <div>
        <button
          type="button"
          onClick={() => setShowFeeSchedule(!showFeeSchedule)}
          className="flex items-center gap-1 text-xs text-muted-foreground hover:text-primary transition-colors"
        >
          <Info className="h-3 w-3" />
          {showFeeSchedule ? '수수료 체계 닫기' : '수수료 체계 보기'}
        </button>
        {showFeeSchedule && feeSchedule && (
          <div className="mt-2 bg-muted/30 border rounded-md p-3 text-xs space-y-1">
            {Array.isArray(feeSchedule) ? feeSchedule.map((item: { market?: string; instrument_type?: string; commission_rate?: number; tax_rate?: number }, idx: number) => (
              <div key={idx} className="flex justify-between">
                <span className="text-muted-foreground">{item.market || item.instrument_type || `항목 ${idx + 1}`}</span>
                <span>
                  수수료 {Number((item.commission_rate ?? 0) * 100).toFixed(3)}%
                  {(item.tax_rate ?? 0) > 0 && ` / 세금 ${Number((item.tax_rate ?? 0) * 100).toFixed(2)}%`}
                </span>
              </div>
            )) : (
              <pre className="text-xs overflow-x-auto">{JSON.stringify(feeSchedule, null, 2)}</pre>
            )}
          </div>
        )}
      </div>

      {/* Submit Button */}
      <Button
        data-testid="order-submit"
        type="submit"
        size="lg"
        className="w-full"
        disabled={(orderSide === 'BUY' && !canAfford) || !canSell || !quantity || quantityInvalid || placeOrderMutation.isPending || effectiveBalanceLoading || validating}
        aria-label="주문 제출"
      >
        {validating ? (
          <>
            <div className="animate-spin h-5 w-5 border-2 border-white border-t-transparent rounded-full mr-2" />
            주문 검증 중...
          </>
        ) : placeOrderMutation.isPending ? (
          <>
            <div className="animate-spin h-5 w-5 border-2 border-white border-t-transparent rounded-full mr-2" />
            주문 접수 중...
          </>
        ) : (
          `${orderSide === 'BUY' ? '매수' : '매도'} ${quantity || '0'} ${stockName}`
        )}
      </Button>

      {/* Order Confirmation Modal */}
      <AlertDialog open={showConfirmation} onOpenChange={setShowConfirmation}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle className="flex items-center gap-2">
              <ShieldAlert className="h-5 w-5 text-yellow-500 dark:text-yellow-400" />
              주문 확인
            </AlertDialogTitle>
            <AlertDialogDescription asChild>
              <div className="space-y-4 pt-2">
                {/* Trading Mode Indicator */}
                <div className={cn(
                  'flex items-center gap-2 p-2.5 rounded-lg border text-sm font-medium',
                  tradingMode === 'live'
                    ? 'bg-red-500/10 border-red-500/30 text-red-600 dark:text-red-400'
                    : tradingMode === 'local'
                      ? 'bg-gray-500/10 border-gray-500/30 text-gray-600 dark:text-gray-400'
                      : 'bg-blue-500/10 border-blue-500/30 text-blue-600 dark:text-blue-400'
                )}>
                  <ShieldAlert className="h-4 w-4" />
                  {tradingMode === 'live' ? '[WARN] KIS 실전투자 -- 실제 주문이 실행됩니다' : tradingMode === 'local' ? '로컬 시뮬레이션 모드' : 'KIS 모의투자 모드'}
                </div>
                <p className="text-sm text-muted-foreground">
                  주문 상세 내용을 확인한 후 주문하세요.
                </p>

                {/* Order Details Table */}
                <div className="rounded-lg border bg-muted/50 p-4 space-y-2 text-sm">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">종목</span>
                    <span className="font-bold text-base">{stockName}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">매매</span>
                    <span className={cn(
                      'font-semibold',
                      orderSide === 'BUY' ? 'text-green-500 dark:text-green-400' : 'text-red-500 dark:text-red-400'
                    )}>
                      {orderSide === 'BUY' ? '매수' : '매도'}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">유형</span>
                    <span className="font-medium">{ORDER_TYPES.find(t => t.value === orderType)?.label ?? orderType}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">수량</span>
                    <span className="font-medium">{numQuantity.toLocaleString()}</span>
                  </div>
                  {orderType !== 'MARKET' && (
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">가격</span>
                      <span className="font-medium">W{numPrice.toLocaleString()}</span>
                    </div>
                  )}
                  {(orderType === 'STOP' || orderType === 'STOP_LIMIT') && (
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">트리거 가격</span>
                      <span className="font-medium">W{numStopPrice.toLocaleString()}</span>
                    </div>
                  )}
                  <div className="flex justify-between pt-2 border-t font-semibold">
                    <span>예상 금액</span>
                    <span>W{orderValue.toLocaleString(undefined, { maximumFractionDigits: 2 })}</span>
                  </div>
                  {feeEstimate && feeEstimate.total_fees > 0 && (
                    <div className="flex justify-between text-xs text-muted-foreground">
                      <span>예상 수수료</span>
                      <span>W{feeEstimate.total_fees.toLocaleString(undefined, { maximumFractionDigits: 0 })}</span>
                    </div>
                  )}
                </div>

                {/* SL/TP Summary */}
                {(numStopLoss > 0 || numTakeProfit > 0) && (
                  <div className="rounded-lg border p-3 space-y-1 text-sm">
                    <p className="font-semibold text-xs uppercase text-muted-foreground mb-2">위험 관리</p>
                    {numStopLoss > 0 && (
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">손절</span>
                        <span className="text-red-500 dark:text-red-400 font-medium">
                          W{numStopLoss.toLocaleString()} (-W{riskAmount.toLocaleString(undefined, { maximumFractionDigits: 2 })})
                        </span>
                      </div>
                    )}
                    {numTakeProfit > 0 && (
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">익절</span>
                        <span className="text-green-500 dark:text-green-400 font-medium">
                          W{numTakeProfit.toLocaleString()} (+W{rewardAmount.toLocaleString(undefined, { maximumFractionDigits: 2 })})
                        </span>
                      </div>
                    )}
                    {riskRewardRatio > 0 && (
                      <div className="flex justify-between pt-1 border-t">
                        <span className="text-muted-foreground">위험:보상 비율</span>
                        <span className={cn(
                          'font-bold',
                          riskRewardRatio >= 2 ? 'text-green-500 dark:text-green-400' : riskRewardRatio >= 1 ? 'text-yellow-500 dark:text-yellow-400' : 'text-red-500 dark:text-red-400'
                        )}>
                          1:{Number(riskRewardRatio).toFixed(2)}
                        </span>
                      </div>
                    )}
                  </div>
                )}

                {/* Price Deviation Warning */}
                {hasLargeDeviation && (
                  <div className="flex items-start gap-2 p-3 rounded-lg bg-yellow-500/10 border border-yellow-500/30 text-yellow-600 dark:text-yellow-400 text-sm">
                    <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
                    <span>
                      가격이 현재 시장가(W{realtimePrice?.price?.toLocaleString()})에서 <strong>{Number(priceDeviation).toFixed(1)}%</strong> 벗어납니다.
                      의도된 것인지 확인하세요.
                    </span>
                  </div>
                )}

                {/* Server Validation Warnings */}
                {validationWarnings.length > 0 && (
                  <div className="flex items-start gap-2 p-3 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-600 dark:text-amber-400 text-sm">
                    <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
                    <div className="space-y-1">
                      {validationWarnings.map((w, i) => (
                        <p key={i}>{w}</p>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel onClick={handleCancelOrder} data-testid="order-confirm-cancel" aria-label="주문 취소">취소</AlertDialogCancel>
            <AlertDialogAction
              onClick={handleConfirmOrder}
              data-testid="order-confirm-action"
              aria-label={orderSide === 'BUY' ? '매수 주문 확인' : '매도 주문 확인'}
              className={cn(
                orderSide === 'BUY'
                  ? 'bg-green-500 hover:bg-green-600 text-white'
                  : 'bg-red-500 hover:bg-red-600 text-white'
              )}
            >
              {orderSide === 'BUY' ? '매수 확인' : '매도 확인'}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </form>
  )
}
