'use client'

import { useState, useEffect, useCallback, useRef, useMemo, Suspense } from 'react'
import { useAlerts, useNotificationSettings, useSendTelegramTest, useStockNames } from '@/lib/hooks/use-queries'
import { useAllServices, type ServiceName, type ConnectionStatus } from '@/stores/connection-store'
import { useSystemAlertsWebSocket } from '@/lib/hooks/useWebSocket'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import {
  Bell,
  BellOff,
  BellRing,
  CheckCircle2,
  AlertTriangle,
  Info,
  XCircle,
  TrendingUp,
  TrendingDown,
  ArrowUp,
  ArrowDown,
  Shield,
  Loader2,
  RefreshCw,
  Inbox,
  Clock,
} from 'lucide-react'
import { cn, formatStockLabel } from '@/lib/utils'
import { formatDistanceToNow } from 'date-fns'
import { ko } from 'date-fns/locale/ko'
import type { PriceAlert } from '@/types/api-types'
import { ErrorBoundary } from '@/components/errors/ErrorBoundary'

// ============================================
// Types
// ============================================

interface Notification {
  id: string
  type: 'alert_triggered' | 'system' | 'info'
  title: string
  message: string
  timestamp: string
  read: boolean
  severity: 'info' | 'warning' | 'success' | 'error'
  icon: React.ReactNode
  metadata?: Record<string, unknown>
}

// ============================================
// Notification Item Component
// ============================================

function NotificationItem({ notification, onMarkRead }: {
  notification: Notification
  onMarkRead: (id: string) => void
}) {
  const severityStyles = {
    info: 'border-l-blue-500',
    warning: 'border-l-yellow-500',
    success: 'border-l-green-500',
    error: 'border-l-red-500',
  }

  return (
    <Card className={cn(
      'border-l-4 transition-all duration-200 hover:shadow-sm',
      severityStyles[notification.severity],
      !notification.read && 'bg-primary/5',
    )}>
      <CardContent className="p-4">
        <div className="flex items-start gap-3">
          <div className="shrink-0 mt-0.5">
            {notification.icon}
          </div>
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-0.5">
              <span className={cn(
                'text-sm font-medium',
                !notification.read && 'font-semibold'
              )}>
                {notification.title}
              </span>
              {!notification.read && (
                <span className="h-2 w-2 rounded-full bg-primary shrink-0" />
              )}
            </div>
            <p className="text-sm text-muted-foreground">{notification.message}</p>
            <div className="flex items-center gap-2 mt-1.5">
              <span className="text-xs text-muted-foreground flex items-center gap-1">
                <Clock className="h-3 w-3" />
                {formatDistanceToNow(new Date(notification.timestamp), { addSuffix: true, locale: ko })}
              </span>
              <Badge variant="outline" className="text-xs px-1.5 py-0">
                {notification.type === 'alert_triggered' ? '알림' : notification.type === 'system' ? '시스템' : '정보'}
              </Badge>
            </div>
          </div>
          {!notification.read && (
            <Button
              variant="ghost"
              size="sm"
              className="shrink-0 text-xs"
              onClick={() => onMarkRead(notification.id)}
            >
              읽음
            </Button>
          )}
        </div>
      </CardContent>
    </Card>
  )
}

// ============================================
// Helper: Build notifications from data
// ============================================

function buildNotificationsFromAlerts(alerts: PriceAlert[], stockNames?: Record<string, string>): Notification[] {
  return alerts
    .filter(a => a.is_triggered)
    .map(a => {
      const conditionIcon = a.condition === 'ABOVE' || a.condition === 'PERCENT_UP'
        ? <ArrowUp className="h-4 w-4 text-green-500" />
        : <ArrowDown className="h-4 w-4 text-red-500" />

      const priceLabel = a.condition.includes('PERCENT')
        ? `${a.target_price}%`
        : `₩${Math.round(a.target_price).toLocaleString()}`

      const label = formatStockLabel(stockNames?.[a.symbol], a.symbol)

      return {
        id: `alert-${a.id}`,
        type: 'alert_triggered' as const,
        title: `${label} -- ${a.condition.replace('_', ' ')} ${priceLabel}`,
        message: a.triggered_price
          ? `₩${Math.round(a.triggered_price).toLocaleString()}에서 트리거됨${a.note ? ` -- ${a.note}` : ''}`
          : `조건 충족${a.note ? ` -- ${a.note}` : ''}`,
        timestamp: a.triggered_at || a.created_at,
        read: false,
        severity: 'warning' as const,
        icon: conditionIcon,
        metadata: { alert_id: a.id, symbol: a.symbol },
      }
    })
    .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime())
}

function buildSystemNotifications(services: Record<ServiceName, { status: ConnectionStatus; lastChecked: number | null; message?: string | null }>): Notification[] {
  const notifications: Notification[] = []
  const statusTimestamp = '2000-01-01T00:00:00.000Z'

  // Check if any service has been checked yet
  const hasData = Object.values(services).some(s => s.lastChecked !== null)
  if (!hasData) return notifications

  const allConnected = Object.values(services).every(s => s.status === 'connected' || s.status === 'checking')

  if (allConnected) {
    notifications.push({
      id: 'sys-health',
      type: 'system',
      title: '시스템 상태: 모두 정상',
      message: '모든 서비스가 정상 작동 중입니다.',
      timestamp: statusTimestamp,
      read: true,
      severity: 'success',
      icon: <Shield className="h-4 w-4 text-green-500" />,
    })
  } else {
    const problemServices = Object.entries(services)
      .filter(([, s]) => s.status === 'disconnected' || s.status === 'degraded')
      .map(([name]) => name)
    notifications.push({
      id: 'sys-health-warn',
      type: 'system',
      title: '시스템 상태 경고',
      message: `문제 서비스: ${problemServices.join(', ')}`,
      timestamp: statusTimestamp,
      read: false,
      severity: 'error',
      icon: <AlertTriangle className="h-4 w-4 text-red-500" />,
    })
  }

  if (services.database?.status === 'disconnected') {
    notifications.push({
      id: 'sys-db',
      type: 'system',
      title: '데이터베이스 연결 문제',
      message: services.database.message || '데이터베이스에 연결할 수 없습니다',
      timestamp: statusTimestamp,
      read: false,
      severity: 'error',
      icon: <XCircle className="h-4 w-4 text-red-500" />,
    })
  }

  if (services.redis?.status === 'disconnected') {
    notifications.push({
      id: 'sys-redis',
      type: 'system',
      title: 'Redis 연결 문제',
      message: services.redis.message || 'Redis에 연결할 수 없습니다',
      timestamp: statusTimestamp,
      read: false,
      severity: 'warning',
      icon: <AlertTriangle className="h-4 w-4 text-yellow-500" />,
    })
  }

  return notifications
}

// ============================================
// Main Page
// ============================================

const NOTIF_READ_KEY = 'kis_notifications_read'

function loadReadSet(): Set<string> {
  if (typeof window === 'undefined') return new Set()
  try {
    const raw = localStorage.getItem(NOTIF_READ_KEY)
    return raw ? new Set(JSON.parse(raw)) : new Set()
  } catch {
    return new Set()
  }
}

function persistReadSet(set: Set<string>) {
  try {
    localStorage.setItem(NOTIF_READ_KEY, JSON.stringify([...set]))
  } catch {}
}

export default function NotificationsPage() {
  return (
    <ErrorBoundary name="NotificationsPage">
      <NotificationsContent />
    </ErrorBoundary>
  )
}

// ============================================
// Telegram Settings Card
// ============================================

function TelegramSettingsCard() {
  const [testResult, setTestResult] = useState<{ success?: boolean; error?: string } | null>(null)

  const { data: settings } = useNotificationSettings({ retry: false })

  const sendTest = useSendTelegramTest()
  const isSending = sendTest.isPending

  const handleTest = () => {
    setTestResult(null)
    sendTest.mutate(undefined, {
      onSuccess: (result) => setTestResult(result),
      onError: (e) => setTestResult({ success: false, error: e.message ?? '전송 실패' }),
    })
  }

  const configured = settings?.telegram_configured ?? false
  const enabled = settings?.notification_enabled ?? false

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-base flex items-center gap-2">
          <svg className="h-5 w-5" viewBox="0 0 24 24" fill="currentColor"><path d="M11.944 0A12 12 0 0 0 0 12a12 12 0 0 0 12 12 12 12 0 0 0 12-12A12 12 0 0 0 12 0a12 12 0 0 0-.056 0zm4.962 7.224c.1-.002.321.023.465.14a.506.506 0 0 1 .171.325c.016.093.036.306.02.472-.18 1.898-.962 6.502-1.36 8.627-.168.9-.499 1.201-.82 1.23-.696.065-1.225-.46-1.9-.902-1.056-.693-1.653-1.124-2.678-1.8-1.185-.78-.417-1.21.258-1.91.177-.184 3.247-2.977 3.307-3.23.007-.032.014-.15-.056-.212s-.174-.041-.249-.024c-.106.024-1.793 1.14-5.061 3.345-.479.33-.913.49-1.302.48-.428-.008-1.252-.241-1.865-.44-.752-.245-1.349-.374-1.297-.789.027-.216.325-.437.893-.663 3.498-1.524 5.83-2.529 6.998-3.014 3.332-1.386 4.025-1.627 4.476-1.635z"/></svg>
          텔레그램 알림
        </CardTitle>
        <CardDescription>
          주문 체결, 가격 알림, 매매 신호 등을 텔레그램으로 받습니다
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex items-center gap-4 text-sm">
          <div className="flex items-center gap-2">
            <span className={cn("h-2 w-2 rounded-full", enabled && configured ? "bg-green-500" : "bg-gray-400")} />
            {enabled && configured ? '활성' : configured ? '비활성 (NOTIFICATION_ENABLED=false)' : '미설정'}
          </div>
          {settings?.telegram_chat_id && (
            <span className="text-muted-foreground">Chat ID: {settings.telegram_chat_id}</span>
          )}
        </div>

        {!configured && (
          <p className="text-xs text-muted-foreground">
            .env 파일에 <code className="bg-muted px-1 rounded">TELEGRAM_BOT_TOKEN</code>과{' '}
            <code className="bg-muted px-1 rounded">TELEGRAM_CHAT_ID</code>를 설정한 뒤 컨테이너를 재시작하세요.
          </p>
        )}

        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={handleTest}
            disabled={!configured || isSending}
          >
            {isSending ? <Loader2 className="mr-1 h-3 w-3 animate-spin" /> : <Bell className="mr-1 h-3 w-3" />}
            테스트 발송
          </Button>
          {testResult && (
            <span className={cn("text-xs", testResult.success ? "text-green-600" : "text-destructive")}>
              {testResult.success ? '[OK] 전송 성공' : testResult.error ?? '전송 실패'}
            </span>
          )}
        </div>
      </CardContent>
    </Card>
  )
}

function NotificationsContent() {
  const [readSet, setReadSet] = useState<Set<string>>(loadReadSet)
  const [activeTab, setActiveTab] = useState('all')
  const [realtimeAlerts, setRealtimeAlerts] = useState<Notification[]>([])

  // Persist read state whenever it changes
  useEffect(() => {
    persistReadSet(readSet)
  }, [readSet])

  // -- Real-time system alerts via WebSocket --
  const severityIconMap: Record<string, React.ReactNode> = {
    CRITICAL: <XCircle className="h-4 w-4 text-red-600" />,
    ERROR: <XCircle className="h-4 w-4 text-red-500" />,
    WARNING: <AlertTriangle className="h-4 w-4 text-yellow-500" />,
    INFO: <Info className="h-4 w-4 text-blue-500" />,
  }
  const severityMap: Record<string, Notification['severity']> = {
    CRITICAL: 'error',
    ERROR: 'error',
    WARNING: 'warning',
    INFO: 'info',
  }

  const handleRealtimeAlert = useCallback((event: { type: string; severity?: string; title?: string; message?: string; source?: string; timestamp: string }) => {
    if (event.type !== 'alert') return
    const notif: Notification = {
      id: `ws-alert-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      type: 'system',
      title: event.title || event.source || '시스템 알림',
      message: event.message || '',
      timestamp: event.timestamp,
      read: false,
      severity: severityMap[event.severity || 'INFO'] || 'info',
      icon: severityIconMap[event.severity || 'INFO'] || <Info className="h-4 w-4 text-blue-500" />,
    }
    setRealtimeAlerts(prev => [notif, ...prev].slice(0, 50)) // Keep max 50 real-time items
  }, [])

  const { isConnected: systemWsConnected } = useSystemAlertsWebSocket({
    onAlertEvent: handleRealtimeAlert,
  })

  // -- Queries (shared hooks -- same cache keys as /alerts page) --
  const { data: triggeredAlerts, isLoading: alertsLoading, isError: alertsError, refetch: refetchAlerts } = useAlerts(
    'triggered',
    { refetchInterval: 30_000 },
  )

  // Use centralized connection store for system health notifications
  const allServices = useAllServices()
  const healthHasData = Object.values(allServices).some(s => s.lastChecked !== null)
  const healthError = Object.values(allServices).some(s => s.status === 'disconnected')

  const hasAnyError = alertsError || healthError
  const allQueriesFailed = alertsError && !healthHasData

  // Build combined notifications (REST + WebSocket real-time)
  const alertSymbols = useMemo(() => (triggeredAlerts?.alerts ?? []).map(a => a.symbol).filter(Boolean), [triggeredAlerts])
  const { data: alertStockNames } = useStockNames(alertSymbols)
  const alertNotifications = buildNotificationsFromAlerts(triggeredAlerts?.alerts ?? [], alertStockNames)
  const systemNotifications = buildSystemNotifications(allServices)

  const allNotifications = [...realtimeAlerts, ...alertNotifications, ...systemNotifications]
    .map(n => ({ ...n, read: n.read || readSet.has(n.id) }))
    .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime())

  const filtered = activeTab === 'all'
    ? allNotifications
    : activeTab === 'alerts'
      ? allNotifications.filter(n => n.type === 'alert_triggered')
      : allNotifications.filter(n => n.type === 'system')

  const unreadCount = allNotifications.filter(n => !n.read).length

  const handleMarkRead = (id: string) => {
    setReadSet(prev => new Set([...prev, id]))
  }

  const handleMarkAllRead = () => {
    setReadSet(new Set(allNotifications.map(n => n.id)))
  }

  const isLoading = alertsLoading || !healthHasData

  return (
    <div className="space-y-4 sm:space-y-6" data-testid="notifications-page">
      {/* -- Header -- */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2" data-testid="notifications-header">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight flex items-center gap-2">
            <BellRing className="h-5 w-5 sm:h-6 sm:w-6 text-primary" />
            알림 센터
            {unreadCount > 0 && (
              <Badge variant="destructive" className="text-xs px-2">{unreadCount}</Badge>
            )}
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-0.5 flex items-center gap-2">
            가격 알림 트리거, 시스템 이벤트 및 중요 업데이트
            <span className={cn(
              "inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full",
              systemWsConnected
                ? "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400"
                : "bg-gray-100 text-gray-500 dark:bg-gray-800 dark:text-gray-400"
            )}>
              <span className={cn("h-1.5 w-1.5 rounded-full", systemWsConnected ? "bg-green-500 animate-pulse" : "bg-gray-400")} />
              {systemWsConnected ? "실시간 연결" : "실시간 끊김"}
            </span>
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="icon" onClick={() => refetchAlerts()} data-testid="notifications-refresh" aria-label="알림 새로고침">
            <RefreshCw className="h-4 w-4" />
          </Button>
          {unreadCount > 0 && (
            <Button variant="outline" size="sm" onClick={handleMarkAllRead} data-testid="notifications-mark-all-read">
              <CheckCircle2 className="h-4 w-4 mr-1.5" />
              모두 읽음
            </Button>
          )}
        </div>
      </div>

      {/* -- Error Banner -- */}
      {hasAnyError && (
        <div className="flex items-center gap-3 p-4 rounded-lg border border-destructive/50 bg-destructive/10 text-destructive">
          <XCircle className="h-5 w-5 flex-shrink-0" />
          <div className="flex-1">
            <p className="font-medium text-sm">
              {alertsError && healthError ? '알림을 불러올 수 없습니다' : '일부 알림을 불러올 수 없습니다'}
            </p>
            <p className="text-xs opacity-80">
              {[alertsError && '가격 알림', healthError && '시스템 상태'].filter(Boolean).join(', ')} 서비스에 연결할 수 없습니다.
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={() => refetchAlerts()} className="text-destructive border-destructive/30">
            다시 시도
          </Button>
        </div>
      )}

      {/* -- Summary -- */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <Card>
          <CardContent className="p-4 text-center">
            <div className="text-2xl font-bold">{allNotifications.length}</div>
            <div className="text-xs text-muted-foreground">전체</div>
          </CardContent>
        </Card>
        <Card className="border-yellow-500/20">
          <CardContent className="p-4 text-center">
            <div className="text-2xl font-bold text-yellow-500">{alertNotifications.length}</div>
            <div className="text-xs text-muted-foreground">알림 트리거</div>
          </CardContent>
        </Card>
        <Card className="border-blue-500/20">
          <CardContent className="p-4 text-center">
            <div className="text-2xl font-bold text-blue-500">{systemNotifications.length}</div>
            <div className="text-xs text-muted-foreground">시스템</div>
          </CardContent>
        </Card>
      </div>

      {/* -- Telegram Settings -- */}
      <TelegramSettingsCard />

      {/* -- Tabs -- */}
      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList>
          <TabsTrigger value="all" data-testid="notifications-tab-all">
            전체
            {allNotifications.length > 0 && (
              <Badge variant="secondary" className="ml-1.5 text-xs px-1.5">{allNotifications.length}</Badge>
            )}
          </TabsTrigger>
          <TabsTrigger value="alerts" data-testid="notifications-tab-alerts">
            알림
            {alertNotifications.length > 0 && (
              <Badge variant="secondary" className="ml-1.5 text-xs px-1.5 bg-yellow-500/15 text-yellow-600">{alertNotifications.length}</Badge>
            )}
          </TabsTrigger>
          <TabsTrigger value="system" data-testid="notifications-tab-system">시스템</TabsTrigger>
        </TabsList>

        <TabsContent value={activeTab} className="mt-4">
          {isLoading ? (
            <div className="space-y-3">
              {[1, 2, 3].map((i) => (
                <Card key={i} className="animate-pulse border-l-4 border-l-muted">
                  <CardContent className="p-4">
                    <div className="flex items-start gap-3">
                      <div className="h-5 w-5 rounded bg-muted" />
                      <div className="flex-1 space-y-2">
                        <div className="h-4 w-48 bg-muted rounded" />
                        <div className="h-3 w-64 bg-muted rounded" />
                        <div className="h-3 w-24 bg-muted rounded" />
                      </div>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          ) : filtered.length === 0 ? (
            <Card>
              <CardContent className="p-12 text-center">
                {allQueriesFailed ? (
                  <>
                    <AlertTriangle className="h-12 w-12 text-destructive/30 mx-auto mb-4" />
                    <h3 className="text-lg font-medium mb-1">알림을 불러오지 못했습니다</h3>
                    <p className="text-sm text-muted-foreground mb-4">
                      서버에 연결할 수 없어 알림 데이터를 표시할 수 없습니다
                    </p>
                    <Button variant="outline" size="sm" onClick={() => refetchAlerts()}>
                      <RefreshCw className="mr-1 h-3 w-3" /> 재시도
                    </Button>
                  </>
                ) : (
                  <>
                    <Inbox className="h-12 w-12 text-muted-foreground/30 mx-auto mb-4" />
                    <h3 className="text-lg font-medium mb-1">알림이 없습니다</h3>
                    <p className="text-sm text-muted-foreground mb-4">
                      {activeTab === 'alerts'
                        ? '아직 트리거된 가격 알림이 없습니다'
                        : activeTab === 'system'
                          ? '보고할 시스템 이벤트가 없습니다'
                          : '모두 확인했습니다 -- 새 알림이 없습니다'}
                    </p>
                    {activeTab === 'alerts' && (
                      <a href="/settings?tab=price-alerts">
                        <Button variant="outline" size="sm">가격 알림 설정</Button>
                      </a>
                    )}
                  </>
                )}
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-2" data-testid="notifications-list" aria-live="polite">
              {filtered.map((notification) => (
                <NotificationItem
                  key={notification.id}
                  notification={notification}
                  onMarkRead={handleMarkRead}
                />
              ))}
            </div>
          )}
        </TabsContent>
      </Tabs>
    </div>
  )
}
