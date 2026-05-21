/**
 * Centralized Connection Status Store
 *
 * Single source of truth for all service connection statuses.
 * Periodically checks each service and stores the result so every
 * component in the app reads from one place -- no duplicate polling.
 */

import { create } from 'zustand'
import { devtools } from 'zustand/middleware'
import { immer } from 'zustand/middleware/immer'

// -- Types --

export type ConnectionStatus = 'connected' | 'disconnected' | 'checking' | 'degraded'

export interface ServiceState {
  status: ConnectionStatus
  lastChecked: number | null   // Date.now()
  latencyMs: number | null
  message: string | null
}

export type ServiceName =
  | 'backend'
  | 'database'
  | 'redis'
  | 'elasticsearch'
  | 'kisApi'
  | 'websocket'
  | 'tradingBot'
  | 'crawler'

const DEFAULT_SERVICE: ServiceState = {
  status: 'checking',
  lastChecked: null,
  latencyMs: null,
  message: null,
}

export type KisMode = 'local' | 'paper' | 'real' | 'unknown'

export interface ConnectionStoreState {
  services: Record<ServiceName, ServiceState>
  kisMode: KisMode

  // Derived: overall status
  overallStatus: () => ConnectionStatus

  // Actions
  setServiceStatus: (
    name: ServiceName,
    status: ConnectionStatus,
    opts?: { latencyMs?: number; message?: string },
  ) => void
  setChecking: (name: ServiceName) => void
  setKisMode: (mode: KisMode) => void
  reset: () => void
}

const SERVICE_NAMES: ServiceName[] = [
  'backend', 'database', 'redis', 'elasticsearch',
  'kisApi', 'websocket', 'tradingBot', 'crawler',
]

function makeInitial(): Record<ServiceName, ServiceState> {
  const m = {} as Record<ServiceName, ServiceState>
  for (const n of SERVICE_NAMES) m[n] = { ...DEFAULT_SERVICE }
  return m
}

export const useConnectionStore = create<ConnectionStoreState>()(
  devtools(
    immer((set, get) => ({
      services: makeInitial(),
      kisMode: 'unknown' as KisMode,

      overallStatus: () => {
        const s = get().services
        const all = SERVICE_NAMES.map((n) => s[n].status)
        if (all.every((v) => v === 'connected')) return 'connected'
        if (all.some((v) => v === 'disconnected')) return 'disconnected'
        if (all.some((v) => v === 'degraded')) return 'degraded'
        return 'checking'
      },

      setServiceStatus: (name, status, opts) =>
        set((state) => {
          state.services[name] = {
            status,
            lastChecked: Date.now(),
            latencyMs: opts?.latencyMs ?? null,
            message: opts?.message ?? null,
          }
        }),

      setChecking: (name) =>
        set((state) => {
          state.services[name].status = 'checking'
        }),

      setKisMode: (mode) =>
        set((state) => {
          state.kisMode = mode
        }),

      reset: () =>
        set((state) => {
          state.services = makeInitial()
          state.kisMode = 'unknown'
        }),
    })),
    { name: 'ConnectionStore' },
  ),
)

// -- Selector hooks --

export function useServiceStatus(name: ServiceName) {
  return useConnectionStore((s) => s.services[name])
}

export function useAllServices() {
  return useConnectionStore((s) => s.services)
}

export function useKisMode() {
  return useConnectionStore((s) => s.kisMode)
}
