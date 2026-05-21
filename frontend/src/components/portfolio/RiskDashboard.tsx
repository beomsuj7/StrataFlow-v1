'use client'

import { usePortfolioRisk, useStockNames } from '@/lib/hooks/use-queries'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn, formatCurrency, formatPercent, formatStockLabel } from '@/lib/utils'
import {
  ShieldAlert, TrendingDown, Activity, BarChart3,
  Loader2, AlertCircle, RefreshCw, Target, Scale,
} from 'lucide-react'
import { useState, useMemo } from 'react'
import Link from 'next/link'
import { StockLabel } from '@/components/ui/stock-label'

function riskColor(value: number, thresholds: [number, number]) {
  if (value >= thresholds[1]) return 'text-red-600 dark:text-red-400'
  if (value >= thresholds[0]) return 'text-yellow-600 dark:text-yellow-400'
  return 'text-green-600 dark:text-green-400'
}

function riskBadge(label: string, value: number, thresholds: [number, number]) {
  const color = value >= thresholds[1] ? 'destructive' : value >= thresholds[0] ? 'secondary' : 'default'
  return <Badge variant={color} className="text-[10px]">{label}</Badge>
}

export function RiskDashboard() {
  const [lookback, setLookback] = useState(90)

  const { data: risk, isLoading, error, refetch, isFetching } = usePortfolioRisk(lookback, {
    refetchInterval: 120_000,
    refetchIntervalInBackground: false,
  })

  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-[40vh]">
        <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[40vh] gap-3">
        <AlertCircle className="h-10 w-10 text-red-500" />
        <p className="text-sm text-muted-foreground">
          리스크 데이터를 불러올 수 없습니다
        </p>
        <Button onClick={() => refetch()} variant="outline" size="sm">
          <RefreshCw className="h-4 w-4 mr-2" /> 재시도
        </Button>
      </div>
    )
  }

  if (!risk) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[40vh] gap-3">
        <ShieldAlert className="h-10 w-10 text-muted-foreground/50" />
        <p className="text-sm text-muted-foreground">
          리스크 데이터가 없습니다
        </p>
        <p className="text-xs text-muted-foreground">
          포트폴리오에 포지션을 추가하면 리스크 지표가 계산됩니다
        </p>
        <Button onClick={() => refetch()} variant="outline" size="sm">
          <RefreshCw className="h-4 w-4 mr-2" /> 새로고침
        </Button>
      </div>
    )
  }

  return (
    <div className="space-y-6" data-testid="risk-dashboard">
      {/* Header with lookback selector */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-base sm:text-lg font-semibold flex items-center gap-2">
            <ShieldAlert className="h-4 sm:h-5 w-4 sm:w-5" />
            리스크 대시보드
          </h2>
          <p className="text-sm text-muted-foreground">포트폴리오 위험 분석 지표</p>
        </div>
        <div className="flex items-center gap-1 flex-wrap">
          {[30, 60, 90, 180, 365].map((d) => (
            <Button
              key={d}
              variant={lookback === d ? 'default' : 'outline'}
              size="sm"
              className="h-9 sm:h-7 text-xs px-2"
              onClick={() => setLookback(d)}
            >
              {d}일
            </Button>
          ))}
          <Button
            onClick={() => refetch()}
            variant="ghost"
            size="sm"
            disabled={isFetching}
          >
            <RefreshCw className={cn('h-4 w-4', isFetching && 'animate-spin')} />
          </Button>
        </div>
      </div>

      {/* Primary Risk Metrics */}
      <div className="grid gap-3 sm:gap-4 grid-cols-2 lg:grid-cols-4">
        {/* VaR 95% */}
        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center gap-1">
              <TrendingDown className="h-4 w-4 text-red-500" />
              VaR (95%)
            </CardDescription>
          </CardHeader>
          <CardContent>
            <p className={cn('text-2xl font-bold', riskColor(Math.abs(risk.var_95), [5, 10]))}>
              {Number(risk.var_95).toFixed(2)}%
            </p>
            <p className="text-xs text-muted-foreground mt-1">
              일 최대 예상 손실 (95% 신뢰)
            </p>
          </CardContent>
        </Card>

        {/* VaR 99% */}
        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center gap-1">
              <TrendingDown className="h-4 w-4 text-red-600" />
              VaR (99%)
            </CardDescription>
          </CardHeader>
          <CardContent>
            <p className={cn('text-2xl font-bold', riskColor(Math.abs(risk.var_99), [7, 15]))}>
              {Number(risk.var_99).toFixed(2)}%
            </p>
            <p className="text-xs text-muted-foreground mt-1">
              일 최대 예상 손실 (99% 신뢰)
            </p>
          </CardContent>
        </Card>

        {/* Beta */}
        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center gap-1">
              <Activity className="h-4 w-4" />
              베타 (β)
            </CardDescription>
          </CardHeader>
          <CardContent>
            <p className={cn('text-2xl font-bold',
              risk.beta > 1.5 ? 'text-red-600 dark:text-red-400' :
              risk.beta > 1.0 ? 'text-yellow-600 dark:text-yellow-400' :
              'text-green-600 dark:text-green-400'
            )}>
              {Number(risk.beta).toFixed(2)}
            </p>
            <p className="text-xs text-muted-foreground mt-1">
              시장 대비 민감도 ({risk.beta > 1 ? '공격적' : '방어적'})
            </p>
          </CardContent>
        </Card>

        {/* Volatility */}
        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center gap-1">
              <BarChart3 className="h-4 w-4" />
              변동성
            </CardDescription>
          </CardHeader>
          <CardContent>
            <p className={cn('text-2xl font-bold', riskColor(risk.volatility, [15, 30]))}>
              {Number(risk.volatility).toFixed(1)}%
            </p>
            <p className="text-xs text-muted-foreground mt-1">
              연율화 변동성
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Secondary Risk Metrics */}
      <div className="grid gap-3 sm:gap-4 grid-cols-1 sm:grid-cols-2 lg:grid-cols-3">
        {/* Sharpe Ratio */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium">샤프 비율</CardTitle>
          </CardHeader>
          <CardContent>
            <p className={cn('text-3xl font-bold',
              risk.sharpe_ratio >= 2 ? 'text-green-600 dark:text-green-400' :
              risk.sharpe_ratio >= 1 ? 'text-yellow-600 dark:text-yellow-400' :
              'text-red-600 dark:text-red-400'
            )}>
              {Number(risk.sharpe_ratio).toFixed(2)}
            </p>
            <p className="text-xs text-muted-foreground mt-1">
              {risk.sharpe_ratio >= 2 ? '우수' : risk.sharpe_ratio >= 1 ? '양호' : risk.sharpe_ratio >= 0 ? '보통' : '부진'}
              {' '}-- 위험 대비 수익
            </p>
          </CardContent>
        </Card>

        {/* Sortino Ratio */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium">소르티노 비율</CardTitle>
          </CardHeader>
          <CardContent>
            <p className={cn('text-3xl font-bold',
              risk.sortino_ratio >= 2 ? 'text-green-600 dark:text-green-400' :
              risk.sortino_ratio >= 1 ? 'text-yellow-600 dark:text-yellow-400' :
              'text-red-600 dark:text-red-400'
            )}>
              {Number(risk.sortino_ratio).toFixed(2)}
            </p>
            <p className="text-xs text-muted-foreground mt-1">
              하방 위험 대비 수익
            </p>
          </CardContent>
        </Card>

        {/* Max Drawdown */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium">최대 낙폭 (MDD)</CardTitle>
          </CardHeader>
          <CardContent>
            <p className={cn('text-3xl font-bold',
              risk.max_drawdown > -10 ? 'text-green-600 dark:text-green-400' :
              risk.max_drawdown > -25 ? 'text-yellow-600 dark:text-yellow-400' :
              'text-red-600 dark:text-red-400'
            )}>
              {Number(risk.max_drawdown).toFixed(1)}%
            </p>
            <p className="text-xs text-muted-foreground mt-1">
              고점 대비 최대 하락폭
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Concentration & Exposure */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <Target className="h-4 w-4" />
            집중도 및 익스포저
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="p-3 rounded-lg bg-muted/50">
              <p className="text-xs text-muted-foreground">총 익스포저</p>
              <p className="text-lg font-bold">{formatCurrency(risk.total_exposure)}</p>
            </div>
            <div className="p-3 rounded-lg bg-muted/50">
              <p className="text-xs text-muted-foreground">포지션 수</p>
              <p className="text-lg font-bold">{risk.position_count}</p>
            </div>
            <div className="p-3 rounded-lg bg-muted/50">
              <p className="text-xs text-muted-foreground">최대 포지션 비중</p>
              <p className={cn('text-lg font-bold', riskColor(risk.largest_position_pct, [30, 50]))}>
                {Number(risk.largest_position_pct).toFixed(1)}%
              </p>
            </div>
            <div className="p-3 rounded-lg bg-muted/50">
              <p className="text-xs text-muted-foreground">집중도 지수</p>
              <p className={cn('text-lg font-bold', riskColor(risk.concentration_risk * 100, [40, 70]))}>
                {Number(Number(risk.concentration_risk) * 100).toFixed(1)}%
              </p>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* #12: Risk Action Suggestions */}
      {(risk.max_drawdown < -25 || risk.largest_position_pct > 40 || risk.concentration_risk > 0.5 || risk.var_95 < -8) && (
        <Card className="border-amber-200 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/30">
          <CardContent className="py-3 px-4 space-y-2">
            <p className="text-sm font-medium text-amber-800 dark:text-amber-300 flex items-center gap-2">
              <AlertCircle className="h-4 w-4" />
              리스크 개선 제안
            </p>
            <ul className="text-xs text-amber-700 dark:text-amber-400 space-y-1 ml-6 list-disc">
              {risk.max_drawdown < -25 && <li>최대 낙폭이 {Number(risk.max_drawdown).toFixed(1)}%로 높습니다. 손절 기준 점검을 권장합니다.</li>}
              {risk.largest_position_pct > 40 && <li>최대 포지션 비중이 {Number(risk.largest_position_pct).toFixed(0)}%입니다. 분산투자를 고려하세요.</li>}
              {risk.concentration_risk > 0.5 && <li>집중도 지수가 높습니다. 종목 추가로 분산 효과를 높일 수 있습니다.</li>}
              {risk.var_95 < -8 && <li>일일 VaR(95%)가 {Number(risk.var_95).toFixed(1)}%입니다. 포지션 축소를 검토하세요.</li>}
            </ul>
            <Link href="/portfolio?tab=rebalance" className="inline-block mt-1">
              <Button size="sm" variant="outline" className="h-7 text-xs border-amber-300 text-amber-700 hover:bg-amber-100 dark:border-amber-700 dark:text-amber-300">
                <Scale className="h-3 w-3 mr-1" />
                리밸런싱으로 이동
              </Button>
            </Link>
          </CardContent>
        </Card>
      )}

      {/* #9: Per-position risk contribution (based on weight) */}
      {(() => {
        const posRisks = (risk as Record<string, unknown>).position_risks;
        if (!Array.isArray(posRisks) || posRisks.length === 0) return null;
        return (
          <Card>
            <CardHeader>
              <CardTitle className="text-sm font-medium flex items-center gap-2">
                <BarChart3 className="h-4 w-4" />
                포지션별 리스크 기여도
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-2">
                {(posRisks as Array<{ symbol: string; weight_pct: number; contribution_pct: number }>)
                  .sort((a, b) => b.contribution_pct - a.contribution_pct)
                  .slice(0, 10)
                  .map((pr) => (
                    <div key={pr.symbol} className="flex items-center gap-2">
                      <StockLabel symbol={pr.symbol} className="text-xs w-20 shrink-0 truncate" />
                      <div className="flex-1 h-3 rounded-full bg-muted overflow-hidden">
                        <div
                          className={cn('h-full rounded-full', pr.contribution_pct > 30 ? 'bg-red-500' : pr.contribution_pct > 15 ? 'bg-yellow-500' : 'bg-blue-500')}
                          style={{ width: `${Math.min(pr.contribution_pct, 100)}%` }}
                        />
                      </div>
                      <span className="text-xs text-muted-foreground w-12 text-right">{Number(pr.contribution_pct).toFixed(1)}%</span>
                    </div>
                  ))}
              </div>
            </CardContent>
          </Card>
        );
      })()}
    </div>
  )
}
