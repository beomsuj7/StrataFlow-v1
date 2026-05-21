'use client'

/**
 * RealtimeStoreBridge
 * 
 * Bridges data from the global SocketProvider into the useRealtimeStore Zustand store.
 * This is a renderless component -- it listens to WebSocket messages via SocketProvider's
 * addMessageListener and dispatches updates to the centralized Zustand store so that
 * any component using useRealtimeStore gets live price/orderbook data.
 */

import { useEffect } from 'react'
import { useSocket } from '@/lib/socket'
import { useRealtimeStore } from '@/stores/realtime-store'

export function RealtimeStoreBridge() {
  const { addMessageListener, isConnected } = useSocket()
  const updatePrice = useRealtimeStore((s) => s.updatePrice)
  const updateOrderBook = useRealtimeStore((s) => s.updateOrderBook)
  const setConnected = useRealtimeStore((s) => s.setConnected)

  // Sync connection status to store
  useEffect(() => {
    setConnected(isConnected)
  }, [isConnected, setConnected])

  // Bridge incoming WS messages to Zustand store
  useEffect(() => {
    const removeListener = addMessageListener((data: any) => {
      if (!data || !data.type) return

      switch (data.type) {
        case 'snapshot':
        case 'price_update':
        case 'overseas_price':
        case 'futures_option': {
          if (data.symbol && (data.data || data.price != null)) {
            // Backend sends two formats:
            // 1) Simulator: { data: { current_price, change_amount, ... } }
            // 2) KIS WS bridge: { price, change, changePercent, volume, ... }
            const d = data.data
            updatePrice(data.symbol, {
              symbol: data.symbol,
              price: d?.current_price ?? data.price ?? 0,
              change: d?.change_amount ?? data.change ?? 0,
              changePercent: d?.change_percent ?? data.changePercent ?? 0,
              volume: d?.volume ?? data.volume ?? 0,
              timestamp: data.timestamp ?? new Date().toISOString(),
              bid: d?.bid,
              ask: d?.ask,
              high24h: d?.high_24h,
              low24h: d?.low_24h,
            })
          }
          break
        }

        case 'orderbook': {
          if (data.symbol && data.data) {
            const rawBids = (data.data.bids || []).map((b: any) =>
              Array.isArray(b) ? { price: b[0], volume: b[1] } : b
            )
            const rawAsks = (data.data.asks || []).map((a: any) =>
              Array.isArray(a) ? { price: a[0], volume: a[1] } : a
            )
            let bidTotal = 0
            const bids = rawBids.map((b: { price: number; volume: number }) => {
              bidTotal += b.volume
              return { ...b, total: bidTotal }
            })
            let askTotal = 0
            const asksReversed = [...rawAsks].reverse()
            const asksWithTotal = asksReversed.map((a: { price: number; volume: number }) => {
              askTotal += a.volume
              return { ...a, total: askTotal }
            }).reverse()
            updateOrderBook(data.symbol, {
              symbol: data.symbol,
              bids,
              asks: asksWithTotal,
              timestamp: data.timestamp ?? new Date().toISOString(),
            })
          }
          break
        }
      }
    })

    return removeListener
  }, [addMessageListener, updatePrice, updateOrderBook])

  return null // renderless
}
