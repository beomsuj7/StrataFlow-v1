import React from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '../ui/card'
import { Activity, CheckCircle, XCircle, Clock, AlertCircle, Database, Wifi } from 'lucide-react'
import { useServiceStatus, type ConnectionStatus } from '@/stores/connection-store'
import { Badge } from '../ui/badge'
import { cn } from '@/lib/utils'

/* -- helper maps (no nested ternaries) -- */

type StatusLevel = 'healthy' | 'unavailable' | 'unknown'

function resolveLevel(status: string | undefined): StatusLevel {
  if (status === 'ok' || status === 'healthy') return 'healthy'
  if (status === 'unavailable' || status === 'error') return 'unavailable'
  return 'unknown'
}

const BADGE_VARIANT: Record<StatusLevel, 'default' | 'destructive' | 'secondary'> = {
  healthy: 'default',
  unavailable: 'destructive',
  unknown: 'secondary',
}

const BADGE_LABEL: Record<StatusLevel, string> = {
  healthy: '정상',
  unavailable: '비활성',
  unknown: '알 수 없음',
}

const ICON_BG: Record<StatusLevel, string> = {
  healthy: 'bg-green-100 dark:bg-green-900/30',
  unavailable: 'bg-red-100 dark:bg-red-900/30',
  unknown: 'bg-amber-100 dark:bg-amber-900/30',
}

const STATUS_DESC: Record<StatusLevel, string> = {
  healthy: '데이터 수집 서비스 정상 동작 중',
  unavailable: '크롤러 서비스에 연결할 수 없습니다',
  unknown: '상태를 확인할 수 없습니다',
}

const WIFI_COLOR: Record<StatusLevel, string> = {
  healthy: 'text-green-500',
  unavailable: 'text-red-500',
  unknown: 'text-muted-foreground',
}

const CONN_TEXT_COLOR: Record<StatusLevel, string> = {
  healthy: 'text-green-600 dark:text-green-400',
  unavailable: 'text-red-600 dark:text-red-400',
  unknown: 'text-muted-foreground',
}

function StatusIcon({ level }: Readonly<{ level: StatusLevel }>) {
  switch (level) {
    case 'healthy':
      return <CheckCircle className="h-5 w-5 text-green-600 dark:text-green-400" />
    case 'unavailable':
      return <XCircle className="h-5 w-5 text-red-600 dark:text-red-400" />
    default:
      return <Activity className="h-5 w-5 text-amber-600 dark:text-amber-400" />
  }
}

/* -- error card (extracted to reduce parent complexity) -- */

function CrawlerErrorCard({ error }: Readonly<{ error: unknown }>) {
  const message = error instanceof Error ? error.message : '크롤러 상태를 불러오지 못했습니다'
  return (
    <Card data-testid="crawler-status">
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="flex items-center gap-2">
          <Database className="h-4 w-4 text-muted-foreground" />
          크롤러 상태
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="flex items-center gap-3">
          <div className="rounded-full bg-red-100 dark:bg-red-900/30 p-2">
            <AlertCircle className="h-5 w-5 text-red-600 dark:text-red-400" />
          </div>
          <div>
            <div className="text-sm font-medium text-red-600 dark:text-red-400">연결 오류</div>
            <div className="text-xs text-muted-foreground">{message}</div>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}

function resolveFromStore(cs: ConnectionStatus): StatusLevel {
  if (cs === 'connected') return 'healthy'
  if (cs === 'disconnected') return 'unavailable'
  return 'unknown'
}

/* -- main component -- */

export function CrawlerStatus() {
  const crawlerState = useServiceStatus('crawler')
  const level = resolveFromStore(crawlerState.status)
  const isLoading = crawlerState.lastChecked === null
  const CONN_LABEL: Record<StatusLevel, string> = { healthy: '연결됨', unavailable: '끊김', unknown: '끊김' }
  const connLabel = isLoading ? '...' : CONN_LABEL[level]

  return (
    <Card data-testid="crawler-status">
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="flex items-center gap-2">
          <Database className="h-4 w-4 text-muted-foreground" />
          크롤러 상태
        </CardTitle>
        <Badge variant={BADGE_VARIANT[level]}>
          {isLoading ? '확인 중' : BADGE_LABEL[level]}
        </Badge>
      </CardHeader>
      <CardContent>
        <div className="space-y-3">
          {/* Connection Status */}
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className={cn('rounded-full p-2', isLoading ? 'bg-muted' : ICON_BG[level])}>
                {isLoading
                  ? <Clock className="h-5 w-5 text-muted-foreground animate-pulse" />
                  : <StatusIcon level={level} />}
              </div>
              <div>
                <div className="text-sm font-medium">서비스 연결</div>
                <div className="text-xs text-muted-foreground">
                  {isLoading ? '상태 확인 중...' : STATUS_DESC[level]}
                </div>
              </div>
            </div>
          </div>

          {/* Service Info */}
          <div className="grid grid-cols-2 gap-2">
            <div className="rounded-lg bg-muted/50 p-2 text-center">
              <p className="text-xs text-muted-foreground">서비스</p>
              <p className="text-sm font-semibold">크롤러</p>
            </div>
            <div className="rounded-lg bg-muted/50 p-2 text-center">
              <p className="text-xs text-muted-foreground">연결</p>
              <div className="flex items-center justify-center gap-1">
                <Wifi className={cn('h-3.5 w-3.5', WIFI_COLOR[level])} />
                <p className={cn('text-sm font-semibold', CONN_TEXT_COLOR[level])}>
                  {connLabel}
                </p>
              </div>
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}