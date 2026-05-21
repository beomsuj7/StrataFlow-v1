'use client'

/**
 * PreferencesSyncBridge
 *
 * Syncs backend user preferences (e.g. kisAccountNumber) into the local
 * Zustand user-settings-store so that all components reading the store
 * get the correct value without each one fetching preferences separately.
 *
 * Mounted once in Providers.
 */

import { useEffect } from 'react'
import { useUserPreferences } from '@/lib/hooks/use-queries'
import { useUserSettingsStore } from '@/stores/user-settings-store'
import { useAuthStore } from '@/stores/auth-store'

export function PreferencesSyncBridge() {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated)
  const { data: prefs } = useUserPreferences({ enabled: isAuthenticated })

  useEffect(() => {
    if (!prefs) return

    const kisAccountNumber = (prefs as Record<string, unknown>).kisAccountNumber as string | undefined
    const currentAccountNumber = useUserSettingsStore.getState().accountNumber

    // Only update if backend has a value and it differs from the current store value
    if (kisAccountNumber && kisAccountNumber !== currentAccountNumber) {
      useUserSettingsStore.getState().updateSettings({ accountNumber: kisAccountNumber })
    }
  }, [prefs])

  return null
}
