'use client'

import { useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { BarChart3, Download, ZoomIn, ZoomOut, Maximize2 } from 'lucide-react'
import { 
  LineChart, 
  Line, 
  AreaChart, 
  Area, 
  XAxis, 
  YAxis, 
  CartesianGrid, 
  Tooltip, 
  ResponsiveContainer,
  Brush,
  ReferenceLine
} from 'recharts'

export interface BacktestReportProps {
  results: BacktestResults
  onExport?: () => void
  className?: string
}

interface BacktestResults {
  strategyName: string
  period: {
    start: string
    end: string
  }
  metrics: {
    totalReturn: number
    annualizedReturn: number
    sharpeRatio: number
    maxDrawdown: number
    winRate: number
    profitFactor: number
    totalTrades: number
    avgTradeReturn: number
  }
  equityCurve: Array<{ date: string; value: number }>
  trades: Array<{
    entryDate: string
    exitDate: string
    symbol: string
    side: 'LONG' | 'SHORT'
    entryPrice: number
    exitPrice: number
    quantity: number
    pnl: number
    pnlPercent: number
  }>
  monthlyReturns: Record<string, number> // YYYY-MM -> return%
}

// No mock defaults -- requires real data via props

export function BacktestReport({ results, onExport, className }: Readonly<BacktestReportProps>) {
  const [selectedView, setSelectedView] = useState<'overview' | 'chart' | 'heatmap'>('overview')

  return (
    <div className={cn('rounded-lg border bg-card overflow-hidden', className)}>
      {/* Header */}
      <div className="p-6 border-b bg-gradient-to-r from-primary/5 to-transparent">
        <div className="flex items-start justify-between">
          <div>
            <h3 className="text-xl font-bold flex items-center">
              <BarChart3 className="h-5 w-5 mr-2 text-primary" />
              백테스트 보고서
            </h3>
            <p className="text-sm text-muted-foreground mt-1">
              {results.strategyName} • {new Date(results.period.start).toLocaleDateString()} - {new Date(results.period.end).toLocaleDateString()}
            </p>
          </div>
          <div className="flex items-center space-x-2">
            <Badge 
              variant={results.metrics.totalReturn >= 0 ? 'default' : 'destructive'}
              className="text-base px-3 py-1"
            >
              {results.metrics.totalReturn >= 0 ? '+' : ''}{Number(results.metrics.totalReturn).toFixed(2)}%
            </Badge>
            {onExport && (
              <Button variant="outline" size="sm" onClick={onExport}>
                <Download className="h-4 w-4 mr-2" />
                내보내기
              </Button>
            )}
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="border-b">
        <div className="flex space-x-1 p-2">
          <Button
            variant={selectedView === 'overview' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setSelectedView('overview')}
          >
            개요
          </Button>
          <Button
            variant={selectedView === 'chart' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setSelectedView('chart')}
          >
            자산 곡선
          </Button>
          <Button
            variant={selectedView === 'heatmap' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setSelectedView('heatmap')}
          >
            월별 히트맵
          </Button>
        </div>
      </div>

      {/* Content */}
      <div className="p-6">
        {selectedView === 'overview' && <OverviewMetrics metrics={results.metrics} />}
        {selectedView === 'chart' && <EquityCurveChart data={results.equityCurve} />}
        {selectedView === 'heatmap' && <MonthlyHeatmap data={results.monthlyReturns} />}
      </div>
    </div>
  )
}

// Overview Metrics
function OverviewMetrics({ metrics }: Readonly<{ metrics: BacktestResults['metrics'] }>) {
  const metricCards = [
    { label: '총 수익률', value: `${metrics.totalReturn >= 0 ? '+' : ''}${Number(metrics.totalReturn).toFixed(2)}%`, positive: metrics.totalReturn >= 0 },
    { label: '연간 수익률', value: `${Number(metrics.annualizedReturn).toFixed(2)}%`, positive: metrics.annualizedReturn >= 0 },
    { label: '샤프 비율', value: Number(metrics.sharpeRatio).toFixed(2), positive: metrics.sharpeRatio > 1 },
    { label: '최대 납입', value: `${Number(metrics.maxDrawdown).toFixed(2)}%`, positive: metrics.maxDrawdown > -10 },
    { label: '승률', value: `${Number(metrics.winRate * 100).toFixed(1)}%`, positive: metrics.winRate > 0.5 },
    { label: '수익 배수', value: Number(metrics.profitFactor).toFixed(2), positive: metrics.profitFactor > 1.5 },
    { label: '총 거래 수', value: metrics.totalTrades.toString(), positive: true },
    { label: '평균 거래 수익률', value: `${metrics.avgTradeReturn >= 0 ? '+' : ''}${Number(metrics.avgTradeReturn).toFixed(2)}%`, positive: metrics.avgTradeReturn >= 0 },
  ]

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
      {metricCards.map((metric) => (
        <div key={metric.label} className="p-4 rounded-lg border bg-muted/30">
          <p className="text-xs text-muted-foreground mb-1">{metric.label}</p>
          <p className={cn(
            'text-2xl font-bold font-mono',
            metric.positive ? 'text-green-500' : 'text-red-500'
          )}>
            {metric.value}
          </p>
        </div>
      ))}
    </div>
  )
}

// Custom Tooltip for Equity Curve
function CustomTooltip({ active, payload, totalReturn }: Readonly<{ active?: boolean; payload?: Array<{ payload: Record<string, number | string> }>; totalReturn?: number }>) {
  if (active && payload?.length) {
    const d = payload[0].payload
    return (
      <div className="bg-background border rounded-lg shadow-lg p-3">
        <p className="text-xs text-muted-foreground mb-1">{d.dateFormatted}</p>
        <p className="text-lg font-bold font-mono">W{Number(d.value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</p>
        <p className={cn(
          "text-xs font-semibold mt-1",
          (totalReturn ?? 0) >= 0 ? "text-green-500" : "text-red-500"
        )}>
          {(totalReturn ?? 0) >= 0 ? '↑' : '↓'} {Number(Math.abs(totalReturn ?? 0)).toFixed(2)}%
        </p>
      </div>
    )
  }
  return null
}

// Equity Curve Chart (Interactive with Recharts)
function EquityCurveChart({ data }: Readonly<{ data: BacktestResults['equityCurve'] }>) {
  const [zoomDomain, setZoomDomain] = useState<[number, number] | null>(null)
  const [showGrid, setShowGrid] = useState(true)
  const [chartType, setChartType] = useState<'line' | 'area'>('area')

  // Transform data for Recharts
  const chartData = data.map(point => ({
    date: new Date(point.date).getTime(),
    dateFormatted: new Date(point.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
    value: point.value,
  }))

  const maxValue = Math.max(...data.map(d => d.value))
  const lastValue = data.at(-1)?.value ?? 0
  const firstValue = data[0]?.value ?? 1
  const totalReturn = ((lastValue - firstValue) / firstValue) * 100

  const handleZoomIn = () => {
    const midPoint = Math.floor(chartData.length / 2)
    const rangeSize = zoomDomain ? (zoomDomain[1] - zoomDomain[0]) / 2 : chartData.length / 2
    const newSize = Math.max(10, Math.floor(rangeSize / 2))
    setZoomDomain([Math.max(0, midPoint - newSize), Math.min(chartData.length - 1, midPoint + newSize)])
  }

  const handleZoomOut = () => {
    if (!zoomDomain) {
      return
    }
    const midPoint = (zoomDomain[0] + zoomDomain[1]) / 2
    const rangeSize = (zoomDomain[1] - zoomDomain[0]) * 2
    const newStart = Math.max(0, Math.floor(midPoint - rangeSize / 2))
    const newEnd = Math.min(chartData.length - 1, Math.ceil(midPoint + rangeSize / 2))
    
    if (newStart === 0 && newEnd === chartData.length - 1) {
      setZoomDomain(null)
    } else {
      setZoomDomain([newStart, newEnd])
    }
  }

  const handleResetZoom = () => {
    setZoomDomain(null)
  }

  const visibleData = zoomDomain 
    ? chartData.slice(zoomDomain[0], zoomDomain[1] + 1)
    : chartData

  return (
    <div className="space-y-4">
      {/* Controls */}
      <div className="flex items-center justify-between">
        <div>
          <h4 className="text-sm font-semibold">누적 수익률 곡선</h4>
          <p className="text-xs text-muted-foreground mt-1">
            확대/축소 및 이동이 가능한 인터랙티브 차트
          </p>
        </div>
        <div className="flex items-center space-x-2">
          <Button
            variant={chartType === 'area' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setChartType('area')}
          >
            영역
          </Button>
          <Button
            variant={chartType === 'line' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setChartType('line')}
          >
            선
          </Button>
          <div className="h-4 w-px bg-border mx-1" />
          <Button
            variant="ghost"
            size="icon"
            onClick={handleZoomIn}
            disabled={!!(zoomDomain && (zoomDomain[1] - zoomDomain[0]) <= 10)}
          >
            <ZoomIn className="h-4 w-4" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            onClick={handleZoomOut}
          >
            <ZoomOut className="h-4 w-4" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            onClick={handleResetZoom}
            disabled={!zoomDomain}
          >
            <Maximize2 className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {/* Main Chart */}
      <div className="w-full h-80 rounded-lg border bg-card p-4">
        <ResponsiveContainer width="100%" height="100%">
          {chartType === 'area' ? (
            <AreaChart data={visibleData}>
              <defs>
                <linearGradient id="colorValue" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="hsl(var(--primary))" stopOpacity={0.8}/>
                  <stop offset="95%" stopColor="hsl(var(--primary))" stopOpacity={0.1}/>
                </linearGradient>
              </defs>
              {showGrid && <CartesianGrid strokeDasharray="3 3" opacity={0.2} />}
              <XAxis 
                dataKey="dateFormatted" 
                tick={{ fontSize: 12 }}
                tickMargin={10}
              />
              <YAxis 
                tick={{ fontSize: 12 }}
                tickFormatter={(value) => `₩${Number(value / 1000).toFixed(0)}k`}
                tickMargin={10}
              />
              <Tooltip content={<CustomTooltip totalReturn={totalReturn} />} />
              <ReferenceLine 
                y={data[0].value} 
                stroke="hsl(var(--muted-foreground))" 
                strokeDasharray="3 3"
                label={{ value: '초기값', position: 'insideTopLeft', fontSize: 10 }}
              />
              <Area
                type="monotone"
                dataKey="value"
                stroke="hsl(var(--primary))"
                strokeWidth={2}
                fillOpacity={1}
                fill="url(#colorValue)"
                animationDuration={300}
              />
            </AreaChart>
          ) : (
            <LineChart data={visibleData}>
              {showGrid && <CartesianGrid strokeDasharray="3 3" opacity={0.2} />}
              <XAxis 
                dataKey="dateFormatted" 
                tick={{ fontSize: 12 }}
                tickMargin={10}
              />
              <YAxis 
                tick={{ fontSize: 12 }}
                tickFormatter={(value) => `₩${Number(value / 1000).toFixed(0)}k`}
                tickMargin={10}
              />
              <Tooltip content={<CustomTooltip totalReturn={totalReturn} />} />
              <ReferenceLine 
                y={data[0].value} 
                stroke="hsl(var(--muted-foreground))" 
                strokeDasharray="3 3"
                label={{ value: '초기값', position: 'insideTopLeft', fontSize: 10 }}
              />
              <Line
                type="monotone"
                dataKey="value"
                stroke="hsl(var(--primary))"
                strokeWidth={2}
                dot={false}
                animationDuration={300}
              />
            </LineChart>
          )}
        </ResponsiveContainer>
      </div>

      {/* Brush for Range Selection */}
      <div className="w-full h-16 rounded-lg border bg-muted/30">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={chartData}>
            <Area
              type="monotone"
              dataKey="value"
              stroke="hsl(var(--primary))"
              fill="hsl(var(--primary))"
              fillOpacity={0.3}
            />
            <Brush
              dataKey="dateFormatted"
              height={50}
              stroke="hsl(var(--primary))"
              onChange={(e: { startIndex?: number; endIndex?: number }) => {
                if (e?.startIndex !== undefined && e?.endIndex !== undefined) {
                  setZoomDomain([e.startIndex, e.endIndex])
                }
              }}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>

      {/* Summary Stats */}
      <div className="grid grid-cols-4 gap-4 p-4 rounded-lg bg-muted/30">
        <div>
          <p className="text-xs text-muted-foreground">시작 가치</p>
          <p className="text-lg font-bold font-mono">W{firstValue.toLocaleString()}</p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">종료 가치</p>
          <p className="text-lg font-bold font-mono">W{lastValue.toLocaleString()}</p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">순이익</p>
          <p className={cn(
            "text-lg font-bold font-mono",
            (lastValue - firstValue) >= 0 ? 'text-green-500' : 'text-red-500'
          )}>
            {(lastValue - firstValue) >= 0 ? '+' : ''}W{(lastValue - firstValue).toLocaleString()}
          </p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">최고 가치</p>
          <p className="text-lg font-bold font-mono">W{maxValue.toLocaleString()}</p>
        </div>
      </div>

      {/* Toggle Options */}
      <div className="flex items-center space-x-4 text-sm">
        <label className="flex items-center space-x-2 cursor-pointer">
          <input
            type="checkbox"
            checked={showGrid}
            onChange={(e) => setShowGrid(e.target.checked)}
            className="rounded"
          />
          <span className="text-muted-foreground">그리드 표시</span>
        </label>
        <div className="text-muted-foreground">
          {chartData.length}개 중 {visibleData.length}개 데이터 포인트 표시
        </div>
      </div>
    </div>
  )
}

// Monthly Returns Heatmap
function MonthlyHeatmap({ data }: Readonly<{ data: Record<string, number> }>) {
  const months = Object.keys(data).sort((a, b) => a.localeCompare(b))
  const years = [...new Set(months.map(m => m.split('-')[0]))]
  const monthNames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

  const getColorForReturn = (value: number) => {
    if (value > 5) return 'bg-green-600'
    if (value > 2) return 'bg-green-500'
    if (value > 0) return 'bg-green-400'
    if (value > -2) return 'bg-red-400'
    if (value > -5) return 'bg-red-500'
    return 'bg-red-600'
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h4 className="text-sm font-semibold">월별 수익률 히트맵</h4>
        <div className="flex items-center space-x-2 text-xs text-muted-foreground">
          <span>승률: {((Object.values(data).filter(v => v > 0).length / Object.values(data).length) * 100).toFixed(0)}%</span>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr>
              <th className="text-left p-2 text-muted-foreground">연도</th>
              {monthNames.map((month) => (
                <th key={month} className="p-2 text-center text-muted-foreground">{month}</th>
              ))}
              <th className="p-2 text-center text-muted-foreground font-bold">합계</th>
            </tr>
          </thead>
          <tbody>
            {years.map((year) => {
              const yearReturns = monthNames.map((_, monthIndex) => {
                const key = `${year}-${String(monthIndex + 1).padStart(2, '0')}`
                return data[key] || null
              })
              const yearTotal = yearReturns.reduce((sum: number, val) => sum + (val || 0), 0)

              return (
                <tr key={year}>
                  <td className="p-2 font-medium">{year}</td>
                  {yearReturns.map((value, index) => (
                    <td key={`${year}-${monthNames[index]}`} className="p-1">
                      {value === null ? (
                        <div className="h-12 w-12 rounded bg-muted/30" />
                      ) : (
                        <div
                          className={cn(
                            'h-12 w-12 rounded flex items-center justify-center font-mono text-white text-xs font-bold',
                            getColorForReturn(value)
                          )}
                          title={`${monthNames[index]} ${year}: ${value >= 0 ? '+' : ''}${Number(value).toFixed(1)}%`}
                        >
                          {Number(value).toFixed(1)}
                        </div>
                      )}
                    </td>
                  ))}
                  <td className="p-2 text-center">
                    <span className={cn(
                      'font-bold font-mono',
                      yearTotal >= 0 ? 'text-green-500' : 'text-red-500'
                    )}>
                      {yearTotal >= 0 ? '+' : ''}{Number(yearTotal).toFixed(1)}%
                    </span>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {/* Legend */}
      <div className="flex items-center justify-center space-x-4 text-xs">
        <span className="text-muted-foreground">수익률:</span>
        <div className="flex items-center space-x-2">
          <div className="h-4 w-4 bg-red-600 rounded" />
          <span>&lt; -5%</span>
        </div>
        <div className="flex items-center space-x-2">
          <div className="h-4 w-4 bg-red-400 rounded" />
          <span>-2% to 0%</span>
        </div>
        <div className="flex items-center space-x-2">
          <div className="h-4 w-4 bg-green-400 rounded" />
          <span>0% to 2%</span>
        </div>
        <div className="flex items-center space-x-2">
          <div className="h-4 w-4 bg-green-600 rounded" />
          <span>&gt; 5%</span>
        </div>
      </div>
    </div>
  )
}
