'use client'

import { useEffect } from 'react'
import { useUIStore } from '@/stores/ui-store'
import { useTradingStore } from '@/stores/trading-store'
import { useThemeStore } from '@/stores/theme-store'
import { useUserSettingsStore } from '@/stores/user-settings-store'

/**
 * StoreHydration -- Rehydrates all Zustand persist stores after mount.
 *
 * With `skipHydration: true`, stores start with default values on both
 * server and client (preventing React hydration mismatch). This component
 * then loads persisted values from localStorage in a useEffect, which
 * only runs on the client after the initial render matches the server.
 */
export function StoreHydration() {
  useEffect(() => {
    useUIStore.persist.rehydrate()
    useTradingStore.persist.rehydrate()
    useThemeStore.persist.rehydrate()
    useUserSettingsStore.persist.rehydrate()
  }, [])

  return null
}
