'use client'

import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  useDLQTasks,
  useCurrentUser,
  useAdminHealth,
  useAdminSystemInfo,
  useCrawlerScheduler,
  usePipelineRuns,
  useCrawlerNewsHealth,
  useTriggerCrawlerTask,
  useRunRecommendationPipeline,
  useTriggerNewsCrawl,
  useFlushCache,
  useResetAllCircuitBreakers,
  useCircuitBreakerStatus,
} from '@/lib/hooks/use-queries'
import { useKisMarketTime, useKisHoliday } from '@/lib/hooks/use-kis-queries'
import { useRouter, useSearchParams } from 'next/navigation'
import dynamic from 'next/dynamic'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Badge } from '@/components/ui/badge'
import {
  Shield, Activity, Database, Server, AlertTriangle,
  Settings, RefreshCw, Clock, Loader2,
  CheckCircle2, XCircle, Users, Inbox, Trash2, RotateCcw, Wrench,
} from 'lucide-react'
import { toast } from 'react-hot-toast'
import { cn } from '@/lib/utils'
import { CircuitBreakerControlPanel } from '@/components/admin/CircuitBreakerPanel'
import { SystemHealthDashboard } from '@/components/admin/SystemHealthDashboard'
import { useAllServices } from '@/stores/connection-store'
import { ErrorBoundary } from '@/components/errors/ErrorBoundary'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'

const TabSkeleton = () => <div className="space-y-3">{[1, 2, 3].map(i => <div key={i} className="h-12 bg-muted animate-pulse rounded" />)}</div>
const AdminUsersTab = dynamic(() => import('@/components/admin/AdminUsersTab'), { loading: () => <TabSkeleton /> })
const AdminDLQTab = dynamic(() => import('@/components/admin/AdminDLQTab'), { loading: () => <TabSkeleton /> })
const AdminConfigTab = dynamic(() => import('@/components/admin/AdminConfigTab'), { loading: () => <TabSkeleton /> })
const AdminMaintenanceTab = dynamic(() => import('@/components/admin/AdminMaintenanceTab'), { loading: () => <TabSkeleton /> })

function toLabel(s: string) {
  if (s === 'connected') return 'healthy'
  if (s === 'degraded') return 'degraded'
  if (s === 'disconnected') return 'unhealthy'
  return 'unknown'
}

/** #6 Relative time helper */
function relativeTime(iso: string | number | null | undefined) {
  if (!iso) return '기록 없음'
  const diff = Date.now() - new Date(iso).getTime()
  const mins = Math.floor(diff / 60_000)
  if (mins < 1) return '방금 전'
  if (mins < 60) return `${mins}분 전`
  const hours = Math.floor(mins / 60)
  if (hours < 24) return `${hours}시간 전`
  return `${Math.floor(hours / 24)}일 전`
}

function getStatusColor(status: string) {
  switch (status?.toLowerCase()) {
    case 'healthy': case 'connected': case 'up':
      return 'text-green-500 bg-green-500/10 border-green-500/20'
    case 'unhealthy': case 'disconnected': case 'down':
      return 'text-red-500 bg-red-500/10 border-red-500/20'
    case 'degraded': case 'warning':
      return 'text-amber-500 bg-amber-500/10 border-amber-500/20'
    default:
      return 'text-gray-500 dark:text-gray-400 bg-gray-500/10 border-gray-500/20'
  }
}

function statusDotColor(status: string) {
  if (status === 'healthy') return 'bg-green-500 animate-pulse'
  if (status === 'degraded') return 'bg-amber-500 animate-pulse'
  return 'bg-red-500'
}

/** #3 Improved service grid — unhealthy sorted first, relative time instead of port */
function AdminServiceStatusGrid() {
  const allSvc = useAllServices()
  const items = useMemo(() => {
    const raw = [
      { name: '백엔드 API', status: toLabel(allSvc.backend.status), checked: allSvc.backend.lastChecked },
      { name: '데이터베이스', status: toLabel(allSvc.database.status), checked: allSvc.database.lastChecked },
      { name: 'Redis 캐시', status: toLabel(allSvc.redis.status), checked: allSvc.redis.lastChecked },
      { name: 'KIS API', status: toLabel(allSvc.kisApi.status), checked: allSvc.kisApi.lastChecked },
      { name: '트레이딩 봇', status: toLabel(allSvc.tradingBot.status), checked: allSvc.tradingBot.lastChecked },
      { name: '크롤러', status: toLabel(allSvc.crawler.status), checked: allSvc.crawler.lastChecked },
      { name: 'WebSocket', status: toLabel(allSvc.websocket.status), checked: allSvc.websocket.lastChecked },
      { name: 'Elasticsearch', status: toLabel(allSvc.elasticsearch.status), checked: allSvc.elasticsearch.lastChecked },
    ]
    const order: Record<string, number> = { unhealthy: 0, degraded: 1, unknown: 2, healthy: 3 }
    return raw.sort((a, b) => (order[a.status] ?? 9) - (order[b.status] ?? 9))
  }, [allSvc])

  return (
    <div className="space-y-3">
      {items.map((service) => (
        <div key={service.name} className="flex items-center justify-between p-3 border rounded-lg">
          <div className="flex items-center gap-3">
            <div className={cn('h-2 w-2 rounded-full', statusDotColor(service.status))} />
            <div>
              <p className="font-medium text-sm">{service.name}</p>
              <p className="text-xs text-muted-foreground">{relativeTime(service.checked)}</p>
            </div>
          </div>
          <Badge variant="outline" className={getStatusColor(service.status)}>{service.status}</Badge>
        </div>
      ))}
    </div>
  )
}

/**
 * System status card content — extracted to avoid nested ternary
 */
function SystemStatusContent({ healthLoading, healthError, health, dlqTotal, cbOpenCount, statusLabelMap }: Readonly<{
  healthLoading: boolean; healthError: boolean
  health: { status?: string } | undefined
  dlqTotal: number; cbOpenCount: number
  statusLabelMap: Record<string, string>
}>) {
  if (healthLoading) return <div className="h-7 bg-muted animate-pulse rounded" />
  if (healthError) return (
    <div className="flex items-center gap-2">
      <AlertTriangle className="h-5 w-5 text-destructive" />
      <span className="text-lg font-bold text-destructive">연결 실패</span>
    </div>
  )
  return (
    <>
      <div className="flex items-center gap-2">
        {health?.status === 'healthy'
          ? <CheckCircle2 className="h-5 w-5 text-green-500" />
          : <XCircle className="h-5 w-5 text-red-500" />}
        <span className="text-2xl font-bold">
          {statusLabelMap[health?.status ?? ''] ?? health?.status ?? '알 수 없음'}
        </span>
      </div>
      <div className="flex items-center gap-3 mt-1 text-xs text-muted-foreground">
        <span>DLQ: {dlqTotal}건</span>
        <span>서킷 이상: {cbOpenCount}개</span>
      </div>
    </>
  )
}

/**
 * 관리자 페이지 (ADMIN 권한 필요)
 */
export default function AdminPage() {
  return (
    <ErrorBoundary name="AdminPage">
      <AdminContent />
    </ErrorBoundary>
  )
}

function AdminContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const initialTab = searchParams.get('tab') || 'monitoring'

  const [autoRefresh, setAutoRefresh] = useState(true)
  const [confirmAction, setConfirmAction] = useState<{ title: string; description: string; onConfirm: () => void } | null>(null)

  const handleTabChange = useCallback((tab: string) => {
    router.replace(`/admin?tab=${tab}`, { scroll: false })
  }, [router])
  
  // Admin role guard -- redirect non-ADMIN users
  const { data: currentUser, isLoading: authLoading } = useCurrentUser({
    staleTime: 5 * 60_000,
    retry: false,
  })
  
  const isAdmin = currentUser?.scopes?.some(s => s.toLowerCase() === 'admin')
  
  useEffect(() => {
    if (!authLoading && !isAdmin) {
      toast.error('관리자 권한이 필요합니다')
      router.replace('/dashboard')
    }
  }, [authLoading, isAdmin, router])

  // DLQ count for badge
  const { data: dlqData } = useDLQTasks({ enabled: !!isAdmin })

  // 관리자 헬스 체크
  const { data: health, isLoading: healthLoading, isError: healthError, refetch: refetchHealth } = useAdminHealth({
    refetchInterval: autoRefresh ? 10000 : false,
    staleTime: 4000,
    enabled: isAdmin,
  })

  // 시스템 정보
  const { data: systemInfo, isLoading: systemLoading, isError: systemError } = useAdminSystemInfo({
    staleTime: 30_000,
    enabled: isAdmin,
  })

  // #2 Circuit breaker summary for overview
  const { data: cbStatus } = useCircuitBreakerStatus({ enabled: !!isAdmin, staleTime: 10_000 })

  // #7 Quick action mutations
  const flushCacheMutation = useFlushCache({
    onSuccess: () => toast.success('캐시가 삭제되었습니다'),
    onError: () => toast.error('캐시 삭제 실패'),
  })
  const resetAllCBMutation = useResetAllCircuitBreakers()

  // DLQ count
  const dlqTotal = dlqData?.stats?.total ?? 0

  // #2 Circuit breaker open count
  const cbOpenCount = useMemo(() => {
    if (!cbStatus) return 0
    if (Array.isArray(cbStatus)) return cbStatus.filter((cb: { state?: string; is_open?: boolean }) => cb.state === 'OPEN' || cb.is_open).length
    return 0
  }, [cbStatus])

  // KIS 장 상태 / 휴장일
  const { data: kisMarketTime } = useKisMarketTime({ staleTime: 60_000, enabled: !!isAdmin }) as { data: Record<string, unknown> | undefined }
  const { data: kisHoliday } = useKisHoliday({ staleTime: 300_000, enabled: !!isAdmin }) as { data: Record<string, string>[] | undefined }

  const handleFlushCache = () => {
    setConfirmAction({
      title: '캐시 삭제',
      description: 'Redis 캐시를 전체 삭제하시겠습니까? 사용자 세션이 초기화될 수 있습니다.',
      onConfirm: () => flushCacheMutation.mutate(),
    })
  }

  const handleResetAllCB = () => {
    setConfirmAction({
      title: '서킷 브레이커 리셋',
      description: '모든 서킷 브레이커를 리셋하시겠습니까?',
      onConfirm: () => resetAllCBMutation.mutate(undefined, {
        onSuccess: () => toast.success('모든 서킷 브레이커 리셋 완료'),
        onError: () => toast.error('서킷 브레이커 리셋 실패'),
      }),
    })
  }

  // Auth loading / not-admin guard
  if (authLoading) {
    return (
      <div className="flex h-[60vh] items-center justify-center" data-testid="admin-page">
        <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
      </div>
    )
  }
  if (!isAdmin) return null

  // Status label map
  const statusLabelMap: Record<string, string> = { healthy: '정상', unhealthy: '비정상', unknown: '알 수 없음' }

  return (
    <div className="space-y-4 sm:space-y-6 animate-in fade-in duration-500" data-testid="admin-page">
      {/* Header + #7 Quick Actions */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2" data-testid="admin-header">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight flex items-center gap-2">
            <Shield className="h-5 w-5 sm:h-6 sm:w-6 text-primary" />
            관리자 대시보드
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">
            시스템 관리 및 모니터링 (관리자 전용)
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <Button variant="outline" size="sm" onClick={handleFlushCache} disabled={flushCacheMutation.isPending}>
            <Trash2 className="mr-1 h-3.5 w-3.5" />캐시 삭제
          </Button>
          <Button variant="outline" size="sm" onClick={handleResetAllCB} disabled={resetAllCBMutation.isPending}>
            <RotateCcw className="mr-1 h-3.5 w-3.5" />서킷 리셋
          </Button>
          <Button onClick={() => refetchHealth()} variant="outline" size="sm" disabled={healthLoading}>
            {healthLoading ? <Loader2 className="mr-1 h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="mr-1 h-3.5 w-3.5" />}
            상태 갱신
          </Button>
        </div>
      </div>

      {/* #4 DLQ Warning Banner (visible outside tabs) */}
      {dlqTotal > 0 && (
        <Card className="border-amber-500/50 bg-amber-500/5">
          <CardContent className="flex items-center gap-3 py-3">
            <Inbox className="h-5 w-5 text-amber-500 shrink-0" />
            <div className="flex-1">
              <p className="text-sm font-medium text-amber-600 dark:text-amber-400">DLQ 대기 작업 {dlqTotal}건</p>
              <p className="text-xs text-muted-foreground">
                대기: {dlqData?.stats?.pending_count ?? 0} / 포기: {dlqData?.stats?.abandoned_count ?? 0}
              </p>
            </div>
            <Button variant="outline" size="sm" onClick={() => handleTabChange('dlq')}>
              <Wrench className="mr-1 h-3 w-3" />처리
            </Button>
          </CardContent>
        </Card>
      )}

      {/* API Error Banner */}
      {(healthError || systemError) && (
        <Card className="border-destructive/50 bg-destructive/5">
          <CardContent className="flex items-center gap-3 py-3">
            <AlertTriangle className="h-5 w-5 text-destructive shrink-0" />
            <div className="flex-1">
              <p className="text-sm font-medium text-destructive">관리자 서비스 연결 오류</p>
            </div>
            <Button variant="outline" size="sm" onClick={() => refetchHealth()}>
              <RefreshCw className="mr-1 h-3 w-3" />재시도
            </Button>
          </CardContent>
        </Card>
      )}

      {/* #5 System Status Overview Cards */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">시스템 상태</CardTitle>
            <Activity className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <SystemStatusContent
              healthLoading={healthLoading} healthError={healthError} health={health}
              dlqTotal={dlqTotal} cbOpenCount={cbOpenCount} statusLabelMap={statusLabelMap}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">데이터베이스</CardTitle>
            <Database className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            {healthLoading ? <div className="h-7 bg-muted animate-pulse rounded" /> : (
              <>
                <div className="flex items-center gap-2">
                  <div className="h-2 w-2 rounded-full bg-green-500 animate-pulse" />
                  <span className="text-2xl font-bold">
                    {health?.database?.active_connections || 0}/{health?.database?.pool_size || 0}
                  </span>
                </div>
                <p className="text-xs text-muted-foreground mt-1">활성 커넥션</p>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Redis 캐시</CardTitle>
            <Server className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            {healthLoading ? <div className="h-7 bg-muted animate-pulse rounded" /> : (
              <>
                <div className="flex items-center gap-2">
                  <div className="h-2 w-2 rounded-full bg-green-500 animate-pulse" />
                  <span className="text-2xl font-bold">
                    {health?.redis?.status === 'connected' ? '연결됨' : '연결 끊김'}
                  </span>
                </div>
                <p className="text-xs text-muted-foreground mt-1">
                  {health?.redis?.connected_clients || 0} 연결된 클라이언트
                </p>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">가동 시간</CardTitle>
            <Clock className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            {systemLoading ? <div className="h-7 bg-muted animate-pulse rounded" /> : (
              <>
                <div className="text-2xl font-bold">
                  {systemInfo?.uptime_seconds
                    ? `${Math.floor(systemInfo.uptime_seconds / 3600)}h ${Math.floor((systemInfo.uptime_seconds % 3600) / 60)}m`
                    : '0h 0m'}
                </div>
                <p className="text-xs text-muted-foreground mt-1">마지막 재시작 이후</p>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Tabs: spec §5.11 — 4 mega-tabs */}
      <Tabs defaultValue={initialTab} onValueChange={handleTabChange} className="space-y-4 sm:space-y-6">
        <div className="flex items-center justify-between gap-2">
          <TabsList className="justify-start overflow-x-auto overflow-y-hidden scrollbar-thin">
            <TabsTrigger value="monitoring" className="flex items-center gap-1 shrink-0 text-xs sm:text-sm px-3 sm:px-4">
              <Activity className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
              시스템 헬스
            </TabsTrigger>
            <TabsTrigger value="users" className="flex items-center gap-1 shrink-0 text-xs sm:text-sm px-3 sm:px-4">
              <Users className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
              사용자 관리
            </TabsTrigger>
            <TabsTrigger value="dlq" className="flex items-center gap-1 shrink-0 text-xs sm:text-sm px-3 sm:px-4">
              <Inbox className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
              DLQ 관리
              {dlqTotal > 0 && (
                <Badge variant="destructive" className="ml-1 h-5 min-w-[20px] px-1 text-[10px]">{dlqTotal}</Badge>
              )}
            </TabsTrigger>
            <TabsTrigger value="maintenance" className="flex items-center gap-1 shrink-0 text-xs sm:text-sm px-3 sm:px-4">
              <Settings className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
              유지보수
            </TabsTrigger>
          </TabsList>
          <div className="flex items-center gap-2 shrink-0">
            <span className="text-xs text-muted-foreground">Auto-refresh</span>
            <Button
              variant={autoRefresh ? 'default' : 'outline'}
              size="sm"
              className="h-7 px-2 text-xs"
              onClick={() => setAutoRefresh(prev => !prev)}
            >
              {autoRefresh ? 'ON' : 'OFF'}
            </Button>
          </div>
        </div>
        {/* ═══ 시스템 헬스 Tab (overview + system health + circuit breaker) ═══ */}
        <TabsContent value="monitoring" className="mt-0 space-y-4">
          <div className="grid gap-6 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>서비스 상태</CardTitle>
                <CardDescription>모든 마이크로서비스의 상태</CardDescription>
              </CardHeader>
              <CardContent>
                {healthLoading ? (
                  <div className="space-y-3">{[1, 2, 3, 4].map(i => <div key={i} className="h-12 bg-muted animate-pulse rounded" />)}</div>
                ) : (
                  <AdminServiceStatusGrid />
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>시스템 정보</CardTitle>
                <CardDescription>서버 및 환경 세부정보</CardDescription>
              </CardHeader>
              <CardContent>
                {systemLoading ? (
                  <div className="space-y-3">{[1, 2, 3, 4].map(i => <div key={i} className="h-4 bg-muted animate-pulse rounded" />)}</div>
                ) : (
                  <div className="space-y-3 text-sm">
                    <div className="flex items-center justify-between">
                      <span className="text-muted-foreground">버전</span>
                      <span className="font-mono">{systemInfo?.version || '1.0.0'}</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-muted-foreground">환경</span>
                      <Badge variant="secondary">{systemInfo?.environment || 'development'}</Badge>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-muted-foreground">서비스 이름</span>
                      <span className="font-mono">{systemInfo?.service_name || 'KIS Trading Platform'}</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-muted-foreground">시작 시간</span>
                      <span className="font-mono">{systemInfo?.start_time ? new Date(systemInfo.start_time).toLocaleString() : 'N/A'}</span>
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          {/* KIS 장 상태 */}
          {(kisMarketTime || kisHoliday) && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm flex items-center gap-2">
                  <Clock className="h-4 w-4" />
                  KIS 장 상태
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-sm">
                {kisMarketTime && (
                  <div className="flex items-center gap-3 flex-wrap">
                    <Badge variant={kisMarketTime.is_open ? 'default' : 'secondary'}>
                      {kisMarketTime.is_open ? '장중' : '장마감'}
                    </Badge>
                    {!!kisMarketTime.market_time && <span className="text-muted-foreground font-mono">{String(kisMarketTime.market_time)}</span>}
                  </div>
                )}
                {Array.isArray(kisHoliday) && kisHoliday.length > 0 && (
                  <div>
                    <span className="text-xs text-muted-foreground">예정 휴장일: </span>
                    <span className="text-xs font-mono">
                      {kisHoliday.slice(0, 5).map((h: Record<string, string>) => h.bass_dt || h.date).filter(Boolean).join(', ')}
                    </span>
                  </div>
                )}
              </CardContent>
            </Card>
          )}

          {/* System Health Dashboard inline */}
          <ErrorBoundary name="SystemHealthDashboard">
            <SystemHealthDashboard />
          </ErrorBoundary>

          {/* Circuit Breaker Panel — spec requires in 시스템 헬스 tab */}
          <ErrorBoundary name="CircuitBreakerPanel">
            <CircuitBreakerControlPanel />
          </ErrorBoundary>
        </TabsContent>

        {/* ═══ 사용자 관리 Tab ═══ */}
        <TabsContent value="users" className="mt-0">
          <ErrorBoundary name="AdminUsersTab">
            <AdminUsersTab />
          </ErrorBoundary>
        </TabsContent>

        {/* ═══ DLQ 관리 Tab (standalone per spec) ═══ */}
        <TabsContent value="dlq" className="mt-0">
          <ErrorBoundary name="AdminDLQTab">
            <AdminDLQTab />
          </ErrorBoundary>
        </TabsContent>

        {/* ═══ 유지보수 Tab (maintenance + config + crawler) ═══ */}
        <TabsContent value="maintenance" className="mt-0 space-y-4">
          <ErrorBoundary name="AdminMaintenanceTab">
            <AdminMaintenanceTab />
          </ErrorBoundary>
          <ErrorBoundary name="AdminConfigTab">
            <AdminConfigTab />
          </ErrorBoundary>
          <ErrorBoundary name="CrawlerAdminTab">
            <CrawlerAdminTab />
          </ErrorBoundary>
        </TabsContent>
      </Tabs>

      {/* Confirm Dialog for dangerous operations */}
      <AlertDialog open={!!confirmAction} onOpenChange={(open) => { if (!open) setConfirmAction(null) }}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{confirmAction?.title}</AlertDialogTitle>
            <AlertDialogDescription>{confirmAction?.description}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>취소</AlertDialogCancel>
            <AlertDialogAction onClick={() => { confirmAction?.onConfirm(); setConfirmAction(null) }}>
              확인
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

// =====================================
// Crawler extracted sub-components
// =====================================

function SchedulerContent(props: Readonly<{
  loading: boolean; error: boolean
  status: ReturnType<typeof useCrawlerScheduler>['data']
  onTrigger: (id: string) => void; triggerPending: boolean
}>) {
  if (props.loading) {
    return <div className="space-y-2">{[1, 2, 3].map(i => <div key={i} className="h-10 bg-muted animate-pulse rounded" />)}</div>
  }
  if (props.error) {
    return <p className="text-sm text-destructive">크롤러 연결 실패 (포트 28002)</p>
  }
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2 mb-3">
        <div className={cn('h-2 w-2 rounded-full', props.status?.running ? 'bg-green-500 animate-pulse' : 'bg-red-500')} />
        <span className="text-sm font-medium">{props.status?.running ? '실행 중' : '중지됨'}</span>
      </div>
      {props.status?.tasks?.map(task => (
        <div key={task.task_id} className="flex items-center justify-between p-2 border rounded text-sm">
          <div>
            <p className="font-medium">{task.name}</p>
            <p className="text-xs text-muted-foreground">
              {task.last_run ? relativeTime(task.last_run) : '실행 기록 없음'}
            </p>
          </div>
          <Button variant="outline" size="sm" disabled={props.triggerPending} onClick={() => props.onTrigger(task.task_id)}>
            실행
          </Button>
        </div>
      )) ?? <p className="text-sm text-muted-foreground">태스크 없음</p>}
    </div>
  )
}

function PipelineRunsContent(props: Readonly<{
  loading: boolean; error: boolean
  runs: ReturnType<typeof usePipelineRuns>['data']
  onRetry: () => void
}>) {
  if (props.loading) {
    return <div className="space-y-2">{[1, 2, 3].map(i => <div key={i} className="h-8 bg-muted animate-pulse rounded" />)}</div>
  }
  if (props.error) {
    return (
      <div className="flex items-center justify-center gap-2 py-8 text-sm text-destructive">
        <AlertTriangle className="h-4 w-4" />파이프라인 이력 조회 실패
        <Button variant="outline" size="sm" onClick={props.onRetry}>재시도</Button>
      </div>
    )
  }
  if ((props.runs?.runs?.length ?? 0) === 0) {
    return <p className="text-sm text-muted-foreground">실행 이력 없음</p>
  }
  return (
    <div className="overflow-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            <th className="pb-2">실행일</th><th className="pb-2">상태</th><th className="pb-2">추천 수</th><th className="pb-2">소요시간</th>
          </tr>
        </thead>
        <tbody>
          {props.runs?.runs?.map(run => (
            <tr key={run.run_id} className="border-b">
              <td className="py-2">{new Date(run.run_date).toLocaleString()}</td>
              <td className="py-2">
                <Badge variant={run.status === 'completed' ? 'default' : 'destructive'}>{run.status}</Badge>
              </td>
              <td className="py-2">{run.recommendation_count}개</td>
              <td className="py-2">{run.duration_seconds ? `${run.duration_seconds}초` : '-'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// =====================================
// Crawler Admin Tab Component
// =====================================

function CrawlerAdminTab() {
  const { data: schedulerStatus, isLoading: schedulerLoading, isError: schedulerError } = useCrawlerScheduler({
    refetchInterval: 10_000,
  })

  const { data: pipelineRuns, isLoading: runsLoading, isError: runsError, refetch: refetchRuns } = usePipelineRuns({
    staleTime: 15_000,
  })

  const { data: newsHealth } = useCrawlerNewsHealth()

  const triggerTaskMutation = useTriggerCrawlerTask({
    onSuccess: () => toast.success('태스크 트리거 성공'),
    onError: () => toast.error('태스크 트리거 실패'),
  })

  const runPipelineMutation = useRunRecommendationPipeline({
    onSuccess: () => toast.success('추천 파이프라인 실행 시작'),
    onError: () => toast.error('파이프라인 실행 실패'),
  })

  const triggerCrawlMutation = useTriggerNewsCrawl({
    onSuccess: () => toast.success('뉴스 크롤링 트리거 성공'),
    onError: () => toast.error('뉴스 크롤링 트리거 실패'),
  })

  return (
    <div className="grid gap-6 md:grid-cols-2">
      {/* Scheduler Status */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Clock className="h-5 w-5" />
            스케줄러 상태
          </CardTitle>
          <CardDescription>크롤러 스케줄러 태스크 현황</CardDescription>
        </CardHeader>
        <CardContent>
          <SchedulerContent
            loading={schedulerLoading} error={schedulerError} status={schedulerStatus}
            onTrigger={(id) => triggerTaskMutation.mutate(id)} triggerPending={triggerTaskMutation.isPending}
          />
        </CardContent>
      </Card>

      {/* Pipeline Controls */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Activity className="h-5 w-5" />
            파이프라인 관리
          </CardTitle>
          <CardDescription>추천 파이프라인 및 뉴스 크롤링</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex gap-2">
            <Button
              onClick={() => runPipelineMutation.mutate()}
              disabled={runPipelineMutation.isPending}
              className="flex-1"
            >
              {runPipelineMutation.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
              추천 파이프라인 실행
            </Button>
            <Button
              variant="outline"
              onClick={() => triggerCrawlMutation.mutate()}
              disabled={triggerCrawlMutation.isPending}
              className="flex-1"
            >
              {triggerCrawlMutation.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
              뉴스 크롤링 실행
            </Button>
          </div>

          {newsHealth && (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <CheckCircle2 className="h-4 w-4 text-green-500" />
              뉴스 인덱스: {newsHealth.indexed_count ?? '?'}건 저장
            </div>
          )}
        </CardContent>
      </Card>

      {/* Pipeline Run History */}
      <Card className="md:col-span-2">
        <CardHeader>
          <CardTitle>파이프라인 실행 이력</CardTitle>
          <CardDescription>최근 추천 파이프라인 실행 기록</CardDescription>
        </CardHeader>
        <CardContent>
          <PipelineRunsContent loading={runsLoading} error={runsError} runs={pipelineRuns} onRetry={() => refetchRuns()} />
        </CardContent>
      </Card>
    </div>
  )
}
