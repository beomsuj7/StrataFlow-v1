'use client'

import { usePathname, useRouter } from 'next/navigation'
import Link from 'next/link'
import { useTheme } from 'next-themes'
import { useUIStore } from '@/stores/ui-store'
import { useTradingStore } from '@/stores/trading-store'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  Bell,
  Moon,
  Sun,
  User,
  LogOut,
  Settings as SettingsIcon,
  ChevronDown,
  Menu,
  Search,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { useI18n, type Locale } from '@/lib/i18n'
import { useCommandPalette } from './command-palette'
import { TradingModeToggle } from '@/components/trading/TradingModeToggle'

export function Topbar() {
  const pathname = usePathname()
  const router = useRouter()
  const { theme, setTheme } = useTheme()
  const { notifications, unreadCount, markNotificationRead, clearNotifications, sidebarCollapsed, setSidebarOpen } = useUIStore()
  const { portfolio } = useTradingStore()
  const { t, locale, setLocale } = useI18n()
  const { setOpen: setCommandOpen } = useCommandPalette()

  // Get page title from pathname
  const getPageTitle = () => {
    const segments = pathname.split('/').filter(Boolean)
    if (segments.length === 0) return t('pages.dashboard')
    
    const key = segments[0]
    const translated = t(`pages.${key}` as any)
    // If translation returns the key itself (not found), use capitalized segment name
    if (translated === `pages.${key}`) {
      return key.charAt(0).toUpperCase() + key.slice(1).replace(/-/g, ' ')
    }
    return translated
  }

  // Get breadcrumbs with i18n
  const getBreadcrumbs = () => {
    const segments = pathname.split('/').filter(Boolean)
    return segments.map((segment, index) => {
      const pageKey = segment as keyof typeof import('@/lib/i18n/locales/ko').default['pages']
      const label = t(`pages.${pageKey}` as any)
      return {
        label: label !== `pages.${pageKey}` ? label : segment.charAt(0).toUpperCase() + segment.slice(1).replace(/-/g, ' '),
        href: '/' + segments.slice(0, index + 1).join('/'),
      }
    })
  }

  const breadcrumbs = getBreadcrumbs()

  return (
    <header
      data-testid="topbar"
      aria-label={t('topbar.label')}
      className={cn(
        'fixed top-0 z-30 flex h-14 sm:h-16 items-center justify-between border-b bg-background/95 backdrop-blur-sm px-2 sm:px-4 md:px-6 transition-all',
        // Mobile: full width (left-0), Desktop: offset by sidebar width
        'left-0',
        sidebarCollapsed ? 'md:left-16' : 'md:left-64',
        'right-0'
      )}
    >
      {/* Left: Hamburger + Page Title + Breadcrumbs */}
      <div className="flex items-center gap-2 min-w-0 flex-1">
        {/* Mobile hamburger menu */}
        <Button
          variant="ghost"
          size="icon"
          className="md:hidden shrink-0 h-11 w-11"
          onClick={() => setSidebarOpen(true)}
          aria-label={t('topbar.openMenu')}
        >
          <Menu className="h-5 w-5" />
        </Button>
        <h1 className="text-base sm:text-xl md:text-2xl font-bold truncate">{getPageTitle()}</h1>
        {/* Breadcrumbs: hidden on mobile */}
        {breadcrumbs.length > 1 && (
          <div className="hidden sm:flex items-center space-x-1 text-sm text-muted-foreground">
            {breadcrumbs.map((crumb, index) => (
              <div key={crumb.href} className="flex items-center">
                {index > 0 && <span className="mx-1 text-muted-foreground/50">/</span>}
                <span className={index === breadcrumbs.length - 1 ? 'text-foreground font-medium' : ''}>
                  {crumb.label}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Right: Actions */}
      <div className="flex items-center gap-1 sm:gap-2 md:gap-3 shrink-0">
        {/* Trading Mode (global) */}
        <div className="hidden sm:block">
          <TradingModeToggle />
        </div>

        {/* Portfolio Summary - Desktop: full, Mobile: compact PnL pill */}
        {portfolio && (
          <>
            {/* Mobile: compact PnL badge */}
            <div className="flex md:hidden items-center">
              <span
                className={cn(
                  'text-xs font-bold tabular-nums px-2 py-0.5 rounded-full',
                  portfolio.todayPnL >= 0
                    ? 'text-green-700 bg-green-500/10 dark:text-green-400 dark:bg-green-500/15'
                    : 'text-red-700 bg-red-500/10 dark:text-red-400 dark:bg-red-500/15'
                )}
              >
                {portfolio.todayPnL >= 0 ? '+' : ''}
                {Number(portfolio.todayPnLPercent).toFixed(2)}%
              </span>
            </div>
            {/* Desktop: full portfolio summary */}
            <div className="hidden md:flex items-center space-x-4 border-l pl-4">
              <div className="text-right">
                <p className="text-xs text-muted-foreground">{t('topbar.totalAssets')}</p>
                <p className="text-sm font-bold tabular-nums">
                  ₩{Math.round(portfolio.totalValue).toLocaleString()}
                </p>
              </div>
              <div className="text-right">
                <p className="text-xs text-muted-foreground">{t('topbar.todayPnl')}</p>
                <p
                  className={cn(
                    'text-sm font-bold tabular-nums',
                    portfolio.todayPnL >= 0 ? 'text-green-500 dark:text-green-400' : 'text-red-500 dark:text-red-400'
                  )}
                >
                  {portfolio.todayPnL >= 0 ? '+' : ''}
                  ₩{Math.round(portfolio.todayPnL).toLocaleString()} (
                  {portfolio.todayPnLPercent >= 0 ? '+' : ''}
                  {Number(portfolio.todayPnLPercent).toFixed(2)}%)
                </p>
              </div>
            </div>
          </>
        )}

        {/* Command Palette Trigger */}
        <Button
          variant="outline"
          className="hidden sm:flex items-center gap-2 h-9 px-3 text-sm text-muted-foreground hover:text-foreground"
          onClick={() => setCommandOpen(true)}
        >
          <Search className="h-4 w-4" />
          <span className="hidden lg:inline text-xs">{t('common.search')}</span>
          <kbd className="hidden lg:inline-flex h-5 items-center gap-0.5 rounded border bg-muted px-1.5 font-mono text-[10px] font-medium text-muted-foreground">
            Ctrl+K
          </kbd>
        </Button>

        {/* Theme Toggle */}
        <Button
          variant="ghost"
          size="icon"
          className="h-11 w-11 sm:h-9 sm:w-9"
          onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
        >
          <Sun className="h-5 w-5 rotate-0 scale-100 transition-all dark:-rotate-90 dark:scale-0" />
          <Moon className="absolute h-5 w-5 rotate-90 scale-0 transition-all dark:rotate-0 dark:scale-100" />
          <span className="sr-only">{t('topbar.themeToggle')}</span>
        </Button>

        {/* Notifications */}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" className="relative h-11 w-11 sm:h-9 sm:w-9" aria-label={t('topbar.openNotifications')}>
              <Bell className="h-5 w-5" />
              {unreadCount > 0 && (
                <Badge
                  variant="destructive"
                  className="absolute -right-1 -top-1 h-5 w-5 rounded-full p-0 text-xs"
                >
                  {unreadCount}
                </Badge>
              )}
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-80">
            <DropdownMenuLabel className="flex items-center justify-between">
              {t('topbar.notifications')}
              {notifications.length > 0 && (
                <button
                  onClick={(e) => { e.stopPropagation(); clearNotifications() }}
                  className="text-xs text-muted-foreground hover:text-foreground font-normal"
                >
                  전체 삭제
                </button>
              )}
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            {notifications.length === 0 ? (
              <div className="p-4 text-center text-sm text-muted-foreground">
                {t('topbar.noNotifications')}
              </div>
            ) : (
              <div className="max-h-96 overflow-y-auto">
                {notifications.slice(0, 5).map((notification) => (
                  <DropdownMenuItem
                    key={notification.id}
                    className="cursor-pointer p-4"
                    onClick={() => markNotificationRead(notification.id)}
                  >
                    <div className="flex flex-col space-y-1">
                      <div className="flex items-center justify-between">
                        <p className="text-sm font-medium">{notification.title}</p>
                        {!notification.read && (
                          <div className="h-2 w-2 rounded-full bg-primary" />
                        )}
                      </div>
                      <p className="text-xs text-muted-foreground">
                        {notification.message}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {new Date(notification.timestamp).toLocaleTimeString()}
                      </p>
                    </div>
                  </DropdownMenuItem>
                ))}
              </div>
            )}
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link href="/settings?tab=notification-center" className="w-full text-center text-sm font-medium">
                {t('topbar.viewAll')}
              </Link>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>

        {/* User Menu */}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" className="flex items-center gap-1.5 h-11 sm:h-9 px-2" aria-label={t('topbar.userMenu')}>
              <div className="flex h-7 w-7 items-center justify-center rounded-full bg-primary text-primary-foreground">
                <User className="h-3.5 w-3.5" />
              </div>
              <span className="hidden md:inline-block text-sm">{t('topbar.admin')}</span>
              <ChevronDown className="h-3.5 w-3.5" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            <DropdownMenuLabel>{t('topbar.myAccount')}</DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={() => router.push('/portfolio?tab=holdings')}>
              <User className="mr-2 h-4 w-4" />
              <span>{t('topbar.profile')}</span>
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => router.push('/settings')}>
              <SettingsIcon className="mr-2 h-4 w-4" />
              <span>{t('nav.settings')}</span>
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            {/* Language Toggle */}
            <DropdownMenuItem onClick={() => setLocale(locale === 'ko' ? 'en' : 'ko')}>
              <span className="mr-2 text-base">{locale === 'ko' ? '🇺🇸' : '🇰🇷'}</span>
              <span>{locale === 'ko' ? 'English' : '한국어'}</span>
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem className="text-red-600 dark:text-red-400" onClick={() => {
              // Clear all auth tokens
              import('@/lib/api/auth').then(({ tokenStorage }) => {
                tokenStorage.clearTokens()
              })
              // Clear auth_session cookie
              document.cookie = 'auth_session=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT'
              // Redirect to login
              router.push('/login')
            }}>
              <LogOut className="mr-2 h-4 w-4" />
              <span>{t('topbar.logout')}</span>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  )
}
