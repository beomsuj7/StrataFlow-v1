'use client'

import { Suspense, useEffect, useCallback, useState } from 'react'
import Link from 'next/link'
import { usePathname, useRouter } from 'next/navigation'
import { useUIStore } from '@/stores/ui-store'
import { useAuthStore } from '@/stores/auth-store'
import { useThemeStore, Theme } from '@/stores/theme-store'
import { useTradingStore } from '@/stores/trading-store'
import { authApi } from '@/lib/api/auth'
import { cn } from '@/lib/utils'
import { Sidebar } from './sidebar'
import { Topbar } from './topbar'
import { ConnectionStatusBanner } from './ConnectionStatusBanner'
import { CommandPalette, useCommandPalette } from './command-palette'
import { GlobalNotificationBridge } from './GlobalNotificationBridge'
import { ErrorBoundary } from '@/components/errors/ErrorBoundary'
import { useI18n } from '@/lib/i18n'
import { NAV_CATEGORIES } from '@/constants'
import {
  LayoutDashboard,
  Briefcase,
  Brain,
  Zap,
  Menu as MenuIcon,
  X,
  Moon,
  Sun,
  LogOut,
  User,
  TrendingUp,
  Settings,
  Sparkles,
  PieChart,
  Bot,
  ShieldCheck,
  Globe,
  BookOpen,
  Cpu,
  FlaskConical,
  FileText,
  Target,
  Cog,
} from 'lucide-react'

// Drawer icon maps
const drawerIconMap: Record<string, React.ComponentType<{ className?: string }>> = {
  LayoutDashboard, TrendingUp, Bot, Settings, Sparkles, PieChart,
  Globe, BookOpen, Cpu, FlaskConical, FileText, Target, ShieldCheck, Brain,
}
const drawerCategoryIconMap: Record<string, React.ComponentType<{ className?: string }>> = {
  dashboard: LayoutDashboard, trading: Zap, research: Brain, algo: Bot, system: Cog,
}

// Routes that should NOT show sidebar/topbar (auth pages)
const AUTH_ROUTES = ['/login', '/register', '/forgot-password', '/reset-password', '/verify-email']

export function AppLayout({ children }: { children: React.ReactNode }) {
  const { sidebarCollapsed } = useUIStore()
  const { open, setOpen } = useCommandPalette()
  const { t } = useI18n()
  const pathname = usePathname()
  const router = useRouter()
  const { setUser, clearUser, setLoading, isAuthenticated, user } = useAuthStore()
  const { theme, setTheme } = useThemeStore()
  const { portfolio } = useTradingStore()
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  // Global keyboard shortcuts
  const THEME_CYCLE: Theme[] = ['dark', 'light', 'bloomberg']
  const handleToggleTheme = useCallback(() => {
    const idx = THEME_CYCLE.indexOf(theme)
    setTheme(THEME_CYCLE[(idx + 1) % THEME_CYCLE.length])
  }, [theme, setTheme])


  // Hydrate auth store on mount
  useEffect(() => {
    const isAuthPage = AUTH_ROUTES.some((route) => pathname?.startsWith(route))
    if (isAuthPage) {
      setLoading(false)
      return
    }

    let cancelled = false
    const hydrate = async () => {
      try {
        setLoading(true)
        const user = await authApi.getCurrentUser()
        if (!cancelled) setUser(user)
      } catch {
        // API unreachable -- fall back to JWT stored in localStorage
        if (!cancelled) {
          const token = typeof window !== 'undefined' ? localStorage.getItem('access_token') : null
          if (token) {
            try {
              const parts = token.split('.')
              if (parts.length === 3) {
                const payload = JSON.parse(atob(parts[1].replace(/-/g, '+').replace(/_/g, '/')))
                if (typeof payload.exp === 'number' && payload.exp * 1000 > Date.now()) {
                  const scopes: string[] = Array.isArray(payload.scopes) ? payload.scopes
                    : typeof payload.scope === 'string' ? payload.scope.split(' ') : []
                  setUser({
                    id: payload.user_id ?? 0,
                    username: payload.sub ?? 'user',
                    email: `${payload.sub ?? 'user'}@local`,
                    is_active: true,
                    scopes,
                    created_at: new Date().toISOString(),
                  } as import('@/types/api-types').UserResponse)
                  return
                }
              }
            } catch { /* malformed token */ }
          }
          clearUser()
        }
      }
    }

    if (!isAuthenticated) {
      hydrate()
    }

    return () => { cancelled = true }
  }, [pathname]) // eslint-disable-line react-hooks/exhaustive-deps

  // Close mobile menu on route change
  useEffect(() => {
    setMobileMenuOpen(false)
  }, [pathname])

  const isAuthPage = AUTH_ROUTES.some((route) => pathname?.startsWith(route))

  if (isAuthPage) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-background via-background to-primary/5 flex items-center justify-center">
        <div className="w-full max-w-md px-4">
          {children}
        </div>
      </div>
    )
  }

  return (
    <div data-testid="app-layout" className="min-h-screen bg-background">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:top-4 focus:left-4 focus:z-50 focus:px-4 focus:py-2 focus:bg-primary focus:text-primary-foreground focus:rounded focus:outline-none focus:ring-2 focus:ring-ring"
      >
        {t('common.skipToContent')}
      </a>
      
      <Sidebar />
      <GlobalNotificationBridge />
      <div
        className={cn(
          'transition-all duration-300',
          'pl-0',
          sidebarCollapsed ? 'md:pl-16' : 'md:pl-64'
        )}
      >
        <Topbar />
        <ConnectionStatusBanner />
        <main
          id="main-content"
          className={cn(
            'min-h-[calc(100dvh-var(--header-h-desktop))]',
            'px-2 pt-[var(--header-h-mobile)] pb-20',
            'sm:px-4 sm:pt-[var(--header-h-desktop)] sm:pb-6',
            'md:px-6 md:pt-20 md:pb-6',
            'lg:px-8',
            'max-w-[1920px] mx-auto',
          )}
        >
          <ErrorBoundary name="PageContent">
            <Suspense fallback={
              <div className="space-y-6 animate-pulse">
                <div className="h-8 w-48 rounded-md bg-muted" />
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  {[1, 2, 3].map(i => (
                    <div key={i} className="rounded-lg border bg-card p-6 h-32" />
                  ))}
                </div>
              </div>
            }>
              {children}
            </Suspense>
          </ErrorBoundary>
        </main>
      </div>

      {/* Mobile Bottom Navigation */}
      <MobileBottomNav pathname={pathname} onMenuOpen={() => setMobileMenuOpen(true)} />

      {/* Mobile Full-Screen Drawer Menu */}
      <MobileDrawerMenu
        open={mobileMenuOpen}
        onClose={() => setMobileMenuOpen(false)}
        user={user}
        portfolio={portfolio}
        theme={theme}
        onThemeToggle={handleToggleTheme}
        router={router}
      />

      <CommandPalette open={open} onOpenChange={setOpen} />
    </div>
  )
}

/** Mobile bottom tab bar - matches design spec */
const BOTTOM_NAV_ITEMS = [
  { href: '/dashboard', icon: LayoutDashboard, label: '홈' },
  { href: '/intelligence', icon: Brain, label: '리서치' },
  { href: '/terminal', icon: Zap, label: '주문' },
  { href: '/portfolio', icon: Briefcase, label: '자산' },
]

function MobileBottomNav({ pathname, onMenuOpen }: { pathname: string; onMenuOpen: () => void }) {
  return (
    <nav className="mobile-bottom-nav md:hidden" aria-label="모바일 네비게이션">
      {BOTTOM_NAV_ITEMS.map((item) => {
        const Icon = item.icon
        const isActive = item.href === '/dashboard'
          ? pathname === item.href
          : pathname.startsWith(item.href)
        return (
          <Link
            key={item.href}
            href={item.href}
            className={cn(isActive && 'active')}
          >
            <Icon />
            <span>{item.label}</span>
          </Link>
        )
      })}
      <button onClick={onMenuOpen} className="flex flex-col items-center justify-center">
        <MenuIcon />
        <span>전체</span>
      </button>
    </nav>
  )
}

/** Mobile Full-Screen Drawer Menu */
function MobileDrawerMenu({
  open,
  onClose,
  user,
  portfolio,
  theme,
  onThemeToggle,
  router,
}: {
  open: boolean
  onClose: () => void
  user: any
  portfolio: any
  theme: string
  onThemeToggle: () => void
  router: ReturnType<typeof useRouter>
}) {
  if (!open) return null

  const totalValue = portfolio?.totalValue ?? 0

  const handleLogout = () => {
    import('@/lib/api/auth').then(({ tokenStorage }) => {
      tokenStorage.clearTokens()
    })
    document.cookie = 'auth_session=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT'
    onClose()
    router.push('/login')
  }

  return (
    <div className="fixed inset-0 z-[60] md:hidden">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/50"
        onClick={onClose}
        onKeyDown={(e) => { if (e.key === 'Escape') onClose() }}
        role="button"
        tabIndex={0}
        aria-label="Close menu"
      />
      
      {/* Drawer - slides from right */}
      <div className="absolute inset-x-0 bottom-0 top-0 bg-background overflow-y-auto animate-in slide-in-from-right duration-300">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b sticky top-0 bg-background z-10">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-primary text-primary-foreground">
              <User className="h-5 w-5" />
            </div>
            <div>
              <p className="font-semibold text-sm">{user?.username ?? '사용자'} 님</p>
              <p className="text-xs text-muted-foreground">
                내 계좌: ₩{Math.round(totalValue).toLocaleString()}
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
          >
            <X className="h-5 w-5" />
            닫기
          </button>
        </div>

        {/* Menu Categories */}
        <div className="p-4 space-y-4">
          {NAV_CATEGORIES.filter((c) => c.key !== 'dashboard').map((category) => {
            const CatIcon = drawerCategoryIconMap[category.key] || LayoutDashboard
            return (
              <div key={category.key} className="space-y-2">
                <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground px-1">
                  <CatIcon className="h-3.5 w-3.5" />
                  {category.labelKey.split('.').pop()?.toUpperCase() || category.key.toUpperCase()}
                </p>
                <div className="grid grid-cols-2 gap-2">
                  {category.items.map((item) => {
                    const ItemIcon = drawerIconMap[item.icon] || LayoutDashboard
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        onClick={onClose}
                        className="flex items-center gap-2 rounded-lg border bg-card p-3 text-sm font-medium hover:bg-accent transition-colors"
                      >
                        <ItemIcon className="h-4 w-4 text-muted-foreground" />
                        <span>{item.title}</span>
                      </Link>
                    )
                  })}
                </div>
              </div>
            )
          })}
        </div>

        {/* Footer */}
        <div className="border-t p-4 mt-4 space-y-3 sticky bottom-0 bg-background">
          <div className="flex items-center justify-between">
            <button
              onClick={onThemeToggle}
              className="flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground"
            >
              {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              {theme === 'dark' ? '라이트모드' : '다크모드'} 설정
            </button>
            <button
              onClick={handleLogout}
              className="flex items-center gap-2 text-sm text-red-500 hover:text-red-400"
            >
              <LogOut className="h-4 w-4" />
              로그아웃
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
