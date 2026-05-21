'use client'

import { useEffect, useRef, useState, useMemo } from 'react'
import { 
  createChart, 
  IChartApi, 
  ISeriesApi, 
  CandlestickData, 
  LineData,
  HistogramData,
  Time,
  LogicalRange,
  TickMarkType,
} from 'lightweight-charts'
import { cn, formatStockLabel } from '@/lib/utils'
import { TrendingUp, TrendingDown, BarChart3 } from 'lucide-react'

/** Convert interval string (e.g. "1m", "5m", "1h", "D") to seconds */
function intervalToSeconds(interval: string): number {
  // Handle standalone D, W, M (no numeric prefix)
  if (interval === 'D') return 86400
  if (interval === 'W') return 604800
  if (interval === 'M') return 2592000
  const match = interval.match(/^(\d+)([mhDWM])$/)
  if (!match) return 60 // default 1 minute
  const [, numStr, unit] = match
  const num = parseInt(numStr, 10)
  switch (unit) {
    case 'm': return num * 60
    case 'h': return num * 3600
    case 'D': return num * 86400
    case 'W': return num * 604800
    case 'M': return num * 2592000
    default: return 60
  }
}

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
 * Resolve CSS custom property (e.g. `hsl(var(--foreground))`) to a hex
 * colour that lightweight-charts can parse.
 */
function resolveColor(cssVar: string, fallback: string): string {
  if (globalThis.window === undefined || typeof document === 'undefined') return fallback
  try {
    const varName = cssVar.replace('hsl(var(', '').replace('))', '').trim()
    const raw = getComputedStyle(document.documentElement).getPropertyValue(varName).trim()
    if (!raw) return fallback
    // raw is like "222.2 84% 4.9%" -- parse components and convert to hex
    const parts = raw.replaceAll('%', '').split(/[\s,/]+/).map(Number)
    if (parts.length >= 3 && parts.every(n => !Number.isNaN(n))) {
      return hslToHex(parts[0], parts[1], parts[2])
    }
  } catch { /* silent */ }
  return fallback
}

/* Fallback palette for when CSS vars are unavailable */
const FALLBACK = {
  fg:        '#e4e4e7',
  mutedFg:   '#a1a1aa',
  border:    '#27272a',
  up:        '#22c55e',
  down:      '#ef4444',
}

function colors() {
  return {
    text:    resolveColor('hsl(var(--foreground))',       FALLBACK.fg),
    mutedFg: resolveColor('hsl(var(--muted-foreground))', FALLBACK.mutedFg),
    border:  resolveColor('hsl(var(--border))',           FALLBACK.border),
    up:      FALLBACK.up,
    down:    FALLBACK.down,
  }
}

/** Korean tick mark formatter for the time axis. */
function koTickMarkFormatter(time: Time, tickMarkType: TickMarkType): string {
  const date = typeof time === 'number'
    ? new Date(time * 1000)
    : typeof time === 'string'
      ? new Date(time)
      : new Date((time as { year: number; month: number; day: number }).year, (time as { year: number; month: number; day: number }).month - 1, (time as { year: number; month: number; day: number }).day)

  const y = date.getFullYear()
  const m = date.getMonth() + 1
  const d = date.getDate()

  switch (tickMarkType) {
    case TickMarkType.Year:
      return `${y}년`
    case TickMarkType.Month:
      return `${y}.${String(m).padStart(2, '0')}`
    case TickMarkType.DayOfMonth:
      return `${m}/${d}`
    case TickMarkType.Time:
    case TickMarkType.TimeWithSeconds:
      return `${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
    default:
      return `${m}/${d}`
  }
}

export interface TradeMarker {
  time: Time
  price: number
  type: 'buy' | 'sell'
  size?: number
  profit?: number
}

export interface RealtimeTick {
  price: number
  volume?: number
  timestamp?: number
}

interface SmartChartProps {
  data: CandlestickData[]
  volumeData?: HistogramData[]
  symbol: string
  stockName?: string
  interval: string
  realtimeTick?: RealtimeTick
  tradeMarkers?: TradeMarker[]
  indicators?: {
    enabled: Set<string>
    sma20?: LineData[]
    sma50?: LineData[]
    sma200?: LineData[]
    ema12?: LineData[]
    ema26?: LineData[]
    rsi?: LineData[]
    macd?: { 
      macd: LineData[]
      signal: LineData[]
      histogram: HistogramData[] 
    }
    bollingerBands?: {
      upper: LineData[]
      middle: LineData[]
      lower: LineData[]
    }
    vwap?: LineData[]
    sar?: LineData[]
    atr?: LineData[]
    stochastic?: {
      k: LineData[]
      d: LineData[]
    }
  }
  onIndicatorToggle?: (indicatorId: string) => void
  className?: string
}

const EMPTY_MARKERS: TradeMarker[] = []

/* ---- Helper: config-driven overlay indicator rendering ---- */
type OverlayConfig = {
  key: string
  color: string
  lineWidth: 1 | 2
  title: string
  lineStyle?: number
  lastValueVisible?: boolean
}

const OVERLAY_INDICATORS: OverlayConfig[] = [
  { key: 'sma20',  color: '#3b82f6', lineWidth: 2, title: 'SMA 20',  lastValueVisible: true },
  { key: 'sma50',  color: '#f59e0b', lineWidth: 2, title: 'SMA 50',  lastValueVisible: true },
  { key: 'sma200', color: '#ef4444', lineWidth: 2, title: 'SMA 200', lastValueVisible: true },
  { key: 'ema12',  color: '#8b5cf6', lineWidth: 2, title: 'EMA 12' },
  { key: 'ema26',  color: '#ec4899', lineWidth: 2, title: 'EMA 26' },
  { key: 'vwap',   color: '#ec4899', lineWidth: 2, title: 'VWAP',    lastValueVisible: true },
  { key: 'sar',    color: '#06b6d4', lineWidth: 1, title: 'SAR',     lineStyle: 3 },
]

function addOverlayIndicators(
  chart: IChartApi,
  indicators: NonNullable<SmartChartProps['indicators']>,
  seriesMap: Map<string, ISeriesApi<any>>,
) {
  // Simple line indicators (data-driven)
  for (const cfg of OVERLAY_INDICATORS) {
    const seriesData = (indicators as Record<string, unknown>)[cfg.key] as LineData[] | undefined
    if (!indicators.enabled.has(cfg.key) || !seriesData) continue
    const series = chart.addLineSeries({
      color: cfg.color,
      lineWidth: cfg.lineWidth,
      title: cfg.title,
      priceLineVisible: false,
      lastValueVisible: cfg.lastValueVisible,
      lineStyle: cfg.lineStyle,
    })
    series.setData(seriesData)
    seriesMap.set(cfg.key, series)
  }

  // Bollinger Bands (3 companion lines)
  if (indicators.enabled.has('bollingerBands') && indicators.bollingerBands) {
    const bb = indicators.bollingerBands
    const bands: Array<{ band: 'upper' | 'middle' | 'lower'; title: string; dashed: boolean }> = [
      { band: 'upper',  title: 'BB Upper',  dashed: true },
      { band: 'middle', title: 'BB Middle', dashed: false },
      { band: 'lower',  title: 'BB Lower',  dashed: true },
    ]
    for (const { band, title, dashed } of bands) {
      const series = chart.addLineSeries({
        color: '#6366f1',
        lineWidth: 1,
        title,
        priceLineVisible: false,
        lineStyle: dashed ? 2 : undefined,
      })
      series.setData(bb[band])
      seriesMap.set(`bollinger_${band}`, series)
    }
  }
}

/* ---- Helper: snap trade markers to nearest candle bar ---- */
function snapTradeMarkers(
  markers: TradeMarker[],
  barTimes: number[],
  c: { up: string; down: string },
) {
  return markers
    .map(marker => {
      const sec = marker.time as number
      let bestIdx = 0
      let bestDist = Math.abs(sec - barTimes[0])
      for (let i = 1; i < barTimes.length; i++) {
        const dist = Math.abs(sec - barTimes[i])
        if (dist < bestDist) { bestDist = dist; bestIdx = i }
      }
      const isBuy = marker.type === 'buy'
      return {
        time: barTimes[bestIdx] as Time,
        position: isBuy ? 'belowBar' : 'aboveBar',
        color: isBuy ? c.up : c.down,
        shape: isBuy ? 'arrowUp' : 'arrowDown',
        text: isBuy ? '매수' : '매도',
      }
    })
    .sort((a, b) => (a.time as number) - (b.time as number)) as any[]
}

/* ---- Helper: colour volume bars by candle direction ---- */
function colorVolumeData(volumeData: HistogramData[], candleData: CandlestickData[]) {
  return volumeData.map((vol, idx) => {
    const candle = candleData[idx]
    const color = candle && candle.close >= candle.open
      ? 'rgba(16, 185, 129, 0.5)'
      : 'rgba(239, 68, 68, 0.5)'
    return { ...vol, color }
  })
}

export function SmartChart({ 
  data, 
  volumeData,
  symbol, 
  stockName,
  interval, 
  realtimeTick,
  tradeMarkers = EMPTY_MARKERS,
  indicators, 
  onIndicatorToggle,
  className 
}: Readonly<SmartChartProps>) {
  const chartContainerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<IChartApi | null>(null)
  const candlestickSeriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null)
  const volumeSeriesRef = useRef<ISeriesApi<'Histogram'> | null>(null)

  // Count sub-chart panels to adjust main chart height
  const subChartCount = useMemo(() => {
    if (!indicators?.enabled) return 0
    let count = 0
    if (indicators.enabled.has('rsi') && indicators.rsi?.length) count++
    if (indicators.enabled.has('macd') && indicators.macd?.macd.length) count++
    if (indicators.enabled.has('atr') && indicators.atr?.length) count++
    if (indicators.enabled.has('stochastic') && indicators.stochastic?.k.length) count++
    return count
  }, [indicators])
  const indicatorSeriesRef = useRef<Map<string, ISeriesApi<any>>>(new Map())
  const [isReady, setIsReady] = useState(false)
  const [currentPrice, setCurrentPrice] = useState<number | null>(null)
  const [priceChange, setPriceChange] = useState<{ value: number; percent: number } | null>(null)

  // Stable fingerprint for indicators to avoid recreating chart on every render
  const indicatorsFingerprint = useMemo(() => {
    if (!indicators) return ''
    const enabled = indicators.enabled ? Array.from(indicators.enabled).sort((a, b) => a.localeCompare(b)).join(',') : ''
    const lengths = [
      indicators.sma20?.length ?? 0,
      indicators.sma50?.length ?? 0,
      indicators.sma200?.length ?? 0,
      indicators.ema12?.length ?? 0,
      indicators.ema26?.length ?? 0,
      indicators.vwap?.length ?? 0,
      indicators.sar?.length ?? 0,
    ].join(',')
    return `${enabled}|${lengths}`
  }, [indicators])

  useEffect(() => {
    if (!chartContainerRef.current || data.length === 0) return

    // Calculate price change
    const firstPrice = data[0].close
    const lastPrice = data.at(-1)!.close
    const change = lastPrice - firstPrice
    const changePercent = (change / firstPrice) * 100
    setCurrentPrice(lastPrice)
    setPriceChange({ value: change, percent: changePercent })

    // Create chart with dual panes (main + volume)
    const c = colors()
    const chart = createChart(chartContainerRef.current, {
      width: chartContainerRef.current.clientWidth,
      height: chartContainerRef.current.clientHeight || 400,
      layout: {
        background: { color: 'transparent' },
        textColor: c.text,
      },
      grid: {
        vertLines: { color: c.border },
        horzLines: { color: c.border },
      },
      crosshair: {
        mode: 1,
        vertLine: {
          width: 1,
          color: c.mutedFg,
          style: 2,
        },
        horzLine: {
          width: 1,
          color: c.mutedFg,
          style: 2,
        },
      },
      rightPriceScale: {
        borderColor: c.border,
        scaleMargins: {
          top: 0.1,
          bottom: volumeData ? 0.3 : 0.1,
        },
        entireTextOnly: true,
      },
      timeScale: {
        borderColor: c.border,
        timeVisible: true,
        secondsVisible: false,
        rightOffset: 12,
        barSpacing: 8,
        fixLeftEdge: true,
        fixRightEdge: true,
        tickMarkFormatter: koTickMarkFormatter,
      },
      localization: {
        locale: 'ko-KR',
        dateFormat: 'yyyy.MM.dd',
        timeFormatter: (time: number) => {
          const d = new Date(time * 1000)
          return `${d.getFullYear()}.${String(d.getMonth() + 1).padStart(2, '0')}.${String(d.getDate()).padStart(2, '0')}`
        },
      },
      handleScale: {
        axisPressedMouseMove: {
          time: true,
          price: true,
        },
      },
    })

    chartRef.current = chart

    // Add candlestick series
    const candlestickSeries = chart.addCandlestickSeries({
      upColor: c.up,
      downColor: c.down,
      borderVisible: false,
      wickUpColor: c.up,
      wickDownColor: c.down,
    })

    candlestickSeriesRef.current = candlestickSeries
    candlestickSeries.setData(data)

    // Add volume histogram if provided
    if (volumeData && volumeData.length > 0) {
      const volumeSeries = chart.addHistogramSeries({
        priceFormat: {
          type: 'volume',
        },
        priceScaleId: 'volume',
      })

      volumeSeries.priceScale().applyOptions({
        scaleMargins: {
          top: 0.7,
          bottom: 0,
        },
      })

      volumeSeries.setData(colorVolumeData(volumeData, data))
      volumeSeriesRef.current = volumeSeries
    }

    // Add trade markers (bot buy/sell points)
    if (tradeMarkers.length > 0 && data.length > 0) {
      const barTimes = data.map(d => d.time as number)
      const markers = snapTradeMarkers(tradeMarkers, barTimes, c)
      try {
        candlestickSeries.setMarkers(markers)
      } catch { /* non-fatal: markers won't render but chart is still usable */ }
    }

    // Clear existing indicator series
    indicatorSeriesRef.current.forEach(series => chart.removeSeries(series))
    indicatorSeriesRef.current.clear()

    // Add overlay indicators (SMA, EMA, BB, VWAP, SAR)
    if (indicators?.enabled) {
      addOverlayIndicators(chart, indicators, indicatorSeriesRef.current)
    }

    // Show recent bars with room to scroll left for history
    if (data.length > 200) {
      chart.timeScale().setVisibleLogicalRange({
        from: data.length - 200,
        to: data.length + 12,
      })
    } else {
      chart.timeScale().fitContent()
    }
    setIsReady(true)

    // Handle resize (panel drag + window resize)
    const containerEl = chartContainerRef.current
    const resizeObserver = new ResizeObserver(() => {
      if (containerEl && chartRef.current) {
        chartRef.current.applyOptions({
          width: containerEl.clientWidth,
          height: containerEl.clientHeight,
        })
      }
    })
    resizeObserver.observe(containerEl)

    // Capture current ref value for cleanup (avoids stale ref in closure)
    const currentIndicatorSeries = indicatorSeriesRef.current

    return () => {
      resizeObserver.disconnect()
      currentIndicatorSeries.clear()
      chart.remove()
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, volumeData, indicatorsFingerprint, tradeMarkers])

  // Real-time tick update -- update last candle without recreating the chart
  // Uses requestAnimationFrame to batch rapid ticks and prevent flickering
  const pendingTickRef = useRef<typeof realtimeTick | null>(null)
  const rafIdRef = useRef<number | null>(null)
  // Track current candle OHLC state so ticks within the same interval update properly
  const currentCandleRef = useRef<{ time: number; open: number; high: number; low: number; close: number; volume: number } | null>(null)

  // Reset current candle state when data (historical candles) changes
  useEffect(() => {
    currentCandleRef.current = null
  }, [data])

  useEffect(() => {
    if (!realtimeTick || !candlestickSeriesRef.current) return

    // Store the latest tick; only the most recent tick is applied per frame
    pendingTickRef.current = realtimeTick

    // Skip if a rAF callback is already scheduled
    if (rafIdRef.current !== null) return

    rafIdRef.current = requestAnimationFrame(() => {
      rafIdRef.current = null
      const tick = pendingTickRef.current
      if (!tick || !candlestickSeriesRef.current) return

      const { price, volume, timestamp } = tick
      // Floor timestamp to the current interval boundary
      const intervalSec = intervalToSeconds(interval)
      const rawSeconds = timestamp ? Math.floor(timestamp) : Math.floor(Date.now() / 1000)
      const flooredTime = Math.floor(rawSeconds / intervalSec) * intervalSec

      const prev = currentCandleRef.current
      if (prev && prev.time === flooredTime) {
        // Same candle — update OHLC (open stays, high/low expand, close updates)
        prev.high = Math.max(prev.high, price)
        prev.low = Math.min(prev.low, price)
        prev.close = price
        if (volume !== undefined) prev.volume += volume
      } else {
        // New candle interval
        currentCandleRef.current = {
          time: flooredTime,
          open: price,
          high: price,
          low: price,
          close: price,
          volume: volume ?? 0,
        }
      }

      const candle = currentCandleRef.current!
      candlestickSeriesRef.current.update({
        time: candle.time as unknown as Time,
        open: candle.open,
        high: candle.high,
        low: candle.low,
        close: candle.close,
      })

      // Update volume bar if series exists
      if (volumeSeriesRef.current) {
        const isPositive = candle.close >= candle.open
        volumeSeriesRef.current.update({
          time: candle.time as unknown as Time,
          value: candle.volume,
          color: isPositive
            ? 'rgba(16, 185, 129, 0.5)'
            : 'rgba(239, 68, 68, 0.5)',
        })
      }

      // Update header price display
      setCurrentPrice(price)
      if (data.length > 0) {
        const firstPrice = data[0].close
        const change = price - firstPrice
        const changePercent = (change / firstPrice) * 100
        setPriceChange({ value: change, percent: changePercent })
      }
    }) // end requestAnimationFrame

    return () => {
      if (rafIdRef.current !== null) {
        cancelAnimationFrame(rafIdRef.current)
        rafIdRef.current = null
      }
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [realtimeTick])

  return (
    <div className={cn('relative rounded-lg border bg-card pb-1 h-full overflow-hidden', className)} role="img" aria-label={`${formatStockLabel(stockName, symbol)} ${interval} 캔들스틱 차트`}>
      {/* Chart Header */}
      <div className="absolute top-4 left-4 z-10 bg-background/90 backdrop-blur-sm rounded-lg px-4 py-3 border shadow-lg">
        <div className="flex items-center gap-3">
          <div>
            <div className="text-lg font-bold">{formatStockLabel(stockName, symbol)}</div>
            <div className="text-xs text-muted-foreground">{interval}</div>
          </div>
          {currentPrice !== null && (
            <div className="border-l pl-3">
              <div className="text-xl font-bold font-mono tabular-nums">
                {Math.round(currentPrice).toLocaleString('ko-KR')}
              </div>
              {priceChange && (
                <div className={cn(
                  'text-sm font-semibold flex items-center gap-1',
                  priceChange.value >= 0 ? 'text-up-color' : 'text-down-color'
                )}>
                  {priceChange.value >= 0 ? <TrendingUp className="h-3 w-3" /> : <TrendingDown className="h-3 w-3" />}
                  <span className="tabular-nums">
                    {priceChange.value >= 0 ? '+' : ''}
                    {Number(priceChange.value).toFixed(2)} ({Number(priceChange.percent).toFixed(2)}%)
                  </span>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Trade Markers Legend */}
      {tradeMarkers.length > 0 && (
        <div className="absolute top-4 right-4 z-10 bg-background/90 backdrop-blur-sm rounded-lg px-4 py-2 border shadow-lg">
          <div className="text-xs text-muted-foreground mb-1">봇 거래</div>
          <div className="flex items-center gap-3 text-xs">
            <div className="flex items-center gap-1">
              <div className="w-2 h-2 rounded-full bg-up-color" />
              <span>매수: {tradeMarkers.filter(m => m.type === 'buy').length}</span>
            </div>
            <div className="flex items-center gap-1">
              <div className="w-2 h-2 rounded-full bg-down-color" />
              <span>매도: {tradeMarkers.filter(m => m.type === 'sell').length}</span>
            </div>
          </div>
        </div>
      )}

      {/* Chart Container */}
      <div ref={chartContainerRef} className="w-full pb-1" style={{ height: subChartCount > 0 ? `calc(100% - ${subChartCount * 100}px)` : '100%' }} data-testid="candlestick-chart" />

      {/* Sub-indicator charts */}
      {indicators?.enabled.has('rsi') && indicators.rsi && indicators.rsi.length > 0 && (
        <IndicatorSubChart
          label="RSI"
          mainChartRef={chartRef}
          lines={[{ data: indicators.rsi, color: '#f59e0b', title: 'RSI' }]}
          height={100}
          yRange={{ min: 0, max: 100 }}
          horizontalLines={[{ value: 70, color: '#ef4444' }, { value: 30, color: '#22c55e' }]}
        />
      )}
      {indicators?.enabled.has('macd') && indicators.macd && indicators.macd.macd.length > 0 && (
        <IndicatorSubChart
          label="MACD"
          mainChartRef={chartRef}
          lines={[
            { data: indicators.macd.macd, color: '#3b82f6', title: 'MACD' },
            { data: indicators.macd.signal, color: '#ef4444', title: 'Signal' },
          ]}
          histogram={indicators.macd.histogram}
          height={100}
        />
      )}
      {indicators?.enabled.has('atr') && indicators.atr && indicators.atr.length > 0 && (
        <IndicatorSubChart
          label="ATR"
          mainChartRef={chartRef}
          lines={[{ data: indicators.atr, color: '#6366f1', title: 'ATR' }]}
          height={100}
        />
      )}
      {indicators?.enabled.has('stochastic') && indicators.stochastic && indicators.stochastic.k.length > 0 && (
        <IndicatorSubChart
          label="Stochastic"
          mainChartRef={chartRef}
          lines={[
            { data: indicators.stochastic.k, color: '#14b8a6', title: '%K' },
            { data: indicators.stochastic.d, color: '#f97316', title: '%D' },
          ]}
          height={100}
          yRange={{ min: 0, max: 100 }}
          horizontalLines={[{ value: 80, color: '#ef4444' }, { value: 20, color: '#22c55e' }]}
        />
      )}

      {/* Empty State -- data array is empty, chart will never render */}
      {data.length === 0 && (
        <div className="absolute inset-0 flex items-center justify-center bg-background/50 backdrop-blur-sm">
          <div className="flex flex-col items-center gap-3 text-center px-4">
            <BarChart3 className="h-10 w-10 text-muted-foreground/50" />
            <div className="text-sm text-muted-foreground">
              {symbol ? `${formatStockLabel(stockName, symbol)} 차트 데이터가 없습니다` : '종목을 선택해주세요'}
            </div>
            <p className="text-xs text-muted-foreground/70">
              시장 데이터를 불러올 수 없거나 아직 수집되지 않았습니다
            </p>
          </div>
        </div>
      )}

      {/* Loading State -- data exists but chart hasn't initialized yet */}
      {data.length > 0 && !isReady && (
        <div className="absolute inset-0 flex items-center justify-center bg-background/50 backdrop-blur-sm">
          <div className="flex flex-col items-center gap-2">
            <div className="animate-spin h-8 w-8 border-4 border-primary border-t-transparent rounded-full" />
            <div className="text-sm text-muted-foreground">차트 데이터 불러오는 중...</div>
          </div>
        </div>
      )}
    </div>
  )
}

// ============ Sub-chart for oscillator indicators ============

interface SubChartLine {
  data: LineData[]
  color: string
  title: string
}

interface IndicatorSubChartProps {
  label: string
  mainChartRef: React.RefObject<IChartApi | null>
  lines: SubChartLine[]
  histogram?: HistogramData[]
  height?: number
  yRange?: { min: number; max: number }
  horizontalLines?: { value: number; color: string }[]
}

function IndicatorSubChart({
  label,
  mainChartRef,
  lines,
  histogram,
  height = 100,
  yRange,
  horizontalLines,
}: Readonly<IndicatorSubChartProps>) {
  const containerRef = useRef<HTMLDivElement>(null)
  const subChartRef = useRef<IChartApi | null>(null)
  const syncingRef = useRef(false)

  useEffect(() => {
    if (!containerRef.current || lines.every(l => l.data.length === 0)) return

    const c = colors()
    const chart = createChart(containerRef.current, {
      width: containerRef.current.clientWidth,
      height,
      layout: {
        background: { color: 'transparent' },
        textColor: c.text,
      },
      grid: {
        vertLines: { color: c.border },
        horzLines: { color: c.border },
      },
      rightPriceScale: {
        borderColor: c.border,
        scaleMargins: { top: 0.1, bottom: 0.1 },
      },
      timeScale: {
        borderColor: c.border,
        timeVisible: true,
        secondsVisible: false,
        visible: false, // hide to reduce vertical space — main chart shows time
      },
      crosshair: { mode: 1 },
      handleScale: { axisPressedMouseMove: { time: true, price: true } },
    })

    subChartRef.current = chart

    // Add lines
    lines.forEach(line => {
      const series = chart.addLineSeries({
        color: line.color,
        lineWidth: 2,
        title: line.title,
        priceLineVisible: false,
        lastValueVisible: true,
      })
      series.setData(line.data)

      // Apply yRange if set
      if (yRange) {
        series.priceScale().applyOptions({
          autoScale: false,
          scaleMargins: { top: 0.05, bottom: 0.05 },
        })
      }
    })

    // Add histogram (for MACD)
    if (histogram && histogram.length > 0) {
      const histSeries = chart.addHistogramSeries({
        priceFormat: { type: 'price', precision: 2 },
        priceScaleId: 'histogram',
      })
      histSeries.priceScale().applyOptions({
        scaleMargins: { top: 0.6, bottom: 0 },
      })
      const coloredHistogram = histogram.map(h => ({
        ...h,
        color: h.value >= 0 ? 'rgba(34,197,94,0.6)' : 'rgba(239,68,68,0.6)',
      }))
      histSeries.setData(coloredHistogram)
    }

    // Sync time scale with main chart
    const mainChart = mainChartRef.current
    if (mainChart) {
      const handleMainRangeChange = (range: LogicalRange | null) => {
        if (syncingRef.current || !range) return
        syncingRef.current = true
        chart.timeScale().setVisibleLogicalRange(range)
        syncingRef.current = false
      }

      const handleSubRangeChange = (range: LogicalRange | null) => {
        if (syncingRef.current || !range) return
        syncingRef.current = true
        mainChart.timeScale().setVisibleLogicalRange(range)
        syncingRef.current = false
      }

      mainChart.timeScale().subscribeVisibleLogicalRangeChange(handleMainRangeChange)
      chart.timeScale().subscribeVisibleLogicalRangeChange(handleSubRangeChange)

      // Initial sync
      const initialRange = mainChart.timeScale().getVisibleLogicalRange()
      if (initialRange) {
        chart.timeScale().setVisibleLogicalRange(initialRange)
      }
    }

    // Resize observer
    const el = containerRef.current
    const resizeObserver = new ResizeObserver(() => {
      if (el && subChartRef.current) {
        subChartRef.current.applyOptions({ width: el.clientWidth, height })
      }
    })
    resizeObserver.observe(el)

    return () => {
      resizeObserver.disconnect()
      chart.remove()
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lines, histogram, height, yRange])

  return (
    <div className="border-t border-border">
      <div className="flex items-center gap-1 px-2 py-0.5 bg-muted/30 text-[10px] text-muted-foreground">
        <span className="font-medium">{label}</span>
        {horizontalLines?.map((hl) => (
          <span key={hl.value} className="ml-1" style={{ color: hl.color }}>—{hl.value}</span>
        ))}
      </div>
      <div ref={containerRef} style={{ height }} />
    </div>
  )
}

// Re-export as CandlestickChart for backward compatibility
export { SmartChart as CandlestickChart }
