'use client'

import { useSystemConnections, useSystemAlerts, useSystemVersion } from '@/lib/hooks/use-queries'
import { useAllServices, type ServiceName, type ConnectionStatus } from '@/stores/connection-store'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Shield, CheckCircle, AlertTriangle, XCircle, Clock, Activity, Loader2, Database, Wifi, Server, Bell, Info } from 'lucide-react'
import { cn } from '@/lib/utils'
import { ErrorBoundary } from '@/components/errors/ErrorBoundary'

/**
 * System Status Page
 * 
 * Real-time system health monitoring with auto-refresh
 * 
 * API Integration:
 * - GET /health (healthCheck)
 * - GET /api/v1/system/connections (systemApi.getConnections)
 * - GET /api/v1/system/alerts (systemApi.getAlerts)
 */

type ServiceStatus = 'healthy' | 'degraded' | 'unhealthy'

const getStatusIcon = (status: ServiceStatus) => {
  switch (status) {
    case 'healthy':
      return <CheckCircle className="h-5 w-5 text-green-500" />
    case 'degraded':
      return <AlertTriangle className="h-5 w-5 text-yellow-500" />
    case 'unhealthy':
      return <XCircle className="h-5 w-5 text-red-500" />
    default:
      return <Activity className="h-5 w-5 text-gray-500 dark:text-gray-400" />
  }
}

const getStatusBadge = (status: ServiceStatus) => {
  switch (status) {
    case 'healthy':
      return <Badge variant="default" className="bg-green-500">정상</Badge>
    case 'degraded':
      return <Badge variant="secondary" className="bg-yellow-500">저하</Badge>
    case 'unhealthy':
      return <Badge variant="destructive">장애</Badge>
    default:
      return <Badge variant="outline">알 수 없음</Badge>
  }
}

const getAlertLevelColor = (level: string) => {
  switch (level.toLowerCase()) {
    case 'critical': return 'border-red-500 bg-red-50 dark:bg-red-950/20'
    case 'error': return 'border-red-400 bg-red-50/50 dark:bg-red-950/10'
    case 'warning': return 'border-yellow-500 bg-yellow-50 dark:bg-yellow-950/20'
    case 'info': return 'border-blue-500 bg-blue-50 dark:bg-blue-950/20'
    default: return 'border-gray-300 bg-gray-50 dark:bg-gray-800'
  }
}

const getAlertBadgeVariant = (level: string) => {
  switch (level.toLowerCase()) {
    case 'critical': return 'destructive' as const
    case 'error': return 'destructive' as const
    case 'warning': return 'secondary' as const
    default: return 'outline' as const
  }
}

export default function StatusPage() {
  return (
    <ErrorBoundary name="StatusPage">
      <StatusContent />
    </ErrorBoundary>
  )
}

function StatusContent() {
  // -- Connection store (centralized, single source of truth) --
  const allServices = useAllServices()

  const toServiceStatus = (cs: ConnectionStatus): ServiceStatus => {
    if (cs === 'connected') return 'healthy'
    if (cs === 'degraded') return 'degraded'
    if (cs === 'checking') return 'healthy' // optimistic while checking
    return 'unhealthy'
  }

  const services: { name: string; key: ServiceName; status: ServiceStatus; description: string }[] = [
    { name: 'API 서버', key: 'backend', status: toServiceStatus(allServices.backend.status), description: 'FastAPI REST 엔드포인트' },
    { name: '데이터베이스', key: 'database', status: toServiceStatus(allServices.database.status), description: 'PostgreSQL + TimescaleDB' },
    { name: 'Redis 캐시', key: 'redis', status: toServiceStatus(allServices.redis.status), description: '인메모리 캐시 레이어' },
    { name: 'Elasticsearch', key: 'elasticsearch', status: toServiceStatus(allServices.elasticsearch.status), description: '전문 검색 엔진' },
    { name: 'KIS API', key: 'kisApi', status: toServiceStatus(allServices.kisApi.status), description: '한국투자증권 연결' },
    { name: 'WebSocket', key: 'websocket', status: toServiceStatus(allServices.websocket.status), description: '실시간 데이터 스트림' },
    { name: '트레이딩 봇', key: 'tradingBot', status: toServiceStatus(allServices.tradingBot.status), description: '자동 매매 엔진' },
    { name: '크롤러', key: 'crawler', status: toServiceStatus(allServices.crawler.status), description: '데이터 수집 서비스' },
  ]

  const overallStatus: ServiceStatus = (() => {
    const statuses = services.map(s => s.status)
    if (statuses.every(s => s === 'healthy')) return 'healthy'
    if (statuses.some(s => s === 'unhealthy')) return 'unhealthy'
    return 'degraded'
  })()

  const isLoading = Object.values(allServices).every(s => s.lastChecked === null)

  // -- Still fetch connections & alerts for extra detail (shared React Query cache) --
  const { data: connectionsData, isLoading: connectionsLoading, isError: connectionsError } = useSystemConnections({
    refetchInterval: 30000,
    retry: 1,
  })

  // Fetch system alerts
  const { data: alertsData, isLoading: alertsLoading, isError: alertsError } = useSystemAlerts({ limit: 20 }, {
    refetchInterval: 60000,
    retry: 1,
  })

  // Fetch system version
  const { data: versionData } = useSystemVersion({
    staleTime: 5 * 60_000,
  })

  const lastCheckedTs = Math.max(...Object.values(allServices).map(s => s.lastChecked ?? 0))
  const lastUpdated = lastCheckedTs > 0 ? new Date(lastCheckedTs) : null

  return (
    <div className="space-y-4 sm:space-y-6" data-testid="status-page">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2" data-testid="status-header">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight flex items-center gap-2">
            <Shield className="h-5 w-5 sm:h-6 sm:w-6" />
            시스템 상태
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">
            모든 서비스 및 인프라의 실시간 모니터링
          </p>
        </div>
        {lastUpdated && (
          <div className="text-right">
            <p className="text-sm text-muted-foreground flex items-center gap-1 justify-end">
              <Clock className="h-4 w-4" />
              마지막 업데이트
            </p>
            <p className="text-sm font-medium">{lastUpdated.toLocaleTimeString()}</p>
          </div>
        )}
      </div>

      {/* Overall Status Banner */}
      <Card className={cn(
        'border-2',
        overallStatus === 'healthy' && 'border-green-500/50 bg-green-500/5',
        overallStatus === 'degraded' && 'border-yellow-500/50 bg-yellow-500/5',
        overallStatus === 'unhealthy' && 'border-red-500/50 bg-red-500/5'
      )}>
        <CardContent className="p-6">
          {isLoading ? (
            <div className="flex items-center gap-3">
              <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
              <div>
                <p className="text-xl font-semibold">시스템 상태 확인 중...</p>
                <p className="text-sm text-muted-foreground">모든 서비스를 확인하는 동안 잠시 기다려 주세요</p>
              </div>
            </div>
          ) : (
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                {getStatusIcon(overallStatus)}
                <div>
                  <p className="text-2xl font-bold">
                    {overallStatus === 'healthy' && '모든 시스템 정상 작동 중'}
                    {overallStatus === 'degraded' && '성능 저하 발생'}
                    {overallStatus === 'unhealthy' && '시스템 장애 발생'}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    {overallStatus === 'healthy' && '모든 서비스가 정상적으로 실행 중입니다'}
                    {overallStatus === 'degraded' && '일부 서비스에 문제가 발생했습니다'}
                    {overallStatus === 'unhealthy' && '핵심 서비스를 사용할 수 없습니다'}
                  </p>
                </div>
              </div>
              {getStatusBadge(overallStatus)}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Service Status Cards */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {services.map((service) => (
          <Card key={service.key} className="transition-all hover:shadow-lg">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between">
                <CardTitle className="text-base">{service.name}</CardTitle>
                {getStatusIcon(service.status as ServiceStatus)}
              </div>
              <CardDescription className="text-xs">{service.description}</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="flex items-center justify-between">
                {getStatusBadge(service.status as ServiceStatus)}
                {service.status === 'healthy' && (
                  <span className="text-sm text-muted-foreground">[OK] 온라인</span>
                )}
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Active Connections */}
      {connectionsLoading ? (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Wifi className="h-5 w-5" />
              활성 연결
            </CardTitle>
          </CardHeader>
          <CardContent><div className="h-20 bg-muted animate-pulse rounded" /></CardContent>
        </Card>
      ) : connectionsError ? (
        <Card className="border-destructive/30">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Wifi className="h-5 w-5" />
              활성 연결
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-sm text-destructive">연결 상태를 불러올 수 없습니다</p>
          </CardContent>
        </Card>
      ) : connectionsData && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Wifi className="h-5 w-5" />
              활성 연결
            </CardTitle>
            <CardDescription>모든 서비스의 커넥션 풀 상태</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
              {/* Database */}
              <div className="rounded-lg border p-4 space-y-2">
                <div className="flex items-center gap-2">
                  <Database className="h-4 w-4 text-blue-500" />
                  <span className="font-medium text-sm">데이터베이스</span>
                  <Badge variant={connectionsData.connections?.database?.status === 'connected' ? 'default' : 'destructive'} className="ml-auto text-xs">
                    {connectionsData.connections?.database?.status || 'unknown'}
                  </Badge>
                </div>
                <div className="text-xs text-muted-foreground space-y-1">
                  {connectionsData.connections?.database?.pool_size != null && (
                    <p>풀 크기: <span className="font-medium text-foreground">{connectionsData.connections.database.pool_size}</span></p>
                  )}
                  {connectionsData.connections?.database?.checked_in != null && (
                    <p>체크인: <span className="font-medium text-foreground">{connectionsData.connections.database.checked_in}</span></p>
                  )}
                  {connectionsData.connections?.database?.checked_out != null && (
                    <p>체크아웃: <span className="font-medium text-foreground">{connectionsData.connections.database.checked_out}</span></p>
                  )}
                </div>
              </div>

              {/* Redis */}
              <div className="rounded-lg border p-4 space-y-2">
                <div className="flex items-center gap-2">
                  <Server className="h-4 w-4 text-red-500" />
                  <span className="font-medium text-sm">레디스</span>
                  <Badge variant={connectionsData.connections?.redis?.status === 'connected' ? 'default' : 'destructive'} className="ml-auto text-xs">
                    {connectionsData.connections?.redis?.status || 'unknown'}
                  </Badge>
                </div>
                <div className="text-xs text-muted-foreground">
                  {connectionsData.connections?.redis?.connected_clients != null && (
                    <p>클라이언트: <span className="font-medium text-foreground">{connectionsData.connections.redis.connected_clients}</span></p>
                  )}
                </div>
              </div>

              {/* WebSocket */}
              <div className="rounded-lg border p-4 space-y-2">
                <div className="flex items-center gap-2">
                  <Activity className="h-4 w-4 text-green-500" />
                  <span className="font-medium text-sm">웹소켓</span>
                </div>
                <div className="text-xs text-muted-foreground">
                  <p>활성: <span className="font-medium text-foreground text-lg">{connectionsData.connections?.websocket?.active ?? 0}</span></p>
                </div>
              </div>

              {/* System TCP */}
              <div className="rounded-lg border p-4 space-y-2">
                <div className="flex items-center gap-2">
                  <Wifi className="h-4 w-4 text-purple-500" />
                  <span className="font-medium text-sm">시스템 TCP</span>
                </div>
                <div className="text-xs text-muted-foreground space-y-1">
                  {connectionsData.connections?.system?.tcp_established != null && (
                    <p>연결됨: <span className="font-medium text-foreground">{connectionsData.connections.system.tcp_established}</span></p>
                  )}
                  {connectionsData.connections?.system?.tcp_listen != null && (
                    <p>대기 중: <span className="font-medium text-foreground">{connectionsData.connections.system.tcp_listen}</span></p>
                  )}
                </div>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* System Alerts */}
      {alertsLoading ? (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Bell className="h-5 w-5" />
              시스템 알림
            </CardTitle>
          </CardHeader>
          <CardContent><div className="h-16 bg-muted animate-pulse rounded" /></CardContent>
        </Card>
      ) : alertsError ? (
        <Card className="border-destructive/30">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Bell className="h-5 w-5" />
              시스템 알림
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-sm text-destructive">시스템 알림을 불러올 수 없습니다</p>
          </CardContent>
        </Card>
      ) : alertsData && alertsData.alerts && alertsData.alerts.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Bell className="h-5 w-5" />
              시스템 알림
            </CardTitle>
            <CardDescription>
              {alertsData.count}개 알림 (전체 {alertsData.total}개 중)
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="space-y-3 max-h-[400px] overflow-y-auto">
              {alertsData.alerts.map((alert) => (
                <div
                  key={alert.id}
                  className={cn('p-3 rounded-lg border-l-4', getAlertLevelColor(alert.level))}
                >
                  <div className="flex items-start justify-between">
                    <div className="flex items-center gap-2">
                      <Badge variant={getAlertBadgeVariant(alert.level)} className="text-xs">
                        {alert.level.toUpperCase()}
                      </Badge>
                      <span className="text-xs text-muted-foreground">{alert.source}</span>
                    </div>
                    <span className="text-xs text-muted-foreground">
                      {new Date(alert.timestamp).toLocaleString()}
                    </span>
                  </div>
                  <p className="text-sm mt-1">{alert.message}</p>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Service Summary */}
      <Card>
        <CardHeader>
          <CardTitle>서비스 요약</CardTitle>
          <CardDescription>전체 상태: {overallStatus} | 업데이트: {lastUpdated ? lastUpdated.toLocaleTimeString() : '-'}</CardDescription>
        </CardHeader>
        <CardContent>
            <div className="grid gap-4 md:grid-cols-3">
              <div className="space-y-1">
                <p className="text-sm text-muted-foreground">정상 서비스</p>
                <p className="text-2xl font-bold text-emerald-500">
                  {services.filter(s => s.status === 'healthy').length}/{services.length}
                </p>
              </div>
              <div className="space-y-1">
                <p className="text-sm text-muted-foreground">비정상 서비스</p>
                <p className="text-2xl font-bold text-red-500">
                  {services.filter(s => s.status === 'unhealthy').length}
                </p>
              </div>
              <div className="space-y-1">
                <p className="text-sm text-muted-foreground">점검 주기</p>
                <p className="text-2xl font-bold">30초</p>
              </div>
            </div>
          </CardContent>
        </Card>

      {/* Auto-refresh Notice */}
      <div className="text-center text-sm text-muted-foreground space-y-1">
        <p>이 페이지는 30초마다 자동 새로고침되어 최신 상태를 표시합니다</p>
        {versionData && (
          <p className="flex items-center justify-center gap-1">
            <Info className="h-3 w-3" />
            {versionData.app_name} v{versionData.version} ({versionData.environment})
          </p>
        )}
      </div>
    </div>
  )
}
