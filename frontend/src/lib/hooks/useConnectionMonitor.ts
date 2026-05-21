/**
 * useConnectionMonitor
 *
 * Mount once (in root layout / providers). Periodically polls every
 * backend service and writes results into the centralized ConnectionStore.
 *
 * Intervals are tuned to avoid KIS API rate-limits:
 *   - Backend simple health  -> every 30 s  (lightweight)
 *   - Detailed health (DB, Redis, KIS, ES) -> every 60 s
 *   - Trading bot status     -> every 30 s
 *   - Crawler health         -> every 60 s
 *   - WebSocket status       -> driven by SocketProvider (event-based)
 */

'use client'

import { useEffect, useRef, useCallback } from 'react'
import { usePathname } from 'next/navigation'
import { useConnectionStore, type ConnectionStatus, type KisMode } from '@/stores/connection-store'
import { systemApi } from '@/lib/api/client'
import { botApi } from '@/lib/api/bot'
import { crawlerApi } from '@/lib/api/crawler'
import { useSocketStatus } from '@/lib/socket'

const AUTH_ROUTES = ['/login', '/register', '/forgot-password', '/reset-password', '/verify-email']

// -- Intervals (ms) --
const BACKEND_INTERVAL = 30_000    // 30s
const DETAILED_INTERVAL = 60_000   // 60s (includes KIS -> rate-limit safe)
const BOT_INTERVAL = 30_000        // 30s
const CRAWLER_INTERVAL = 60_000    // 60s

function elapsed(start: number): number {
  return Math.round(performance.now() - start)
}

export function useConnectionMonitor() {
  const set = useConnectionStore((s) => s.setServiceStatus)
  const setKisMode = useConnectionStore((s) => s.setKisMode)
  const { isConnected: wsConnected } = useSocketStatus()
  const pathname = usePathname()
  const isAuthPage = AUTH_ROUTES.some((route) => pathname?.startsWith(route))
  const mountedRef = useRef(true)

  // -- WebSocket (event-driven, from SocketProvider) --
  useEffect(() => {
    set('websocket', wsConnected ? 'connected' : 'disconnected')
  }, [wsConnected, set])

  // -- Backend simple health --
  const checkBackend = useCallback(async () => {
    if (!mountedRef.current) return
    const t0 = performance.now()
    try {
      const data = await systemApi.getHealth()
      if (!mountedRef.current) return
      const ok = data?.status === 'ok' || data?.status === 'healthy'
      set('backend', ok ? 'connected' : 'degraded', { latencyMs: elapsed(t0) })
      // Extract KIS mode from health response
      if (data?.kis_mode && ['local', 'paper', 'real'].includes(data.kis_mode)) {
        setKisMode(data.kis_mode as KisMode)
      }
    } catch {
      if (mountedRef.current) set('backend', 'disconnected', { latencyMs: elapsed(t0), message: 'API 연결 실패' })
    }
  }, [set, setKisMode])

  // -- Detailed health (DB, Redis, KIS, ES) -- single call --
  const checkDetailed = useCallback(async () => {
    if (!mountedRef.current) return
    const t0 = performance.now()
    try {
      const data = await systemApi.getDetailedHealth()
      if (!mountedRef.current) return
      const ms = elapsed(t0)

      const resolve = (s?: string): ConnectionStatus => {
        if (s === 'healthy') return 'connected'
        if (s === 'degraded') return 'degraded'
        return 'disconnected'
      }

      set('database', resolve(data?.services?.database), { latencyMs: ms })
      set('redis', resolve(data?.services?.redis), { latencyMs: ms })
      set('kisApi', resolve(data?.services?.kis_api), { latencyMs: ms })
      if (data?.services?.elasticsearch) {
        set('elasticsearch', resolve(data.services.elasticsearch), { latencyMs: ms })
      } else {
        set('elasticsearch', 'disconnected', { message: '미설정' })
      }
    } catch {
      if (!mountedRef.current) return
      set('database', 'disconnected', { message: '상태 확인 실패' })
      set('redis', 'disconnected', { message: '상태 확인 실패' })
      set('kisApi', 'disconnected', { message: '상태 확인 실패' })
      set('elasticsearch', 'disconnected', { message: '상태 확인 실패' })
    }
  }, [set])

  // -- Trading bot --
  const checkBot = useCallback(async () => {
    if (!mountedRef.current) return
    const t0 = performance.now()
    try {
      const data = await botApi.getHealth()
      if (!mountedRef.current) return
      const status = data?.status
      // idle = bot service is healthy but not actively trading (waiting for /control/start)
      const healthy = status === 'running' || status === 'initializing' || status === 'idle'
      set('tradingBot', healthy ? 'connected' : 'degraded', {
        latencyMs: elapsed(t0),
        message: status ?? null,
      })
    } catch {
      if (mountedRef.current) set('tradingBot', 'disconnected', { latencyMs: elapsed(t0), message: '봇 연결 실패' })
    }
  }, [set])

  // -- Crawler --
  const checkCrawler = useCallback(async () => {
    if (!mountedRef.current) return
    const t0 = performance.now()
    try {
      const data = await crawlerApi.getHealth()
      if (!mountedRef.current) return
      const ok = data?.status === 'ok' || data?.status === 'healthy'
      set('crawler', ok ? 'connected' : 'disconnected', { latencyMs: elapsed(t0) })
    } catch {
      if (mountedRef.current) set('crawler', 'disconnected', { latencyMs: elapsed(t0), message: '크롤러 연결 실패' })
    }
  }, [set])

  // -- Start polling loops (skip on auth pages to avoid 401 -> redirect loop) --
  useEffect(() => {
    mountedRef.current = true

    if (isAuthPage) {
      return () => { mountedRef.current = false }
    }

    // Run all immediately on mount
    checkBackend()
    checkDetailed()
    checkBot()
    checkCrawler()

    const timers = [
      setInterval(checkBackend, BACKEND_INTERVAL),
      setInterval(checkDetailed, DETAILED_INTERVAL),
      setInterval(checkBot, BOT_INTERVAL),
      setInterval(checkCrawler, CRAWLER_INTERVAL),
    ]

    return () => {
      mountedRef.current = false
      timers.forEach(clearInterval)
    }
  }, [checkBackend, checkDetailed, checkBot, checkCrawler, isAuthPage])
}
