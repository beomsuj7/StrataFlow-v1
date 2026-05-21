'use client'

/**
 * WebSocket Hook - Real-time Market Data Connection
 * =================================================
 * Purpose: Connect to backend WebSocket simulator for live market data
 * 
 * Features:
 * - Auto-reconnection with exponential backoff
 * - Symbol subscription management
 * - Price updates, order book, trade execution
 * - Connection state management (connecting, connected, disconnected)
 * 
 * Usage:
 *   const { subscribe, unsubscribe, isConnected } = useMarketWebSocket();
 *   subscribe(['005930', '000660']);
 */

import { useEffect, useRef, useCallback, useState } from 'react'
import { logger } from '@/lib/logger'
import { getWebSocketUrl } from '@/lib/api/client'
import { WS_BASE_URL, getWsFallbackUrl } from '@/lib/api/config'
import { tokenStorage, ensureFreshToken } from '@/lib/api/auth'
import { useRealtimeStore } from '@/stores/realtime-store'
import toast from 'react-hot-toast'

// Use fallback URL (derived from browser hostname) when available, to support LAN access
const WS_URL = (typeof window !== 'undefined' ? getWsFallbackUrl() : null) || WS_BASE_URL
const RECONNECT_INTERVAL = 3000 // 3 seconds
const MAX_RECONNECT_DELAY = 30000 // 30 seconds

const MAX_RECONNECT_ATTEMPTS = 15

// =====================================
// Generic WebSocket Channel Hook
// =====================================

export function useWebSocketChannel<T = any>(
  url: string,
  channel: string,
  onMessage: (data: T) => void,
  options?: { reconnect?: boolean; maxRetries?: number }
) {
  const wsRef = useRef<WebSocket | null>(null)
  const [isConnected, setIsConnected] = useState(false)
  const retryCountRef = useRef(0)
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const onMessageRef = useRef(onMessage)
  const { reconnect = true, maxRetries = 10 } = options || {}

  // Keep onMessage ref up-to-date without triggering reconnection
  useEffect(() => { onMessageRef.current = onMessage })

  useEffect(() => {
    let unmounted = false

    const connect = () => {
      if (unmounted) return
      try {
        const ws = new WebSocket(url)
        wsRef.current = ws

        ws.onopen = () => {
          if (unmounted) { ws.close(); return }
          setIsConnected(true)
          retryCountRef.current = 0
          if (channel) {
            ws.send(JSON.stringify({ type: 'subscribe', channel }))
          }
        }

        ws.onmessage = (event) => {
          try {
            const data = JSON.parse(event.data)
            onMessageRef.current(data)
          } catch (error) {
            logger.error('Failed to parse WebSocket message:', error)
          }
        }

        ws.onerror = (error) => {
          logger.error('WebSocket error:', error)
        }

        ws.onclose = () => {
          if (unmounted) return
          setIsConnected(false)
          wsRef.current = null
          if (reconnect && retryCountRef.current < maxRetries) {
            const delay = Math.min(RECONNECT_INTERVAL * Math.pow(2, retryCountRef.current), MAX_RECONNECT_DELAY)
            retryCountRef.current++
            reconnectTimerRef.current = setTimeout(connect, delay)
          }
        }
      } catch (error) {
        logger.error('Failed to create WebSocket:', error)
        setIsConnected(false)
      }
    }

    connect()

    return () => {
      unmounted = true
      clearTimeout(reconnectTimerRef.current)
      wsRef.current?.close()
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url, channel])

  return { isConnected, ws: wsRef.current }
}

// =====================================
// Stock Price Stream Hook
// =====================================

interface StockPrice {
  symbol: string
  price: number
  change: number
  changePercent: number
  volume: number
  timestamp: string
}

export function useStockPriceStream(symbols: string[]) {
  const wsRef = useRef<WebSocket | null>(null)
  const [isConnected, setIsConnected] = useState(false)
  const [prices, setPrices] = useState<Record<string, StockPrice>>({})
  const retryCountRef = useRef(0)
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)

  const symbolsKey = symbols.join(',')

  useEffect(() => {
    if (!symbols || symbols.length === 0) return

    let unmounted = false

    const connect = () => {
      if (unmounted) return
      const ws = new WebSocket(WS_URL)
      wsRef.current = ws

      ws.onopen = () => {
        if (unmounted) { ws.close(); return }
        logger.info('[StockPriceStream] Connected')
        setIsConnected(true)
        retryCountRef.current = 0
        
        // Subscribe to all symbols (batch)
        if (symbols.length > 0) {
          ws.send(JSON.stringify({
            type: 'subscribe',
            symbols: symbols
          }))
        }
      }

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          
          if (data.type === 'price_update' || data.type === 'snapshot') {
            setPrices(prev => ({
              ...prev,
              [data.symbol]: {
                symbol: data.symbol,
                price: data.data.current_price,
                change: data.data.change_amount || 0,
                changePercent: data.data.change_percent || 0,
                volume: data.data.volume || 0,
                timestamp: data.timestamp
              }
            }))
          } else if (data.type === 'orderbook' && data.symbol && data.data) {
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
            useRealtimeStore.getState().updateOrderBook(data.symbol, {
              symbol: data.symbol,
              bids,
              asks: asksWithTotal,
              timestamp: data.timestamp ?? new Date().toISOString(),
            })
          }
        } catch (error) {
          logger.error('[StockPriceStream] Failed to parse message:', error)
        }
      }

      ws.onerror = (error) => {
        logger.error('[StockPriceStream] Error:', error)
        setIsConnected(false)
      }

      ws.onclose = () => {
        if (unmounted) return
        logger.info('[StockPriceStream] Disconnected')
        setIsConnected(false)
        wsRef.current = null

        // Reconnect with exponential backoff (max 10 retries)
        if (!unmounted && retryCountRef.current < 10) {
          const delay = Math.min(2000 * Math.pow(2, retryCountRef.current), 30000)
          retryCountRef.current++
          logger.info(`[StockPriceStream] Reconnecting in ${delay}ms (attempt ${retryCountRef.current})`)
          reconnectTimerRef.current = setTimeout(connect, delay)
        } else {
          logger.error('[StockPriceStream] Max reconnection attempts reached')
        }
      }
    }

    connect()

    return () => {
      unmounted = true
      clearTimeout(reconnectTimerRef.current)
      retryCountRef.current = 0
      // Only send unsubscribe if WebSocket is still open
      if (wsRef.current?.readyState === WebSocket.OPEN && symbols.length > 0) {
        wsRef.current.send(JSON.stringify({
          type: 'unsubscribe',
          symbols: symbols
        }))
      }
      wsRef.current?.close()
    }
  }, [symbolsKey, symbols])  // Re-connect when symbols change

  return { prices, isConnected }
}

// =====================================
// Market WebSocket Hook (Advanced)
// =====================================

export function useMarketWebSocket() {
  const wsRef = useRef<WebSocket | null>(null)
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null)
  const reconnectAttemptRef = useRef(0)
  const subscribedSymbolsRef = useRef<Set<string>>(new Set())
  
  const [isConnected, setIsConnected] = useState(false)
  const [isConnecting, setIsConnecting] = useState(false)
  const [prices, setPrices] = useState<Record<string, any>>({})
  const [orderBooks, setOrderBooks] = useState<Record<string, any>>({})

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      logger.debug('[WebSocket] Already connected')
      return
    }

    logger.info('[WebSocket] Connecting to', WS_URL)
    setIsConnecting(true)

    try {
      const ws = new WebSocket(WS_URL)
      wsRef.current = ws

      ws.onopen = () => {
        logger.info('[WebSocket] Connected successfully')
        setIsConnected(true)
        setIsConnecting(false)
        reconnectAttemptRef.current = 0

        // Resubscribe to all symbols (batch)
        if (subscribedSymbolsRef.current.size > 0) {
          ws.send(JSON.stringify({
            type: 'subscribe',
            symbols: Array.from(subscribedSymbolsRef.current)
          }))
        }
      }

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          
          switch (data.type) {
            case 'snapshot':
            case 'price_update':
              setPrices(prev => ({
                ...prev,
                [data.symbol]: {
                  price: data.data.current_price,
                  change: data.data.change_amount || 0,
                  changePercent: data.data.change_percent || 0,
                  volume: data.data.volume || 0,
                  timestamp: data.timestamp
                }
              }))
              break

            case 'orderbook':
              setOrderBooks(prev => ({
                ...prev,
                [data.symbol]: {
                  symbol: data.symbol,
                  bids: data.data.bids.map((b: [number, number]) => ({
                    price: b[0],
                    volume: b[1]
                  })),
                  asks: data.data.asks.map((a: [number, number]) => ({
                    price: a[0],
                    volume: a[1]
                  })),
                  timestamp: data.timestamp
                }
              }))
              break

            case 'execution':
            case 'trade_execution':
              logger.info('[WebSocket] Trade execution:', data)
              break

            case 'pong':
              // Heartbeat response
              break

            case 'error':
              logger.error('[WebSocket] Server error:', data.message)
              break

            default:
              logger.warn('[WebSocket] Unknown message type:', data.type)
          }
        } catch (error) {
          logger.error('[WebSocket] Failed to parse message:', error)
        }
      }

      ws.onerror = (error) => {
        logger.error('[WebSocket] Error:', error)
      }

      ws.onclose = (event) => {
        logger.info(`[WebSocket] Disconnected (code: ${event.code}, reason: ${event.reason})`)
        setIsConnected(false)
        setIsConnecting(false)
        wsRef.current = null

        // Attempt reconnection with exponential backoff (with max-retry guard)
        if (reconnectAttemptRef.current >= MAX_RECONNECT_ATTEMPTS) {
          logger.error('[WebSocket] Max reconnection attempts reached -- giving up')
          return
        }

        const delay = Math.min(
          RECONNECT_INTERVAL * Math.pow(2, reconnectAttemptRef.current),
          MAX_RECONNECT_DELAY
        )

        logger.info(`[WebSocket] Reconnecting in ${delay}ms (attempt ${reconnectAttemptRef.current + 1})`)
        
        reconnectTimeoutRef.current = setTimeout(() => {
          reconnectAttemptRef.current++
          connect()
        }, delay)
      }
    } catch (error) {
      logger.error('[WebSocket] Connection failed:', error)
      setIsConnected(false)
      setIsConnecting(false)
    }
  }, [])

  const disconnect = useCallback(() => {
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current)
      reconnectTimeoutRef.current = null
    }

    if (wsRef.current) {
      logger.info('[WebSocket] Disconnecting...')
      wsRef.current.close(1000, 'Client disconnect')
      wsRef.current = null
    }

    subscribedSymbolsRef.current.clear()
    setIsConnected(false)
  }, [])

  const subscribe = useCallback((symbols: string[]) => {
    symbols.forEach(symbol => {
      subscribedSymbolsRef.current.add(symbol)
    })

    if (wsRef.current?.readyState === WebSocket.OPEN) {
      logger.debug('[WebSocket] Subscribing to', symbols)
      wsRef.current.send(JSON.stringify({
        type: 'subscribe',
        symbols: symbols
      }))
    } else {
      logger.debug('[WebSocket] Queued subscription for', symbols, '(waiting for connection)')
    }
  }, [])

  const unsubscribe = useCallback((symbols: string[]) => {
    symbols.forEach(symbol => {
      subscribedSymbolsRef.current.delete(symbol)
    })

    if (wsRef.current?.readyState === WebSocket.OPEN) {
      logger.debug('[WebSocket] Unsubscribing from', symbols)
      wsRef.current.send(JSON.stringify({
        type: 'unsubscribe',
        symbols: symbols
      }))
    }
  }, [])

  const ping = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'ping' }))
    }
  }, [])

  // Auto-connect on mount
  useEffect(() => {
    connect()

    // Heartbeat
    const heartbeatInterval = setInterval(ping, 30000) // 30 seconds

    return () => {
      disconnect()
      clearInterval(heartbeatInterval)
    }
  }, [connect, disconnect, ping])

  return {
    subscribe,
    unsubscribe,
    isConnected,
    isConnecting,
    prices,
    orderBooks
  }
}

// =====================================
// Order Status WebSocket Hook
// =====================================

interface OrderStatusEvent {
  type: 'order_update' | 'order_created' | 'order_filled' | 'order_partial_fill' | 'order_rejected' | 'order_cancelled' | 'trade_executed'
  order_id: string
  symbol: string
  side: 'BUY' | 'SELL'
  status: string
  filled_quantity?: number
  quantity?: number
  average_fill_price?: number
  rejection_reason?: string
  event_id?: string
  data?: Record<string, unknown>
  timestamp: string
}

interface UseOrderWebSocketOptions {
  /** Show toast notifications for order events (default: true) */
  showToasts?: boolean
  /** Callback fired on every order status event */
  onOrderEvent?: (event: OrderStatusEvent) => void
}

export function useOrderWebSocket(options: UseOrderWebSocketOptions = {}) {
  const { showToasts = true, onOrderEvent } = options
  const wsRef = useRef<WebSocket | null>(null)
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null)
  const reconnectAttemptRef = useRef(0)
  const [isConnected, setIsConnected] = useState(false)
  const [lastEvent, setLastEvent] = useState<OrderStatusEvent | null>(null)
  const onOrderEventRef = useRef(onOrderEvent)
  onOrderEventRef.current = onOrderEvent
  const showToastsRef = useRef(showToasts)
  showToastsRef.current = showToasts

  const connect = useCallback(async () => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return

    const baseUrl = getWebSocketUrl('/api/v1/ws/orders')
    // Ensure JWT is still valid before (re)connecting -- refresh if near-expiry
    const freshToken = await ensureFreshToken()
    if (!freshToken) {
      logger.error('[OrderWS] Session expired -- cannot connect')
      toast.error('세션이 만료되었습니다. 다시 로그인해 주세요.', { id: 'ws-session-expired', duration: 8000 })
      return
    }
    const url = `${baseUrl}?token=${freshToken}`
    logger.info('[OrderWS] Connecting to', baseUrl)

    try {
      const ws = new WebSocket(url)
      wsRef.current = ws

      ws.onopen = () => {
        logger.info('[OrderWS] Connected')
        setIsConnected(true)
        reconnectAttemptRef.current = 0
      }

      ws.onmessage = (event) => {
        try {
          const data: OrderStatusEvent = JSON.parse(event.data)
          setLastEvent(data)
          onOrderEventRef.current?.(data)

          if (showToastsRef.current) {
            const side = data.side ?? ''
            const symbol = data.symbol ?? ''
            switch (data.type) {
              case 'order_created':
                toast.success(
                  `주문 접수: ${side} ${symbol}`.trim(),
                  { icon: '📝', id: `order-${data.order_id}`, duration: 4000 }
                )
                break
              case 'order_filled':
                toast.success(
                  `주문 체결: ${side} ${symbol} -- ${data.filled_quantity} @ W${data.average_fill_price?.toLocaleString()}`,
                  { icon: '[OK]', id: `order-${data.order_id}`, duration: 5000 }
                )
                break
              case 'order_partial_fill':
                toast(
                  `부분 체결: ${side} ${symbol} -- ${data.filled_quantity}/${data.quantity}`,
                  { icon: '...', id: `order-${data.order_id}` }
                )
                break
              case 'order_rejected':
                toast.error(
                  `주문 거부: ${symbol} -- ${data.rejection_reason || '알 수 없음'}`,
                  { icon: '[FAIL]', id: `order-${data.order_id}`, duration: 8000 }
                )
                break
              case 'order_cancelled':
                toast(`주문 취소: ${side} ${symbol}`, {
                  icon: '🚫',
                  id: `order-${data.order_id}`,
                })
                break
              case 'trade_executed':
                toast.success(
                  `체결 완료: ${side} ${symbol}`,
                  { icon: '💹', id: `trade-${data.order_id}`, duration: 5000 }
                )
                break
              case 'order_update':
                // Silent update -- consumers should use lastEvent/callback
                break
            }
          }
        } catch (error) {
          logger.error('[OrderWS] Failed to parse message:', error)
        }
      }

      ws.onerror = (error) => {
        logger.error('[OrderWS] Error:', error)
      }

      ws.onclose = (event) => {
        logger.info(`[OrderWS] Disconnected (code: ${event.code})`)
        setIsConnected(false)
        wsRef.current = null

        // Reconnect with exponential backoff (with max-retry guard)
        if (reconnectAttemptRef.current >= MAX_RECONNECT_ATTEMPTS) {
          logger.error('[OrderWS] Max reconnection attempts reached -- giving up')
          return
        }

        const delay = Math.min(
          RECONNECT_INTERVAL * Math.pow(2, reconnectAttemptRef.current),
          MAX_RECONNECT_DELAY
        )
        reconnectTimeoutRef.current = setTimeout(() => {
          reconnectAttemptRef.current++
          connect()
        }, delay)
      }
    } catch (error) {
      logger.error('[OrderWS] Connection failed:', error)
      setIsConnected(false)
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    connect()
    return () => {
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current)
      }
      wsRef.current?.close(1000, 'Component unmount')
      wsRef.current = null
    }
  }, [connect])

  return { isConnected, lastEvent }
}

// =====================================
// Position WebSocket Hook
// =====================================

interface PositionEvent {
  type: 'position_update' | 'position_opened' | 'position_closed' | 'balance_updated' | 'connected'
  symbol?: string
  side?: 'LONG' | 'SHORT'
  quantity?: number
  entry_price?: number
  current_price?: number
  unrealized_pnl?: number
  realized_pnl?: number
  message?: string
  event_id?: string
  data?: Record<string, unknown>
  timestamp: string
}

interface UsePositionWebSocketOptions {
  /** Show toast notifications for position events (default: true) */
  showToasts?: boolean
  /** Callback fired on every position event */
  onPositionEvent?: (event: PositionEvent) => void
}

export function usePositionWebSocket(options: UsePositionWebSocketOptions = {}) {
  const { showToasts = true, onPositionEvent } = options
  const wsRef = useRef<WebSocket | null>(null)
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null)
  const reconnectAttemptRef = useRef(0)
  const [isConnected, setIsConnected] = useState(false)
  const [lastEvent, setLastEvent] = useState<PositionEvent | null>(null)
  const onPositionEventRef = useRef(onPositionEvent)
  onPositionEventRef.current = onPositionEvent
  const showToastsRef = useRef(showToasts)
  showToastsRef.current = showToasts

  const connect = useCallback(async () => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return

    const baseUrl = getWebSocketUrl('/api/v1/ws/positions')
    const freshToken = await ensureFreshToken()
    if (!freshToken) {
      logger.error('[PositionWS] Session expired -- cannot connect')
      toast.error('세션이 만료되었습니다. 다시 로그인해 주세요.', { id: 'ws-session-expired', duration: 8000 })
      return
    }
    const url = `${baseUrl}?token=${freshToken}`
    logger.info('[PositionWS] Connecting to', baseUrl)

    try {
      const ws = new WebSocket(url)
      wsRef.current = ws

      ws.onopen = () => {
        logger.info('[PositionWS] Connected')
        setIsConnected(true)
        reconnectAttemptRef.current = 0
      }

      ws.onmessage = (event) => {
        try {
          const data: PositionEvent = JSON.parse(event.data)
          if (data.type === 'connected') {
            logger.info('[PositionWS] Welcome:', data.message)
            return
          }
          setLastEvent(data)
          onPositionEventRef.current?.(data)

          if (showToastsRef.current) {
            switch (data.type) {
              case 'position_opened':
                toast.success(
                  `새 포지션: ${data.side} ${data.symbol} -- ${data.quantity}주 @ W${data.entry_price?.toLocaleString()}`,
                  { icon: '📈', id: `pos-open-${data.symbol}-${Date.now()}`, duration: 5000 }
                )
                break
              case 'position_closed':
                toast(
                  `포지션 청산: ${data.symbol} -- 실현 P&L: W${data.realized_pnl?.toLocaleString()}`,
                  { icon: '📊', id: `pos-close-${data.symbol}-${Date.now()}`, duration: 5000 }
                )
                break
              case 'position_update':
                // Silent update -- too frequent for toasts; consumers should use lastEvent/callback
                break
              case 'balance_updated':
                // Silent update -- triggers React Query invalidation via callback
                break
            }
          }
        } catch (error) {
          logger.error('[PositionWS] Failed to parse message:', error)
        }
      }

      ws.onerror = (error) => {
        logger.error('[PositionWS] Error:', error)
      }

      ws.onclose = (event) => {
        logger.info(`[PositionWS] Disconnected (code: ${event.code})`)
        setIsConnected(false)
        wsRef.current = null

        if (reconnectAttemptRef.current >= MAX_RECONNECT_ATTEMPTS) {
          logger.error('[PositionWS] Max reconnection attempts reached -- giving up')
          return
        }

        const delay = Math.min(
          RECONNECT_INTERVAL * Math.pow(2, reconnectAttemptRef.current),
          MAX_RECONNECT_DELAY
        )
        reconnectTimeoutRef.current = setTimeout(() => {
          reconnectAttemptRef.current++
          connect()
        }, delay)
      }
    } catch (error) {
      logger.error('[PositionWS] Connection failed:', error)
      setIsConnected(false)
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    connect()
    return () => {
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current)
      }
      wsRef.current?.close(1000, 'Component unmount')
      wsRef.current = null
    }
  }, [connect])

  return { isConnected, lastEvent }
}

// =====================================
// System Alerts WebSocket Hook
// =====================================

type AlertSeverity = 'CRITICAL' | 'ERROR' | 'WARNING' | 'INFO'

interface SystemAlertEvent {
  type: 'alert' | 'alert_triggered' | 'signal_generated' | 'system_notification' | 'connected' | 'pong' | 'ping'
  severity?: AlertSeverity
  title?: string
  message?: string
  source?: string
  context?: Record<string, unknown>
  notification?: { type: string; message: string; level: string; timestamp: string }
  event_id?: string
  data?: Record<string, unknown>
  timestamp: string
}

interface UseSystemAlertsWebSocketOptions {
  /** Show toast notifications for alerts (default: true) */
  showToasts?: boolean
  /** Callback fired on every alert event */
  onAlertEvent?: (event: SystemAlertEvent) => void
}

export function useSystemAlertsWebSocket(options: UseSystemAlertsWebSocketOptions = {}) {
  const { showToasts = true, onAlertEvent } = options
  const wsRef = useRef<WebSocket | null>(null)
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null)
  const reconnectAttemptRef = useRef(0)
  const [isConnected, setIsConnected] = useState(false)
  const [lastAlert, setLastAlert] = useState<SystemAlertEvent | null>(null)
  const onAlertEventRef = useRef(onAlertEvent)
  onAlertEventRef.current = onAlertEvent
  const showToastsRef = useRef(showToasts)
  showToastsRef.current = showToasts

  const connect = useCallback(async () => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return

    const baseUrl = getWebSocketUrl('/api/v1/ws/system-alerts')
    // System alerts allow anonymous -- still use fresh token if available
    const freshToken = await ensureFreshToken()
    const url = freshToken ? `${baseUrl}?token=${freshToken}` : baseUrl
    logger.info('[SystemAlertWS] Connecting to', baseUrl)

    try {
      const ws = new WebSocket(url)
      wsRef.current = ws

      ws.onopen = () => {
        logger.info('[SystemAlertWS] Connected')
        setIsConnected(true)
        reconnectAttemptRef.current = 0
      }

      ws.onmessage = (event) => {
        try {
          const data: SystemAlertEvent = JSON.parse(event.data)

          // Skip protocol-level messages
          if (data.type === 'connected' || data.type === 'pong' || data.type === 'ping') {
            if (data.type === 'connected') {
              logger.info('[SystemAlertWS] Welcome:', data.message)
            }
            return
          }

          setLastAlert(data)
          onAlertEventRef.current?.(data)

          if (showToastsRef.current) {
            // Handle system_notification (from WebSocketBroadcaster)
            if (data.type === 'system_notification') {
              const notif = data.notification
              const msg = notif?.message || data.message || ''
              const level = notif?.level || 'info'
              if (level === 'error') {
                toast.error(msg, { duration: 8000, id: `sysnotif-${data.timestamp}` })
              } else if (level === 'warning') {
                toast(`[WARN] ${msg}`, { duration: 6000, id: `sysnotif-${data.timestamp}` })
              } else {
                toast(`ℹ️ ${msg}`, { duration: 4000, id: `sysnotif-${data.timestamp}` })
              }
              return
            }

            // Handle alert, alert_triggered, signal_generated
            if (data.type === 'alert' || data.type === 'alert_triggered' || data.type === 'signal_generated') {
              const label = data.title || data.source || (data.type === 'signal_generated' ? '매매 신호' : '시스템 알림')
              const msg = data.message || ''

              switch (data.severity) {
                case 'CRITICAL':
                  toast.error(`🚨 ${label}: ${msg}`, { duration: 10000, id: `alert-${data.timestamp}` })
                  break
                case 'ERROR':
                  toast.error(`${label}: ${msg}`, { duration: 8000, id: `alert-${data.timestamp}` })
                  break
                case 'WARNING':
                  toast(`[WARN] ${label}: ${msg}`, { duration: 6000, id: `alert-${data.timestamp}` })
                  break
                case 'INFO':
                default:
                  toast(`ℹ️ ${label}: ${msg}`, { duration: 4000, id: `alert-${data.timestamp}` })
                  break
              }
            }
          }
        } catch (error) {
          logger.error('[SystemAlertWS] Failed to parse message:', error)
        }
      }

      ws.onerror = (error) => {
        logger.error('[SystemAlertWS] Error:', error)
      }

      ws.onclose = (event) => {
        logger.info(`[SystemAlertWS] Disconnected (code: ${event.code})`)
        setIsConnected(false)
        wsRef.current = null

        if (reconnectAttemptRef.current >= MAX_RECONNECT_ATTEMPTS) {
          logger.error('[SystemAlertWS] Max reconnection attempts reached -- giving up')
          return
        }

        const delay = Math.min(
          RECONNECT_INTERVAL * Math.pow(2, reconnectAttemptRef.current),
          MAX_RECONNECT_DELAY
        )
        reconnectTimeoutRef.current = setTimeout(() => {
          reconnectAttemptRef.current++
          connect()
        }, delay)
      }
    } catch (error) {
      logger.error('[SystemAlertWS] Connection failed:', error)
      setIsConnected(false)
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    connect()
    return () => {
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current)
      }
      wsRef.current?.close(1000, 'Component unmount')
      wsRef.current = null
    }
  }, [connect])

  return { isConnected, lastAlert }
}

// =====================================
// Account Balance WebSocket Hook
// =====================================

interface AccountUpdateEvent {
  type: 'account_update' | 'connected' | 'pong' | 'ping'
  account?: {
    totalAssets: number
    availableCash: number
    purchasedAmount: number
    evaluationAmount: number
    profitLoss: number
    profitLossPercent: number
    timestamp: string
  }
  message?: string
  timestamp: string
}

interface UseAccountWebSocketOptions {
  /** Callback fired on every account update event */
  onAccountEvent?: (event: AccountUpdateEvent) => void
}

export function useAccountWebSocket(options: UseAccountWebSocketOptions = {}) {
  const { onAccountEvent } = options
  const wsRef = useRef<WebSocket | null>(null)
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null)
  const reconnectAttemptRef = useRef(0)
  const [isConnected, setIsConnected] = useState(false)
  const [lastEvent, setLastEvent] = useState<AccountUpdateEvent | null>(null)
  const onAccountEventRef = useRef(onAccountEvent)
  onAccountEventRef.current = onAccountEvent

  const connect = useCallback(async () => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return

    const baseUrl = getWebSocketUrl('/api/v1/ws/account')
    const freshToken = await ensureFreshToken()
    if (!freshToken) {
      logger.error('[AccountWS] Session expired -- cannot connect')
      return
    }
    const url = `${baseUrl}?token=${freshToken}`

    try {
      const ws = new WebSocket(url)
      wsRef.current = ws

      ws.onopen = () => {
        logger.info('[AccountWS] Connected')
        setIsConnected(true)
        reconnectAttemptRef.current = 0
      }

      ws.onmessage = (event) => {
        try {
          const data: AccountUpdateEvent = JSON.parse(event.data)
          if (data.type === 'connected' || data.type === 'pong' || data.type === 'ping') return
          setLastEvent(data)
          onAccountEventRef.current?.(data)
        } catch (error) {
          logger.error('[AccountWS] Failed to parse message:', error)
        }
      }

      ws.onerror = (error) => {
        logger.error('[AccountWS] Error:', error)
      }

      ws.onclose = (event) => {
        logger.info(`[AccountWS] Disconnected (code: ${event.code})`)
        setIsConnected(false)
        wsRef.current = null

        if (reconnectAttemptRef.current >= MAX_RECONNECT_ATTEMPTS) return

        const delay = Math.min(
          RECONNECT_INTERVAL * Math.pow(2, reconnectAttemptRef.current),
          MAX_RECONNECT_DELAY,
        )
        reconnectTimeoutRef.current = setTimeout(() => {
          reconnectAttemptRef.current++
          connect()
        }, delay)
      }
    } catch (error) {
      logger.error('[AccountWS] Connection failed:', error)
      setIsConnected(false)
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    connect()
    return () => {
      if (reconnectTimeoutRef.current) clearTimeout(reconnectTimeoutRef.current)
      wsRef.current?.close(1000, 'Component unmount')
      wsRef.current = null
    }
  }, [connect])

  return { isConnected, lastEvent }
}
