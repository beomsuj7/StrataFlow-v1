'use client'

import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import type { RiskGuardrailStatus, BotSentimentResponse } from '@/lib/api/bot'
import { useBotStatus, useBotMode, useStartBot, useStopBot, useSetBotMode, useBotSentiment, useBotRiskStatus, useRecentLogs } from '@/lib/hooks/use-queries'
import { useServiceStatus } from '@/stores/connection-store'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Skeleton } from '@/components/ui/skeletons'
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogCancel,
  AlertDialogAction,
} from '@/components/ui/alert-dialog'
import Link from 'next/link'
import {
  Cpu,
  Play,
  Square,
  RefreshCw,
  Activity,
  Clock,
  Zap,
  Shield,
  ToggleLeft,
  ToggleRight,
  AlertTriangle,
  CheckCircle,
  XCircle,
  Settings,
  ShieldAlert,
  TrendingDown,
  Hand,
  ArrowLeftRight,
} from 'lucide-react'
import toast from 'react-hot-toast'
import { ErrorBoundary } from '@/components/errors/ErrorBoundary'
import { StockLabel } from '@/components/ui/stock-label'

// ==========================================
// Helpers
// ==========================================

function formatUptime(seconds: number): string {
  if (seconds <= 0) return '--'
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = seconds % 60
  if (h > 0) return `${h}h ${m}m ${s}s`
  if (m > 0) return `${m}m ${s}s`
  return `${s}s`
}

function statusColor(status: string): string {
  switch (status.toLowerCase()) {
    case 'running': return 'bg-green-500'
    case 'stopped': return 'bg-red-500'
    case 'initializing': return 'bg-yellow-500'
    case 'stopping': return 'bg-orange-500'
    default: return 'bg-muted-foreground'
  }
}

function statusBadgeVariant(status: string): 'default' | 'secondary' | 'destructive' | 'outline' {
  switch (status.toLowerCase()) {
    case 'running': return 'default'
    case 'stopped': return 'destructive'
    default: return 'secondary'
  }
}

// ==========================================
// Sub-Components
// ==========================================

function BotStatusCard({ status, mode, uptime, activeStrategies, isLoading, modeLoading, modeError }: {
  status: string
  mode: string
  uptime: number
  activeStrategies: number
  isLoading: boolean
  modeLoading?: boolean
  modeError?: boolean
}) {
  if (isLoading) {
    return (
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        {[...Array(4)].map((_, i) => (
          <Card key={i}><CardContent className="pt-6"><Skeleton className="h-12 w-full" /></CardContent></Card>
        ))}
      </div>
    )
  }
  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
      <Card>
        <CardContent className="pt-6">
          <div className="flex items-center gap-3">
            <div className={`w-3 h-3 rounded-full ${statusColor(status)} animate-pulse`} />
            <div>
              <p className="text-sm text-muted-foreground">상태</p>
              <p className="text-xl font-bold">{({'running': '실행 중', 'stopped': '중지됨', 'initializing': '초기화 중', 'error': '오류'} as Record<string, string>)[status] ?? status}</p>
            </div>
          </div>
        </CardContent>
      </Card>
      <Card className={modeError ? 'border-yellow-500/50' : ''}>
        <CardContent className="pt-6">
          <div className="flex items-center gap-3">
            <Shield className="h-5 w-5 text-muted-foreground" />
            <div>
              <p className="text-sm text-muted-foreground">트레이딩 모드</p>
              {modeLoading ? (
                <Skeleton className="h-7 w-16 mt-0.5" />
              ) : modeError ? (
                <p className="text-lg font-bold text-yellow-600 dark:text-yellow-400 flex items-center gap-1">
                  <AlertTriangle className="h-4 w-4" /> 확인 불가
                </p>
              ) : (
                <p className="text-xl font-bold">{({'live': 'KIS 실전투자', 'paper': 'KIS 모의투자', 'local': '로컬 시뮬레이션'} as Record<string, string>)[mode] ?? mode}</p>
              )}
            </div>
          </div>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="pt-6">
          <div className="flex items-center gap-3">
            <Clock className="h-5 w-5 text-muted-foreground" />
            <div>
              <p className="text-sm text-muted-foreground">가동 시간</p>
              <p className="text-xl font-bold">{formatUptime(uptime)}</p>
            </div>
          </div>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="pt-6">
          <div className="flex items-center gap-3">
            <Zap className="h-5 w-5 text-muted-foreground" />
            <div>
              <p className="text-sm text-muted-foreground">활성 전략</p>
              <p className="text-xl font-bold">{activeStrategies}</p>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}

function ControlPanel({ status, mode, onStart, onStop, onModeSwitch, isStarting, isStopping, isSwitching }: {
  status: string
  mode: string
  onStart: () => void
  onStop: () => void
  onModeSwitch: () => void
  isStarting: boolean
  isStopping: boolean
  isSwitching: boolean
}) {
  const isRunning = status.toLowerCase() === 'running'

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Settings className="h-5 w-5" />
          봇 제어판
        </CardTitle>
        <CardDescription>트레이딩 봇 시작, 중지 및 설정</CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        {/* Start / Stop */}
        <div>
          <h4 className="text-sm font-medium mb-3">전원 제어</h4>
          <div className="flex gap-3">
            <Button
              onClick={onStart}
              disabled={isRunning || isStarting}
              className="flex items-center gap-2"
              variant="default"
              aria-label="봇 시작"
            >
              {isStarting ? <RefreshCw className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
              {isStarting ? '시작 중…' : '봇 시작'}
            </Button>
            <Button
              onClick={onStop}
              disabled={!isRunning || isStopping}
              variant="destructive"
              className="flex items-center gap-2"
              aria-label="봇 정지"
            >
              {isStopping ? <RefreshCw className="h-4 w-4 animate-spin" /> : <Square className="h-4 w-4" />}
              {isStopping ? '정지 중…' : '봇 정지'}
            </Button>
          </div>
        </div>

        {/* Mode Switch */}
        <div>
          <h4 className="text-sm font-medium mb-3">트레이딩 모드</h4>
          <div className="flex items-center gap-4">
            <Button
              onClick={onModeSwitch}
              disabled={isSwitching}
              variant="outline"
              className="flex items-center gap-2"
              aria-label="트레이딩 모드 전환"
            >
              {mode === 'paper'
                ? <ToggleLeft className="h-4 w-4 text-blue-500 dark:text-blue-400" />
                : <ToggleRight className="h-4 w-4 text-red-500 dark:text-red-400" />}
              {isSwitching ? '전환 중…' : mode === 'paper' ? '라이브로 전환' : '모의로 전환'}
            </Button>
            <div className="flex items-center gap-2">
              <Badge variant={mode === 'live' ? 'destructive' : 'secondary'}>
                {mode === 'paper' ? '🧪 모의 트레이딩' : '🔴 라이브 트레이딩'}
              </Badge>
              {mode === 'live' && (
                <span className="text-xs text-destructive flex items-center gap-1">
                  <AlertTriangle className="h-3 w-3" />
                  실제 자금 위험
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Safety Info */}
        <div className="bg-muted rounded-lg p-4">
          <h4 className="text-sm font-medium mb-2 flex items-center gap-2">
            <Shield className="h-4 w-4" />
            안전 참고사항
          </h4>
          <ul className="text-xs text-muted-foreground space-y-1">
            <li>• 모의 모드는 가상 트레이딩 엔진을 사용합니다 -- 실제 주문이 실행되지 않습니다</li>
            <li>• 라이브 모드는 KIS 브로커 API로 주문을 전송합니다 -- 주의해서 사용하세요</li>
            <li>• 봇은 설정에서 구성된 모든 위험 관리 한도를 준수합니다</li>
            <li>• 모드를 변경하기 전에 봇을 정상적으로 중지하세요</li>
          </ul>
        </div>
      </CardContent>
    </Card>
  )
}

function ActivityLog() {
  const { data: logsData, isLoading, isError } = useRecentLogs({ limit: 15 })

  const logs = logsData?.logs ?? []

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Activity className="h-5 w-5" />
          최근 활동
        </CardTitle>
        <CardDescription>최신 시스템 로그 및 이벤트</CardDescription>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <div className="space-y-3">
            {[1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-12 w-full rounded-md" />
            ))}
          </div>
        ) : isError ? (
          <div className="flex items-center gap-2 p-4 rounded-lg bg-destructive/10 text-destructive text-sm">
            <XCircle className="h-4 w-4 shrink-0" />
            활동 로그를 불러올 수 없습니다
          </div>
        ) : logs.length === 0 ? (
          <div className="text-center py-8">
            <p className="text-sm text-muted-foreground mb-3">
              최근 활동이 없습니다. 봇을 시작하면 이벤트가 여기에 표시됩니다.
            </p>
            <Link href="/strategy">
              <Button variant="outline" size="sm">전략 설정</Button>
            </Link>
          </div>
        ) : (
          <div className="space-y-2 max-h-80 overflow-y-auto scrollbar-hide">
            {logs.map((log, i) => (
              <div key={`${log.timestamp}-${log.level}-${i}`} className="flex items-start gap-3 p-2 rounded-md bg-muted/50">
                {(log.level === 'INFO') && <CheckCircle className="h-4 w-4 text-blue-500 dark:text-blue-400 shrink-0 mt-0.5" />}
                {(log.level === 'WARNING') && <AlertTriangle className="h-4 w-4 text-yellow-500 dark:text-yellow-400 shrink-0 mt-0.5" />}
                {(log.level === 'ERROR' || log.level === 'CRITICAL') && <XCircle className="h-4 w-4 text-red-500 dark:text-red-400 shrink-0 mt-0.5" />}
                <div className="flex-1 min-w-0">
                  <p className="text-sm truncate">{log.message}</p>
                  <p className="text-xs text-muted-foreground">
                    {log.module && <span className="font-mono mr-2">{log.module}</span>}
                    {new Date(log.timestamp).toLocaleString('ko-KR')}
                  </p>
                </div>
                <Badge
                  variant={log.level === 'ERROR' || log.level === 'CRITICAL' ? 'destructive' : log.level === 'WARNING' ? 'secondary' : 'outline'}
                  className="text-[10px] shrink-0"
                >
                  {log.level}
                </Badge>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

// ==========================================
// Main Page
// ==========================================

export default function BotManagementPage() {
  return (
    <ErrorBoundary name="BotManagementPage">
      <BotManagementContent />
    </ErrorBoundary>
  )
}

function BotManagementContent() {
  const queryClient = useQueryClient()
  const botState = useServiceStatus('tradingBot')

  // Queries -- centralized hooks
  const statusQuery = useBotStatus({
    refetchInterval: 30000,
    enabled: botState.status !== 'disconnected',
  })

  const modeQuery = useBotMode({
    refetchInterval: 10000,
  })

  const botStatus = statusQuery.data?.status ?? 'unknown'
  const botMode = modeQuery.data?.mode ?? (modeQuery.isError ? 'unknown' : 'paper')
  const modeLoading = modeQuery.isLoading
  const modeError = modeQuery.isError
  const botUptime = statusQuery.data?.uptime ?? 0
  const activeStrategies = statusQuery.data?.active_strategies ?? 0

  // Mutations -- centralized hooks
  const startMutation = useStartBot()
  const stopMutation = useStopBot()
  const modeMutation = useSetBotMode()

  const [showLiveModeDialog, setShowLiveModeDialog] = useState(false)

  const handleModeSwitch = () => {
    if (modeError) {
      toast.error('현재 모드를 확인할 수 없어 모드 전환이 불가합니다. 새로고침 후 시도하세요.')
      return
    }
    const newMode = botMode === 'paper' ? 'live' : 'paper'
    if (newMode === 'live') {
      setShowLiveModeDialog(true)
      return
    }
    modeMutation.mutate(newMode, {
      onSuccess: (data) => toast.success(data.message || '모드 전환됨'),
      onError: () => toast.error('모드 전환 실패'),
    })
  }

  const confirmLiveMode = () => {
    modeMutation.mutate('live', {
      onSuccess: (data) => toast.success(data.message || '모드 전환됨'),
      onError: () => toast.error('모드 전환 실패'),
    })
    setShowLiveModeDialog(false)
  }

  return (
    <div className="space-y-4 sm:space-y-6 animate-in fade-in duration-500" data-testid="bot-page">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2" data-testid="bot-header">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight flex items-center gap-2">
            <Cpu className="h-5 w-5 sm:h-6 sm:w-6" />
            봇 관리
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">
            AI 트레이딩 봇을 제어하고 모니터링하세요
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => {
            statusQuery.refetch()
            modeQuery.refetch()
          }}
          className="flex items-center gap-2"
          aria-label="봇 상태 새로고침"
        >
          <RefreshCw className="h-4 w-4" />
          새로고침
        </Button>
      </div>

      {/* Error Banner */}
      {statusQuery.isError && (
        <div className="flex items-center gap-3 p-4 rounded-lg border border-destructive/50 bg-destructive/10 text-destructive">
          <XCircle className="h-5 w-5 flex-shrink-0" />
          <div className="flex-1">
            <p className="font-medium text-sm">봇 서비스에 연결할 수 없습니다</p>
            <p className="text-xs opacity-80">포트 28003의 TradingBot 서비스가 중단되었을 수 있습니다. Docker 컨테이너를 확인하세요.</p>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => statusQuery.refetch()}
            className="text-destructive border-destructive/30 hover:bg-destructive/10"
          >
            다시 시도
          </Button>
        </div>
      )}

      {/* Mode Error Banner */}
      {modeError && !statusQuery.isError && (
        <div className="flex items-center gap-3 p-4 rounded-lg border border-yellow-500/50 bg-yellow-500/10 text-yellow-700 dark:text-yellow-400">
          <AlertTriangle className="h-5 w-5 flex-shrink-0" />
          <div className="flex-1">
            <p className="font-medium text-sm">트레이딩 모드를 확인할 수 없습니다</p>
            <p className="text-xs opacity-80">현재 모드(모의투자/실전투자)를 확인할 수 없습니다. 모드 전환 전에 반드시 확인하세요.</p>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => modeQuery.refetch()}
            className="text-yellow-700 dark:text-yellow-400 border-yellow-500/30 hover:bg-yellow-500/10"
          >
            다시 시도
          </Button>
        </div>
      )}

      {/* Status Cards */}
      <BotStatusCard
        status={botStatus}
        mode={botMode}
        uptime={botUptime}
        activeStrategies={activeStrategies}
        isLoading={statusQuery.isLoading}
        modeLoading={modeLoading}
        modeError={modeError}
      />

      {/* Market Hours Note */}
      {botStatus === 'running' && (() => {
        const now = new Date()
        const kst = new Date(now.toLocaleString('en-US', { timeZone: 'Asia/Seoul' }))
        const h = kst.getHours(), m = kst.getMinutes(), d = kst.getDay()
        const inMarket = d >= 1 && d <= 5 && (h > 9 || (h === 9 && m >= 0)) && (h < 15 || (h === 15 && m <= 30))
        return !inMarket ? (
          <div className="flex items-center gap-2 p-3 rounded-lg bg-blue-500/10 text-blue-700 dark:text-blue-400 text-sm">
            <Clock className="h-4 w-4 shrink-0" />
            현재 장 마감 시간입니다. 봇은 대기 상태이며 장 시작 시 자동으로 매매를 재개합니다.
          </div>
        ) : null
      })()}

      {/* Tabs: Control / Activity / Sentiment / Risk */}
      <Tabs defaultValue="control" className="space-y-4">
        <TabsList className="grid w-full grid-cols-4 max-w-2xl">
          <TabsTrigger value="control">제어판</TabsTrigger>
          <TabsTrigger value="activity">활동 로그</TabsTrigger>
          <TabsTrigger value="sentiment">센티멘트</TabsTrigger>
          <TabsTrigger value="risk">리스크 가드레일</TabsTrigger>
        </TabsList>

        <TabsContent value="control">
          <ControlPanel
            status={botStatus}
            mode={botMode}
            onStart={() => startMutation.mutate(undefined, {
              onSuccess: (data) => toast.success(data.message || '봇 시작됨'),
              onError: () => toast.error('봇 시작 실패'),
            })}
            onStop={() => stopMutation.mutate(undefined, {
              onSuccess: (data) => toast.success(data.message || '봇 중지됨'),
              onError: () => toast.error('봇 중지 실패'),
            })}
            onModeSwitch={handleModeSwitch}
            isStarting={startMutation.isPending}
            isStopping={stopMutation.isPending}
            isSwitching={modeMutation.isPending}
          />
        </TabsContent>

        <TabsContent value="activity">
          <ActivityLog />
        </TabsContent>

        <TabsContent value="sentiment">
          <SentimentPanel />
        </TabsContent>

        <TabsContent value="risk">
          <RiskGuardrailsPanel />
        </TabsContent>
      </Tabs>

      {/* Live Mode Confirmation Dialog */}
      <AlertDialog open={showLiveModeDialog} onOpenChange={setShowLiveModeDialog}>
        <AlertDialogContent data-testid="live-mode-dialog">
          <AlertDialogHeader>
            <AlertDialogTitle>[WARN] KIS 실전투자 모드 전환</AlertDialogTitle>
            <AlertDialogDescription>
              실전투자 모드로 전환하시겠습니까? KIS 브로커 API를 사용하여 실제 주문이 실행됩니다.
              이 작업은 실제 자산에 영향을 미칩니다.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>돌아가기</AlertDialogCancel>
            <AlertDialogAction
              onClick={confirmLiveMode}
              className="bg-red-600 hover:bg-red-700 text-white"
            >
              실전투자 전환
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* Connection Status Footer */}
      <Card data-testid="bot-connection-footer">
        <CardContent className="pt-4">
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted-foreground">
              봇 서비스: <code className="text-xs bg-muted px-1.5 py-0.5 rounded">TradingBot (port 28003)</code>
            </span>
            <Badge variant={botState.status === 'connected' ? 'default' : botState.status === 'disconnected' ? 'destructive' : 'outline'}>
              {botState.status === 'connected' ? '연결됨' : botState.status === 'disconnected' ? '연결 안 됨' : botState.status === 'checking' ? '확인 중...' : '불안정'}
            </Badge>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}

// ==========================================
// Sentiment Panel -- Crawler pipeline sentiment cache
// ==========================================

function SentimentPanel() {
  const { data, isLoading } = useBotSentiment({
    refetchInterval: 30000,
  })

  if (isLoading) return <Skeleton className="h-40" />

  const symbols = data?.symbols ?? []

  return (
    <Card data-testid="sentiment-panel">
      <CardHeader className="pb-3">
        <CardTitle className="text-sm">센티멘트 캐시 ({symbols.length}종목)</CardTitle>
        <CardDescription className="text-xs">
          크롤러 파이프라인 추천 기반 &middot; 갱신: {data?.updated_at ? new Date(data.updated_at).toLocaleString('ko-KR') : '--'}
        </CardDescription>
      </CardHeader>
      <CardContent>
        {symbols.length === 0 ? (
          <p className="text-sm text-muted-foreground">센티멘트 데이터 없음 (봇 실행 후 자동 갱신)</p>
        ) : (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-2">
            {symbols.map((s) => (
              <div
                key={s.symbol}
                className="flex items-center justify-between rounded-md border px-3 py-2 text-xs"
              >
                <StockLabel symbol={s.symbol} className="font-medium" />
                <Badge variant={s.positive_prob >= 0.85 ? 'default' : s.positive_prob >= 0.7 ? 'secondary' : 'outline'}>
                  {Number(s.positive_prob * 100).toFixed(1)}%
                </Badge>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

// ==========================================
// Risk Guardrails Panel
// ==========================================

function RiskGuardrailsPanel() {
  const riskQuery = useBotRiskStatus({
    refetchInterval: 10000,
    retry: 1,
  })

  if (riskQuery.isLoading) {
    return (
      <div className="space-y-4">
        <h3 className="text-base font-semibold flex items-center gap-2">
          <ShieldAlert className="h-4 w-4 text-red-500" />
          리스크 가드레일
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {[...Array(4)].map((_, i) => (
            <Card key={i}><CardContent className="pt-6"><Skeleton className="h-32 w-full" /></CardContent></Card>
          ))}
        </div>
      </div>
    )
  }

  if (riskQuery.error) {
    return (
      <Card className="border-destructive/50">
        <CardContent className="p-6 text-center">
          <AlertTriangle className="h-8 w-8 text-destructive mx-auto mb-2" />
          <p className="text-sm text-muted-foreground">리스크 상태를 불러올 수 없습니다</p>
          <Button variant="outline" size="sm" className="mt-3" onClick={() => riskQuery.refetch()}>
            <RefreshCw className="h-3 w-3 mr-1" /> 재시도
          </Button>
        </CardContent>
      </Card>
    )
  }

  const risk = riskQuery.data!

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
      {/* Kill Switch */}
      <Card className={risk.kill_switch.status === 'TRIGGERED' ? 'border-red-500/50' : ''}>
        <CardHeader className="pb-3">
          <CardTitle className="text-base flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-red-500" />
            Kill Switch (일일 손실 제한)
            <Badge
              variant={risk.kill_switch.enabled ? 'default' : 'secondary'}
              className="text-xs ml-auto"
            >
              {risk.kill_switch.enabled ? '활성' : '비활성'}
            </Badge>
          </CardTitle>
          <CardDescription>
            일일 최대 손실 한도 초과 시 자동 매매 중단
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">상태</p>
              <p className={`text-sm font-bold ${
                risk.kill_switch.status === 'ACTIVE' ? 'text-green-600 dark:text-green-400' :
                risk.kill_switch.status === 'TRIGGERED' ? 'text-red-600 dark:text-red-400' : 'text-amber-600 dark:text-amber-400'
              }`}>
                {risk.kill_switch.status === 'ACTIVE' ? '정상' : risk.kill_switch.status === 'TRIGGERED' ? '발동됨' : '쿨다운'}
              </p>
            </div>
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">매매 허용</p>
              <p className="text-sm font-bold flex items-center gap-1">
                {risk.kill_switch.trading_allowed ?
                  <><CheckCircle className="h-3.5 w-3.5 text-green-500" /> 허용</> :
                  <><XCircle className="h-3.5 w-3.5 text-red-500" /> 차단</>
                }
              </p>
            </div>
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">일일 손실 한도</p>
              <p className="text-sm font-mono font-medium">
                {risk.kill_switch.daily_loss_limit.toLocaleString('ko-KR')}원
              </p>
              <p className="text-xs text-muted-foreground">({risk.kill_switch.daily_loss_limit_percentage}%)</p>
            </div>
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">금일 손익</p>
              <p className={`text-sm font-mono font-medium ${
                risk.kill_switch.daily_total_pnl >= 0 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
              }`}>
                {risk.kill_switch.daily_total_pnl >= 0 ? '+' : ''}{risk.kill_switch.daily_total_pnl.toLocaleString('ko-KR')}원
              </p>
            </div>
          </div>
          <div className="space-y-1">
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>남은 손실 여력</span>
              <span className="font-mono">{risk.kill_switch.remaining_loss_budget.toLocaleString('ko-KR')}원</span>
            </div>
            <div className="w-full bg-muted rounded-full h-2 overflow-hidden">
              <div
                className={`h-full rounded-full transition-all ${
                  risk.kill_switch.daily_loss_limit > 0 ?
                    (risk.kill_switch.remaining_loss_budget / risk.kill_switch.daily_loss_limit > 0.5 ? 'bg-green-500' :
                     risk.kill_switch.remaining_loss_budget / risk.kill_switch.daily_loss_limit > 0.2 ? 'bg-amber-500' : 'bg-red-500')
                    : 'bg-green-500'
                }`}
                style={{
                  width: `${risk.kill_switch.daily_loss_limit > 0
                    ? Math.min(100, (risk.kill_switch.remaining_loss_budget / risk.kill_switch.daily_loss_limit) * 100)
                    : 100}%`
                }}
              />
            </div>
          </div>
          {risk.kill_switch.events_count > 0 && (
            <p className="text-xs text-amber-600 dark:text-amber-400">[WARN] Kill Switch 발동 이력: {risk.kill_switch.events_count}회</p>
          )}
        </CardContent>
      </Card>

      {/* MDD Protection */}
      <Card className={risk.mdd_protection.status === 'PROTECTED' ? 'border-red-500/50' :
                        risk.mdd_protection.status === 'WARNING' ? 'border-amber-500/50' : ''}>
        <CardHeader className="pb-3">
          <CardTitle className="text-base flex items-center gap-2">
            <TrendingDown className="h-4 w-4 text-amber-500" />
            MDD 보호 (최대 낙폭)
            <Badge
              variant={risk.mdd_protection.enabled ? 'default' : 'secondary'}
              className="text-xs ml-auto"
            >
              {risk.mdd_protection.enabled ? '활성' : '비활성'}
            </Badge>
          </CardTitle>
          <CardDescription>
            최대 낙폭(MDD) 임계치 초과 시 신규 매매 제한
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">상태</p>
              <p className={`text-sm font-bold ${
                risk.mdd_protection.status === 'NORMAL' ? 'text-green-600 dark:text-green-400' :
                risk.mdd_protection.status === 'WARNING' ? 'text-amber-600 dark:text-amber-400' :
                risk.mdd_protection.status === 'PROTECTED' ? 'text-red-600 dark:text-red-400' : 'text-blue-600 dark:text-blue-400'
              }`}>
                {({'NORMAL': '정상', 'WARNING': '경고', 'PROTECTED': '보호 모드', 'RECOVERY': '회복 중'} as Record<string, string>)[risk.mdd_protection.status] ?? risk.mdd_protection.status}
              </p>
            </div>
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">현재 낙폭</p>
              <p className={`text-sm font-mono font-bold ${risk.mdd_protection.current_drawdown > risk.mdd_protection.warning_threshold_percentage ? 'text-red-600 dark:text-red-400' : 'text-foreground'}`}>
                {Number(risk.mdd_protection.current_drawdown).toFixed(2)}%
              </p>
            </div>
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">MDD 한도</p>
              <p className="text-sm font-mono font-medium">{risk.mdd_protection.mdd_threshold_percentage}%</p>
              <p className="text-xs text-muted-foreground">경고: {risk.mdd_protection.warning_threshold_percentage}%</p>
            </div>
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">최대 낙폭(역대)</p>
              <p className="text-sm font-mono font-bold text-amber-600 dark:text-amber-400">{Number(risk.mdd_protection.max_drawdown).toFixed(2)}%</p>
            </div>
          </div>
          <div className="space-y-1">
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>낙폭 게이지</span>
              <span>{Number(risk.mdd_protection.current_drawdown).toFixed(1)}% / {risk.mdd_protection.mdd_threshold_percentage}%</span>
            </div>
            <div className="w-full bg-muted rounded-full h-2 overflow-hidden">
              <div
                className={`h-full rounded-full transition-all ${
                  risk.mdd_protection.current_drawdown > risk.mdd_protection.mdd_threshold_percentage ? 'bg-red-500' :
                  risk.mdd_protection.current_drawdown > risk.mdd_protection.warning_threshold_percentage ? 'bg-amber-500' : 'bg-green-500'
                }`}
                style={{
                  width: `${Math.min(100, (risk.mdd_protection.current_drawdown / risk.mdd_protection.mdd_threshold_percentage) * 100)}%`
                }}
              />
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Fat Finger Protection */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base flex items-center gap-2">
            <Hand className="h-4 w-4 text-purple-500" />
            Fat Finger 보호
            <Badge
              variant={risk.fat_finger.enabled ? 'default' : 'secondary'}
              className="text-xs ml-auto"
            >
              {risk.fat_finger.enabled ? '활성' : '비활성'}
            </Badge>
          </CardTitle>
          <CardDescription>
            비정상적으로 큰 주문 자동 거부
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">최대 주문 금액</p>
              <p className="text-sm font-mono font-medium">{risk.fat_finger.max_order_value.toLocaleString('ko-KR')}원</p>
            </div>
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">최대 주문 수량</p>
              <p className="text-sm font-mono font-medium">{risk.fat_finger.max_order_quantity.toLocaleString()}주</p>
            </div>
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">계좌 비중 한도</p>
              <p className="text-sm font-mono font-medium">{risk.fat_finger.max_order_percentage}%</p>
            </div>
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">분당 주문 한도</p>
              <p className="text-sm font-mono font-medium">{risk.fat_finger.max_orders_per_minute}건</p>
            </div>
          </div>
          {risk.fat_finger.total_validations > 0 && (
            <div className="flex items-center gap-4 pt-1 text-xs text-muted-foreground">
              <span>검증: {risk.fat_finger.total_validations}건</span>
              <span className="text-green-600 dark:text-green-400">승인: {Number(risk.fat_finger.approval_rate).toFixed(0)}%</span>
              {risk.fat_finger.rejected_orders > 0 && (
                <span className="text-red-600 dark:text-red-400">거부: {risk.fat_finger.rejected_orders}건</span>
              )}
              {risk.fat_finger.warning_orders > 0 && (
                <span className="text-amber-600 dark:text-amber-400">경고: {risk.fat_finger.warning_orders}건</span>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Slippage Control */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base flex items-center gap-2">
            <ArrowLeftRight className="h-4 w-4 text-blue-500" />
            슬리피지 제어
            <Badge
              variant={risk.slippage_control.enabled ? 'default' : 'secondary'}
              className="text-xs ml-auto"
            >
              {risk.slippage_control.enabled ? '활성' : '비활성'}
            </Badge>
          </CardTitle>
          <CardDescription>
            체결 가격 미끄러짐(슬리피지) 임계치 관리
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">최대 슬리피지</p>
              <p className="text-sm font-mono font-medium">{risk.slippage_control.max_slippage_pct}%</p>
            </div>
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">초과 시 행동</p>
              <p className="text-sm font-medium">
                {({'CANCEL': '주문 취소', 'CONVERT_TO_LIMIT': '지정가 전환', 'ALLOW': '허용'} as Record<string, string>)[risk.slippage_control.action] ?? risk.slippage_control.action}
              </p>
            </div>
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">평균 슬리피지</p>
              <p className="text-sm font-mono font-medium">{Number(risk.slippage_control.average_slippage_pct).toFixed(3)}%</p>
            </div>
            <div className="rounded-md border p-2.5">
              <p className="text-xs text-muted-foreground">슬리피지 이벤트</p>
              <p className="text-sm font-mono font-medium">
                {risk.slippage_control.slippage_events_count}건
                {risk.slippage_control.total_orders > 0 && (
                  <span className="text-xs text-muted-foreground ml-1">
                    / {risk.slippage_control.total_orders}건
                  </span>
                )}
              </p>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
