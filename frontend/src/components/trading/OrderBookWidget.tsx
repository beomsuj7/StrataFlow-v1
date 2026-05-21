/**
 * OrderBookWidget Component (Production)
 * 
 * Production-ready order book display for real-time trading data.
 * 
 * Features:
 * - Real-time bid/ask visualization with depth bars
 * - Price flash indicators on changes
 * - Bid/Ask strength meter
 * - Spread calculation
 * - Interactive price selection
 * 
 * Used in: /trading, /market pages
 * For tests: See OrderBook.tsx
 */
'use client'

import { cn } from '@/lib/utils'
import { TrendingUp, TrendingDown, Activity, BarChart2 } from 'lucide-react'
import { useMemo, useState, useEffect, useRef, useCallback } from 'react'

export interface OrderBookEntry {
  price: number
  volume: number
  total: number
}

export interface OrderBookProps {
  bids: OrderBookEntry[]
  asks: OrderBookEntry[]
  lastPrice?: number
  className?: string
  onPriceClick?: (price: number, suggestedSide?: 'BUY' | 'SELL') => void
}

export function OrderBookWidget({ 
  bids, 
  asks, 
  lastPrice, 
  className,
  onPriceClick 
}: Readonly<OrderBookProps>) {
  const [displayCount, setDisplayCount] = useState(15)
  const [priceChangeDirection, setPriceChangeDirection] = useState<'up' | 'down' | null>(null)
  const prevPriceRef = useRef(lastPrice)

  // Roving tabindex state for ask/bid rows
  const [activeAskIndex, setActiveAskIndex] = useState(0)
  const [activeBidIndex, setActiveBidIndex] = useState(0)
  const askRowRefs = useRef<(HTMLDivElement | null)[]>([])
  const bidRowRefs = useRef<(HTMLDivElement | null)[]>([])

  const handleAskKeyDown = useCallback((e: React.KeyboardEvent, i: number, askCount: number) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      const reversedAsks = asks.slice(0, displayCount).reverse()
      onPriceClick?.(reversedAsks[i]?.price, 'BUY')
      return
    }
    let next = i
    if (e.key === 'ArrowDown') { e.preventDefault(); next = Math.min(i + 1, askCount - 1) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); next = Math.max(i - 1, 0) }
    else if (e.key === 'Home') { e.preventDefault(); next = 0 }
    else if (e.key === 'End') { e.preventDefault(); next = askCount - 1 }
    else return
    setActiveAskIndex(next)
    askRowRefs.current[next]?.focus()
  }, [asks, displayCount, onPriceClick])

  const handleBidKeyDown = useCallback((e: React.KeyboardEvent, i: number, bidCount: number) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      onPriceClick?.(bids[i]?.price, 'SELL')
      return
    }
    let next = i
    if (e.key === 'ArrowDown') { e.preventDefault(); next = Math.min(i + 1, bidCount - 1) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); next = Math.max(i - 1, 0) }
    else if (e.key === 'Home') { e.preventDefault(); next = 0 }
    else if (e.key === 'End') { e.preventDefault(); next = bidCount - 1 }
    else return
    setActiveBidIndex(next)
    bidRowRefs.current[next]?.focus()
  }, [bids, onPriceClick])
  
  // Calculate depth visualization metrics
  const { maxBidVolume, maxAskVolume, spread, spreadPercent, totalBidVolume, totalAskVolume } = useMemo(() => {
    const maxBid = Math.max(...bids.slice(0, displayCount).map((b) => b.volume), 1)
    const maxAsk = Math.max(...asks.slice(0, displayCount).map((a) => a.volume), 1)
    const totalBid = bids.slice(0, displayCount).reduce((sum, b) => sum + b.volume, 0)
    const totalAsk = asks.slice(0, displayCount).reduce((sum, a) => sum + a.volume, 0)
    
    const spreadValue = asks[0] && bids[0] ? asks[0].price - bids[0].price : 0
    const spreadPct = lastPrice ? (spreadValue / lastPrice) * 100 : 0
    
    return {
      maxBidVolume: maxBid,
      maxAskVolume: maxAsk,
      spread: spreadValue,
      spreadPercent: spreadPct,
      totalBidVolume: totalBid,
      totalAskVolume: totalAsk,
    }
  }, [bids, asks, lastPrice, displayCount])

  // Detect price change direction for flash effect
  useEffect(() => {
    if (lastPrice !== undefined && prevPriceRef.current !== undefined) {
      if (lastPrice > prevPriceRef.current) {
        setPriceChangeDirection('up')
      } else if (lastPrice < prevPriceRef.current) {
        setPriceChangeDirection('down')
      }
      
      prevPriceRef.current = lastPrice
      const timer = setTimeout(() => setPriceChangeDirection(null), 300)
      return () => clearTimeout(timer)
    }
    prevPriceRef.current = lastPrice
  }, [lastPrice])

  // Calculate bid/ask strength
  const bidStrength = useMemo(() => {
    if (totalBidVolume + totalAskVolume === 0) return 50
    return (totalBidVolume / (totalBidVolume + totalAskVolume)) * 100
  }, [totalBidVolume, totalAskVolume])

  return (
    <div className={cn('rounded-lg border bg-card flex flex-col h-full', className)} data-testid="order-book-widget" role="table" aria-label="호가창">
      {/* Header */}
      <div className="p-4 border-b shrink-0">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-muted-foreground" />
            <h3 className="font-semibold">호가창</h3>
          </div>
          <div className="flex items-center gap-2 text-xs">
            <button
              onClick={() => setDisplayCount(10)}
              aria-label="10개씩 보기"
              aria-pressed={displayCount === 10}
              data-testid="orderbook-depth-10"
              className={cn(
                'px-2 py-1 rounded transition-colors',
                displayCount === 10 ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:bg-muted'
              )}
            >
              10
            </button>
            <button
              onClick={() => setDisplayCount(15)}
              aria-label="15개씩 보기"
              aria-pressed={displayCount === 15}
              data-testid="orderbook-depth-15"
              className={cn(
                'px-2 py-1 rounded transition-colors',
                displayCount === 15 ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:bg-muted'
              )}
            >
              15
            </button>
            <button
              onClick={() => setDisplayCount(20)}
              aria-label="20개씩 보기"
              aria-pressed={displayCount === 20}
              data-testid="orderbook-depth-20"
              className={cn(
                'px-2 py-1 rounded transition-colors',
                displayCount === 20 ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:bg-muted'
              )}
            >
              20
            </button>
          </div>
        </div>

        {/* Spread Info */}
        <div className="flex items-center justify-between text-xs">
          <div className="flex items-center gap-1 text-muted-foreground">
            <BarChart2 className="h-3 w-3" />
            <span>스프레드:</span>
          </div>
          <div className="font-mono font-semibold">
            {Number(spread).toFixed(2)} <span className="text-muted-foreground">({Number(spreadPercent).toFixed(3)}%)</span>
          </div>
        </div>

        {/* Bid/Ask Strength Bar */}
        <div className="mt-3">
          <div className="flex justify-between text-xs mb-1">
            <span className="text-up-color">매수 {Number(bidStrength).toFixed(0)}%</span>
            <span className="text-down-color">매도 {Number(100 - bidStrength).toFixed(0)}%</span>
          </div>
          <div className="h-2 bg-down-color/20 rounded-full overflow-hidden">
            <div 
              className="h-full bg-up-color rounded-full transition-all duration-300"
              style={{ width: `${bidStrength}%` }}
            />
          </div>
        </div>
      </div>

      {/* Column Headers */}
      <div role="row" className="grid grid-cols-4 gap-2 px-3 py-2 text-xs font-medium text-muted-foreground bg-muted/50 shrink-0">
        <div role="columnheader" className="text-left">가격</div>
        <div role="columnheader" className="text-right">수량</div>
        <div role="columnheader" className="text-right">누적</div>
        <div role="columnheader" className="text-right">합계</div>
      </div>

      {/* Scrollable Order Book */}
      <div className="flex-1 overflow-auto">
        {/* Asks (Sell Orders) - Display in reverse to show closest to spread at bottom */}
        <div className="p-2 space-y-0.5">
          {(() => {
            const sliced = asks.slice(0, displayCount)
            // Cumulative from spread outward (reversed for display)
            const cumulative: number[] = []
            for (let j = 0; j < sliced.length; j++) {
              cumulative.push((cumulative[j - 1] ?? 0) + sliced[j].volume)
            }
            // Reverse both for display
            const reversed = [...sliced].reverse()
            const reversedCum = [...cumulative].reverse()
            const reversedCount = reversed.length
            return reversed.map((ask, i) => {
              const depthPercent = (ask.volume / maxAskVolume) * 100
              return (
                <div
                  key={`ask-${ask.price}-${i}`}
                  ref={(el) => { askRowRefs.current[i] = el }}
                  className="relative grid grid-cols-4 gap-2 text-xs py-1.5 px-2 rounded cursor-pointer hover:bg-down-color/20 transition-colors group"
                  onClick={() => onPriceClick?.(ask.price, 'BUY')}
                  role="row"
                  tabIndex={i === activeAskIndex ? 0 : -1}
                  onKeyDown={(e) => handleAskKeyDown(e, i, reversedCount)}
                  onFocus={() => setActiveAskIndex(i)}
                  aria-label={`매도 호가 ${ask.price.toLocaleString('ko-KR')}원 ${Number(ask.volume).toFixed(2)}주`}
                  data-testid={`ask-row-${i}`}
                >
                  {/* Depth Bar */}
                  <div
                    className="absolute right-0 inset-y-0 bg-down-color/10 group-hover:bg-down-color/15 rounded transition-all"
                    style={{ width: `${depthPercent}%` }}
                  />
                  <div className="relative text-down-color font-mono font-semibold tabular-nums">
                    {ask.price.toLocaleString('ko-KR')}
                  </div>
                  <div className="relative text-right font-mono tabular-nums">
                    {Number(ask.volume).toFixed(2)}
                  </div>
                  <div className="relative text-right text-muted-foreground font-mono tabular-nums text-[10px]">
                    {Number(reversedCum[i] ?? 0).toFixed(0)}
                  </div>
                  <div className="relative text-right text-muted-foreground font-mono tabular-nums text-[10px]">
                    {Number(ask.total).toFixed(2)}
                  </div>
                </div>
              )
            })
          })()}
        </div>

        {/* Current Price Indicator */}
        {lastPrice !== undefined && (
          <div
            data-testid="orderbook-current-price"
            className={cn(
              'flex items-center justify-between px-4 py-3 border-y transition-all duration-300',
              priceChangeDirection === 'up' && 'bg-up-color/20 border-up-color/30',
              priceChangeDirection === 'down' && 'bg-down-color/20 border-down-color/30',
              !priceChangeDirection && 'bg-muted/30'
            )}
          >
            <div className="flex items-center gap-2">
              {priceChangeDirection === 'up' ? (
                <TrendingUp className="h-4 w-4 text-up-color animate-bounce" />
              ) : priceChangeDirection === 'down' ? (
                <TrendingDown className="h-4 w-4 text-down-color animate-bounce" />
              ) : (
                <Activity className="h-3 w-3 text-muted-foreground" />
              )}
              <span className="text-xs text-muted-foreground">현재가</span>
            </div>
            <span 
              className={cn(
                'text-lg font-bold font-mono tabular-nums transition-colors',
                priceChangeDirection === 'up' && 'text-up-color',
                priceChangeDirection === 'down' && 'text-down-color',
                !priceChangeDirection && 'text-foreground'
              )}
            >
              {lastPrice.toLocaleString('ko-KR')}
            </span>
          </div>
        )}

        {/* Bids (Buy Orders) */}
        <div className="p-2 space-y-0.5">
          {(() => {
            const sliced = bids.slice(0, displayCount)
            const cumulative: number[] = []
            for (let j = 0; j < sliced.length; j++) {
              cumulative.push((cumulative[j - 1] ?? 0) + sliced[j].volume)
            }
            const slicedCount = sliced.length
            return sliced.map((bid, i) => {
              const depthPercent = (bid.volume / maxBidVolume) * 100
              return (
                <div
                  key={`bid-${bid.price}-${i}`}
                  ref={(el) => { bidRowRefs.current[i] = el }}
                  className="relative grid grid-cols-4 gap-2 text-xs py-1.5 px-2 rounded cursor-pointer hover:bg-up-color/20 transition-colors group"
                  onClick={() => onPriceClick?.(bid.price, 'SELL')}
                  role="row"
                  tabIndex={i === activeBidIndex ? 0 : -1}
                  onKeyDown={(e) => handleBidKeyDown(e, i, slicedCount)}
                  onFocus={() => setActiveBidIndex(i)}
                  aria-label={`매수 호가 ${bid.price.toLocaleString('ko-KR')}원 ${Number(bid.volume).toFixed(2)}주`}
                  data-testid={`bid-row-${i}`}
                >
                  {/* Depth Bar */}
                  <div
                    className="absolute right-0 inset-y-0 bg-up-color/10 group-hover:bg-up-color/15 rounded transition-all"
                    style={{ width: `${depthPercent}%` }}
                  />
                  <div className="relative text-up-color font-mono font-semibold tabular-nums">
                    {bid.price.toLocaleString('ko-KR')}
                  </div>
                  <div className="relative text-right font-mono tabular-nums">
                    {Number(bid.volume).toFixed(2)}
                  </div>
                  <div className="relative text-right text-muted-foreground font-mono tabular-nums text-[10px]">
                    {Number(cumulative[i] ?? 0).toFixed(0)}
                  </div>
                  <div className="relative text-right text-muted-foreground font-mono tabular-nums text-[10px]">
                    {Number(bid.total).toFixed(2)}
                  </div>
                </div>
              )
            })
          })()}
        </div>
      </div>

      {/* Footer Stats */}
      <div className="grid grid-cols-2 gap-2 p-3 border-t bg-muted/30 text-xs shrink-0">
        <div>
          <div className="text-muted-foreground mb-0.5">총 매수</div>
          <div className="font-mono font-semibold text-up-color tabular-nums">
            {Number(totalBidVolume).toFixed(2)}
          </div>
        </div>
        <div className="text-right">
          <div className="text-muted-foreground mb-0.5">총 매도</div>
          <div className="font-mono font-semibold text-down-color tabular-nums">
            {Number(totalAskVolume).toFixed(2)}
          </div>
        </div>
      </div>
    </div>
  )
}
