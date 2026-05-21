'use client'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { Play, Pause, Settings, Activity, Loader2, Trash2, TrendingUp, Repeat, Zap, GitBranch, Shuffle, Newspaper, Brain, Code2, BarChart3, Terminal, ChevronDown } from 'lucide-react'
import { useStrategyPerformance, useMarketSentiment } from '@/lib/hooks/use-queries'
import { useStrategySchemas } from '@/lib/hooks/use-strategy-queries'
import type { StrategyConfig, StrategyPerformanceResponse } from '@/types/api-types'
import { useState } from 'react'

/** Map strategy type to icon + Korean label + color */
const STRATEGY_TYPE_MAP: Record<string, { icon: React.ElementType; label: string; color: string }> = {
  MOMENTUM: { icon: TrendingUp, label: '모멘텀', color: 'text-blue-500' },
  MEAN_REVERSION: { icon: Repeat, label: '평균 회귀', color: 'text-green-500' },
  BREAKOUT: { icon: Zap, label: '돌파', color: 'text-orange-500' },
  PAIRS_TRADING: { icon: GitBranch, label: '페어', color: 'text-purple-500' },
  ARBITRAGE: { icon: Shuffle, label: '차익거래', color: 'text-cyan-500' },
  NEWS_BASED: { icon: Newspaper, label: '뉴스 기반', color: 'text-yellow-500' },
  AI_DRIVEN: { icon: Brain, label: 'AI 기반', color: 'text-pink-500' },
  CUSTOM: { icon: Code2, label: '커스텀', color: 'text-gray-500' },
}

export interface StrategyCardProps {
  strategy: StrategyConfig
  onToggle: (id: string) => void
  onConfigure: (id: string) => void
  onDelete?: (id: string) => void
  onBacktest?: (id: string) => void
  onViewLogs?: (id: string) => void
  onViewDetail?: (id: string) => void
  isToggling?: boolean
  isDeleting?: boolean
  /** Pre-fetched performance data (avoids N+1 API calls) */
  performance?: StrategyPerformanceResponse | null
  className?: string
}

const STATUS_LABEL: Record<string, string> = {
  ACTIVE: '활성',
  INACTIVE: '비활성',
  STOPPED: '중지',
  ERROR: '오류',
}

function sharpeColor(v: number): string {
  if (v >= 1) return 'text-green-600 dark:text-green-400'
  if (v >= 0.5) return 'text-yellow-600 dark:text-yellow-400'
  return 'text-red-600 dark:text-red-400'
}

function overallVariant(overall: string) {
  if (overall === 'bullish') return 'default' as const
  if (overall === 'bearish') return 'destructive' as const
  return 'secondary' as const
}

function overallLabel(overall: string) {
  if (overall === 'bullish') return '강세'
  if (overall === 'bearish') return '약세'
  return '중립'
}

function PerformanceMetrics({ perf, isProfit }: Readonly<{ perf: StrategyPerformanceResponse; isProfit: boolean }>) {
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 mb-4 p-3 rounded-lg bg-muted/40">
      <div className="text-center">
        <p className="text-xs text-muted-foreground">수익률</p>
        <p className={cn(
          'text-sm font-bold font-mono',
          isProfit ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
        )}>
          {isProfit && '+'}{Number(perf.profitLossPercent).toFixed(1)}%
        </p>
      </div>
      <div className="text-center">
        <p className="text-xs text-muted-foreground">승률</p>
        <p className={cn(
          'text-sm font-bold font-mono',
          perf.winRate >= 50 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
        )}>
          {Number(perf.winRate).toFixed(1)}%
        </p>
      </div>
      <div className="text-center">
        <p className="text-xs text-muted-foreground">샤프</p>
        <p className={cn(
          'text-sm font-bold font-mono',
          sharpeColor(perf.sharpeRatio)
        )}>
          {Number(perf.sharpeRatio).toFixed(2)}
        </p>
      </div>
      <div className="text-center">
        <p className="text-xs text-muted-foreground">MDD</p>
        <p className="text-sm font-bold font-mono text-red-600 dark:text-red-400">
          {Number(perf.maxDrawdown).toFixed(1)}%
        </p>
      </div>
      <div className="text-center">
        <p className="text-xs text-muted-foreground">거래 수</p>
        <p className="text-sm font-bold font-mono">{perf.totalTrades}</p>
      </div>
      <div className="text-center">
        <p className="text-xs text-muted-foreground">평균 W/L</p>
        <p className="text-xs font-mono">
          <span className="text-green-600 dark:text-green-400">+{Number(perf.avgWin).toFixed(0)}</span>
          {'/'}
          <span className="text-red-600 dark:text-red-400">-{Number(Math.abs(perf.avgLoss)).toFixed(0)}</span>
        </p>
      </div>
    </div>
  )
}

function ToggleButtonContent({ isToggling, isRunning }: Readonly<{ isToggling: boolean; isRunning: boolean }>) {
  if (isToggling) {
    return (
      <>
        <Loader2 className="h-4 w-4 mr-2 animate-spin" />
        처리 중…
      </>
    )
  }
  if (isRunning) {
    return (
      <>
        <Pause className="h-4 w-4 mr-2" />
        중지
      </>
    )
  }
  return (
    <>
      <Play className="h-4 w-4 mr-2" />
      시작
    </>
  )
}

export function StrategyCard({ strategy, onToggle, onConfigure, onDelete, onBacktest, onViewLogs, onViewDetail, isToggling, isDeleting, performance, className }: Readonly<StrategyCardProps>) {
  const isRunning = strategy.status?.toUpperCase() === 'ACTIVE'
  const [confirmDelete, setConfirmDelete] = useState(false)

  // Use pre-fetched performance if provided, otherwise fetch individually (backward compat)
  const { data: fetchedPerf, isLoading: fetchedPerfLoading } = useStrategyPerformance(
    strategy.id.toString(),
    { enabled: performance === undefined },
  )
  const perf = performance === undefined ? fetchedPerf : performance
  const perfLoading = performance === undefined ? fetchedPerfLoading : false

  // Market sentiment for strategy context
  const { data: sentiment } = useMarketSentiment({
    refetchIntervalInBackground: false,
    staleTime: 60_000,
  })

  // Strategy schema info for description
  const { data: schemas } = useStrategySchemas()
  const schemaInfo = schemas?.find(s => s.type === strategy.type?.toLowerCase())

  const isProfit = (perf?.profitLossPercent ?? 0) >= 0

  return (
    <div
      data-testid={`strategy-card-${strategy.id}`}
      className={cn(
      'rounded-lg border bg-card p-6 transition-all hover:shadow-md',
      className
    )}>
      {/* Header */}
      <div className="flex items-start justify-between mb-4">
        <div>
          <h3 className="text-lg font-semibold">
            {onViewDetail ? (
              <button type="button" className="hover:text-primary transition-colors text-left" onClick={() => onViewDetail(strategy.id.toString())}>
                {strategy.name}
                <ChevronDown className="inline h-3.5 w-3.5 ml-1 text-muted-foreground" />
              </button>
            ) : strategy.name}
          </h3>
          <p className="text-sm text-muted-foreground mt-1">{strategy.description}</p>
        </div>
        <Badge variant={isRunning ? 'default' : 'secondary'} className="flex items-center space-x-1">
          <Activity className={cn('h-3 w-3', isRunning && 'animate-pulse')} />
          <span>{STATUS_LABEL[strategy.status?.toUpperCase()] ?? strategy.status}</span>
        </Badge>
      </div>

      {/* Performance Metrics */}
      {perfLoading && (
        <div className="flex items-center gap-2 text-xs text-muted-foreground mb-4">
          <Loader2 className="h-3 w-3 animate-spin" />
          <span>성과 불러오는 중…</span>
        </div>
      )}
      {!perfLoading && perf && (
        <PerformanceMetrics perf={perf} isProfit={isProfit} />
      )}
      {!perfLoading && !perf && (
        <div className="text-xs text-muted-foreground mb-4 p-2 rounded bg-muted/30 text-center">
          성과 데이터 없음 -- 전략을 실행하면 축적됩니다
        </div>
      )}

      {/* Configuration Display */}
      <div className="mb-4 space-y-2">
        <div className="flex items-center justify-between text-sm">
          <span className="text-muted-foreground">종목:</span>
          <span className="font-medium">{strategy.symbols?.join(', ') || 'N/A'}</span>
        </div>
        <div className="flex items-center justify-between text-sm">
          <span className="text-muted-foreground">유형:</span>
          {(() => {
            const typeInfo = STRATEGY_TYPE_MAP[strategy.type?.toUpperCase() ?? '']
            if (typeInfo) {
              const TypeIcon = typeInfo.icon
              return (
                <span className={cn('font-medium flex items-center gap-1', typeInfo.color)}>
                  <TypeIcon className="h-3.5 w-3.5" />
                  {typeInfo.label}
                </span>
              )
            }
            if (schemaInfo) {
              return <span className="font-medium">{schemaInfo.label}</span>
            }
            return <span className="font-medium">{strategy.type || 'N/A'}</span>
          })()}
        </div>
        {schemaInfo && (
          <p className="text-xs text-muted-foreground leading-relaxed">{schemaInfo.description}</p>
        )}
        {schemaInfo && (
          <div className="text-[10px] text-muted-foreground">
            커스텀 가능 파라미터 {schemaInfo.parameters.length}개
          </div>
        )}
      </div>

      {/* Market Context */}
      {sentiment && (
        <div className="mb-4 p-2 rounded-md bg-muted/30 flex items-center justify-between text-xs">
          <div className="flex items-center gap-1.5">
            <TrendingUp className="h-3 w-3 text-muted-foreground" />
            <span className="text-muted-foreground">시장 감성</span>
          </div>
          <div className="flex items-center gap-2">
            <Badge
              variant={overallVariant(sentiment.overall)}
              className="text-[10px] py-0"
            >
              {overallLabel(sentiment.overall)}
            </Badge>
            {sentiment.fearGreedIndex != null && (
              <span className="font-mono text-muted-foreground">F&G {sentiment.fearGreedIndex}</span>
            )}
          </div>
        </div>
      )}

      {/* Actions */}
      <div className="flex items-center space-x-2">
        <Button
          variant={isRunning ? 'destructive' : 'default'}
          size="sm"
          className="flex-1"
          data-testid={`strategy-toggle-${strategy.id}`}
          aria-label={isRunning ? `${strategy.name} 전략 중지` : `${strategy.name} 전략 시작`}
          disabled={isToggling}
          onClick={() => onToggle(strategy.id.toString())}
        >
          <ToggleButtonContent isToggling={!!isToggling} isRunning={isRunning} />
        </Button>
        <Button
          variant="outline"
          size="sm"
          data-testid={`strategy-configure-${strategy.id}`}
          aria-label={`${strategy.name} 전략 설정`}
          onClick={() => onConfigure(strategy.id.toString())}
        >
          <Settings className="h-4 w-4" />
        </Button>
        {onBacktest && (
          <Button
            variant="outline"
            size="sm"
            aria-label={`${strategy.name} 백테스트`}
            onClick={() => onBacktest(strategy.id.toString())}
          >
            <BarChart3 className="h-4 w-4" />
          </Button>
        )}
        {onViewLogs && (
          <Button
            variant="outline"
            size="sm"
            aria-label={`${strategy.name} 로그 보기`}
            onClick={() => onViewLogs(strategy.id.toString())}
          >
            <Terminal className="h-4 w-4" />
          </Button>
        )}
        {onDelete && (
          confirmDelete ? (
            <div className="flex items-center space-x-1">
              <Button
                variant="destructive"
                size="sm"
                disabled={isDeleting || isRunning}
                data-testid={`strategy-delete-confirm-${strategy.id}`}
                onClick={() => {
                  onDelete(strategy.id.toString());
                  setConfirmDelete(false);
                }}
              >
                {isDeleting ? <Loader2 className="h-4 w-4 animate-spin" /> : '확인'}
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setConfirmDelete(false)}
              >
                취소
              </Button>
            </div>
          ) : (
            <Button
              variant="ghost"
              size="sm"
              disabled={isRunning}
              data-testid={`strategy-delete-${strategy.id}`}
              aria-label={`${strategy.name} 전략 삭제`}
              title={isRunning ? '실행 중인 전략은 삭제할 수 없습니다' : '전략 삭제'}
              onClick={() => setConfirmDelete(true)}
            >
              <Trash2 className="h-4 w-4 text-muted-foreground hover:text-destructive" />
            </Button>
          )
        )}
      </div>
    </div>
  )
}
