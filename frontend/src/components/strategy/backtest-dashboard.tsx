'use client'

import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Play, BarChart3 } from 'lucide-react'
import { BacktestChart, type BacktestResult } from '@/components/charts/BacktestChart'
import type { BacktestResult as ApiBacktestResult } from '@/types/api-types'
import type { StrategyConfig } from '@/types/api-types'
import { useUnifiedPositions } from '@/lib/hooks/use-queries'
import toast from 'react-hot-toast'

const STRATEGY_TYPES = [
  { value: 'MA_CROSSOVER', label: 'MA 크로스오버' },
  { value: 'RSI', label: 'RSI' },
  { value: 'MACD', label: 'MACD' },
] as const

/** Map API snake_case BacktestResult → chart camelCase BacktestResult */
function toChartResult(api: ApiBacktestResult, strategyName: string): BacktestResult {
  const startTs = api.start_date ? new Date(api.start_date).getTime() / 1000 : 0
  const endTs = api.end_date ? new Date(api.end_date).getTime() / 1000 : 0

  /** Convert ISO datetime string to YYYY-MM-DD for TradingView lightweight-charts */
  const toChartDate = (isoDate: string): string => {
    if (!isoDate) return ''
    // Handle both ISO and YYYY-MM-DD formats
    const d = new Date(isoDate)
    if (isNaN(d.getTime())) return isoDate.slice(0, 10)
    return d.toISOString().slice(0, 10)
  }

  return {
    symbol: '',
    strategyName,
    startDate: startTs,
    endDate: endTs,
    initialCapital: api.initial_capital ?? 0,
    finalCapital: api.final_capital ?? 0,
    totalReturn: api.total_return ?? 0,
    totalReturnPercent: api.total_return_pct ?? 0,
    maxDrawdown: api.max_drawdown ?? 0,
    maxDrawdownPercent: api.max_drawdown_pct ?? 0,
    sharpeRatio: api.sharpe_ratio ?? 0,
    winRate: api.win_rate ?? 0,
    totalTrades: api.total_trades ?? 0,
    winningTrades: api.winning_trades ?? 0,
    losingTrades: api.losing_trades ?? 0,
    avgWin: api.avg_win ?? 0,
    avgLoss: api.avg_loss ?? 0,
    profitFactor: api.profit_factor ?? 0,
    equityCurve: (api.equity_curve ?? [])
      .filter((p) => p.date && p.equity != null)
      .map((p) => ({
        time: toChartDate(p.date) as any,
        value: p.equity,
      })),
    drawdownCurve: (api.equity_curve ?? [])
      .filter((p) => p.date)
      .map((p) => ({
        time: toChartDate(p.date) as any,
        value: -(p.drawdown ?? 0),
      })),
    trades: (api.trades ?? []).map((t) => ({
      time: toChartDate(t.entry_date) as any,
      type: (t.side === 'SHORT' ? 'sell' : 'buy') as 'buy' | 'sell',
      price: t.entry_price ?? 0,
      quantity: t.quantity ?? 0,
      profit: t.pnl ?? 0,
      reason: '',
    })),
  }
}

interface BacktestDashboardProps {
  strategy: StrategyConfig
  onRunBacktest: (params: {
    startDate: string
    endDate: string
    initialCapital: number
    symbol: string
    strategyType: string
    parameters: Record<string, any>
    riskManagement: { stop_loss_pct: number; take_profit_pct: number; position_size_pct: number }
  }) => void
  className?: string
}

export function BacktestDashboard({ strategy, onRunBacktest, className }: Readonly<BacktestDashboardProps>): React.JSX.Element {
  const { accountSummary: kisAcct } = useUnifiedPositions()
  const kisCashBalance = kisAcct.cashBalance > 0 ? kisAcct.cashBalance : 10000000
  // Dynamic default dates: 1 year ago -> today
  const today = new Date();
  const oneYearAgo = new Date(today.getFullYear() - 1, today.getMonth(), today.getDate());
  const toDateStr = (d: Date) => d.toISOString().split('T')[0];

  const [startDate, setStartDate] = useState(toDateStr(oneYearAgo))
  const [endDate, setEndDate] = useState(toDateStr(today))
  const [initialCapital, setInitialCapital] = useState('')
  const [stopLoss, setStopLoss] = useState('5')
  const [takeProfit, setTakeProfit] = useState('10')
  const [positionSize, setPositionSize] = useState('100')
  const [isRunning, setIsRunning] = useState(false)

  // Strategy-specific params
  const rawType = ((strategy as any)?.type ?? 'MA_CROSSOVER').toUpperCase()
  const defaultParams = ((strategy as any)?.parameters ?? {}) as Record<string, number>

  // Determine default backtest strategy type from the saved strategy
  const inferredType = (() => {
    if (['RSI', 'MEAN_REVERSION'].includes(rawType)) return 'RSI'
    if (rawType === 'MACD') return 'MACD'
    if (['MOMENTUM', 'MA_CROSSOVER', 'MA_CROSS'].includes(rawType)) return 'MA_CROSSOVER'
    // For meta/custom strategies, default to MA_CROSSOVER
    return 'MA_CROSSOVER'
  })()

  const [backtestType, setBacktestType] = useState(inferredType)
  const [shortMA, setShortMA] = useState(String(defaultParams.ma_short ?? defaultParams.shortMA ?? defaultParams.short_window ?? 5))
  const [longMA, setLongMA] = useState(String(defaultParams.ma_long ?? defaultParams.longMA ?? defaultParams.long_window ?? 20))
  const [rsiPeriod, setRsiPeriod] = useState(String(defaultParams.rsi_period ?? defaultParams.rsiPeriod ?? 14))
  const [rsiOverbought, setRsiOverbought] = useState(String(defaultParams.rsi_overbought ?? defaultParams.rsiOverbought ?? 70))
  const [rsiOversold, setRsiOversold] = useState(String(defaultParams.rsi_oversold ?? defaultParams.rsiOversold ?? 30))
  const [macdFast, setMacdFast] = useState(String(defaultParams.macd_fast ?? defaultParams.macdFast ?? 12))
  const [macdSlow, setMacdSlow] = useState(String(defaultParams.macd_slow ?? defaultParams.macdSlow ?? 26))
  const [macdSignal, setMacdSignal] = useState(String(defaultParams.macd_signal ?? defaultParams.macdSignal ?? 9))
  const [symbol, setSymbol] = useState('005930')

  const effectiveCapital = initialCapital || String(kisCashBalance)
  const isMAType = backtestType === 'MA_CROSSOVER'
  const isRSIType = backtestType === 'RSI'
  const isMACDType = backtestType === 'MACD'

  // Inline validation hints
  const dateHintVisible = startDate !== '' && endDate !== '' && startDate >= endDate
  const capitalHintVisible = effectiveCapital === '0' || Number(effectiveCapital) <= 0
  const maHintVisible = isMAType && Number(shortMA) >= Number(longMA)
  const macdHintVisible = isMACDType && Number(macdFast) >= Number(macdSlow)

  // Get backtest result from strategy and convert to chart format
  const apiResult = ('backtestResult' in strategy) ? (strategy as any).backtestResult as ApiBacktestResult : null
  const result = apiResult ? toChartResult(apiResult, (strategy as any)?.name ?? '백테스트') : null

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    
    // Date validation
    if (startDate >= endDate) {
      toast.error('시작일은 종료일보다 이전이어야 합니다.')
      return
    }

    // Capital validation
    const capital = Number.parseFloat(effectiveCapital)
    if (Number.isNaN(capital) || capital <= 0) {
      toast.error('초기 자본금은 0보다 커야 합니다.')
      return
    }

    setIsRunning(true)
    
    try {
      onRunBacktest({ 
        startDate, 
        endDate, 
        initialCapital: capital,
        symbol,
        strategyType: backtestType,
        parameters: {
          ...(isMAType ? { short_window: Number(shortMA), long_window: Number(longMA) } : {}),
          ...(isRSIType ? { rsi_period: Number(rsiPeriod), rsi_overbought: Number(rsiOverbought), rsi_oversold: Number(rsiOversold) } : {}),
          ...(isMACDType ? { macd_fast: Number(macdFast), macd_slow: Number(macdSlow), macd_signal: Number(macdSignal) } : {}),
        },
        riskManagement: {
          stop_loss_pct: Number(stopLoss),
          take_profit_pct: Number(takeProfit),
          position_size_pct: Number(positionSize),
        },
      })
    } catch (error) {
      toast.error(`백테스트 실패: ${error instanceof Error ? error.message : '알 수 없는 오류'}`)
    } finally {
      setIsRunning(false)
    }
  }

  return (
    <div className={className} data-testid="backtest-dashboard">
      {/* Configuration Form */}
      <form onSubmit={handleSubmit} className="mb-6 p-6 rounded-lg border bg-card space-y-4">
        <h2 className="text-lg font-semibold flex items-center">
          <BarChart3 className="h-5 w-5 mr-2" />
          백테스트 분석
        </h2>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="space-y-2">
            <Label htmlFor="symbol">종목 코드</Label>
            <Input
              id="symbol"
              data-testid="backtest-symbol-input"
              role="combobox"
              type="text"
              value={symbol}
              onChange={(e) => setSymbol(e.target.value)}
              placeholder="종목 코드 (예: 005930)"
              disabled={isRunning}
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="backtestType">전략 유형</Label>
            <select
              id="backtestType"
              data-testid="backtest-strategy-type"
              className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus:outline-none focus:ring-2 focus:ring-ring"
              value={backtestType}
              onChange={(e) => setBacktestType(e.target.value)}
              disabled={isRunning}
            >
              {STRATEGY_TYPES.map((t) => (
                <option key={t.value} value={t.value}>{t.label}</option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="space-y-2">
            <Label htmlFor="startDate">시작일</Label>
            <Input
              id="startDate"
              data-testid="backtest-start-date"
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              disabled={isRunning}
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="endDate">종료일</Label>
            <Input
              id="endDate"
              data-testid="backtest-end-date"
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              disabled={isRunning}
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="initialCapital">초기 자본금 (₩)</Label>
            <Input
              id="initialCapital"
              data-testid="backtest-initial-capital"
              type="number"
              value={initialCapital}
              onChange={(e) => setInitialCapital(e.target.value)}
              placeholder={String(kisCashBalance)}
              min="1000"
              step="1000"
              disabled={isRunning}
            />
          </div>
        </div>

        {dateHintVisible && (
          <p data-testid="backtest-date-hint" className="text-xs text-destructive">시작일은 종료일보다 이전이어야 합니다.</p>
        )}
        {capitalHintVisible && (
          <p data-testid="backtest-capital-hint" className="text-xs text-destructive">초기 자본금은 0보다 커야 합니다.</p>
        )}

        {/* Risk Management */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="space-y-2">
            <Label htmlFor="stopLoss">손절 (%)</Label>
            <Input
              id="stopLoss"
              data-testid="backtest-stop-loss"
              type="number"
              value={stopLoss}
              onChange={(e) => setStopLoss(e.target.value)}
              min="0" max="100" step="0.5"
              disabled={isRunning}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="takeProfit">익절 (%)</Label>
            <Input
              id="takeProfit"
              data-testid="backtest-take-profit"
              type="number"
              value={takeProfit}
              onChange={(e) => setTakeProfit(e.target.value)}
              min="0" max="100" step="0.5"
              disabled={isRunning}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="positionSize">포지션 크기 (%)</Label>
            <Input
              id="positionSize"
              data-testid="backtest-position-size"
              type="number"
              value={positionSize}
              onChange={(e) => setPositionSize(e.target.value)}
              min="1" max="100" step="1"
              disabled={isRunning}
            />
          </div>
        </div>

        {/* Strategy-Specific Parameters */}
        {isMAType && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label htmlFor="shortMA">단기 이동평균</Label>
              <Input
                id="shortMA"
                data-testid="backtest-param-shortMA"
                type="number"
                value={shortMA}
                onChange={(e) => setShortMA(e.target.value)}
                min="1"
                disabled={isRunning}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="longMA">장기 이동평균</Label>
              <Input
                id="longMA"
                data-testid="backtest-param-longMA"
                type="number"
                value={longMA}
                onChange={(e) => setLongMA(e.target.value)}
                min="1"
                disabled={isRunning}
              />
            </div>
          </div>
        )}
        {maHintVisible && (
          <p data-testid="backtest-ma-hint" className="text-xs text-destructive">단기 이동평균은 장기 이동평균보다 작아야 합니다.</p>
        )}

        {isRSIType && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="space-y-2">
              <Label htmlFor="rsiPeriod">RSI 기간</Label>
              <Input
                id="rsiPeriod"
                data-testid="backtest-param-rsiPeriod"
                type="number"
                value={rsiPeriod}
                onChange={(e) => setRsiPeriod(e.target.value)}
                min="1"
                disabled={isRunning}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="rsiOverbought">과매수</Label>
              <Input
                id="rsiOverbought"
                data-testid="backtest-param-rsiOverbought"
                type="number"
                value={rsiOverbought}
                onChange={(e) => setRsiOverbought(e.target.value)}
                min="50" max="100"
                disabled={isRunning}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="rsiOversold">과매도</Label>
              <Input
                id="rsiOversold"
                data-testid="backtest-param-rsiOversold"
                type="number"
                value={rsiOversold}
                onChange={(e) => setRsiOversold(e.target.value)}
                min="0" max="50"
                disabled={isRunning}
              />
            </div>
          </div>
        )}

        {isMACDType && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="space-y-2">
              <Label htmlFor="macdFast">MACD Fast</Label>
              <Input
                id="macdFast"
                data-testid="backtest-param-macdFast"
                type="number"
                value={macdFast}
                onChange={(e) => setMacdFast(e.target.value)}
                min="1"
                disabled={isRunning}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="macdSlow">MACD Slow</Label>
              <Input
                id="macdSlow"
                data-testid="backtest-param-macdSlow"
                type="number"
                value={macdSlow}
                onChange={(e) => setMacdSlow(e.target.value)}
                min="1"
                disabled={isRunning}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="macdSignal">MACD Signal</Label>
              <Input
                id="macdSignal"
                data-testid="backtest-param-macdSignal"
                type="number"
                value={macdSignal}
                onChange={(e) => setMacdSignal(e.target.value)}
                min="1"
                disabled={isRunning}
              />
            </div>
          </div>
        )}
        {macdHintVisible && (
          <p data-testid="backtest-macd-hint" className="text-xs text-destructive">Fast 기간은 Slow 기간보다 작아야 합니다.</p>
        )}

        <Button data-testid="backtest-run-btn" type="submit" className="w-full" disabled={isRunning}>
          <Play className="h-4 w-4 mr-2" />
          {isRunning ? '백테스트 실행 중...' : '백테스트 실행'}
        </Button>
      </form>

      {/* Interactive Backtest Results with Charts */}
      <BacktestChart result={result} />
    </div>
  )
}
