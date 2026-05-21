'use client'

import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { Activity, Clock, AlertCircle, CheckCircle, Cpu, Shield, Zap, RefreshCw, AlertTriangle } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useBotStatus, useBotMode, useBotRiskStatus } from '@/lib/hooks/use-queries'
import { useServiceStatus } from '@/stores/connection-store'

export interface BotStatusMonitorProps {
  className?: string
}

function formatUptime(seconds: number): string {
  if (seconds <= 0) return '--'
  const days = Math.floor(seconds / 86400)
  const hours = Math.floor((seconds % 86400) / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  if (days > 0) return `${days}d ${hours}h`
  if (hours > 0) return `${hours}h ${minutes}m`
  return `${minutes}m`
}

const STATUS_LABEL: Record<string, string> = {
  idle: '대기 중',
  running: '실행 중',
  stopped: '중지됨',
  error: '오류',
  initializing: '초기화 중',
  unknown: '알 수 없음',
}

const MODE_LABEL: Record<string, string> = {
  local: '로컬 시뮬레이션',
  paper: 'KIS 모의투자',
  live: 'KIS 실전투자',
}

export function BotStatusMonitor({ className }: BotStatusMonitorProps) {
  const botState = useServiceStatus('tradingBot')
  const { data: botStatus, refetch } = useBotStatus({
    refetchInterval: 30_000,
    enabled: botState.status !== 'disconnected',
  })
  const isLoading = botState.lastChecked === null
  const error = botState.status === 'disconnected'

  const { data: modeData } = useBotMode({
    refetchInterval: 10000,
  })

  const { data: riskStatus } = useBotRiskStatus({
    refetchInterval: 15_000,
    enabled: botState.status !== 'disconnected',
    refetchIntervalInBackground: false,
  })

  const status = botStatus?.status ?? 'unknown'
  const uptime = botStatus?.uptime ?? 0
  const activeStrategies = botStatus?.active_strategies ?? 0
  const mode = modeData?.mode ?? botStatus?.mode ?? 'paper'
  const isRunning = status.toLowerCase() === 'running'

  // Risk level calculation
  const riskLevel = (() => {
    if (!riskStatus) return 'unknown'
    const killSwitch = riskStatus.kill_switch
    const mdd = riskStatus.mdd_protection
    if (!killSwitch.trading_allowed || !mdd.trading_allowed) return 'critical'
    if (mdd.current_drawdown > mdd.warning_threshold_percentage) return 'warning'
    if (killSwitch.remaining_loss_budget < killSwitch.daily_loss_limit * 0.3) return 'warning'
    return 'normal'
  })()

  return (
    <div className={cn('rounded-lg border bg-card', className)} data-testid="bot-status-monitor">
      <div className="p-4 border-b">
        <div className="flex items-center justify-between">
          <h3 className="font-semibold flex items-center">
            <Activity className="h-5 w-5 mr-2 text-primary" />
            봇 상태 모니터
          </h3>
          <Badge
            variant={isRunning ? 'default' : status === 'error' ? 'destructive' : 'secondary'}
            className="text-xs"
          >
            {STATUS_LABEL[status] ?? status}
          </Badge>
        </div>
      </div>

      <div className="p-4 space-y-4">
        {isLoading ? (
          <div className="flex items-center justify-center py-6 text-muted-foreground text-sm">
            <Activity className="h-4 w-4 animate-spin mr-2" />
            봇 서비스에 연결 중…
          </div>
        ) : error ? (
          <div className="flex flex-col items-center justify-center py-6 gap-3">
            <div className="flex items-center text-muted-foreground text-sm">
              <AlertCircle className="h-4 w-4 mr-2 text-yellow-500" />
              봇 서비스에 연결할 수 없습니다
            </div>
            <Button variant="outline" size="sm" onClick={() => refetch()}>
              <RefreshCw className="h-3 w-3 mr-1" />
              다시 시도
            </Button>
          </div>
        ) : (
          <>
            {/* Status Indicator */}
            <div className="flex items-center gap-3">
              <div className={cn(
                'h-3 w-3 rounded-full',
                isRunning && 'bg-green-500 animate-pulse',
                status === 'idle' && 'bg-blue-400 dark:bg-blue-500',
                status === 'stopped' && 'bg-gray-400 dark:bg-gray-500',
                status === 'error' && 'bg-red-500 animate-pulse',
                status === 'initializing' && 'bg-yellow-500 animate-pulse',
                !['running', 'idle', 'stopped', 'error', 'initializing'].includes(status) && 'bg-gray-400 dark:bg-gray-500',
              )} />
              <span className="font-medium">{STATUS_LABEL[status] ?? status}</span>
            </div>

            {/* Metrics Grid */}
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
              <div className="p-3 rounded-md bg-muted/50 text-center">
                <Clock className="h-4 w-4 mx-auto text-muted-foreground mb-1" />
                <p className="text-xs text-muted-foreground">가동 시간</p>
                <p className="text-sm font-bold">{formatUptime(uptime)}</p>
              </div>
              <div className="p-3 rounded-md bg-muted/50 text-center">
                <Zap className="h-4 w-4 mx-auto text-muted-foreground mb-1" />
                <p className="text-xs text-muted-foreground">전략</p>
                <p className="text-sm font-bold">{activeStrategies}</p>
              </div>
              <div className="p-3 rounded-md bg-muted/50 text-center">
                <Shield className="h-4 w-4 mx-auto text-muted-foreground mb-1" />
                <p className="text-xs text-muted-foreground">모드</p>
                <p className={cn(
                  'text-sm font-bold',
                  mode === 'live' ? 'text-red-500 dark:text-red-400' : 'text-blue-500 dark:text-blue-400'
                )}>
                  {MODE_LABEL[mode] ?? mode}
                </p>
              </div>
              <div className={cn(
                'p-3 rounded-md text-center',
                riskLevel === 'critical' ? 'bg-red-500/10' : riskLevel === 'warning' ? 'bg-yellow-500/10' : 'bg-muted/50'
              )}>
                {riskLevel === 'critical' ? (
                  <AlertTriangle className="h-4 w-4 mx-auto text-red-500 mb-1" />
                ) : riskLevel === 'warning' ? (
                  <AlertTriangle className="h-4 w-4 mx-auto text-yellow-500 mb-1" />
                ) : (
                  <Shield className="h-4 w-4 mx-auto text-green-500 mb-1" />
                )}
                <p className="text-xs text-muted-foreground">리스크</p>
                <p className={cn(
                  'text-sm font-bold',
                  riskLevel === 'critical' ? 'text-red-500' : riskLevel === 'warning' ? 'text-yellow-500' : 'text-green-500'
                )}>
                  {riskLevel === 'critical' ? '위험' : riskLevel === 'warning' ? '주의' : riskLevel === 'unknown' ? '--' : '정상'}
                </p>
              </div>
            </div>

            {/* Risk Warning Banner */}
            {riskLevel === 'critical' && riskStatus && (
              <div className="flex items-center gap-2 p-2 rounded-md bg-red-500/10 border border-red-500/20 text-sm">
                <AlertTriangle className="h-4 w-4 text-red-500 shrink-0" />
                <span className="text-red-600 dark:text-red-400">
                  {!riskStatus.kill_switch.trading_allowed
                    ? `킬스위치 작동: 일일 손실 ${riskStatus.kill_switch.daily_total_pnl.toLocaleString()}원`
                    : `MDD 보호 작동: 현재 DD ${Number(riskStatus.mdd_protection.current_drawdown).toFixed(1)}%`}
                  {' — 거래가 차단되었습니다'}
                </span>
              </div>
            )}

            {/* Health Footer */}
            <div className="flex items-center justify-between text-xs text-muted-foreground pt-2 border-t">
              {isRunning ? (
                <div className="flex items-center gap-1 text-green-500 dark:text-green-400">
                  <CheckCircle className="h-3 w-3" />
                  <span>봇 정상</span>
                </div>
              ) : (
                <div className="flex items-center gap-1">
                  <Cpu className="h-3 w-3" />
                  <span>봇 대기 중</span>
                </div>
              )}
              <span>자동 새로고침 (30초)</span>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
