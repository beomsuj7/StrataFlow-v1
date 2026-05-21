'use client'

import { useState, useEffect, useCallback, useMemo } from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { cn } from '@/lib/utils'
import { useUIStore } from '@/stores/ui-store'
import { useAuthStore } from '@/stores/auth-store'
import { useServiceStatus } from '@/stores/connection-store'
import { NAV_CATEGORIES, type NavItem } from '@/constants'
import {
  LayoutDashboard,
  TrendingUp,
  Settings,
  PanelLeftClose,
  PanelLeft,
  Wifi,
  WifiOff,
  Clock,
  Sparkles,
  PieChart,
  Bot,
  Shield,
  ShieldCheck,
  Eye,
  FlaskConical,
  FileText,
  Target,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip'
import { useI18n } from '@/lib/i18n'

const categoryIconMap: Record<string, React.ComponentType<{ className?: string }>> = {
  dashboard: LayoutDashboard,
  trading: TrendingUp,
  research: Sparkles,
  algo: FlaskConical,
  system: Settings,
}

const iconMap: Record<string, React.ComponentType<{ className?: string }>> = {
  LayoutDashboard,
  TrendingUp,
  Bot,
  Settings,
  Sparkles,
  PieChart,
  FlaskConical,
  FileText,
  Target,
}

const roleIconMap = {
  '관리자': ShieldCheck,
  '트레이더': Shield,
  '뷰어': Eye,
}

const roleBadgeColor = {
  '관리자': 'bg-red-500/15 text-red-600 border-red-500/30',
  '트레이더': 'bg-blue-500/15 text-blue-600 border-blue-500/30',
  '뷰어': 'bg-gray-500/15 text-gray-600 border-gray-500/30',
}

export function Sidebar() {
  const pathname = usePathname()
  const { sidebarCollapsed, toggleSidebar, sidebarOpen, setSidebarOpen } = useUIStore()
  const { hasAnyScope, getRoleName, user, isAuthenticated } = useAuthStore()
  const wsStatus = useServiceStatus('websocket')
  const backendStatus = useServiceStatus('backend')
  const isConnected = wsStatus.status === 'connected'
  const apiStatus = backendStatus.status === 'connected' ? 'active'
    : backendStatus.status === 'disconnected' ? 'error' : 'unknown'
  const { t } = useI18n()

  // Filter categories by user scopes
  const filteredCategories = useMemo(() => {
    return NAV_CATEGORIES.map((cat) => ({
      ...cat,
      items: isAuthenticated
        ? cat.items.filter((item) => hasAnyScope([...item.requiredScopes]))
        : cat.items,
    })).filter((cat) => cat.items.length > 0)
  }, [isAuthenticated, hasAnyScope])

  const roleName = getRoleName()
  const RoleIcon = roleIconMap[roleName as keyof typeof roleIconMap] || Eye
  const roleColor = roleBadgeColor[roleName as keyof typeof roleBadgeColor] || roleBadgeColor['뷰어']

  // Market status (KST)
  const getMarketStatus = (): 'open' | 'closed' | 'pre-market' => {
    const now = new Date()
    const kstOffset = 9 * 60
    const localOffset = now.getTimezoneOffset()
    const kstTime = new Date(now.getTime() + (kstOffset + localOffset) * 60000)
    const hours = kstTime.getHours()
    const minutes = kstTime.getMinutes()
    const currentMinutes = hours * 60 + minutes
    const dayOfWeek = kstTime.getDay()
    if (dayOfWeek === 0 || dayOfWeek === 6) return 'closed'
    if (currentMinutes >= 540 && currentMinutes < 930) return 'open'
    if (currentMinutes >= 510 && currentMinutes < 540) return 'pre-market'
    return 'closed'
  }

  const [marketStatus, setMarketStatus] = useState<'open' | 'closed' | 'pre-market'>(getMarketStatus())

  useEffect(() => {
    const interval = setInterval(() => setMarketStatus(getMarketStatus()), 60000)
    return () => clearInterval(interval)
  }, [])

  const isActive = (href: string) => {
    if (href === '/dashboard') return pathname === href
    return pathname.startsWith(href)
  }

  const closeMobileSidebar = useCallback(() => {
    setSidebarOpen(false)
  }, [setSidebarOpen])

  useEffect(() => {
    closeMobileSidebar()
  }, [pathname, closeMobileSidebar])

  const renderNavItem = (item: NavItem) => {
    const Icon = iconMap[item.icon] || LayoutDashboard
    const active = isActive(item.href)
    return (
      <TooltipProvider key={item.href}>
        <Tooltip>
          <TooltipTrigger asChild>
            <Link
              data-testid={`nav-${item.href.slice(1)}`}
              href={item.href}
              className={cn(
                'group relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                active
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground',
                sidebarCollapsed && 'justify-center px-2',
                active && sidebarCollapsed && 'before:absolute before:left-0 before:top-1 before:bottom-1 before:w-[3px] before:rounded-full before:bg-primary-foreground'
              )}
            >
              <Icon className="h-4.5 w-4.5 flex-shrink-0" />
              {!sidebarCollapsed && <span className="truncate">{item.title}</span>}
            </Link>
          </TooltipTrigger>
          {sidebarCollapsed && (
            <TooltipContent side="right">
              <div>
                <p className="font-semibold">{item.title}</p>
                <p className="text-xs text-muted-foreground">{item.description}</p>
              </div>
            </TooltipContent>
          )}
        </Tooltip>
      </TooltipProvider>
    )
  }

  return (
    <>
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/50 md:hidden"
          onClick={closeMobileSidebar}
          aria-hidden="true"
        />
      )}
      <aside
        data-testid="sidebar"
        aria-label={t('sidebar.primaryNavigation')}
        className={cn(
          'fixed left-0 top-0 z-50 h-dvh border-r bg-background transition-all duration-300 flex flex-col',
          sidebarCollapsed ? 'md:w-16' : 'md:w-64',
          'w-64 -translate-x-full md:translate-x-0',
          sidebarOpen && 'translate-x-0'
        )}
      >
        {/* Header */}
        <div className="flex h-14 items-center justify-between border-b px-4 flex-shrink-0">
          {!sidebarCollapsed && (
            <Link href="/dashboard" className="flex items-center space-x-2">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
                <TrendingUp className="h-5 w-5" />
              </div>
              <span className="text-lg font-bold">KIS Pro</span>
            </Link>
          )}
          {sidebarCollapsed && (
            <Link href="/dashboard" className="mx-auto flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <TrendingUp className="h-5 w-5" />
            </Link>
          )}
          <Button
            data-testid="sidebar-toggle"
            variant="ghost"
            size="icon"
            onClick={toggleSidebar}
            aria-label={sidebarCollapsed ? t('sidebar.openSidebar') : t('sidebar.closeSidebar')}
            className={cn(sidebarCollapsed && 'hidden md:flex', 'hidden md:flex')}
          >
            {sidebarCollapsed ? (
              <PanelLeft className="h-5 w-5" />
            ) : (
              <PanelLeftClose className="h-5 w-5" />
            )}
          </Button>
        </div>

        {/* User role badge */}
        {isAuthenticated && !sidebarCollapsed && (
          <div className="px-4 py-2 border-b flex-shrink-0">
            <div className={cn('inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs font-medium', roleColor)}>
              <RoleIcon className="h-3 w-3" />
              {user?.username && <span>{user.username}</span>}
              <span className="opacity-70">.</span>
              <span>{roleName}</span>
            </div>
          </div>
        )}
        {isAuthenticated && sidebarCollapsed && (
          <div className="py-2 border-b flex-shrink-0 flex justify-center">
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <div className={cn('flex items-center justify-center rounded-md border p-1.5', roleColor)}>
                    <RoleIcon className="h-3.5 w-3.5" />
                  </div>
                </TooltipTrigger>
                <TooltipContent side="right">
                  <p className="font-semibold">{user?.username} . {roleName}</p>
                </TooltipContent>
              </Tooltip>
            </TooltipProvider>
          </div>
        )}

        {/* Navigation - Grouped */}
        <nav aria-label={t('sidebar.mainMenu')} className="flex-1 overflow-y-auto overflow-x-hidden py-2 scrollbar-thin">
          {filteredCategories.map((category, catIdx) => (
            <div key={category.key} className={cn(catIdx > 0 && 'mt-2')}>
              {/* Category header */}
              {category.key !== 'dashboard' && !sidebarCollapsed && (() => {
                const CatIcon = categoryIconMap[category.key] || LayoutDashboard
                return (
                  <div className="px-4 py-1.5">
                    <p className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground/60">
                      <CatIcon className="h-3 w-3" />
                      {t(category.labelKey as any)}
                    </p>
                  </div>
                )
              })()}
              {category.key !== 'dashboard' && sidebarCollapsed && (
                <div className="my-1.5 mx-2 border-t border-border/40" />
              )}
              {/* Items */}
              <div className="px-2 space-y-0.5">
                {category.items.map(renderNavItem)}
              </div>
            </div>
          ))}
        </nav>

        {/* Footer - Status + Collapse */}
        {!sidebarCollapsed && (
          <div className="border-t p-3 space-y-2 flex-shrink-0">
            <div className="grid grid-cols-3 gap-1.5">
              <TooltipProvider>
                <Tooltip>
                  <TooltipTrigger asChild>
                    <div className="flex flex-col items-center rounded-md bg-muted p-1.5">
                      {isConnected ? (
                        <Wifi className="h-3.5 w-3.5 text-green-500" />
                      ) : (
                        <WifiOff className="h-3.5 w-3.5 text-destructive" />
                      )}
                      <span className="text-[10px] mt-0.5 text-muted-foreground">
                        {isConnected ? t('sidebar.connected') : t('sidebar.disconnected')}
                      </span>
                    </div>
                  </TooltipTrigger>
                  <TooltipContent>
                    <p>{isConnected ? t('sidebar.websocketConnected') : t('sidebar.websocketDisconnected')}</p>
                  </TooltipContent>
                </Tooltip>
              </TooltipProvider>

              <TooltipProvider>
                <Tooltip>
                  <TooltipTrigger asChild>
                    <div className="flex flex-col items-center rounded-md bg-muted p-1.5">
                      <Clock className={cn(
                        "h-3.5 w-3.5",
                        marketStatus === 'open' ? 'text-green-500' :
                        marketStatus === 'pre-market' ? 'text-yellow-500' : 'text-muted-foreground'
                      )} />
                      <span className="text-[10px] mt-0.5 text-muted-foreground">
                        {marketStatus === 'open' ? t('sidebar.marketOpen') : marketStatus === 'pre-market' ? t('sidebar.marketPreMarket') : t('sidebar.marketClosed')}
                      </span>
                    </div>
                  </TooltipTrigger>
                  <TooltipContent>
                    <p>{marketStatus === 'open' ? t('sidebar.marketDetailOpen') : marketStatus === 'pre-market' ? t('sidebar.marketDetailPreMarket') : t('sidebar.marketDetailClosed')}</p>
                  </TooltipContent>
                </Tooltip>
              </TooltipProvider>

              <TooltipProvider>
                <Tooltip>
                  <TooltipTrigger asChild>
                    <div className="flex flex-col items-center rounded-md bg-muted p-1.5">
                      <div className="h-3.5 w-3.5 rounded-full flex items-center justify-center">
                        <div className={cn(
                          "h-2 w-2 rounded-full",
                          apiStatus === 'active' && "bg-green-500",
                          apiStatus === 'error' && "bg-red-500",
                          apiStatus === 'unknown' && "bg-yellow-500 animate-pulse",
                        )} />
                      </div>
                      <span className="text-[10px] mt-0.5 text-muted-foreground">
                        {apiStatus === 'active' ? t('sidebar.apiActive') : apiStatus === 'error' ? t('sidebar.apiError') : t('sidebar.apiChecking')}
                      </span>
                    </div>
                  </TooltipTrigger>
                  <TooltipContent>
                    <p>{apiStatus === 'active' ? t('sidebar.apiDetailActive') : apiStatus === 'error' ? t('sidebar.apiDetailError') : t('sidebar.apiDetailChecking')}</p>
                  </TooltipContent>
                </Tooltip>
              </TooltipProvider>
            </div>

            {/* Collapse button */}
            <div className="flex items-center justify-end pt-1">
              <Button variant="ghost" size="sm" className="h-7 gap-1 text-xs text-muted-foreground" onClick={toggleSidebar}>
                <PanelLeftClose className="h-3.5 w-3.5" />
                접기 ◀
              </Button>
            </div>
          </div>
        )}

        {/* Collapsed Footer */}
        {sidebarCollapsed && (
          <div className="border-t p-2 flex-shrink-0 space-y-1">
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <div className="flex justify-center py-1">
                    <div className={cn(
                      "h-2 w-2 rounded-full",
                      isConnected ? "animate-pulse bg-green-500" : "bg-destructive"
                    )} />
                  </div>
                </TooltipTrigger>
                <TooltipContent side="right">
                  <p>{isConnected ? t('sidebar.websocketConnected') : t('sidebar.websocketDisconnected')}</p>
                </TooltipContent>
              </Tooltip>
            </TooltipProvider>
          </div>
        )}
      </aside>
    </>
  )
}
