/**
 * WebSocket Context Provider
 * 
 * Provides global WebSocket connection for real-time market data
 */

'use client'

import React, { createContext, useContext, useCallback, useEffect, useRef, useState } from 'react'
import { logger } from '@/lib/logger'
import { WS_BASE_URL, getWsFallbackUrl } from '@/lib/api/config'

interface SocketContextValue {
  socket: WebSocket | null
  isConnected: boolean
  subscribe: (symbol: string) => void
  unsubscribe: (symbol: string) => void
  addMessageListener: (listener: (data: any) => void) => () => void
}

const SocketContext = createContext<SocketContextValue | undefined>(undefined)

export function SocketProvider({ 
  children, 
  url 
}: { 
  children: React.ReactNode
  url?: string
}) {
  // In the browser, prefer fallback URL (derived from hostname) to avoid localhost issues on LAN
  const wsUrl = (typeof window !== 'undefined' ? getWsFallbackUrl() : null) || url || WS_BASE_URL
  const socketRef = useRef<WebSocket | null>(null)
  const [isConnected, setIsConnected] = useState(false)
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null)
  const reconnectAttemptsRef = useRef(0)
  const isMountedRef = useRef(true)
  const listenersRef = useRef<Set<(data: any) => void>>(new Set())
  const subscribedSymbolsRef = useRef<Set<string>>(new Set())
  const usingFallbackRef = useRef(false)

  // Number of failed attempts on the primary URL before switching to fallback
  const FALLBACK_THRESHOLD = 3
  const MAX_RECONNECT_ATTEMPTS = 10

  const getActiveUrl = useCallback(() => {
    if (usingFallbackRef.current) {
      return getWsFallbackUrl() || wsUrl
    }
    return wsUrl
  }, [wsUrl])

  const connect = useCallback(() => {
    if (socketRef.current?.readyState === WebSocket.OPEN) {
      return
    }

    const activeUrl = getActiveUrl()

    try {
      const ws = new WebSocket(activeUrl)
      socketRef.current = ws

      ws.onopen = () => {
        if (usingFallbackRef.current) {
          logger.info('[SocketProvider] Connected to WebSocket via fallback URL:', activeUrl)
        } else {
          logger.info('[SocketProvider] Connected to WebSocket:', activeUrl)
        }
        setIsConnected(true)
        reconnectAttemptsRef.current = 0
        
        // Re-subscribe to all previously subscribed symbols after reconnect
        if (subscribedSymbolsRef.current.size > 0) {
          const symbols = Array.from(subscribedSymbolsRef.current)
          ws.send(JSON.stringify({ type: 'subscribe', symbols }))
        }
      }

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          listenersRef.current.forEach((listener) => listener(data))
        } catch (err) {
          logger.warn('[SocketProvider] Failed to parse WS message:', err)
        }
      }

      ws.onclose = () => {
        logger.info('[SocketProvider] WebSocket closed')
        setIsConnected(false)
        
        // Guard against reconnection after unmount
        if (!isMountedRef.current) return

        reconnectAttemptsRef.current++

        // After FALLBACK_THRESHOLD failures on primary, switch to fallback
        if (!usingFallbackRef.current && reconnectAttemptsRef.current >= FALLBACK_THRESHOLD) {
          const fallback = getWsFallbackUrl()
          if (fallback && fallback !== wsUrl) {
            logger.info(`[SocketProvider] Primary URL unreachable after ${FALLBACK_THRESHOLD} attempts, switching to fallback: ${fallback}`)
            usingFallbackRef.current = true
            reconnectAttemptsRef.current = 0
          }
        }

        if (reconnectAttemptsRef.current >= MAX_RECONNECT_ATTEMPTS) {
          logger.warn('[SocketProvider] Max reconnect attempts reached, giving up')
          return
        }

        const delay = Math.min(1000 * Math.pow(2, reconnectAttemptsRef.current), 30000)
        reconnectTimeoutRef.current = setTimeout(() => {
          connect()
        }, delay)
      }

      ws.onerror = (error) => {
        logger.error('[SocketProvider] WebSocket error:', error)
      }
    } catch (error) {
      logger.error('[SocketProvider] Failed to create WebSocket:', error)
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wsUrl, getActiveUrl])

  useEffect(() => {
    isMountedRef.current = true
    connect()

    return () => {
      isMountedRef.current = false
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current)
      }
      if (socketRef.current) {
        socketRef.current.close()
      }
    }
  }, [connect])

  const subscribe = useCallback((symbol: string) => {
    subscribedSymbolsRef.current.add(symbol)
    const ws = socketRef.current
    if (ws?.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({
        type: 'subscribe',
        symbols: [symbol]
      }))
    } else if (ws?.readyState === WebSocket.CONNECTING) {
      // WS is still connecting; onopen will re-subscribe from subscribedSymbolsRef
      logger.info('[SocketProvider] WS connecting, will subscribe on open:', symbol)
    }
  }, [])

  const unsubscribe = useCallback((symbol: string) => {
    subscribedSymbolsRef.current.delete(symbol)
    if (socketRef.current?.readyState === WebSocket.OPEN) {
      socketRef.current.send(JSON.stringify({
        type: 'unsubscribe',
        symbols: [symbol]
      }))
    }
  }, [])

  const addMessageListener = useCallback((listener: (data: any) => void) => {
    listenersRef.current.add(listener)
    return () => {
      listenersRef.current.delete(listener)
    }
  }, [])

  const contextValue = React.useMemo<SocketContextValue>(() => ({
    socket: socketRef.current,
    isConnected,
    subscribe,
    unsubscribe,
    addMessageListener
  }), [isConnected, subscribe, unsubscribe, addMessageListener])

  return (
    <SocketContext.Provider value={contextValue}>
      {children}
    </SocketContext.Provider>
  )
}

export function useSocket() {
  const context = useContext(SocketContext)
  if (!context) {
    throw new Error('useSocket must be used within SocketProvider')
  }
  return context
}

export function useSocketStatus() {
  const { isConnected } = useSocket()
  return { isConnected, status: isConnected ? 'connected' : 'disconnected' }
}
