'use client'

import { useState, useMemo, useEffect } from 'react'
import {
  usePredictionScore,
  usePredictionForecast,
  usePredictionAnomalies,
  usePredictionBatchScoresMutation,
} from '@/lib/hooks/use-queries'
import { useCrawlerRecommendations } from '@/lib/hooks/use-intelligence-queries'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeletons'
import { cn, formatStockLabel } from '@/lib/utils'
import {
  Brain, TrendingUp, TrendingDown, AlertTriangle,
  BarChart3, Activity, Shield, Zap, Search, RefreshCw,
} from 'lucide-react'
import {
  AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer,
  CartesianGrid, ReferenceLine,
} from 'recharts'
import type { EnsembleScoreResponse, AnomalyAlertResponse } from '@/lib/api/prediction'
import { useStockNames } from '@/lib/hooks/use-stock-queries'

// =============================================
// Helper functions
// =============================================

function getActionColor(action: string): string {
  switch (action) {
    case 'strong_buy': return 'text-green-400 bg-green-900/30'
    case 'buy': return 'text-green-300 bg-green-900/20'
    case 'hold': return 'text-yellow-300 bg-yellow-900/20'
    case 'sell': return 'text-red-300 bg-red-900/20'
    case 'strong_sell': return 'text-red-400 bg-red-900/30'
    default: return 'text-foreground bg-muted'
  }
}

function getActionLabel(action: string): string {
  switch (action) {
    case 'strong_buy': return '강력 매수'
    case 'buy': return '매수'
    case 'hold': return '보합'
    case 'sell': return '매도'
    case 'strong_sell': return '강력 매도'
    default: return action
  }
}

function getScoreColor(score: number): string {
  if (score >= 75) return 'text-green-400'
  if (score >= 60) return 'text-green-300'
  if (score >= 40) return 'text-yellow-300'
  if (score >= 25) return 'text-red-300'
  return 'text-red-400'
}

function getTrendIcon(direction: string) {
  if (direction.includes('up')) return <TrendingUp className="h-4 w-4 text-green-400" />
  if (direction.includes('down')) return <TrendingDown className="h-4 w-4 text-red-400" />
  return <Activity className="h-4 w-4 text-yellow-400" />
}

function getSeverityColor(severity: number): string {
  if (severity >= 0.7) return 'bg-red-900/30 text-red-400'
  if (severity >= 0.4) return 'bg-yellow-900/30 text-yellow-300'
  return 'bg-blue-900/30 text-blue-300'
}

// =============================================
// Components
// =============================================

function ScoreGauge({ score, size = 'lg' }: { score: number; size?: 'sm' | 'lg' }) {
  const radius = size === 'lg' ? 60 : 30
  const stroke = size === 'lg' ? 10 : 6
  const circumference = 2 * Math.PI * radius
  const offset = circumference - (score / 100) * circumference

  return (
    <div className="relative inline-flex items-center justify-center">
      <svg width={(radius + stroke) * 2} height={(radius + stroke) * 2}>
        <circle
          cx={radius + stroke} cy={radius + stroke} r={radius}
          fill="none" stroke="rgba(255,255,255,0.1)" strokeWidth={stroke}
        />
        <circle
          cx={radius + stroke} cy={radius + stroke} r={radius}
          fill="none"
          stroke={score >= 70 ? '#4ade80' : score >= 40 ? '#facc15' : '#f87171'}
          strokeWidth={stroke}
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          strokeLinecap="round"
          transform={`rotate(-90 ${radius + stroke} ${radius + stroke})`}
        />
      </svg>
      <span className={cn(
        "absolute font-bold",
        size === 'lg' ? 'text-3xl' : 'text-lg',
        getScoreColor(score),
      )}>
        {Number(score).toFixed(0)}
      </span>
    </div>
  )
}

function SignalBreakdown({ score }: { score: EnsembleScoreResponse }) {
  const [showDetails, setShowDetails] = useState(false)

  const signals = [
    { name: 'ML 예측', value: score.ml_score, icon: Brain },
    { name: '시계열', value: score.timeseries_score, icon: TrendingUp },
    { name: '이벤트', value: score.anomaly_score, icon: Zap },
    { name: '기술지표', value: score.technical_score, icon: BarChart3 },
    { name: '수급', value: score.supply_demand_score, icon: Activity },
    { name: '감성', value: score.sentiment_score, icon: Brain },
  ]

  const totalWeightedScore = score.components.reduce((sum, c) => sum + c.weighted_score, 0)

  return (
    <div className="space-y-4">
      {/* 카테고리별 점수 요약 */}
      <div className="grid grid-cols-2 gap-3">
        {signals.map(s => (
          <div key={s.name} className="flex items-center gap-2 p-2 rounded bg-muted/50">
            <s.icon className="h-4 w-4 text-muted-foreground shrink-0" />
            <div className="flex-1 min-w-0">
              <div className="text-xs text-muted-foreground">{s.name}</div>
              <div className="flex items-center gap-2">
                <div className="flex-1 h-1.5 bg-muted rounded-full overflow-hidden">
                  <div
                    className={cn(
                      "h-full rounded-full transition-all",
                      s.value >= 60 ? 'bg-green-400' : s.value >= 40 ? 'bg-yellow-400' : 'bg-red-400',
                    )}
                    style={{ width: `${s.value}%` }}
                  />
                </div>
                <span className={cn("text-sm font-mono", getScoreColor(s.value))}>
                  {Number(s.value).toFixed(0)}
                </span>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* 상세 분해 토글 */}
      {score.components.length > 0 && (
        <>
          <Button
            variant="ghost"
            size="sm"
            className="w-full text-purple-400 hover:text-purple-300"
            onClick={() => setShowDetails(!showDetails)}
          >
            {showDetails ? '산출 근거 숨기기' : '산출 근거 보기 (가중치 · 기여도 · 설명)'}
          </Button>

          {showDetails && (
            <div className="space-y-3 border-t border-border pt-3">
              {/* 가중치 기여??차트 */}
              <div className="text-xs text-muted-foreground mb-2">
                총점 = Σ(정규화 점수 × 가중치) = <span className="text-foreground font-mono">{Number(totalWeightedScore).toFixed(1)}</span>
              </div>

              {score.components.map((comp) => (
                <div key={comp.name} className="p-3 rounded-lg bg-muted/40 space-y-2">
                  {/* 시그널 이름 + 가중치 + 점수 */}
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-foreground">{comp.name}</span>
                      <Badge variant="outline" className="text-[10px] px-1.5 py-0 text-purple-400 border-purple-800">
                        가중치 {Number(Number(comp.weight) * 100).toFixed(0)}%
                      </Badge>
                    </div>
                    <div className="flex items-center gap-2 text-sm">
                      <span className="text-muted-foreground">{Number(comp.normalized_score).toFixed(0)}</span>
                      <span className="text-muted-foreground">×</span>
                      <span className="text-muted-foreground">{Number(comp.weight).toFixed(2)}</span>
                      <span className="text-muted-foreground">=</span>
                      <span className={cn("font-bold font-mono", getScoreColor(comp.weighted_score / comp.weight))}>
                        {Number(comp.weighted_score).toFixed(1)}
                      </span>
                    </div>
                  </div>

                  {/* 기여도 바 */}
                  <div className="relative h-2 bg-muted rounded-full overflow-hidden">
                    <div
                      className="absolute inset-y-0 left-0 rounded-full bg-purple-500/60"
                      style={{ width: `${totalWeightedScore > 0 ? (comp.weighted_score / totalWeightedScore) * 100 : 0}%` }}
                    />
                  </div>

                  {/* 신뢰도 + 설명 */}
                  <div className="flex items-start gap-2">
                    <span className="text-[10px] text-muted-foreground shrink-0 mt-0.5">
                      신뢰도: {Number(comp.confidence * 100).toFixed(0)}%
                    </span>
                    {comp.description && (
                      <p className="text-xs text-muted-foreground leading-relaxed">{comp.description}</p>
                    )}
                  </div>
                </div>
              ))}

              {/* 총점 공식 */}
              <div className="p-2 rounded bg-muted/60 text-xs text-muted-foreground space-y-1">
                <div className="font-medium text-foreground">점수 산출 공식</div>
                <div>총점 = ML(25%) + 시계열(15%) + 이벤트(15%) + 기술지표(20%) + 수급(15%) + 감성(10%)</div>
                <div className="text-muted-foreground">100점 만점, {'>'} 70 매수 고려, {'<'} 40 매도 고려</div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}

function AnomalyCard({ alert }: { alert: AnomalyAlertResponse }) {
  return (
    <div className={cn("p-3 rounded-lg", getSeverityColor(alert.severity))}>
      <div className="flex items-center gap-2 mb-1">
        <AlertTriangle className="h-4 w-4" />
        <span className="text-sm font-medium">{alert.anomaly_type.replace('_', ' ')}</span>
        <Badge variant="outline" className="ml-auto text-xs">
          {alert.event_sentiment}
        </Badge>
      </div>
      <p className="text-sm opacity-80">{alert.description}</p>
      <div className="flex items-center gap-2 mt-1 text-xs opacity-60">
        <span>심각도: {Number(alert.severity * 100).toFixed(0)}%</span>
        <span>·</span>
        <span>{new Date(alert.detected_at).toLocaleDateString('ko-KR')}</span>
      </div>
    </div>
  )
}

// =============================================
// Main Page
// =============================================

export default function PredictionPage({ onSelectSymbol }: { onSelectSymbol?: (symbol: string) => void } = {}) {
  const [symbol, setSymbol] = useState('005930')
  const [searchInput, setSearchInput] = useState('005930')

  // 선택된 종목이 변경될 때 부모 컴포넌트에 알림
  const selectSymbol = (sym: string) => {
    setSymbol(sym)
    setSearchInput(sym)
    onSelectSymbol?.(sym)
  }

  // Queries
  const scoreQuery = usePredictionScore(symbol)
  const forecastQuery = usePredictionForecast(symbol, 5)
  const forecastChartQuery = usePredictionForecast(symbol, 30, { enabled: !!symbol })
  const anomalyQuery = usePredictionAnomalies(symbol)
  const batchMutation = usePredictionBatchScoresMutation()

  // 추천 종목 연동
  const { data: recommendations } = useCrawlerRecommendations(30)
  const recSymbols = useMemo(() => recommendations?.map(r => r.symbol) ?? [], [recommendations])

  // 추천 종목 로드 시 자동 배치 스캔 + 첫 종목 선택
  useEffect(() => {
    if (recSymbols.length > 0 && !batchMutation.data) {
      batchMutation.mutate({ symbols: recSymbols, top_n: 10 })
      selectSymbol(recSymbols[0])
    }
  }, [recSymbols]) // eslint-disable-line react-hooks/exhaustive-deps

  // 종목명 조회
  const batchSymbols = useMemo(() => batchMutation.data?.map(s => s.symbol) ?? [], [batchMutation.data])
  const { data: stockNames } = useStockNames([symbol, ...batchSymbols])

  const handleSearch = () => {
    const trimmed = searchInput.trim()
    if (trimmed) selectSymbol(trimmed)
  }

  const handleBatchScan = () => {
    const symbols = recSymbols.length > 0 ? recSymbols : [
      '005930', '000660', '035720', '051910', '006400',
      '035420', '068270', '105560', '055550', '000270',
    ]
    batchMutation.mutate({ symbols, top_n: 10 })
  }

  return (
    <div className="min-h-screen bg-background text-foreground">
      <div className="max-w-7xl mx-auto px-4 py-6 space-y-6">

        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold flex items-center gap-2">
              <Brain className="h-7 w-7 text-purple-400" />
              AI 주가 예측
            </h1>
            <p className="text-sm text-muted-foreground mt-1">
              ML 앙상블 + 시계열 + 이상탐지 + 기술지표 + 수급 + 감성 통합 분석
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={handleBatchScan} disabled={batchMutation.isPending}>
            <RefreshCw className={cn("h-4 w-4 mr-1", batchMutation.isPending && "animate-spin")} />
            Top 10 스캔
          </Button>
        </div>

        {/* Search Bar */}
        <div className="flex gap-2">
          <Input
            placeholder="종목 코드 입력 (예: 005930)"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
            className="bg-card border-border max-w-xs"
          />
          <Button onClick={handleSearch}>
            <Search className="h-4 w-4 mr-1" /> 분석
          </Button>
        </div>

        {/* Main Score Card */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">

          {/* Ensemble Score */}
          <Card className="bg-card border-border lg:col-span-1">
            <CardHeader>
              <CardTitle className="text-lg flex items-center gap-2">
                <Shield className="h-5 w-5 text-purple-400" />
                종합 AI 스코어 — {formatStockLabel(stockNames?.[symbol], symbol)}
              </CardTitle>
            </CardHeader>
            <CardContent>
              {scoreQuery.isLoading ? (
                <Skeleton className="h-40 w-full" />
              ) : scoreQuery.data ? (
                <div className="space-y-4">
                  <div className="flex items-center justify-center">
                    <ScoreGauge score={scoreQuery.data.total_score} />
                  </div>
                  <div className="text-center">
                    <Badge className={cn("text-lg px-4 py-1", getActionColor(scoreQuery.data.action))}>
                      {getActionLabel(scoreQuery.data.action)}
                    </Badge>
                    <p className="text-sm text-muted-foreground mt-2">
                      신뢰도: {Number(scoreQuery.data.confidence * 100).toFixed(0)}%
                    </p>
                    {scoreQuery.data.scored_at && (
                      <p className="text-xs text-muted-foreground mt-1">
                        분석 시각: {new Date(scoreQuery.data.scored_at).toLocaleString('ko-KR')}
                      </p>
                    )}
                  </div>
                  {scoreQuery.data.risk_flags.length > 0 && (
                    <div className="space-y-1">
                      {scoreQuery.data.risk_flags.map((flag, i) => (
                        <div key={i} className="text-xs text-yellow-400 flex items-center gap-1">
                          <AlertTriangle className="h-3 w-3" />
                          {flag}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : scoreQuery.isError ? (
                <p className="text-muted-foreground text-center">데이터를 불러올 수 없습니다</p>
              ) : (
                <p className="text-muted-foreground text-center">{formatStockLabel(stockNames?.[symbol], symbol)} 종목은 아직 AI 분석이 되지 않았습니다<br/><span className="text-xs">최소 60일 이상의 가격 데이터가 필요합니다</span></p>
              )}
            </CardContent>
          </Card>

          {/* Signal Breakdown */}
          <Card className="bg-card border-border lg:col-span-2">
            <CardHeader>
              <CardTitle className="text-lg flex items-center gap-2">
                <BarChart3 className="h-5 w-5 text-blue-400" />
                시그널 상세
              </CardTitle>
            </CardHeader>
            <CardContent>
              {scoreQuery.isLoading ? (
                <Skeleton className="h-40 w-full" />
              ) : scoreQuery.data ? (
                <SignalBreakdown score={scoreQuery.data} />
              ) : (
                <p className="text-muted-foreground text-center">종목을 검색해주세요</p>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Forecast & Anomalies */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">

          {/* Time Series Forecast */}
          <Card className="bg-card border-border">
            <CardHeader>
              <CardTitle className="text-lg flex items-center gap-2">
                <TrendingUp className="h-5 w-5 text-green-400" />
                시계열 예측 (5일)
              </CardTitle>
            </CardHeader>
            <CardContent>
              {forecastQuery.isLoading ? (
                <Skeleton className="h-40 w-full" />
              ) : forecastQuery.data ? (
                <div className="space-y-3">
                  <div className="flex items-center gap-3">
                    {getTrendIcon(forecastQuery.data.trend_direction)}
                    <span className="text-lg font-bold">
                      {forecastQuery.data.predicted_return_pct >= 0 ? '+' : ''}
                      {Number(forecastQuery.data.predicted_return_pct).toFixed(2)}%
                    </span>
                    <Badge variant="outline">{forecastQuery.data.model_type}</Badge>
                    <span className="text-sm text-muted-foreground ml-auto">
                      MAPE: {Number(forecastQuery.data.mape ?? 0).toFixed(1) ?? 'N/A'}%
                    </span>
                  </div>
                  <div className="space-y-1.5">
                    {forecastQuery.data.forecast_points.map((fp, i) => (
                      <div key={i} className="flex items-center justify-between text-sm">
                        <span className="text-muted-foreground">
                          {new Date(fp.date).toLocaleDateString('ko-KR', { month: 'short', day: 'numeric' })}
                        </span>
                        <div className="flex items-center gap-3">
                          <span className="text-xs text-muted-foreground">
                            {fp.lower_bound.toLocaleString()}
                          </span>
                          <span className="font-mono font-bold">
                            {fp.predicted_price.toLocaleString()}
                          </span>
                          <span className="text-xs text-muted-foreground">
                            {fp.upper_bound.toLocaleString()}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <p className="text-muted-foreground text-center">{formatStockLabel(stockNames?.[symbol], symbol)} 예측 데이터 없음 (최소 60일 가격 데이터 필요)</p>
              )}
            </CardContent>
          </Card>

          {/* Anomaly Alerts */}
          <Card className="bg-card border-border">
            <CardHeader>
              <CardTitle className="text-lg flex items-center gap-2">
                <AlertTriangle className="h-5 w-5 text-yellow-400" />
                이상 탐지 알림
              </CardTitle>
            </CardHeader>
            <CardContent>
              {anomalyQuery.isLoading ? (
                <Skeleton className="h-40 w-full" />
              ) : anomalyQuery.data && anomalyQuery.data.length > 0 ? (
                <div className="space-y-2">
                  {anomalyQuery.data.map((alert, i) => (
                    <AnomalyCard key={i} alert={alert} />
                  ))}
                </div>
              ) : (
                <p className="text-muted-foreground text-center">감지된 이상 없음</p>
              )}
            </CardContent>
          </Card>
        </div>

        {/* AI 주가 예측 차트 (30일) */}
        <Card className="bg-card border-border">
          <CardHeader>
            <CardTitle className="text-lg flex items-center gap-2">
              <Activity className="h-5 w-5 text-orange-400" />
              AI 주가 예측 차트 — {formatStockLabel(stockNames?.[symbol], symbol)}
            </CardTitle>
          </CardHeader>
          <CardContent>
            {forecastChartQuery.isLoading ? (
              <Skeleton className="h-64 w-full" />
            ) : forecastChartQuery.data ? (() => {
              const forecast = forecastChartQuery.data
              const histFit = forecast.historical_fit ?? []
              const historyData = histFit.map((hp) => ({
                date: hp.date.slice(5, 10),
                actual: Math.round(hp.actual_price),
                fitted: Math.round(hp.fitted_price),
                predicted: null as number | null,
                lower: null as number | null,
                upper: null as number | null,
              }))
              const forecastData = forecast.forecast_points.map((fp) => ({
                date: new Date(fp.date).toLocaleDateString('ko-KR', { month: 'numeric', day: 'numeric' }).replace('. ', '/').replace('.', ''),
                actual: null as number | null,
                fitted: null as number | null,
                predicted: Math.round(fp.predicted_price),
                lower: Math.round(fp.lower_bound),
                upper: Math.round(fp.upper_bound),
              }))
              const lastActual = historyData[historyData.length - 1]
              if (lastActual && forecastData.length > 0) {
                forecastData[0].actual = lastActual.actual
                forecastData[0].fitted = lastActual.fitted
              }
              const chartData = [...historyData, ...forecastData]
              const todayIdx = historyData.length - 1
              const trendUp = forecast.trend_direction.includes('up')

              return (
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      {trendUp ? <TrendingUp className="h-4 w-4 text-green-400" /> : <TrendingDown className="h-4 w-4 text-red-400" />}
                      <Badge variant={trendUp ? 'default' : 'destructive'} className="text-xs">
                        {forecast.predicted_return_pct > 0 ? '+' : ''}{forecast.predicted_return_pct.toFixed(1)}%
                      </Badge>
                      <Badge variant="outline" className="text-xs">{forecast.model_type}</Badge>
                    </div>
                    <span className="text-xs text-muted-foreground">
                      신뢰도 {(forecast.confidence_score * 100).toFixed(0)}%
                      {forecast.mape != null && ` · MAPE ${forecast.mape.toFixed(1)}%`}
                    </span>
                  </div>
                  <div className="flex gap-3 text-[10px] text-muted-foreground">
                    <span className="flex items-center gap-1"><span className="inline-block w-3 h-0.5 bg-blue-500" /> 실제 가격</span>
                    <span className="flex items-center gap-1"><span className="inline-block w-3 h-0.5 bg-emerald-500" style={{borderStyle:'dashed'}} /> 모델 적합</span>
                    <span className="flex items-center gap-1"><span className="inline-block w-3 h-0.5 bg-orange-500" /> 미래 예측</span>
                    <span className="flex items-center gap-1"><span className="inline-block w-3 h-2 bg-orange-100/20 border border-orange-500/30" /> 신뢰 구간</span>
                  </div>
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={chartData} margin={{ top: 5, right: 10, bottom: 5, left: 5 }}>
                        <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                        <XAxis dataKey="date" tick={{ fontSize: 9 }} interval={Math.floor(chartData.length / 8)} />
                        <YAxis tick={{ fontSize: 9 }} domain={['auto', 'auto']} tickFormatter={(v: number) => `${(v / 10000).toFixed(1)}만`} />
                        <Tooltip
                          formatter={(value: any, name: string) => {
                            if (value == null) return ['-', name]
                            const label = name === 'actual' ? '실제' : name === 'fitted' ? '모델 적합' : name === 'predicted' ? '예측' : name === 'upper' ? '상한' : '하한'
                            return [`${Number(value).toLocaleString('ko-KR')}원`, label]
                          }}
                          labelStyle={{ fontSize: 11 }}
                          contentStyle={{ fontSize: 11, backgroundColor: 'hsl(var(--card))', borderColor: 'hsl(var(--border))' }}
                        />
                        <ReferenceLine x={chartData[todayIdx]?.date} stroke="#888" strokeDasharray="4 4" label={{ value: '오늘', fontSize: 9, position: 'top' }} />
                        <Area type="monotone" dataKey="upper" stroke="none" fill="rgba(249,115,22,0.15)" connectNulls={false} />
                        <Area type="monotone" dataKey="lower" stroke="none" fill="hsl(var(--card))" fillOpacity={1} connectNulls={false} />
                        <Area type="monotone" dataKey="actual" stroke="#3b82f6" fill="rgba(59,130,246,0.1)" strokeWidth={2} connectNulls={false} dot={false} />
                        <Area type="monotone" dataKey="fitted" stroke="#10b981" fill="none" strokeWidth={1.5} strokeDasharray="4 2" connectNulls={false} dot={false} />
                        <Area type="monotone" dataKey="predicted" stroke="#f97316" fill="rgba(249,115,22,0.1)" strokeWidth={2} connectNulls={false} dot={false} />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="flex justify-between text-[10px] text-muted-foreground">
                    <span>과거 {histFit.length}일 (실제 vs 모델) + 미래 30일 예측</span>
                  </div>
                </div>
              )
            })() : (
              <p className="text-muted-foreground text-center">{formatStockLabel(stockNames?.[symbol], symbol)} 예측 차트 데이터 없음 (최소 60일 가격 데이터 필요)</p>
            )}
          </CardContent>
        </Card>

        {/* Batch Results */}
        {batchMutation.data && batchMutation.data.length > 0 && (
          <Card className="bg-card border-border">
            <CardHeader>
              <CardTitle className="text-lg flex items-center gap-2">
                <Zap className="h-5 w-5 text-orange-400" />
                Top 종목 AI 스코어              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-muted-foreground border-b border-border">
                      <th className="py-2 text-left">#</th>
                      <th className="py-2 text-left">종목</th>
                      <th className="py-2 text-center">스코어</th>
                      <th className="py-2 text-center">추천</th>
                      <th className="py-2 text-center">신뢰도</th>
                      <th className="py-2 text-center">ML</th>
                      <th className="py-2 text-center">기술</th>
                      <th className="py-2 text-center">수급</th>
                      <th className="py-2 text-center">시계열</th>
                      <th className="py-2 text-center">이벤트</th>
                      <th className="py-2 text-center">감성</th>
                    </tr>
                  </thead>
                  <tbody>
                    {batchMutation.data.map((s, i) => (
                      <tr
                        key={s.symbol}
                        className="border-b border-border/50 hover:bg-muted/30 cursor-pointer"
                        onClick={() => selectSymbol(s.symbol)}
                      >
                        <td className="py-2 text-muted-foreground">{i + 1}</td>
                        <td className="py-2 font-mono font-bold">{formatStockLabel(stockNames?.[s.symbol], s.symbol)}</td>
                        <td className="py-2 text-center">
                          <span className={cn("font-bold", getScoreColor(s.total_score))}>
                            {Number(s.total_score).toFixed(0)}
                          </span>
                        </td>
                        <td className="py-2 text-center">
                          <Badge className={cn("text-xs", getActionColor(s.action))}>
                            {getActionLabel(s.action)}
                          </Badge>
                        </td>
                        <td className="py-2 text-center text-muted-foreground">
                          {Number(s.confidence * 100).toFixed(0)}%
                        </td>
                        <td className="py-2 text-center">{Number(s.ml_score).toFixed(0)}</td>
                        <td className="py-2 text-center">{Number(s.technical_score).toFixed(0)}</td>
                        <td className="py-2 text-center">{Number(s.supply_demand_score).toFixed(0)}</td>
                        <td className="py-2 text-center">{Number(s.timeseries_score).toFixed(0)}</td>
                        <td className="py-2 text-center">{Number(s.anomaly_score).toFixed(0)}</td>
                        <td className="py-2 text-center">{Number(s.sentiment_score).toFixed(0)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  )
}
