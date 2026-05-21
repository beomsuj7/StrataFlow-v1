'use client'

import { useSystemAlertsWebSocket } from '@/lib/hooks/useWebSocket'
import { useUIStore } from '@/stores/ui-store'
import { useCallback } from 'react'

/**
 * GlobalNotificationBridge
 * Bridges real-time WebSocket system alerts into the Zustand notification store,
 * making the topbar Bell icon show persistent notification history.
 * Mount once in AppLayout -- renders nothing.
 */
export function GlobalNotificationBridge() {
  const addNotification = useUIStore((s) => s.addNotification)

  const handleAlert = useCallback(
    (event: { type: string; severity?: string; title?: string; source?: string; message?: string; notification?: { type: string; message: string; level: string } }) => {
      if (event.type === 'connected' || event.type === 'pong' || event.type === 'ping') return

      const severityMap: Record<string, 'error' | 'warning' | 'info' | 'success'> = {
        CRITICAL: 'error',
        ERROR: 'error',
        WARNING: 'warning',
        INFO: 'info',
      }

      // Handle system_notification type from WebSocketBroadcaster
      if (event.type === 'system_notification' && event.notification) {
        const levelMap: Record<string, 'error' | 'warning' | 'info' | 'success'> = {
          error: 'error',
          warning: 'warning',
          info: 'info',
        }
        addNotification({
          type: levelMap[event.notification.level] ?? 'info',
          title: event.notification.type || '시스템 알림',
          message: event.notification.message || '',
        })
        return
      }

      addNotification({
        type: severityMap[event.severity ?? ''] ?? 'info',
        title: event.title || event.source || (event.type === 'signal_generated' ? '매매 신호' : '시스템 알림'),
        message: event.message || '',
      })
    },
    [addNotification]
  )

  useSystemAlertsWebSocket({ showToasts: false, onAlertEvent: handleAlert })

  return null
}
