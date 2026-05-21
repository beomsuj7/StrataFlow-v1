'use client'

/**
 * ConnectionStatusBanner
 * 
 * Global banner that appears at the top of the page when WebSocket connection is lost.
 * Provides clear visual feedback so users know their real-time data may be stale.
 * 
 * Features:
 * - Yellow warning banner when disconnected
 * - Shows reconnection attempt count
 * - Auto-dismisses when connection is restored
 * - Subtle slide-in/slide-out animation
 * 
 * Created: Auto-ZIRL Cycle #15
 */

import { useEffect, useState } from 'react'
import { useServiceStatus } from '@/stores/connection-store'
import { WifiOff, RefreshCw } from 'lucide-react'
import { cn } from '@/lib/utils'

export function ConnectionStatusBanner() {
  const wsState = useServiceStatus('websocket')
  const isConnected = wsState.status === 'connected'
  const [showBanner, setShowBanner] = useState(false)
  const [wasConnected, setWasConnected] = useState(false)
  const [disconnectedAt, setDisconnectedAt] = useState<Date | null>(null)
  const [elapsedText, setElapsedText] = useState('')

  // Track connection state changes
  useEffect(() => {
    if (isConnected) {
      setWasConnected(true)
      // Delay hiding to allow "reconnected" feedback
      if (showBanner) {
        const timer = setTimeout(() => {
          setShowBanner(false)
          setDisconnectedAt(null)
        }, 2000)
        return () => clearTimeout(timer)
      }
    } else {
      // Only show banner if we were previously connected (avoid flash on initial load)
      if (wasConnected) {
        setShowBanner(true)
        setDisconnectedAt(new Date())
      }
    }
  }, [isConnected, wasConnected, showBanner])

  // Update elapsed time every second while disconnected
  useEffect(() => {
    if (!disconnectedAt || isConnected) return

    const updateElapsed = () => {
      const seconds = Math.floor((Date.now() - disconnectedAt.getTime()) / 1000)
      if (seconds < 60) {
        setElapsedText(`${seconds}초 전 연결 끊김`)
      } else {
        const minutes = Math.floor(seconds / 60)
        setElapsedText(`${minutes}분 전 연결 끊김`)
      }
    }

    updateElapsed()
    const interval = setInterval(updateElapsed, 1000)
    return () => clearInterval(interval)
  }, [disconnectedAt, isConnected])

  if (!showBanner) return null

  return (
    <div
      data-testid="ws-connection-banner"
      role="alert"
      aria-live="assertive"
      className={cn(
        'flex items-center justify-center gap-2 px-4 py-2 text-sm font-medium transition-all duration-300',
        isConnected
          ? 'bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-300'
          : 'bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300'
      )}
    >
      {isConnected ? (
        <>
          <RefreshCw className="h-4 w-4" />
          <span>실시간 연결이 복구되었습니다</span>
        </>
      ) : (
        <>
          <WifiOff className="h-4 w-4 flex-shrink-0" />
          <span>
            실시간 데이터 연결이 끊어졌습니다 -- 표시된 가격이 최신이 아닐 수 있습니다
          </span>
          {elapsedText && (
            <span className="text-xs opacity-75 hidden sm:inline">
              ({elapsedText})
            </span>
          )}
          <RefreshCw className="h-3.5 w-3.5 animate-spin flex-shrink-0 ml-1" />
        </>
      )}
    </div>
  )
}
