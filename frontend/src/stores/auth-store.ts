import { create } from 'zustand'
import { devtools } from 'zustand/middleware'
import { immer } from 'zustand/middleware/immer'
import type { UserResponse } from '@/types/api-types'

// =====================================
// Backend scope constants (mirrors backend Scopes enum)
// =====================================

export const SCOPES = {
  READ: 'read',
  TRADE: 'trade',
  ADMIN: 'admin',
} as const

export type Scope = (typeof SCOPES)[keyof typeof SCOPES]

// =====================================
// Auth Store Interface
// =====================================

interface AuthState {
  user: UserResponse | null
  scopes: string[]
  isAuthenticated: boolean
  isLoading: boolean
  error: string | null

  // Actions
  setUser: (user: UserResponse) => void
  clearUser: () => void
  setLoading: (loading: boolean) => void
  setError: (error: string | null) => void

  // Scope helpers
  hasScope: (scope: string) => boolean
  hasAnyScope: (scopes: string[]) => boolean
  hasAllScopes: (scopes: string[]) => boolean

  // Computed getters
  isAdmin: () => boolean
  isTrader: () => boolean
  isViewer: () => boolean
  getRoleName: () => string
}

// =====================================
// Auth Store
// =====================================

export const useAuthStore = create<AuthState>()(
  devtools(
    immer((set, get) => ({
      user: null,
      scopes: [],
      isAuthenticated: false,
      isLoading: true,
      error: null,

      setUser: (user) =>
        set((state) => {
          state.user = user
          state.scopes = user.scopes || []
          state.isAuthenticated = true
          state.isLoading = false
          state.error = null
        }),

      clearUser: () =>
        set((state) => {
          state.user = null
          state.scopes = []
          state.isAuthenticated = false
          state.isLoading = false
          state.error = null
        }),

      setLoading: (loading) =>
        set((state) => {
          state.isLoading = loading
        }),

      setError: (error) =>
        set((state) => {
          state.error = error
          state.isLoading = false
        }),

      // Admin scope has implicit all-access
      hasScope: (scope) => {
        const { scopes } = get()
        return scopes.includes(SCOPES.ADMIN) || scopes.includes(scope)
      },

      hasAnyScope: (requiredScopes) => {
        const { scopes } = get()
        if (scopes.includes(SCOPES.ADMIN)) return true
        return requiredScopes.some((s) => scopes.includes(s))
      },

      hasAllScopes: (requiredScopes) => {
        const { scopes } = get()
        if (scopes.includes(SCOPES.ADMIN)) return true
        return requiredScopes.every((s) => scopes.includes(s))
      },

      isAdmin: () => get().scopes.includes(SCOPES.ADMIN),
      isTrader: () => {
        const { scopes } = get()
        return scopes.includes(SCOPES.TRADE) || scopes.includes(SCOPES.ADMIN)
      },
      isViewer: () => {
        const { scopes } = get()
        return (
          scopes.includes(SCOPES.READ) &&
          !scopes.includes(SCOPES.TRADE) &&
          !scopes.includes(SCOPES.ADMIN)
        )
      },
      getRoleName: () => {
        const { scopes } = get()
        if (scopes.includes(SCOPES.ADMIN)) return '관리자'
        if (scopes.includes(SCOPES.TRADE)) return '트레이더'
        return '뷰어'
      },
    })),
    { name: 'auth-store' }
  )
)
