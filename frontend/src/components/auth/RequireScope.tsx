'use client'

import { useAuthStore } from '@/stores/auth-store'
import { ShieldX } from 'lucide-react'
import { Button } from '@/components/ui/button'
import Link from 'next/link'

interface RequireScopeProps {
  /** Required scope -- user must have this scope (or "admin" for implicit all-access) */
  scope: string
  /** Alternative: require any of these scopes */
  anyOf?: string[]
  /** Content to render when user has required scope */
  children: React.ReactNode
  /** Custom fallback (default: access denied card) */
  fallback?: React.ReactNode
  /** If true, render nothing instead of fallback (useful for hiding UI elements) */
  silent?: boolean
}

/**
 * Declarative scope guard component.
 * Wraps content that should only be visible to users with specific scopes.
 *
 * Usage:
 *   <RequireScope scope="trade">...trade-only content...</RequireScope>
 *   <RequireScope scope="admin">...admin-only content...</RequireScope>
 *   <RequireScope anyOf={["trade", "admin"]}>...trader or admin...</RequireScope>
 *   <RequireScope scope="admin" silent>...hidden if not admin...</RequireScope>
 */
export function RequireScope({ scope, anyOf, children, fallback, silent = false }: Readonly<RequireScopeProps>) {
  const { hasScope, hasAnyScope, isLoading } = useAuthStore()

  // Still loading auth state -- show nothing
  if (isLoading) return null

  const hasAccess = anyOf
    ? hasAnyScope(anyOf)
    : hasScope(scope)

  if (hasAccess) {
    return <>{children}</>
  }

  // No access
  if (silent) return null

  if (fallback) return <>{fallback}</>

  // Default: access denied card
  return <AccessDeniedCard />
}

function AccessDeniedCard() {
  return (
    <div className="flex flex-col items-center justify-center min-h-[50vh] space-y-4 text-center">
      <div className="flex h-16 w-16 items-center justify-center rounded-full bg-destructive/10">
        <ShieldX className="h-8 w-8 text-destructive" />
      </div>
      <div className="space-y-2">
        <h2 className="text-xl font-semibold">접근 권한 없음</h2>
        <p className="text-sm text-muted-foreground max-w-md">
          이 페이지에 접근하려면 추가 권한이 필요합니다.
          관리자에게 권한 요청을 하세요.
        </p>
      </div>
      <Link href="/dashboard">
        <Button variant="outline">대시보드로 이동</Button>
      </Link>
    </div>
  )
}

/**
 * Hook version for programmatic scope checking in components
 */
export function useScopeCheck(scope: string): { hasAccess: boolean; isLoading: boolean } {
  const { hasScope, isLoading } = useAuthStore()
  return { hasAccess: hasScope(scope), isLoading }
}
