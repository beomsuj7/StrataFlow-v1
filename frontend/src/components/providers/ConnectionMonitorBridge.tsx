'use client'

import { useConnectionMonitor } from '@/lib/hooks/useConnectionMonitor'

/**
 * Invisible component that runs the centralized connection monitor.
 * Must be mounted inside SocketProvider.
 */
export function ConnectionMonitorBridge() {
  useConnectionMonitor()
  return null
}
