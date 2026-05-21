'use client'

import { Suspense, useState, useMemo, useCallback, useEffect } from 'react'
import { useSearchParams, useRouter } from 'next/navigation'
import Link from 'next/link'
import dynamic from 'next/dynamic'
import { RequireScope } from '@/components/auth/RequireScope'
import { StrategyCard } from '@/components/strategy/strategy-card'
import { StrategyConfigModal } from '@/components/strategy/strategy-config-modal'
import { BotStatusMonitor } from '@/components/strategy/bot-status-monitor'
import { BacktestDashboard } from '@/components/strategy/backtest-dashboard'
import { BacktestReport, type BacktestReportProps } from '@/components/strategy/BacktestReport'
import { LiveLogs } from '@/components/strategy/live-logs'
import { StrategyComparison } from '@/components/strategy/StrategyComparison'
import { OptimizationHeatmap } from '@/components/strategy/OptimizationHeatmap'
import { CardSkeleton } from '@/components/ui/skeletons'
import { ErrorBoundary } from '@/components/errors/ErrorBoundary'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { 
  useStrategies, 
  useStartStrategy, 
  useStopStrategy, 
  usePauseStrategy,
  useUpdateStrategy,
  useRunBacktest,
  useRecentLogs,
  useDeleteStrategy,
  useBacktestHistory,
  useStrategiesPerformance,
  useJournalEntries,
  useOptimizeStrategy,
  useBotSentiment,
  useAIOpportunities,
  useStockNames,
} from '@/lib/hooks/use-queries'
import {
  useKisVolumeSurge,
  useKisProgramToday,
  useKisQuote,
  useKisVolumePower,
  useKisIndexCategory,
} from '@/lib/hooks/use-kis-queries'
import {
  useLsStockChart,
  useLsTradeStrength,
} from '@/lib/hooks/use-ls-queries'
import { Activity, BarChart3, Terminal, Trophy, Plus, AlertCircle, RefreshCw, TrendingUp, Repeat, Zap, Cpu, Gamepad2, Calculator, History, Search, X, Brain, ChevronDown, Loader2 } from 'lucide-react'
import { HotStocksPanel } from '@/components/trading/HotStocksPanel'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { cn, formatStockLabel } from '@/lib/utils'
import toast from 'react-hot-toast'
import type { BacktestResult, StrategyConfig, OptimizeResponse } from '@/types/api-types'

// Lazy-load absorbed sub-pages
const BotPage = dynamic(() => import('@/components/views/BotPage'), { loading: () => <div className="p-6 text-sm text-muted-foreground">봇제어 로딩 중...</div> })
const PaperTradingPage = dynamic(() => import('@/components/views/PaperTradingPage'), { loading: () => <div className="p-6 text-sm text-muted-foreground">모의투자 로딩 중...</div> })
const JournalPage = dynamic(() => import('@/components/views/JournalPage'), { loading: () => <div className="p-6 text-sm text-muted-foreground">매매일지 로딩 중...</div> })
const PositionSizingPanel = dynamic(() => import('@/components/strategy/PositionSizingPanel').then(m => ({ default: m.PositionSizingPanel })), { loading: () => <div className="p-6 text-sm text-muted-foreground">포지션사이징 로딩 중...</div> })
const AlgoExecutionPanel = dynamic(() => import('@/components/strategy/AlgoExecutionPanel').then(m => ({ default: m.AlgoExecutionPanel })), { loading: () => <div className="p-6 text-sm text-muted-foreground">알고실행 로딩 중...</div> })

function sentimentVariant(prob: number) {
  if (prob >= 0.6) return 'default' as const
  if (prob < 0.4) return 'destructive' as const
  return 'secondary' as const
}

const ANALYSIS_SUBS = new Set(['performance', 'backtest', 'bt-history'])
const EXECUTION_SUBS = new Set(['bot', 'paper', 'logs'])

function filterStrategies(strategies: StrategyConfig[], searchQuery: string, statusFilter: string) {
  return strategies.filter((s) => {
    const q = searchQuery.toLowerCase()
    const matchesSearch = !searchQuery || 
      s.name.toLowerCase().includes(q) ||
      (s.type?.toLowerCase().includes(q) ?? false) ||
      (s.symbols?.some(sym => sym.includes(searchQuery.toUpperCase())) ?? false)
    const matchesStatus = statusFilter === 'all' || s.status?.toLowerCase() === statusFilter
    return matchesSearch && matchesStatus
  })
}

function StrategyContent() {
  const { data: strategies = [], isLoading, isError, refetch } = useStrategies()
  const [selectedStrategy, setSelectedStrategy] = useState<string | null>(null)
  const [isConfigModalOpen, setIsConfigModalOpen] = useState(false)
  const searchParams = useSearchParams()
  const router = useRouter()

  // Auto-select first strategy for backtest when strategies load
  const effectiveStrategy = selectedStrategy ?? (strategies.length > 0 ? strategies[0].id.toString() : null)

  const selectedStrategyData = strategies.find((s) => s.id.toString() === effectiveStrategy)
  // Map legacy sub-tab URL params to parent tab + sub-tab
  const urlTab = searchParams.get('tab') || 'strategies'
  const urlSub = searchParams.get('sub') || ''
  const TOOLS_ALIASES = new Set(['journal', 'tools'])
  const initialTab = ANALYSIS_SUBS.has(urlTab) ? 'analysis' : EXECUTION_SUBS.has(urlTab) ? 'execution' : TOOLS_ALIASES.has(urlTab) ? 'tools' : urlTab
  const initialAnalysisSub = ANALYSIS_SUBS.has(urlTab) ? urlTab as 'performance' | 'backtest' | 'bt-history' : (ANALYSIS_SUBS.has(urlSub) ? urlSub as 'performance' | 'backtest' | 'bt-history' : 'performance')
  const initialExecutionSub = EXECUTION_SUBS.has(urlTab) ? urlTab as 'bot' | 'paper' | 'logs' : (EXECUTION_SUBS.has(urlSub) ? urlSub as 'bot' | 'paper' | 'logs' : 'bot')

  const [activeTab, setActiveTab] = useState(initialTab)

  // Search & filter for strategy list
  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState<string>('all')
  const [logStrategyFilter, setLogStrategyFilter] = useState<string>('')
  const [detailStrategyId, setDetailStrategyId] = useState<string | null>(null)
  const [analysisSubTab, setAnalysisSubTab] = useState<'performance' | 'backtest' | 'bt-history'>(initialAnalysisSub)
  const [executionSubTab, setExecutionSubTab] = useState<'bot' | 'paper' | 'logs'>(initialExecutionSub)

  const filteredStrategies = useMemo(() => filterStrategies(strategies, searchQuery, statusFilter), [strategies, searchQuery, statusFilter])

  // Batch-fetch performance for all strategies (avoids N+1)
  const strategyIds = useMemo(() => strategies.map(s => s.id.toString()), [strategies])
  const { data: performanceMap } = useStrategiesPerformance(strategyIds)

  // URL-synced tab switching (handles legacy sub-tab names)
  const handleTabChange = useCallback((tab: string) => {
    if (ANALYSIS_SUBS.has(tab)) {
      setActiveTab('analysis')
      setAnalysisSubTab(tab as typeof analysisSubTab)
      router.replace(`/strategy?tab=analysis&sub=${tab}`, { scroll: false })
      return
    }
    if (EXECUTION_SUBS.has(tab)) {
      setActiveTab('execution')
      setExecutionSubTab(tab as typeof executionSubTab)
      router.replace(`/strategy?tab=execution&sub=${tab}`, { scroll: false })
      return
    }
    setActiveTab(tab)
    router.replace(`/strategy?tab=${tab}`, { scroll: false })
  }, [router])
  
  // Fetch real system logs -- only poll when logs tab is active
  const { data: systemLogs, isError: logsError, isLoading: logsLoading } = useRecentLogs(
    { limit: 50, ...(logStrategyFilter ? { search: logStrategyFilter } : {}) },
    {
      refetchInterval: activeTab === 'execution' && executionSubTab === 'logs' ? 5000 : false,
      enabled: activeTab === 'execution' && executionSubTab === 'logs',
      staleTime: 3000,
    },
  )
  
  // Mutations for strategy control
  const startStrategy = useStartStrategy({
    onSuccess: () => {
      toast.success('전략이 시작되었습니다')
    },
    onError: (error) => {
      toast.error(`전략 시작 실패: ${error.message}`)
    }
  })
  
  const stopStrategy = useStopStrategy({
    onSuccess: () => {
      toast.success('전략이 중지되었습니다')
    },
    onError: (error) => {
      toast.error(`전략 중지 실패: ${error.message}`)
    }
  })
  
  const pauseStrategy = usePauseStrategy({
    onSuccess: () => {
      toast.success('전략이 일시정지되었습니다')
    },
    onError: (error) => {
      toast.error(`전략 일시정지 실패: ${error.message}`)
    }
  })
  
  const updateStrategy = useUpdateStrategy({
    onSuccess: () => {
      toast.success('설정이 저장되었습니다')
      setIsConfigModalOpen(false)
    },
    onError: (error) => {
      toast.error(`설정 저장 실패: ${error.message}`)
    }
  })

  const deleteStrategy = useDeleteStrategy({
    onSuccess: () => {
      toast.success('전략이 삭제되었습니다')
    },
    onError: (error: Error) => {
      toast.error(`전략 삭제 실패: ${error.message}`)
    },
  })

  // Convert system logs to display format
  const logs = systemLogs?.logs?.map(log => ({
    timestamp: log.timestamp,
    level: log.level as 'INFO' | 'WARNING' | 'ERROR' | 'CRITICAL' | 'SUCCESS',
    message: log.message,
  })) || []

  const handleToggleStrategy = (id: string) => {
    const strategy = strategies.find((s) => s.id.toString() === id)
    
    if (!strategy) {
      toast.error('전략을 찾을 수 없습니다')
      return
    }
    
    const action = strategy.status === 'active' ? pauseStrategy : startStrategy
    action.mutate(id)
  }

  const handleConfigureStrategy = (id: string) => {
    setSelectedStrategy(id)
    setIsConfigModalOpen(true)
  }

  const handleDeleteStrategy = (id: string) => {
    deleteStrategy.mutate(id)
  }

  const handleSaveConfig = (config: Record<string, unknown>) => {
    if (!effectiveStrategy) return
    
    updateStrategy.mutate({
      id: effectiveStrategy,
      data: {
        parameters: config,
        // Include other fields as needed
      }
    })
  }

  const [backtestResult, setBacktestResult] = useState<BacktestResult | null>(null)
  const [optimizeResult, setOptimizeResult] = useState<OptimizeResponse | null>(null)

  const runBacktest = useRunBacktest({
    onSuccess: (data) => {
      if (data.result) {
        setBacktestResult(data.result)
        toast.success(
          `백테스트 완료 -- ${data.result.total_trades}건 거래, ${Number(data.result.win_rate * 100).toFixed(1)}% 승률`,
          { duration: 5000 }
        )
      } else {
        toast.success('백테스트 제출됨. 처리 중...', { icon: '...' })
      }
    },
    onError: (error) => {
      toast.error(`백테스트 실패: ${error.message}`)
    },
  })

  const handleRunBacktest = async (params: {
    startDate: string
    endDate: string
    initialCapital: number
    symbol?: string
    strategyType?: string
    parameters?: Record<string, any>
    riskManagement?: { stop_loss_pct: number; take_profit_pct: number; position_size_pct: number }
  }) => {
    if (!effectiveStrategy || !selectedStrategyData) {
      toast.error('전략을 선택해주세요')
      return
    }

    setBacktestResult(null)

    await runBacktest.mutateAsync({
      strategy_id: effectiveStrategy,
      symbols: params.symbol ? [params.symbol] : (selectedStrategyData.symbols?.length
        ? selectedStrategyData.symbols
        : ['005930']),
      start_date: params.startDate,
      end_date: params.endDate,
      initial_capital: params.initialCapital,
      parameters: {
        ...(selectedStrategyData.parameters ?? {}),
        ...(params.parameters ?? {}),
        ...(params.riskManagement ? { risk_management: params.riskManagement } : {}),
        ...(params.strategyType ? { strategy_type_override: params.strategyType } : {}),
      },
    })
  }

  const optimizeStrategy = useOptimizeStrategy({
    onSuccess: (data) => {
      setOptimizeResult(data)
      if (data.best_result) {
        toast.success(`최적화 완료 — 최적 Sharpe ${Number(data.best_result.metrics.sharpe_ratio).toFixed(2)}`, { duration: 5000 })
      } else {
        toast.success('최적화 작업 제출됨')
      }
    },
    onError: (error) => {
      toast.error(`최적화 실패: ${error.message}`)
    },
  })

  const handleOptimize = () => {
    if (!effectiveStrategy || !selectedStrategyData) {
      toast.error('전략을 선택해주세요')
      return
    }
    const params = selectedStrategyData.parameters ?? {}
    // Build parameter ranges from existing params (±50%, 5 steps)
    const paramRanges: Record<string, { min: number; max: number; step: number }> = {}
    for (const [key, val] of Object.entries(params)) {
      const v = Number(val)
      if (!Number.isNaN(v) && v !== 0) {
        paramRanges[key] = { min: v * 0.5, max: v * 1.5, step: v / 5 }
      }
    }
    if (Object.keys(paramRanges).length === 0) {
      toast.error('최적화할 수치 파라미터가 없습니다')
      return
    }
    setOptimizeResult(null)
    optimizeStrategy.mutate({
      strategy_id: Number(effectiveStrategy),
      parameters: paramRanges,
      metric: 'sharpe_ratio',
    })
  }

  // selectedStrategyData computed at top of function via effectiveStrategy (v2)

  return (
    <div className="flex gap-4">
    <div className="flex-1 min-w-0 space-y-4 sm:space-y-6 animate-in fade-in duration-500" data-testid="strategy-page">
      {/* Header */}
      <div className="flex items-center justify-between gap-2" data-testid="strategy-header">
        <div className="min-w-0">
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight flex items-center gap-2">
            <Activity className="h-5 w-5 sm:h-6 sm:w-6" />
            봇 전략
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">
            자동 거래 전략을 구성, 백테스트 및 관리하세요
          </p>
        </div>
        <Link href="/strategy/new">
          <Button size="sm">
            <Plus className="h-4 w-4 sm:mr-2" />
            <span className="hidden sm:inline">새 전략</span>
          </Button>
        </Link>
      </div>

      {/* Bot Status Monitor - Always visible */}
      <BotStatusMonitor />

      {/* AI Sentiment Insights - collapsible */}
      <AIStrategyInsights strategies={strategies} />

      {/* Main Content Tabs — 2 primary groups */}
      <Tabs value={activeTab} onValueChange={handleTabChange} className="space-y-4 sm:space-y-6">
        <div className="space-y-2">
          {/* Mega-tab selector */}
          <div className="flex gap-1.5">
            {[
              { key: 'lab', label: '전략연구소', subs: ['strategies', 'analysis', 'tools'] },
              { key: 'bot', label: '트레이딩봇', subs: ['execution'] },
            ].map(group => {
              const isActive = group.subs.includes(activeTab)
              return (
                <Button key={group.key} variant={isActive ? 'default' : 'outline'} size="sm" className="shrink-0 text-xs sm:text-sm h-8 sm:h-9" onClick={() => handleTabChange(group.subs[0])}>
                  {group.label}
                </Button>
              )
            })}
          </div>
          {/* Sub-tabs (only for lab group) */}
          {['strategies', 'analysis', 'tools'].includes(activeTab) && (
            <TabsList className="w-full justify-start overflow-x-auto overflow-y-hidden scrollbar-thin">
              <TabsTrigger value="strategies" className="flex items-center gap-1 shrink-0 text-xs sm:text-sm px-2 sm:px-3">
                <Activity className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
                <span>전략목록</span>
              </TabsTrigger>
              <TabsTrigger value="analysis" className="flex items-center gap-1 shrink-0 text-xs sm:text-sm px-2 sm:px-3">
                <BarChart3 className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
                <span>분석</span>
              </TabsTrigger>
              <TabsTrigger value="tools" className="flex items-center gap-1 shrink-0 text-xs sm:text-sm px-2 sm:px-3">
                <Calculator className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
                <span>도구</span>
              </TabsTrigger>
            </TabsList>
          )}
        </div>

        {/* Strategies Tab */}
        <TabsContent value="strategies" className="space-y-6">
          {isLoading && (
            <div className="grid gap-6 md:grid-cols-2">
              <CardSkeleton />
              <CardSkeleton />
            </div>
          )}
          {!isLoading && isError && (
            <div className="text-center py-12 rounded-lg border bg-card">
              <AlertCircle className="h-10 w-10 mx-auto text-destructive/60 mb-3" />
              <p className="font-medium text-destructive mb-2">전략을 불러오지 못했습니다</p>
              <p className="text-sm text-muted-foreground mb-4">연결 상태를 확인하고 다시 시도해 주세요.</p>
              <Button variant="outline" onClick={() => refetch()}>
                <RefreshCw className="h-4 w-4 mr-2" />
                다시 시도
              </Button>
            </div>
          )}
          {!isLoading && !isError && strategies.length === 0 && (
            <div className="text-center py-12 rounded-lg border bg-card space-y-6">
              <div>
                <Activity className="h-12 w-12 mx-auto text-muted-foreground/40 mb-3" />
                <h3 className="text-lg font-semibold mb-1">아직 설정된 전략이 없습니다</h3>
                <p className="text-sm text-muted-foreground max-w-md mx-auto">
                  자동 매매 전략을 만들어 봇이 시장 신호에 따라 자동으로 거래하도록 설정할 수 있습니다.
                </p>
              </div>
              <div className="flex flex-wrap justify-center gap-2">
                <Badge variant="secondary" className="gap-1"><TrendingUp className="h-3 w-3" /> 모멘텀</Badge>
                <Badge variant="secondary" className="gap-1"><Repeat className="h-3 w-3" /> 평균 회귀</Badge>
                <Badge variant="secondary" className="gap-1"><Zap className="h-3 w-3" /> 돌파</Badge>
                <Badge variant="outline">+5가지 유형</Badge>
              </div>
              <Link href="/strategy/new">
                <Button size="lg">
                  <Plus className="h-4 w-4 mr-2" />
                  첫 전략 만들기
                </Button>
              </Link>
            </div>
          )}
          {!isLoading && !isError && strategies.length > 0 && (
            <>
              {/* Search & Filter Bar */}
              <div className="flex flex-col sm:flex-row gap-2">
                <div className="relative flex-1">
                  <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                  <Input
                    placeholder="전략 이름, 유형, 종목 검색..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    className="pl-9"
                  />
                </div>
                <Select value={statusFilter} onValueChange={setStatusFilter}>
                  <SelectTrigger className="w-full sm:w-[140px]">
                    <SelectValue placeholder="상태 필터" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">전체</SelectItem>
                    <SelectItem value="active">활성</SelectItem>
                    <SelectItem value="stopped">중지</SelectItem>
                    <SelectItem value="pending">대기</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              {filteredStrategies.length === 0 ? (
                <div className="text-center py-8 rounded-lg border bg-card">
                  <Search className="h-8 w-8 mx-auto text-muted-foreground/40 mb-2" />
                  <p className="text-sm text-muted-foreground">검색 조건에 맞는 전략이 없습니다</p>
                </div>
              ) : (
                <div className="grid gap-6 md:grid-cols-2">
                  {filteredStrategies.map((strategy) => (
                    <StrategyCard
                      key={strategy.id}
                      strategy={strategy}
                      onToggle={handleToggleStrategy}
                      onConfigure={handleConfigureStrategy}
                      onDelete={handleDeleteStrategy}
                      onBacktest={(id) => {
                        setSelectedStrategy(id)
                        handleTabChange('backtest')
                      }}
                      onViewLogs={(id) => {
                        const s = strategies.find(st => st.id.toString() === id)
                        if (s) setLogStrategyFilter(s.name)
                        handleTabChange('logs')
                      }}
                      onViewDetail={(id) => setDetailStrategyId(prev => prev === id ? null : id)}
                      isToggling={startStrategy.isPending || stopStrategy.isPending}
                      isDeleting={deleteStrategy.isPending}
                      performance={performanceMap?.[strategy.id.toString()] ?? null}
                    />
                  ))}
                </div>
              )}

              {/* Strategy Trade Detail Panel */}
              {detailStrategyId && (() => {
                const detailStrategy = strategies.find(s => s.id.toString() === detailStrategyId)
                if (!detailStrategy) return null
                return (
                  <StrategyTradeDetail
                    strategy={detailStrategy}
                    onClose={() => setDetailStrategyId(null)}
                  />
                )
              })()}
            </>            
          )}
        </TabsContent>

        {/* Analysis Tab (Performance + Backtest + History) */}
        <TabsContent value="analysis" className="space-y-4">
          {/* Sub-navigation */}
          <div className="flex gap-1 border-b pb-2">
            <Button
              variant={analysisSubTab === 'performance' ? 'default' : 'ghost'}
              size="sm"
              className="text-xs h-7"
              onClick={() => setAnalysisSubTab('performance')}
            >
              <Trophy className="h-3 w-3 mr-1" />
              성과비교
            </Button>
            <Button
              variant={analysisSubTab === 'backtest' ? 'default' : 'ghost'}
              size="sm"
              className="text-xs h-7"
              onClick={() => setAnalysisSubTab('backtest')}
            >
              <BarChart3 className="h-3 w-3 mr-1" />
              백테스트
            </Button>
            <Button
              variant={analysisSubTab === 'bt-history' ? 'default' : 'ghost'}
              size="sm"
              className="text-xs h-7"
              onClick={() => setAnalysisSubTab('bt-history')}
            >
              <History className="h-3 w-3 mr-1" />
              BT히스토리
            </Button>
          </div>

          {analysisSubTab === 'performance' && (
            <StrategyComparison
              onBacktest={(id) => {
                setSelectedStrategy(id)
                setAnalysisSubTab('backtest')
              }}
              onToggle={handleToggleStrategy}
              onConfigure={handleConfigureStrategy}
            />
          )}

          {analysisSubTab === 'backtest' && (<>
            {/* Strategy selector for backtest */}
            <div className="mb-4">
              <Select
                value={effectiveStrategy ?? ''}
                onValueChange={(v) => setSelectedStrategy(v)}
              >
                <SelectTrigger className="w-full sm:w-[300px]" data-testid="backtest-strategy-select">
                  <SelectValue placeholder="백테스트할 전략 선택..." />
                </SelectTrigger>
                <SelectContent>
                  {strategies.map((s) => (
                    <SelectItem key={s.id} value={s.id.toString()}>
                      {s.name} ({s.type ?? '기타'})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            {/* BacktestDashboard always renders -- uses selected strategy, first strategy, or placeholder */}
            <BacktestDashboard
              strategy={
                (() => {
                  const s = selectedStrategyData ?? strategies[0]
                  if (!s) return { id: 0, name: '', type: 'MOMENTUM', status: 'inactive', parameters: {} } as unknown as StrategyConfig
                  return backtestResult ? { ...s, backtestResult } as StrategyConfig & { backtestResult: typeof backtestResult } : s
                })()
              }
              onRunBacktest={(selectedStrategyData ?? strategies[0]) ? handleRunBacktest : () => toast.error('전략을 먼저 선택해주세요')}
            />

            {(selectedStrategyData ?? strategies[0]) && (
                <div className="mt-6 rounded-lg border bg-card p-4 space-y-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <h3 className="text-sm font-semibold flex items-center gap-2">
                        <TrendingUp className="h-4 w-4" />
                        파라미터 최적화
                      </h3>
                      <p className="text-xs text-muted-foreground mt-0.5">
                        현재 파라미터 기준 ±50% 범위에서 최적 조합을 탐색합니다
                      </p>
                    </div>
                    <Button
                      size="sm"
                      onClick={handleOptimize}
                      disabled={optimizeStrategy.isPending}
                    >
                      {optimizeStrategy.isPending ? (
                        <>
                          <RefreshCw className="h-3.5 w-3.5 mr-1.5 animate-spin" />
                          최적화 중...
                        </>
                      ) : (
                        <>
                          <Zap className="h-3.5 w-3.5 mr-1.5" />
                          최적화 실행
                        </>
                      )}
                    </Button>
                  </div>

                  {optimizeResult?.results && optimizeResult.results.length > 0 && (() => {
                    const paramKeys = Object.keys(optimizeResult.results[0].parameters)
                    const pX = paramKeys[0] ?? 'param1'
                    const pY = paramKeys.length > 1 ? paramKeys[1] : pX
                    return (
                      <div className="space-y-3">
                        {optimizeResult.best_result && (
                          <div className="p-3 rounded-md bg-green-50 dark:bg-green-950/30 border border-green-200 dark:border-green-800 text-xs">
                            <span className="font-medium text-green-700 dark:text-green-400">최적 결과:</span>{' '}
                            Sharpe {Number(optimizeResult.best_result.metrics.sharpe_ratio).toFixed(2)}, 수익률 {Number(optimizeResult.best_result.metrics.total_return).toFixed(2)}%, MDD {Number(optimizeResult.best_result.metrics.max_drawdown).toFixed(2)}%
                            <span className="ml-2 text-muted-foreground">
                              ({Object.entries(optimizeResult.best_result.parameters).map(([k, v]) => `${k}=${v}`).join(', ')})
                            </span>
                          </div>
                        )}
                        <OptimizationHeatmap
                          results={optimizeResult.results}
                          paramX={pX}
                          paramY={pY}
                          metric="sharpe_ratio"
                          onApplyBest={(best) => {
                            const paramStr = Object.entries(best.parameters).map(([k, v]) => `${k}=${v}`).join(', ')
                            toast.success(`최적 파라미터 적용: ${paramStr}`)
                          }}
                        />
                      </div>
                    )
                  })()}
                </div>
            )}
          </>)}

          {analysisSubTab === 'bt-history' && (
            <BacktestHistoryPanel
              strategies={strategies}
              onRerun={(strategyId) => {
                setSelectedStrategy(strategyId)
                setAnalysisSubTab('backtest')
              }}
            />
          )}
        </TabsContent>

        {/* Execution Tab (Bot + Paper + Logs) */}
        <TabsContent value="execution" className="space-y-4">
          {/* Sub-navigation */}
          <div className="flex gap-1 border-b pb-2">
            <Button
              variant={executionSubTab === 'bot' ? 'default' : 'ghost'}
              size="sm"
              className="text-xs h-7"
              onClick={() => setExecutionSubTab('bot')}
            >
              <Cpu className="h-3 w-3 mr-1" />
              봇제어
            </Button>
            <Button
              variant={executionSubTab === 'paper' ? 'default' : 'ghost'}
              size="sm"
              className="text-xs h-7"
              onClick={() => setExecutionSubTab('paper')}
            >
              <Gamepad2 className="h-3 w-3 mr-1" />
              모의투자
            </Button>
            <Button
              variant={executionSubTab === 'logs' ? 'default' : 'ghost'}
              size="sm"
              className="text-xs h-7"
              onClick={() => setExecutionSubTab('logs')}
            >
              <Terminal className="h-3 w-3 mr-1" />
              실시간로그
            </Button>
          </div>

          {executionSubTab === 'bot' && (
            <ErrorBoundary><BotPage /></ErrorBoundary>
          )}

          {executionSubTab === 'paper' && (
            <ErrorBoundary><PaperTradingPage /></ErrorBoundary>
          )}

          {executionSubTab === 'logs' && (<>
            {/* Strategy filter for logs */}
            <div className="flex items-center gap-2 mb-4">
              <Select value={logStrategyFilter} onValueChange={setLogStrategyFilter}>
                <SelectTrigger className="w-full sm:w-[200px]">
                  <SelectValue placeholder="전략별 필터..." />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="__all__">전체 로그</SelectItem>
                  {strategies.map((s) => (
                    <SelectItem key={s.id} value={s.name}>{s.name}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {logStrategyFilter && logStrategyFilter !== '__all__' && (
                <Badge variant="secondary" className="text-xs gap-1">
                  {logStrategyFilter}
                  <button onClick={() => setLogStrategyFilter('')} className="ml-1 text-muted-foreground hover:text-foreground">×</button>
                </Badge>
              )}
            </div>
            {logsLoading && (
              <div className="flex items-center justify-center py-12">
                <div className="h-5 w-5 animate-spin rounded-full border-2 border-muted-foreground border-t-transparent" />
              </div>
            )}
            {!logsLoading && logsError && (
              <div className="text-center py-12 rounded-lg border bg-card">
                <p className="text-destructive font-medium text-sm">시스템 로그를 불러올 수 없습니다</p>
                <p className="text-xs text-muted-foreground mt-1">잠시 후 자동으로 재시도됩니다</p>
              </div>
            )}
            {!logsLoading && !logsError && (
              <LiveLogs logs={logs} />
            )}
          </>)}
        </TabsContent>

        {/* Tools Tab (Journal + Position Sizing + Algo Execution) */}
        <TabsContent value="tools">
          <ErrorBoundary>
            <div className="space-y-6">
              <JournalPage />
              <div className="border-t pt-6">
                <PositionSizingPanel />
              </div>
              <div className="border-t pt-6">
                <AlgoExecutionPanel />
              </div>
            </div>
          </ErrorBoundary>
        </TabsContent>
      </Tabs>

      {/* Configuration Modal */}
      <StrategyConfigModal
        strategy={selectedStrategyData || null}
        isOpen={isConfigModalOpen}
        onClose={() => setIsConfigModalOpen(false)}
        onSave={handleSaveConfig}
      />
    </div>
    {/* Hot Stocks Sidebar (desktop only) */}
    <aside className="hidden lg:block w-64 shrink-0 sticky top-4 self-start">
      <HotStocksPanel filter="recommendations" compact />
    </aside>
    </div>
  )
}

/* --- D4.1 Backtest History Panel --- */

/** Map API BacktestResult -> BacktestReport props shape */
function toReportProps(bt: BacktestResult): BacktestReportProps['results'] {
  const monthlyReturns: Record<string, number> = {}
  for (const t of bt.trades) {
    const mo = t.exit_date.slice(0, 7) // YYYY-MM
    monthlyReturns[mo] = (monthlyReturns[mo] ?? 0) + t.pnl_pct
  }
  return {
    strategyName: '백테스트',
    period: {
      start: bt.equity_curve[0]?.date ?? '',
      end: bt.equity_curve.at(-1)?.date ?? '',
    },
    metrics: {
      totalReturn: bt.total_return_pct,
      annualizedReturn: bt.total_return_pct, // simplified
      sharpeRatio: bt.sharpe_ratio,
      maxDrawdown: bt.max_drawdown_pct,
      winRate: bt.win_rate,
      profitFactor: bt.profit_factor,
      totalTrades: bt.total_trades,
      avgTradeReturn:
        bt.total_trades > 0
          ? (bt.winning_trades * bt.avg_win + bt.losing_trades * bt.avg_loss) / bt.total_trades
          : 0,
    },
    equityCurve: bt.equity_curve.map((p) => ({ date: p.date, value: p.equity })),
    trades: bt.trades.map((t) => ({
      entryDate: t.entry_date,
      exitDate: t.exit_date,
      symbol: t.symbol,
      side: t.side === 'SHORT' ? ('SHORT' as const) : ('LONG' as const),
      entryPrice: t.entry_price,
      exitPrice: t.exit_price,
      quantity: t.quantity,
      pnl: t.pnl,
      pnlPercent: t.pnl_pct,
    })),
    monthlyReturns,
  }
}

function BacktestHistoryPanel({ strategies, onRerun }: { strategies: StrategyConfig[]; onRerun?: (strategyId: string) => void }) {
  const { data: results, isLoading, isError, refetch } = useBacktestHistory(20)
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null)

  // Strategy name lookup
  const strategyNameMap = useMemo(() => {
    const map = new Map<string, string>()
    for (const s of strategies) map.set(s.id.toString(), s.name)
    return map
  }, [strategies])

  // Trade symbol names
  const tradeSymbols = useMemo(() => {
    if (!results) return []
    return [...new Set(results.flatMap(bt => bt.trades.map(t => t.symbol)))]
  }, [results])
  const { data: stockNames } = useStockNames(tradeSymbols)

  if (isLoading) {
    return <div className="text-center py-12 text-muted-foreground text-sm">백테스트 이력 로딩 중...</div>
  }

  if (isError) {
    return (
      <div className="flex items-center justify-center gap-3 py-12 text-sm">
        <AlertCircle className="h-5 w-5 text-destructive" />
        <span className="text-destructive">백테스트 이력을 불러오지 못했습니다</span>
        <button className="text-primary hover:underline" onClick={() => refetch()}>재시도</button>
      </div>
    )
  }

  if (!results || results.length === 0) {
    return (
      <div className="text-center py-12 rounded-lg border bg-card">
        <p className="text-muted-foreground">백테스트 이력이 없습니다. 전략 탭에서 백테스트를 실행해보세요.</p>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      {results.map((bt, idx) => {
        const btKey = `${bt.equity_curve[0]?.date ?? idx}-${bt.total_return_pct}-${bt.total_trades}`
        const isPositive = bt.total_return_pct >= 0
        const isExpanded = expandedIdx === idx
        const symbols = [...new Set(bt.trades.map(t => t.symbol))]
        const dateRange = bt.equity_curve.length > 0
          ? `${bt.equity_curve[0]?.date ?? ''} ~ ${bt.equity_curve.at(-1)?.date ?? ''}`
          : ''
        const strategyId = (bt as unknown as Record<string, unknown>).strategy_id as string | undefined
        const strategyName = strategyId ? strategyNameMap.get(strategyId) : undefined
        return (
          <div key={btKey}>
            <button
              type="button"
              className="w-full text-left rounded-lg border bg-card p-4 hover:border-primary/40 transition-colors"
              onClick={() => setExpandedIdx(isExpanded ? null : idx)}
            >
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-2">
                  <TrendingUp className={`h-4 w-4 ${isPositive ? 'text-green-500' : 'text-red-500'}`} />
                  <div>
                    <span className="text-sm font-medium">
                      {strategyName && <span className="text-primary mr-1">{strategyName}</span>}
                      수익률 <span className={isPositive ? 'text-green-600' : 'text-red-600'}>
                        {isPositive ? '+' : ''}{Number(bt.total_return_pct).toFixed(2)}%
                      </span>
                    </span>
                    {(dateRange || symbols.length > 0) && (
                      <div className="text-[10px] text-muted-foreground flex items-center gap-2 mt-0.5">
                        {dateRange && <span>{dateRange}</span>}
                        {symbols.length > 0 && <span>· {symbols.slice(0, 3).map(s => formatStockLabel(stockNames?.[s], s)).join(', ')}{symbols.length > 3 ? ` +${symbols.length - 3}` : ''}</span>}
                      </div>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={bt.sharpe_ratio >= 1 ? 'default' : 'secondary'} className="text-xs">
                    Sharpe {Number(bt.sharpe_ratio).toFixed(2)}
                  </Badge>
                  {onRerun && strategyId && (
                    <Button
                      variant="ghost"
                      size="sm"
                      className="h-7 px-2 text-xs"
                      onClick={(e) => { e.stopPropagation(); onRerun(strategyId) }}
                    >
                      <Repeat className="h-3 w-3 mr-1" /> 다시실행
                    </Button>
                  )}
                  <span className="text-xs text-muted-foreground">{isExpanded ? '▲' : '▼'}</span>
                </div>
              </div>
              <div className="grid grid-cols-2 md:grid-cols-5 gap-2 text-xs text-muted-foreground">
                <div>총 거래: <span className="text-foreground font-mono">{bt.total_trades}</span></div>
                <div>승률: <span className="text-foreground font-mono">{Number(bt.win_rate).toFixed(1)}%</span></div>
                <div>MDD: <span className="text-foreground font-mono text-red-500">{Number(bt.max_drawdown_pct).toFixed(2)}%</span></div>
                <div>PF: <span className="text-foreground font-mono">{Number(bt.profit_factor).toFixed(2)}</span></div>
                <div>최대승: <span className="text-foreground font-mono text-green-500">{bt.largest_win.toLocaleString()}</span></div>
              </div>
            </button>
            {isExpanded && (
              <div className="mt-2 animate-in fade-in slide-in-from-top-2 duration-200">
                <BacktestReport results={toReportProps(bt)} />
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}

/* --- AI Strategy Insights Panel --- */
function AIStrategyInsights({ strategies }: Readonly<{ strategies: StrategyConfig[] }>) {
  const [isOpen, setIsOpen] = useState(false)
  const activeSymbols = useMemo(() => {
    const syms = new Set<string>()
    for (const s of strategies) {
      if (s.status === 'active' && s.symbols) {
        for (const sym of s.symbols) syms.add(sym)
      }
    }
    return [...syms]
  }, [strategies])

  const { data: sentiment } = useBotSentiment({
    enabled: isOpen,
    staleTime: 30_000,
    refetchIntervalInBackground: false,
  })
  const { data: opportunities, isLoading: oppsLoading } = useAIOpportunities({
    enabled: isOpen,
    staleTime: 60_000,
    refetchIntervalInBackground: false,
  })
  const { data: stockNames } = useStockNames(activeSymbols)

  // KIS 시장 데이터 (전략 관련)
  const primarySymbol = activeSymbols[0] || ''
  const { data: kisQuote } = useKisQuote(primarySymbol, {
    enabled: isOpen && !!primarySymbol,
    staleTime: 15_000,
  }) as { data: Record<string, string> | undefined }
  const { data: kisVolumePower } = useKisVolumePower(primarySymbol, {
    enabled: isOpen && !!primarySymbol,
    staleTime: 15_000,
  }) as { data: Record<string, string> | undefined }
  const { data: kisProgramToday } = useKisProgramToday({
    enabled: isOpen,
    staleTime: 30_000,
  }) as { data: Record<string, string> | undefined }
  const { data: kisVolumeSurge } = useKisVolumeSurge({
    enabled: isOpen,
    staleTime: 30_000,
  }) as { data: Record<string, string>[] | undefined }
  const { data: kisIndexCategory } = useKisIndexCategory('0001', {
    enabled: isOpen,
    staleTime: 60_000,
  }) as { data: Record<string, string>[] | undefined }

  // LS 차트/체결강도 데이터 (전략 관련)
  const { data: lsChart } = useLsStockChart(primarySymbol, 'D', {
    enabled: isOpen && !!primarySymbol,
    staleTime: 30_000,
  })
  const { data: lsStrength } = useLsTradeStrength(primarySymbol, {
    enabled: isOpen && !!primarySymbol,
    staleTime: 15_000,
  })

  if (activeSymbols.length === 0) return null

  const lsChartRows = Array.isArray(lsChart) ? lsChart : (lsChart as Record<string, unknown>)?.output1 ? (lsChart as Record<string, unknown[]>).output1 : []
  const lsStrengthData = lsStrength && typeof lsStrength === 'object' ? (lsStrength as Record<string, string>) : null

  // Filter volume surge data to active symbols
  const surgeItems = (Array.isArray(kisVolumeSurge) ? kisVolumeSurge : [])
    .filter((v: Record<string, string>) => v.mksc_shrn_iscd && activeSymbols.includes(v.mksc_shrn_iscd))
    .slice(0, 5)

  // Filter opportunities to match active strategy symbols
  type Opp = { symbol?: string; score?: number; total_score?: number; action?: string; reason?: string; sentiment?: string }
  const relevantOpps = ((opportunities ?? []) as Opp[])
    .filter(o => o.symbol && activeSymbols.includes(o.symbol))
    .slice(0, 5)

  const relevantSentiment = (sentiment?.symbols ?? [])
    .filter(s => activeSymbols.includes(s.symbol))

  return (
    <div className="rounded-lg border bg-card">
      <button
        type="button"
        className="w-full flex items-center justify-between p-3 text-sm font-medium hover:bg-muted/30 transition-colors"
        onClick={() => setIsOpen(prev => !prev)}
      >
        <span className="flex items-center gap-2">
          <Brain className="h-4 w-4 text-pink-500" />
          AI 전략 인사이트
          {activeSymbols.length > 0 && (
            <Badge variant="outline" className="text-[10px]">{activeSymbols.length}종목</Badge>
          )}
        </span>
        <ChevronDown className={cn('h-4 w-4 text-muted-foreground transition-transform', isOpen && 'rotate-180')} />
      </button>
      {isOpen && (
        <div className="px-3 pb-3 space-y-3 animate-in fade-in slide-in-from-top-1 duration-150">
          {/* Bot Sentiment for active symbols */}
          {relevantSentiment.length > 0 && (
            <div>
              <p className="text-xs font-medium text-muted-foreground mb-1.5">종목 감성 분석</p>
              <div className="flex flex-wrap gap-2">
                {relevantSentiment.map(s => (
                  <Badge
                    key={s.symbol}
                    variant={sentimentVariant(s.positive_prob)}
                    className="text-xs gap-1"
                  >
                    {formatStockLabel(stockNames?.[s.symbol], s.symbol)}
                    <span className="font-mono">{Number(s.positive_prob * 100).toFixed(0)}%</span>
                  </Badge>
                ))}
              </div>
            </div>
          )}
          {/* AI Opportunities for active symbols */}
          {oppsLoading && (
            <div className="flex items-center gap-2 text-xs text-muted-foreground py-2">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> AI가 투자 기회를 분석하고 있습니다...
            </div>
          )}
          {relevantOpps.length > 0 && (
            <div>
              <p className="text-xs font-medium text-muted-foreground mb-1.5">관련 AI 기회</p>
              <div className="space-y-1">
                {relevantOpps.map((o, i) => (
                  <div key={o.symbol ?? i} className="flex items-center justify-between text-xs p-1.5 rounded bg-muted/20">
                    <div className="flex-1 min-w-0">
                      <span className="font-medium">{formatStockLabel(stockNames?.[o.symbol ?? ''], o.symbol)}</span>
                      {o.reason && <p className="text-[10px] text-muted-foreground mt-0.5 line-clamp-1">{o.reason}</p>}
                    </div>
                    <div className="flex items-center gap-2 shrink-0 ml-2">
                      {(o.total_score ?? o.score) != null && (
                        <span className="font-mono text-muted-foreground">점수 {Number(o.total_score ?? o.score ?? 0).toFixed(0)}</span>
                      )}
                      {o.sentiment && (
                        <Badge variant={o.sentiment === 'bullish' ? 'default' : o.sentiment === 'bearish' ? 'destructive' : 'secondary'} className="text-[10px] py-0">
                          {o.sentiment === 'bullish' ? '긍정' : o.sentiment === 'bearish' ? '부정' : o.sentiment}
                        </Badge>
                      )}
                      {o.action && !o.sentiment && (
                        <Badge variant="outline" className="text-[10px] py-0">{o.action}</Badge>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
          {relevantSentiment.length === 0 && relevantOpps.length === 0 && (
            <p className="text-xs text-muted-foreground text-center py-3">활성 종목에 대한 AI 데이터가 없습니다</p>
          )}
          {/* KIS 주요 종목 시세 */}
          {kisQuote && primarySymbol && (
            <div>
              <p className="text-xs font-medium text-muted-foreground mb-1.5">KIS 주요 종목 시세</p>
              <div className="flex items-center justify-between text-xs p-1.5 rounded bg-muted/20">
                <span className="font-medium">{formatStockLabel(stockNames?.[primarySymbol], primarySymbol)}</span>
                <div className="flex items-center gap-2">
                  <span className="font-mono">{Number(kisQuote.stck_prpr || 0).toLocaleString()}원</span>
                  {kisQuote.prdy_ctrt && (
                    <Badge variant={Number(kisQuote.prdy_ctrt) >= 0 ? 'default' : 'destructive'} className="text-[10px] py-0">
                       {Number(kisQuote.prdy_ctrt) > 0 ? '+' : ''}{Number(kisQuote.prdy_ctrt).toFixed(2)}%
                    </Badge>
                  )}
                  {kisVolumePower?.seln_cnqn_smtn && (
                    <span className="text-muted-foreground">체결강도 {kisVolumePower.vol_tnrt || '-'}</span>
                  )}
                </div>
              </div>
            </div>
          )}
          {/* KIS 프로그램 매매 현황 */}
          {kisProgramToday && (
            <div>
              <p className="text-xs font-medium text-muted-foreground mb-1.5">KIS 프로그램 매매</p>
              <div className="grid grid-cols-3 gap-1 text-xs text-center">
                <div className="p-1 rounded bg-muted/20">
                  <span className="text-muted-foreground">차익</span>
                  <div className="font-mono font-medium">{kisProgramToday.arbt_ndvl_netd || '-'}</div>
                </div>
                <div className="p-1 rounded bg-muted/20">
                  <span className="text-muted-foreground">비차익</span>
                  <div className="font-mono font-medium">{kisProgramToday.narbt_ndvl_netd || '-'}</div>
                </div>
                <div className="p-1 rounded bg-muted/20">
                  <span className="text-muted-foreground">전체</span>
                  <div className="font-mono font-medium">{kisProgramToday.tot_ndvl_netd || '-'}</div>
                </div>
              </div>
            </div>
          )}
          {/* KIS 거래량 급등 종목 (전략 관련) */}
          {surgeItems.length > 0 && (
            <div>
              <p className="text-xs font-medium text-muted-foreground mb-1.5">전략 종목 거래량 급등</p>
              <div className="space-y-1">
                {surgeItems.map((v: Record<string, string>) => (
                  <div key={v.mksc_shrn_iscd} className="flex items-center justify-between text-xs p-1.5 rounded bg-muted/20">
                    <span className="font-medium">{formatStockLabel(stockNames?.[v.mksc_shrn_iscd], v.mksc_shrn_iscd)}</span>
                    <Badge variant="outline" className="text-[10px] py-0">
                      거래량 {Number(v.acml_vol || 0).toLocaleString()}
                    </Badge>
                  </div>
                ))}
              </div>
            </div>
          )}
          {/* KIS 업종별 지수 */}
          {Array.isArray(kisIndexCategory) && kisIndexCategory.length > 0 && (
            <div>
              <p className="text-xs font-medium text-muted-foreground mb-1.5">업종별 지수</p>
              <div className="grid grid-cols-2 gap-1">
                {kisIndexCategory.slice(0, 6).map((idx: Record<string, string>, i: number) => {
                  const rate = Number(idx.bstp_nmix_prdy_ctrt || 0)
                  return (
                    <div key={i} className="flex items-center justify-between text-xs p-1 rounded bg-muted/20">
                      <span className="truncate max-w-[80px]">{idx.bstp_cls_code_nm || '-'}</span>
                      <span className={cn('font-mono', rate > 0 ? 'text-red-500' : rate < 0 ? 'text-blue-500' : '')}>
                        {rate > 0 ? '+' : ''}{Number(rate).toFixed(2)}%
                      </span>
                    </div>
                  )
                })}
              </div>
            </div>
          )}
          {/* LS 차트 데이터 & 체결강도 */}
          {(lsChartRows.length > 0 || lsStrengthData) && primarySymbol && (
            <div>
              <p className="text-xs font-medium text-muted-foreground mb-1.5">LS 시세 데이터</p>
              {lsStrengthData && (
                <div className="flex items-center gap-3 text-xs p-1.5 rounded bg-muted/20 mb-1">
                  <span className="font-medium">{formatStockLabel(stockNames?.[primarySymbol], primarySymbol)}</span>
                  {lsStrengthData.cntg_vol && <span className="text-muted-foreground">체결량 {Number(lsStrengthData.cntg_vol).toLocaleString()}</span>}
                  {lsStrengthData.trd_pwr && <span className="font-mono">체결강도 {lsStrengthData.trd_pwr}</span>}
                </div>
              )}
              {(lsChartRows as Record<string, string>[]).length > 0 && (
                <div className="space-y-0.5 text-xs max-h-24 overflow-auto">
                  <div className="grid grid-cols-5 gap-1 font-medium text-muted-foreground border-b pb-0.5">
                    <span>일자</span><span className="text-right">시가</span><span className="text-right">고가</span><span className="text-right">저가</span><span className="text-right">종가</span>
                  </div>
                  {(lsChartRows as Record<string, string>[]).slice(0, 5).map((row, i) => (
                    <div key={i} className="grid grid-cols-5 gap-1 font-mono">
                      <span>{row.date || row.dt || '-'}</span>
                      <span className="text-right">{row.open ? Number(row.open).toLocaleString() : '-'}</span>
                      <span className="text-right">{row.high ? Number(row.high).toLocaleString() : '-'}</span>
                      <span className="text-right">{row.low ? Number(row.low).toLocaleString() : '-'}</span>
                      <span className="text-right">{row.close ? Number(row.close).toLocaleString() : '-'}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

/* --- Strategy Trade Detail Panel --- */
function StrategyTradeDetail({ strategy, onClose }: Readonly<{ strategy: StrategyConfig; onClose: () => void }>) {
  const { data: journal, isLoading } = useJournalEntries(
    { strategy: strategy.name, limit: 20 },
    { staleTime: 30_000, refetchIntervalInBackground: false },
  )

  const trades = journal?.entries ?? []
  const tradeSymbols = useMemo(() => Array.from(new Set(trades.map((t) => t.symbol).filter(Boolean))), [trades])
  const { data: stockNames } = useStockNames(tradeSymbols)

  return (
    <div className="rounded-lg border bg-card p-4 animate-in fade-in slide-in-from-top-2 duration-200">
      <div className="flex items-center justify-between mb-3">
        <h4 className="text-sm font-semibold flex items-center gap-2">
          <History className="h-4 w-4" />
          {strategy.name} — 최근 거래 내역
        </h4>
        <button type="button" onClick={onClose} className="text-muted-foreground hover:text-foreground">
          <X className="h-4 w-4" />
        </button>
      </div>

      {isLoading && (
        <div className="flex items-center justify-center py-8">
          <div className="h-4 w-4 animate-spin rounded-full border-2 border-muted-foreground border-t-transparent" />
        </div>
      )}

      {!isLoading && trades.length === 0 && (
        <p className="text-sm text-muted-foreground text-center py-6">이 전략의 거래 내역이 없습니다</p>
      )}

      {!isLoading && trades.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-muted-foreground border-b">
                <th className="text-left py-2 pr-3 font-medium">일시</th>
                <th className="text-left py-2 pr-3 font-medium">종목</th>
                <th className="text-left py-2 pr-3 font-medium">방향</th>
                <th className="text-right py-2 pr-3 font-medium">수량</th>
                <th className="text-right py-2 pr-3 font-medium">가격</th>
                <th className="text-right py-2 pr-3 font-medium">실현 손익</th>
                <th className="text-left py-2 font-medium">상태</th>
              </tr>
            </thead>
            <tbody>
              {trades.map((t) => {
                const isBuy = t.side?.toUpperCase() === 'BUY'
                const pnl = t.realized_pnl
                return (
                  <tr key={t.entry_id} className="border-b last:border-0 hover:bg-muted/30 transition-colors">
                    <td className="py-2 pr-3 font-mono text-muted-foreground whitespace-nowrap">
                      {new Date(t.timestamp).toLocaleString('ko-KR', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })}
                    </td>
                    <td className="py-2 pr-3 font-medium">{formatStockLabel(stockNames?.[t.symbol], t.symbol)}</td>
                    <td className="py-2 pr-3">
                      <Badge variant={isBuy ? 'default' : 'destructive'} className="text-[10px] py-0">
                        {isBuy ? '매수' : '매도'}
                      </Badge>
                    </td>
                    <td className="py-2 pr-3 text-right font-mono">{t.quantity.toLocaleString()}</td>
                    <td className="py-2 pr-3 text-right font-mono">{(t.executed_price ?? t.price).toLocaleString()}</td>
                    <td className="py-2 pr-3 text-right font-mono">
                      {pnl == null ? (
                        <span className="text-muted-foreground">—</span>
                      ) : (
                        <span className={pnl >= 0 ? 'text-green-600' : 'text-red-600'}>
                          {pnl >= 0 ? '+' : ''}{pnl.toLocaleString()}
                          {t.pnl_percentage != null && (
                            <span className="text-muted-foreground ml-1">({Number(t.pnl_percentage).toFixed(1)}%)</span>
                          )}
                        </span>
                      )}
                    </td>
                    <td className="py-2">
                      <Badge variant="outline" className="text-[10px] py-0">{t.status}</Badge>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

export default function StrategyPage() {
  return (
    <RequireScope scope="trade">
      <ErrorBoundary>
        <Suspense fallback={<CardSkeleton />}>
          <StrategyContent />
        </Suspense>
      </ErrorBoundary>
    </RequireScope>
  )
}
