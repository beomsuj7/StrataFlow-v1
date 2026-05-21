'use client'

import { useEffect, useRef, useState } from 'react'
import {
  createChart,
  IChartApi,
  ISeriesApi,
  LineData,
  HistogramData,
  Time,
} from 'lightweight-charts'
import { cn } from '@/lib/utils'
import { StockLabel } from '@/components/ui/stock-label'
import { TrendingUp, TrendingDown, Activity, BarChart3, DollarSign } from 'lucide-react'
import { Button } from '@/components/ui/button'

/** Convert HSL (h in degrees, s/l in 0-100) to hex string */
function hslToHex(h: number, s: number, l: number): string {
  s /= 100
  l /= 100
  const a = s * Math.min(l, 1 - l)
  const f = (n: number) => {
    const k = (n + h / 30) % 12
    const color = l - a * Math.max(Math.min(k - 3, 9 - k, 1), -1)
    return Math.round(255 * color).toString(16).padStart(2, '0')
  }
  return `#${f(0)}${f(8)}${f(4)}`
}

/**
 * Resolve CSS custom property to a hex colour that lightweight-charts can parse.
 */
function resolveColor(cssVar: string, fallback: string): string {
  if (typeof window === 'undefined' || typeof document === 'undefined') return fallback
  try {
    const varName = cssVar.replace('hsl(var(', '').replace('))', '').trim()
    const raw = getComputedStyle(document.documentElement).getPropertyValue(varName).trim()
    if (!raw) return fallback
    const parts = raw.replace(/%/g, '').split(/[\s,/]+/).map(Number)
    if (parts.length >= 3 && parts.every(n => !isNaN(n))) {
      return hslToHex(parts[0], parts[1], parts[2])
    }
  } catch { /* silent */ }
  return fallback
}

const chartColors = {
  foreground: '#09090b',
  border: '#e4e4e7',
  green: '#10b981',
  red: '#ef4444',
}

function getChartColors() {
  return {
    textColor: resolveColor('hsl(var(--foreground))', chartColors.foreground),
    borderColor: resolveColor('hsl(var(--border))', chartColors.border),
    gridColor: resolveColor('hsl(var(--border))', chartColors.border),
  }
}

export interface BacktestTrade {
  time: Time
  type: 'buy' | 'sell'
  price: number
  quantity: number
  profit?: number
  reason: string
}

export interface BacktestResult {
  symbol: string
  strategyName: string
  startDate: number
  endDate: number
  initialCapital: number
  finalCapital: number
  totalReturn: number
  totalReturnPercent: number
  maxDrawdown: number
  maxDrawdownPercent: number
  sharpeRatio: number
  winRate: number
  totalTrades: number
  winningTrades: number
  losingTrades: number
  avgWin: number
  avgLoss: number
  profitFactor: number
  equityCurve: LineData[]
  drawdownCurve: LineData[]
  trades: BacktestTrade[]
  monthlyReturns?: HistogramData[]
  period?: string
}

interface BacktestChartProps {
  result: BacktestResult | null
  className?: string
}

export function BacktestChart({ result, className }: Readonly<BacktestChartProps>) {
  const equityChartRef = useRef<HTMLDivElement>(null)
  const drawdownChartRef = useRef<HTMLDivElement>(null)
  const returnsChartRef = useRef<HTMLDivElement>(null)
  
  const equityChartInstance = useRef<IChartApi | null>(null)
  const drawdownChartInstance = useRef<IChartApi | null>(null)
  const returnsChartInstance = useRef<IChartApi | null>(null)
  
  const [viewMode, setViewMode] = useState<'equity' | 'drawdown' | 'returns'>('equity')
  const [showTrades, setShowTrades] = useState(true)

  useEffect(() => {
    if (!result) return

    const colors = getChartColors()

    // Create Equity Curve Chart
    if (equityChartRef.current && result.equityCurve.length > 0) {
      const chart = createChart(equityChartRef.current, {
        width: equityChartRef.current.clientWidth,
        height: 400,
        layout: {
          background: { color: 'transparent' },
          textColor: colors.textColor,
        },
        grid: {
          vertLines: { color: colors.gridColor },
          horzLines: { color: colors.gridColor },
        },
        rightPriceScale: {
          borderColor: colors.borderColor,
        },
        timeScale: {
          borderColor: colors.borderColor,
          timeVisible: true,
          secondsVisible: false,
        },
        crosshair: {
          mode: 1,
        },
      })

      equityChartInstance.current = chart

      const equitySeries = chart.addLineSeries({
        color: result.totalReturn >= 0 ? '#10b981' : '#ef4444',
        lineWidth: 2,
        title: '자산',
        priceFormat: {
          type: 'price',
          precision: 0,
          minMove: 1,
        },
      })

      equitySeries.setData(result.equityCurve)

      // Add trade markers if enabled
      if (showTrades && result.trades.length > 0) {
        const markers = result.trades.map(trade => ({
          time: trade.time,
          color: trade.type === 'buy' ? chartColors.green : chartColors.red,
          shape: trade.type === 'buy' ? 'arrowUp' : 'arrowDown',
          text: `${trade.type === 'buy' ? '매수' : '매도'}\n${trade.price.toLocaleString()}`,
        })) as any[]

        equitySeries.setMarkers(markers)
      }

      chart.timeScale().fitContent()
    }

    // Create Drawdown Chart
    if (drawdownChartRef.current && result.drawdownCurve.length > 0) {
      const chart = createChart(drawdownChartRef.current, {
        width: drawdownChartRef.current.clientWidth,
        height: 250,
        layout: {
          background: { color: 'transparent' },
          textColor: colors.textColor,
        },
        grid: {
          vertLines: { color: colors.gridColor },
          horzLines: { color: colors.gridColor },
        },
        rightPriceScale: {
          borderColor: colors.borderColor,
        },
        timeScale: {
          borderColor: colors.borderColor,
          timeVisible: true,
        },
      })

      drawdownChartInstance.current = chart

      const drawdownSeries = chart.addLineSeries({
        color: chartColors.red,
        lineWidth: 2,
        title: '낙폭 %',
        priceFormat: {
          type: 'percent',
        },
      })

      drawdownSeries.setData(result.drawdownCurve)
      chart.timeScale().fitContent()
    }

    // Create Monthly Returns Chart
    if (returnsChartRef.current && result.monthlyReturns && result.monthlyReturns.length > 0) {
      const chart = createChart(returnsChartRef.current, {
        width: returnsChartRef.current.clientWidth,
        height: 250,
        layout: {
          background: { color: 'transparent' },
          textColor: colors.textColor,
        },
        grid: {
          vertLines: { color: colors.gridColor },
          horzLines: { color: colors.gridColor },
        },
        rightPriceScale: {
          borderColor: colors.borderColor,
        },
        timeScale: {
          borderColor: colors.borderColor,
          timeVisible: true,
        },
      })

      returnsChartInstance.current = chart

      const returnsSeries = chart.addHistogramSeries({
        priceFormat: {
          type: 'percent',
        },
      })

      const coloredReturns = result.monthlyReturns.map(ret => ({
        ...ret,
        color: ret.value >= 0 ? 'rgba(16, 185, 129, 0.7)' : 'rgba(239, 68, 68, 0.7)',
      }))

      returnsSeries.setData(coloredReturns)
      chart.timeScale().fitContent()
    }

    // Handle resize
    const handleResize = () => {
      if (equityChartRef.current && equityChartInstance.current) {
        equityChartInstance.current.applyOptions({
          width: equityChartRef.current.clientWidth,
        })
      }
      if (drawdownChartRef.current && drawdownChartInstance.current) {
        drawdownChartInstance.current.applyOptions({
          width: drawdownChartRef.current.clientWidth,
        })
      }
      if (returnsChartRef.current && returnsChartInstance.current) {
        returnsChartInstance.current.applyOptions({
          width: returnsChartRef.current.clientWidth,
        })
      }
    }

    window.addEventListener('resize', handleResize)

    return () => {
      window.removeEventListener('resize', handleResize)
      if (equityChartInstance.current) equityChartInstance.current.remove()
      if (drawdownChartInstance.current) drawdownChartInstance.current.remove()
      if (returnsChartInstance.current) returnsChartInstance.current.remove()
    }
  }, [result, showTrades])

  if (!result) {
    return (
      <div className={cn('rounded-lg border bg-card p-8', className)}>
        <div className="flex flex-col items-center justify-center text-muted-foreground">
          <Activity className="h-12 w-12 mb-4 opacity-50" />
          <p className="text-lg font-semibold">백테스트 결과 없음</p>
          <p className="text-sm">백테스트를 실행하여 성과 분석을 확인하세요</p>
        </div>
      </div>
    )
  }

  const isProfit = result.totalReturn >= 0

  return (
    <div className={cn('rounded-lg border bg-card', className)}>
      {/* Header - Performance Summary */}
      <div className="p-6 border-b">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-2xl font-bold">{result.strategyName}</h2>
            <div className="flex items-center gap-4 text-sm text-muted-foreground mt-1">
              <StockLabel symbol={result.symbol} />
              <span>•</span>
              <span>
                {new Date(result.startDate).toLocaleDateString()} - {new Date(result.endDate).toLocaleDateString()}
              </span>
            </div>
          </div>
          
          {/* Main Performance Badge */}
          <div className={cn(
            'px-6 py-4 rounded-lg border-2',
            isProfit ? 'bg-green-500/10 border-green-500/50' : 'bg-red-500/10 border-red-500/50'
          )}>
            <div className="text-sm text-muted-foreground mb-1">총 수익률</div>
            <div className={cn(
              'text-3xl font-bold font-mono tabular-nums flex items-center gap-2',
              isProfit ? 'text-green-500' : 'text-red-500'
            )}>
              {isProfit ? <TrendingUp className="h-6 w-6" /> : <TrendingDown className="h-6 w-6" />}
              <span>
                {isProfit ? '+' : ''}W{Math.abs(result.totalReturn).toLocaleString('ko-KR')}
              </span>
            </div>
            <div className={cn(
              'text-lg font-semibold font-mono tabular-nums mt-1',
              isProfit ? 'text-green-400' : 'text-red-400'
            )}>
              ({isProfit ? '+' : ''}{Number(result.totalReturnPercent).toFixed(2)}%)
            </div>
          </div>
        </div>

        {/* Key Metrics Grid */}
        <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-4">
          <MetricCard
            label="초기 자본금"
            value={`₩${Math.round(result.initialCapital).toLocaleString('ko-KR')}`}
            icon={<DollarSign className="h-4 w-4" />}
          />
          <MetricCard
            label="최종 자산"
            value={`₩${Math.round(result.finalCapital).toLocaleString('ko-KR')}`}
            icon={<DollarSign className="h-4 w-4" />}
          />
          <MetricCard
            label="최대 납입"
            value={`${Number(result.maxDrawdownPercent).toFixed(2)}%`}
            subValue={`₩${Math.round(Math.abs(result.maxDrawdown)).toLocaleString('ko-KR')}`}
            valueColor="text-red-500"
          />
          <MetricCard
            label="샤프 비율"
            value={Number(result.sharpeRatio).toFixed(2)}
            valueColor={result.sharpeRatio > 1 ? 'text-green-500' : 'text-yellow-500'}
          />
          <MetricCard
            label="승률"
            value={`${Number(result.winRate).toFixed(1)}%`}
            subValue={`${result.winningTrades}/${result.totalTrades}`}
            valueColor={result.winRate > 50 ? 'text-green-500' : 'text-red-500'}
          />
          <MetricCard
            label="수익 배수"
            value={Number(result.profitFactor).toFixed(2)}
            valueColor={result.profitFactor > 1 ? 'text-green-500' : 'text-red-500'}
          />
        </div>
      </div>

      {/* View Mode Selector */}
      <div className="p-4 border-b bg-muted/30">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Button
              variant={viewMode === 'equity' ? 'default' : 'outline'}
              size="sm"
              onClick={() => setViewMode('equity')}
            >
              <TrendingUp className="h-4 w-4 mr-1" />
              자산 곡선
            </Button>
            <Button
              variant={viewMode === 'drawdown' ? 'default' : 'outline'}
              size="sm"
              onClick={() => setViewMode('drawdown')}
            >
              <TrendingDown className="h-4 w-4 mr-1" />
              납입 대비 손실
            </Button>
            <Button
              variant={viewMode === 'returns' ? 'default' : 'outline'}
              size="sm"
              onClick={() => setViewMode('returns')}
            >
              <BarChart3 className="h-4 w-4 mr-1" />
              월별 수익률
            </Button>
          </div>
          
          <div className="flex items-center gap-2">
            <label className="text-sm text-muted-foreground flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={showTrades}
                onChange={(e) => setShowTrades(e.target.checked)}
                className="rounded"
              />
              거래 마커 표시
            </label>
          </div>
        </div>
      </div>

      {/* Charts */}
      <div className="p-4">
        {viewMode === 'equity' && (
          <div>
            <div ref={equityChartRef} className="w-full" />
            <div className="mt-4 p-3 bg-muted/50 rounded-lg">
              <p className="text-sm text-muted-foreground">
                📈 <strong>자산 곡선:</strong> 시간에 따른 포트폴리오 가치를 표시합니다.
                초록은 수익, 빨간색은 손실을 나타냅니다. 거래 마커는 진입/탈출 지점을 보여줍니다.
              </p>
            </div>
          </div>
        )}

        {viewMode === 'drawdown' && (
          <div>
            <div ref={drawdownChartRef} className="w-full" />
            <div className="mt-4 p-3 bg-muted/50 rounded-lg">
              <p className="text-sm text-muted-foreground">
                📉 <strong>납입 대비 손실:</strong> 최고점 대비 자산 하락 비율을 표시합니다.
                이 기간 동안 최대 납입 대비 손실은 {Number(result.maxDrawdownPercent).toFixed(2)}%입니다.
              </p>
            </div>
          </div>
        )}

        {viewMode === 'returns' && result.monthlyReturns && (
          <div>
            <div ref={returnsChartRef} className="w-full" />
            <div className="mt-4 p-3 bg-muted/50 rounded-lg">
              <p className="text-sm text-muted-foreground">
                📊 <strong>월별 수익률:</strong> 월별 성과 분포를 표시합니다.
                초록 바는 수익 월, 빨간 바는 손실 월을 나타냅니다.
              </p>
            </div>
          </div>
        )}
      </div>

      {/* Trade Statistics */}
      <div className="p-6 border-t bg-muted/30">
        <h3 className="text-lg font-semibold mb-4">거래 통계</h3>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div>
            <div className="text-sm text-muted-foreground mb-1">총 거래 수</div>
            <div className="text-2xl font-bold font-mono tabular-nums">{result.totalTrades}</div>
          </div>
          <div>
            <div className="text-sm text-muted-foreground mb-1">수익 거래</div>
            <div className="text-2xl font-bold font-mono tabular-nums text-green-500">
              {result.winningTrades}
            </div>
          </div>
          <div>
            <div className="text-sm text-muted-foreground mb-1">손실 거래</div>
            <div className="text-2xl font-bold font-mono tabular-nums text-red-500">
              {result.losingTrades}
            </div>
          </div>
          <div>
            <div className="text-sm text-muted-foreground mb-1">평균 수익 / 손실</div>
            <div className="text-lg font-semibold font-mono tabular-nums">
              <span className="text-green-500">W{result.avgWin.toLocaleString('ko-KR')}</span>
              {' / '}
              <span className="text-red-500">W{Math.abs(result.avgLoss).toLocaleString('ko-KR')}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

// ============================================
// Metric Card Component
// ============================================

interface MetricCardProps {
  label: string
  value: string
  subValue?: string
  icon?: React.ReactNode
  valueColor?: string
}

function MetricCard({ label, value, subValue, icon, valueColor }: MetricCardProps) {
  return (
    <div className="p-3 rounded-lg border bg-card">
      <div className="flex items-center gap-2 text-xs text-muted-foreground mb-1">
        {icon}
        <span>{label}</span>
      </div>
      <div className={cn('text-xl font-bold font-mono tabular-nums', valueColor)}>
        {value}
      </div>
      {subValue && (
        <div className="text-xs text-muted-foreground mt-1">{subValue}</div>
      )}
    </div>
  )
}

