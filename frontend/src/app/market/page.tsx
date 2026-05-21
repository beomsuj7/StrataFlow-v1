'use client'

import { useState, useMemo, useCallback, Suspense } from 'react'
import dynamic from 'next/dynamic'
import { useRouter, useSearchParams } from 'next/navigation'
import { ErrorBoundary } from '@/components/errors/ErrorBoundary'
import { CardSkeleton, Skeleton } from '@/components/ui/skeletons'
import {
  useMarketOverview,
  useMarketGainers,
  useMarketLosers,
  useMarketActive,
  useInstitutionalFlow,
  useEconomicCalendar,
  useMarketSectors,
  useSectorRotation,
  useMarketHeatmap,
  useYieldCurve,
  useHistoricalSpread,
} from '@/lib/hooks/use-queries'
import {
  useKisFluctuationDetail,
  useKisVolumeSurge,
  useKisNewHighlow,
  useKisTopInterest,
  useKisInvestorDailyMarket,
  useKisProgramToday,
  useKisBulkTrans,
  useKisCaptureUplow,
  useKisOvertimeFluctuation,
  useKisOvertimeVolume,
} from '@/lib/hooks/use-kis-queries'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { cn, formatStockLabel } from '@/lib/utils'
import {
  TrendingUp, TrendingDown, BarChart3, Globe, Activity,
  ArrowUpRight, ArrowDownRight, Building2, CalendarDays, Layers,
  AlertCircle, Search, LineChart, Crown, Loader2,
} from 'lucide-react'
import { useStockPriceStream } from '@/lib/hooks/useWebSocket'
import { useTradingStore } from '@/stores/trading-store'
import { useServiceStatus } from '@/stores/connection-store'
import type { StockSummary } from '@/types/api-types'
import { HotStocksPanel } from '@/components/trading/HotStocksPanel'

// Lazy-load heavy heatmap component
const MarketHeatmapTab = dynamic(
  () => import('@/components/intelligence/widgets/MarketHeatmapTab'),
  { ssr: false, loading: () => <CardSkeleton className="h-64" /> }
)

const EtfElwPanel = dynamic(
  () => import('@/components/market/EtfElwPanel'),
  { loading: () => <div className="flex items-center justify-center h-32"><Loader2 className="h-5 w-5 animate-spin" /></div> }
)

const ShortSellCreditPanel = dynamic(
  () => import('@/components/market/ShortSellCreditPanel'),
  { loading: () => <div className="flex items-center justify-center h-32"><Loader2 className="h-5 w-5 animate-spin" /></div> }
)

const LsConditionSearchPanel = dynamic(
  () => import('@/components/market/LsConditionSearchPanel'),
  { loading: () => <div className="flex items-center justify-center h-32"><Loader2 className="h-5 w-5 animate-spin" /></div> }
)

const WsTypesPanel = dynamic(
  () => import('@/components/market/WsTypesPanel'),
  { loading: () => <div className="flex items-center justify-center h-32"><Loader2 className="h-5 w-5 animate-spin" /></div> }
)

function StockTable({
  stocks,
  isLoading,
  realtimePrices,
  onSelect,
}: {
  stocks: StockSummary[]
  isLoading: boolean
  realtimePrices?: Record<string, { price: number; changePercent: number; volume: number }>
  onSelect?: (symbol: string) => void
}) {
  if (isLoading) {
    return (
      <div className="space-y-2">
        {Array.from({ length: 10 }).map((_, i) => (
          <Skeleton key={i} className="h-12 w-full rounded-md" />
        ))}
      </div>
    )
  }

  if (stocks.length === 0) {
    return <p className="text-sm text-muted-foreground text-center py-8">데이터가 없습니다</p>
  }

  return (
    <>
      {/* Mobile Card View */}
      <div className="space-y-2 sm:hidden">
        {stocks.map((stock) => {
          const rt = realtimePrices?.[stock.symbol]
          const displayPrice = rt?.price ?? stock.price
          const displayChange = rt?.changePercent ?? stock.changePercent
          const isUp = displayChange >= 0
          return (
            <div
              key={stock.symbol}
              role="button"
              tabIndex={0}
              className="p-3 border rounded-lg hover:bg-muted/50 transition-colors cursor-pointer"
              onClick={() => onSelect?.(stock.symbol)}
              onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelect?.(stock.symbol) } }}
            >
              <div className="flex items-start justify-between mb-1">
                <div className="min-w-0">
                  <p className="font-medium text-sm truncate">
                    {formatStockLabel(stock.name, stock.symbol)}
                    {stock.market && (
                      <span className={`ml-1 inline-flex items-center rounded px-1 py-0.5 text-[10px] font-semibold leading-none ${stock.market === 'KOSPI' ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300' : 'bg-purple-100 text-purple-700 dark:bg-purple-900/40 dark:text-purple-300'}`}>
                        {stock.market}
                      </span>
                    )}
                    {stock.stockType && stock.stockType !== 'COMMON' && (
                      <span className="ml-1 inline-flex items-center rounded bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300 px-1 py-0.5 text-[10px] font-semibold leading-none">
                        {stock.stockType}
                      </span>
                    )}
                  </p>
                </div>
                <div className="text-right shrink-0 ml-2">
                  <p className="font-medium text-sm tabular-nums">{Math.round(displayPrice ?? 0).toLocaleString() || '-'}</p>
                  <div className={cn('flex items-center justify-end gap-0.5 text-xs', isUp ? 'text-green-500' : 'text-red-500')}>
                    {isUp ? <ArrowUpRight className="h-3 w-3" /> : <ArrowDownRight className="h-3 w-3" />}
                    {isUp ? '+' : ''}{Number(displayChange ?? 0).toFixed(2)}%
                  </div>
                </div>
              </div>
              {stock.volume != null && (
                <p className="text-[10px] text-muted-foreground mt-0.5">
                  거래량 <span className="tabular-nums">{stock.volume >= 1_000_000 ? `${Number(stock.volume / 1_000_000).toFixed(1)}M` : stock.volume >= 1_000 ? `${Number(stock.volume / 1_000).toFixed(0)}K` : stock.volume.toLocaleString()}</span>
                </p>
              )}
            </div>
          )
        })}
      </div>

      {/* Desktop Table View */}
      <div className="hidden sm:block overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b text-muted-foreground text-xs">
            <th className="text-left py-2 px-3 font-medium">#</th>
            <th className="text-left py-2 px-3 font-medium">종목</th>
            <th className="text-right py-2 px-3 font-medium">현재가</th>
            <th className="text-right py-2 px-3 font-medium">등락률</th>
            <th className="text-right py-2 px-3 font-medium">거래량</th>
            <th className="text-right py-2 px-3 font-medium">시가총액</th>
          </tr>
        </thead>
        <tbody>
          {stocks.map((stock, i) => {
            const rt = realtimePrices?.[stock.symbol]
            const displayPrice = rt?.price ?? stock.price
            const displayChange = rt?.changePercent ?? stock.changePercent
            const displayVolume = rt?.volume ?? stock.volume
            const isUp = displayChange >= 0
            const isRealtime = !!rt
            return (
              <tr
                key={stock.symbol}
                className={cn('border-b hover:bg-muted/50 transition-colors', onSelect && 'cursor-pointer')}
                onClick={() => onSelect?.(stock.symbol)}
              >
                <td className="py-2.5 px-3 text-muted-foreground">{i + 1}</td>
                <td className="py-2.5 px-3">
                  <div>
                    <span className="font-medium">{formatStockLabel(stock.name, stock.symbol)}</span>
                    {stock.market && (
                      <span className={`ml-1 inline-flex items-center rounded px-1 py-0.5 text-[10px] font-semibold leading-none ${stock.market === 'KOSPI' ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300' : 'bg-purple-100 text-purple-700 dark:bg-purple-900/40 dark:text-purple-300'}`}>
                        {stock.market}
                      </span>
                    )}
                    {stock.stockType && stock.stockType !== 'COMMON' && (
                      <span className="ml-1 inline-flex items-center rounded bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300 px-1 py-0.5 text-[10px] font-semibold leading-none">
                        {stock.stockType}
                      </span>
                    )}
                  </div>
                </td>
                <td className={cn(
                  'py-2.5 px-3 text-right font-mono font-medium',
                  isRealtime && 'animate-pulse-once'
                )}>
                  {Math.round(displayPrice ?? 0).toLocaleString() || '-'}
                </td>
                <td className={cn(
                  'py-2.5 px-3 text-right font-mono font-medium',
                  isUp ? 'text-green-500 dark:text-green-400' : 'text-red-500 dark:text-red-400'
                )}>
                  <span className="inline-flex items-center gap-0.5">
                    {isUp ? <ArrowUpRight className="h-3 w-3" /> : <ArrowDownRight className="h-3 w-3" />}
                    {isUp ? '+' : ''}{Number(displayChange ?? 0).toFixed(2)}%
                  </span>
                </td>
                <td className="py-2.5 px-3 text-right text-muted-foreground">
                  {displayVolume ? (displayVolume >= 1_000_000
                    ? `${Number(displayVolume / 1_000_000).toFixed(1)}M`
                    : displayVolume >= 1_000
                      ? `${Number(displayVolume / 1_000).toFixed(0)}K`
                      : displayVolume.toLocaleString()
                  ) : '-'}
                </td>
                <td className="py-2.5 px-3 text-right text-muted-foreground">
                  {stock.marketCap ? (stock.marketCap >= 1_000_000_000_000
                    ? `${Math.round(stock.marketCap / 1_000_000_000_000).toLocaleString()}조`
                    : stock.marketCap >= 100_000_000
                      ? `${Math.round(stock.marketCap / 100_000_000).toLocaleString()}억`
                      : Math.round(stock.marketCap).toLocaleString()
                  ) : '-'}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      </div>
    </>
  )
}

// --- Period selector button group -------------------
function PeriodSelector<T extends string | number>({
  value,
  options,
  onChange,
}: {
  value: T
  options: { value: T; label: string }[]
  onChange: (v: T) => void
}) {
  return (
    <div className="flex gap-1">
      {options.map((opt) => (
        <Button
          key={String(opt.value)}
          variant={value === opt.value ? 'default' : 'outline'}
          size="sm"
          className="h-9 sm:h-7 text-xs px-3"
          onClick={() => onChange(opt.value)}
        >
          {opt.label}
        </Button>
      ))}
    </div>
  )
}

export default function MarketPage() {
  return (
    <ErrorBoundary>
      <Suspense fallback={<CardSkeleton className="h-[calc(100vh-6rem)]" />}>
        <MarketContent />
      </Suspense>
    </ErrorBoundary>
  )
}

function MarketContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const [activeTab, setActiveTab] = useState(searchParams.get('tab') || 'gainers')
  const [flowDays, setFlowDays] = useState(30)
  const [sectorTimeframe, setSectorTimeframe] = useState<'1d' | '1w' | '1m'>('1d')
  const [stockPeriod, setStockPeriod] = useState<'1d' | '1w' | '1m'>('1d')
  const [calendarRange, setCalendarRange] = useState<7 | 30 | 90>(30)
  const [searchQuery, setSearchQuery] = useState('')

  const { data: overview, isLoading: overviewLoading, isError: overviewError, refetch: refetchOverview } = useMarketOverview({
    refetchInterval: 30000,
    refetchIntervalInBackground: false,
  })

  const { data: gainers, isLoading: gainersLoading, isError: gainersError, refetch: refetchGainers } = useMarketGainers(50, stockPeriod, {
    refetchInterval: 30000,
    refetchIntervalInBackground: false,
  })

  const { data: losers, isLoading: losersLoading, isError: losersError, refetch: refetchLosers } = useMarketLosers(50, stockPeriod, {
    refetchInterval: 30000,
    refetchIntervalInBackground: false,
  })

  const { data: active, isLoading: activeLoading, isError: activeError, refetch: refetchActive } = useMarketActive(50, stockPeriod, {
    refetchInterval: 30000,
    refetchIntervalInBackground: false,
  })

  const { data: flowData, isLoading: flowLoading, isError: flowError, refetch: refetchFlow } = useInstitutionalFlow(undefined, flowDays, {
    refetchInterval: 300_000,
    refetchIntervalInBackground: false,
    enabled: activeTab === 'flow',
  })

  const calendarStart = new Date().toISOString().slice(0, 10)
  const calendarEnd = new Date(Date.now() + calendarRange * 86400000).toISOString().slice(0, 10)
  const { data: calendarData, isLoading: calendarLoading, isError: calendarError, refetch: refetchCalendar } = useEconomicCalendar(calendarStart, calendarEnd, undefined, {
    refetchInterval: 300_000,
    refetchIntervalInBackground: false,
    enabled: activeTab === 'calendar',
  })

  const { data: sectorsData, isLoading: sectorsLoading, isError: sectorsError, refetch: refetchSectors } = useMarketSectors({
    refetchInterval: 300_000,
    refetchIntervalInBackground: false,
    enabled: activeTab === 'sectors',
  })

  const { data: rotationData, isLoading: rotationLoading, isError: rotationError, refetch: refetchRotation } = useSectorRotation({
    refetchInterval: 300_000,
    refetchIntervalInBackground: false,
    enabled: activeTab === 'sectors',
  })

  // Heatmap (lazy tab — MarketHeatmapTab fetches its own data)
  useMarketHeatmap({
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
    enabled: activeTab === 'heatmap',
  })

  // Yield Curve & Spread (macro tab)
  const { data: yieldCurveData, isLoading: yieldCurveLoading, isError: yieldCurveError } = useYieldCurve({
    refetchInterval: 300_000,
    refetchIntervalInBackground: false,
    enabled: activeTab === 'macro',
  })
  const { data: spreadData, isLoading: spreadLoading, isError: spreadError } = useHistoricalSpread(30, {
    refetchInterval: 300_000,
    refetchIntervalInBackground: false,
    enabled: activeTab === 'macro',
  })

  // KIS Rankings (lazy)
  type KisArr = Record<string, string>[]
  const [kisRankSub, setKisRankSub] = useState<'fluctuation' | 'volume' | 'highlow' | 'interest' | 'investor' | 'program' | 'bulk' | 'capture' | 'overtime-fluct' | 'overtime-vol'>('fluctuation')
  const { data: kisFluctuation, isLoading: kisFluctLoading } = useKisFluctuationDetail({ enabled: activeTab === 'kis-ranking' && kisRankSub === 'fluctuation' }) as { data: KisArr | undefined; isLoading: boolean }
  const { data: kisVolumeSurge, isLoading: kisVolSurgeLoading } = useKisVolumeSurge({ enabled: activeTab === 'kis-ranking' && kisRankSub === 'volume' }) as { data: KisArr | undefined; isLoading: boolean }
  const { data: kisHighlow, isLoading: kisHighlowLoading } = useKisNewHighlow({ enabled: activeTab === 'kis-ranking' && kisRankSub === 'highlow' }) as { data: KisArr | undefined; isLoading: boolean }
  const { data: kisTopInterest, isLoading: kisInterestLoading } = useKisTopInterest({ enabled: activeTab === 'kis-ranking' && kisRankSub === 'interest' }) as { data: KisArr | undefined; isLoading: boolean }
  const { data: kisInvestorDaily, isLoading: kisInvDailyLoading } = useKisInvestorDailyMarket({ enabled: activeTab === 'kis-ranking' && kisRankSub === 'investor' }) as { data: KisArr | undefined; isLoading: boolean }
  const { data: kisProgramToday, isLoading: kisProgramLoading } = useKisProgramToday({ enabled: activeTab === 'kis-ranking' && kisRankSub === 'program' }) as { data: KisArr | undefined; isLoading: boolean }
  const { data: kisBulkTrans, isLoading: kisBulkLoading } = useKisBulkTrans({ enabled: activeTab === 'kis-ranking' && kisRankSub === 'bulk' }) as { data: KisArr | undefined; isLoading: boolean }
  const { data: kisCaptureUplow, isLoading: kisCaptureLoading } = useKisCaptureUplow({ enabled: activeTab === 'kis-ranking' && kisRankSub === 'capture' }) as { data: KisArr | undefined; isLoading: boolean }
  const { data: kisOvertimeFluct, isLoading: kisOvertimeFluctLoading } = useKisOvertimeFluctuation({ enabled: activeTab === 'kis-ranking' && kisRankSub === 'overtime-fluct' }) as { data: KisArr | undefined; isLoading: boolean }
  const { data: kisOvertimeVol, isLoading: kisOvertimeVolLoading } = useKisOvertimeVolume({ enabled: activeTab === 'kis-ranking' && kisRankSub === 'overtime-vol' }) as { data: KisArr | undefined; isLoading: boolean }

  const hasAnyError = overviewError || gainersError || losersError || activeError || flowError || calendarError || sectorsError || rotationError

  // --- Real-time price subscription ---------------
  // Subscribe to symbols visible in the active stock tab
  const activeStocks = activeTab === 'gainers' ? gainers
    : activeTab === 'losers' ? losers
    : activeTab === 'active' ? active
    : undefined

  // Client-side search filtering for stock lists
  const filteredActiveStocks = useMemo(() => {
    if (!searchQuery || !activeStocks) return activeStocks
    const q = searchQuery.toLowerCase()
    return activeStocks.filter(s => s.symbol.toLowerCase().includes(q) || s.name.toLowerCase().includes(q))
  }, [activeStocks, searchQuery])

  const symbolsToSubscribe = useMemo(
    () => (filteredActiveStocks ?? []).slice(0, 20).map((s) => s.symbol),
    [filteredActiveStocks],
  )

  const { prices: realtimePrices } = useStockPriceStream(symbolsToSubscribe)

  // Connection status from centralized store
  const wsStatus = useServiceStatus('websocket')
  const kisStatus = useServiceStatus('kisApi')
  const wsConnected = wsStatus.status === 'connected'
  const kisConnected = kisStatus.status === 'connected'

  const setSelectedSymbol = useTradingStore((s) => s.setSelectedSymbol)

  const handleTabChange = useCallback((tab: string) => {
    setActiveTab(tab)
    router.replace(`/market?tab=${tab}`, { scroll: false })
  }, [router])

  const handleSelectStock = useCallback((symbol: string) => {
    setSelectedSymbol(symbol)
    router.push('/terminal')
  }, [setSelectedSymbol, router])

  // ── Two-tier tab grouping — 4 mega-tabs (asset-class oriented) ──────────────
  const MARKET_TAB_GROUPS = [
    { key: 'market-index', label: '시장·업종', subs: ['gainers', 'losers', 'active', 'heatmap', 'sectors', 'macro', 'calendar'] },
    { key: 'ranking', label: '순위·랭킹', subs: ['kis-ranking', 'short-credit'] },
    { key: 'flow-trend', label: '수급·동향', subs: ['flow', 'ws-types'] },
    { key: 'screener-special', label: '검색·특화', subs: ['condition-search', 'etf-elw'] },
  ]

  const activeMegaTab = MARKET_TAB_GROUPS.find(g => g.subs.includes(activeTab))?.key ?? 'market-index'
  const activeGroup = MARKET_TAB_GROUPS.find(g => g.key === activeMegaTab)!
  const activeGroupSubs = activeGroup.subs

  const SUB_TAB_META: Record<string, string> = {
    gainers: '상승',
    losers: '하락',
    active: '거래량',
    heatmap: '히트맵',
    sectors: '업종',
    macro: '매크로',
    calendar: '캘린더',
    'kis-ranking': 'KIS순위',
    'short-credit': '공매도/신용',
    flow: '수급',
    'ws-types': 'WS유형',
    'condition-search': '조건검색',
    'etf-elw': 'ETF/ELW',
  }

  return (
    <div className="flex gap-4">
    <div className="flex-1 min-w-0 space-y-4 sm:space-y-6 animate-in fade-in duration-500">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight flex items-center gap-2">
            <Globe className="h-5 w-5 sm:h-6 sm:w-6" />
            시장 현황
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">전체 종목 시세 및 시장 동향</p>
        </div>
        <div className="flex items-center gap-3">
          <span className={cn(
            'inline-flex items-center gap-1.5 text-xs',
            wsConnected ? 'text-green-500' : 'text-muted-foreground'
          )}>
            <span className={cn('h-2 w-2 rounded-full', wsConnected ? 'bg-green-500 animate-pulse' : 'bg-muted-foreground')} />
            WS {wsConnected ? '연결' : '끊김'}
          </span>
          <span className={cn(
            'inline-flex items-center gap-1.5 text-xs',
            kisConnected ? 'text-green-500' : 'text-amber-500'
          )}>
            <span className={cn('h-2 w-2 rounded-full', kisConnected ? 'bg-green-500' : 'bg-amber-500')} />
            KIS {kisConnected ? '정상' : '미연결'}
          </span>
        </div>
      </div>

      {/* Market Indices */}
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3 sm:gap-4">
        {overviewLoading ? (
          Array.from({ length: 4 }).map((_, i) => (
            <Card key={i}><CardContent className="pt-6"><Skeleton className="h-16 w-full" /></CardContent></Card>
          ))
        ) : (<>
          {overview?.indices?.map((idx) => (
          <Card key={idx.code}>
            <CardContent className="pt-5 pb-4">
              <p className="text-xs text-muted-foreground">{idx.name}</p>
              <p className="text-2xl font-bold mt-1">
                {idx.value?.toLocaleString(undefined, { maximumFractionDigits: 2 })}
              </p>
              <div className={cn(
                'flex items-center gap-1 text-xs mt-1',
                (idx.changePercent ?? 0) >= 0 ? 'text-green-500' : 'text-red-500'
              )}>
                {(idx.changePercent ?? 0) >= 0
                  ? <TrendingUp className="h-3 w-3" />
                  : <TrendingDown className="h-3 w-3" />}
                {(idx.changePercent ?? 0) >= 0 ? '+' : ''}
                {Number(idx.changePercent ?? 0).toFixed(2)}%
              </div>
            </CardContent>
          </Card>
          ))}
          {/* 감성지수 — 4th card in grid per spec §5.4 */}
          {overview?.sentiment && (
          <Card>
            <CardContent className="pt-5 pb-4">
              <p className="text-xs text-muted-foreground">감성지수</p>
              <p className="text-2xl font-bold mt-1">
                <span className={cn(
                  overview.sentiment.fearGreedIndex != null
                    ? (overview.sentiment.fearGreedIndex < 30 ? 'text-red-500' :
                       overview.sentiment.fearGreedIndex > 70 ? 'text-green-500' : 'text-yellow-500')
                    : ''
                )}>
                  {overview.sentiment.fearGreedIndex ?? '–'}
                </span>
                <span className="text-sm text-muted-foreground font-normal">/100</span>
              </p>
              <div className="flex items-center gap-1 text-xs mt-1">
                <Badge variant={
                  overview.sentiment.overall === 'bullish' ? 'default' :
                  overview.sentiment.overall === 'bearish' ? 'destructive' : 'secondary'
                } className="text-[10px] h-4 px-1">
                  {overview.sentiment.overall === 'bullish' ? 'Greed' :
                   overview.sentiment.overall === 'bearish' ? 'Fear' : 'Neutral'}
                </Badge>
                {overview.sentiment.vix != null && (
                  <span className="text-muted-foreground ml-1">VIX {Number(overview.sentiment.vix).toFixed(1)}</span>
                )}
              </div>
            </CardContent>
          </Card>
          )}
        </>)}
      </div>

      {/* Sentiment Breakdown — detailed view */}
      {overview?.sentiment && (
        <Card>
          <CardContent className="pt-4 pb-3">
            <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
              <div className="flex items-center gap-3 flex-wrap">
                <span className="text-sm text-muted-foreground">시장 감성</span>
                <Badge variant={
                  overview.sentiment.overall === 'bullish' ? 'default' :
                  overview.sentiment.overall === 'bearish' ? 'destructive' : 'secondary'
                }>
                  {overview.sentiment.overall === 'bullish' ? '🐂 강세' :
                   overview.sentiment.overall === 'bearish' ? '🐻 약세' : '⚖️ 중립'}
                </Badge>
              </div>
              <div className="flex items-center gap-4 text-xs">
                {overview.sentiment.fearGreedIndex != null && (
                  <div className="flex items-center gap-1.5">
                    <span className="text-muted-foreground">공포/탐욕:</span>
                    <span className={cn('font-bold tabular-nums',
                      overview.sentiment.fearGreedIndex < 30 ? 'text-red-500' :
                      overview.sentiment.fearGreedIndex > 70 ? 'text-green-500' : 'text-yellow-500'
                    )}>
                      {overview.sentiment.fearGreedIndex}
                    </span>
                  </div>
                )}
                {overview.sentiment.vix != null && (
                  <div className="flex items-center gap-1.5">
                    <span className="text-muted-foreground">VIX:</span>
                    <span className={cn('font-bold tabular-nums',
                      overview.sentiment.vix > 30 ? 'text-red-500' :
                      overview.sentiment.vix < 15 ? 'text-green-500' : 'text-yellow-500'
                    )}>
                      {Number(overview.sentiment.vix).toFixed(1)}
                    </span>
                  </div>
                )}
              </div>
            </div>
            {/* Bullish/Bearish/Neutral breakdown bar */}
            <div className="mt-3 flex items-center gap-2">
              <div className="flex-1 flex h-2.5 rounded-full overflow-hidden bg-muted">
                <div className="bg-green-500" style={{ width: `${overview.sentiment.bullishPercent}%` }} title={`강세 ${Number(overview.sentiment.bullishPercent).toFixed(0)}%`} />
                <div className="bg-yellow-500" style={{ width: `${overview.sentiment.neutralPercent}%` }} title={`중립 ${Number(overview.sentiment.neutralPercent).toFixed(0)}%`} />
                <div className="bg-red-500" style={{ width: `${overview.sentiment.bearishPercent}%` }} title={`약세 ${Number(overview.sentiment.bearishPercent).toFixed(0)}%`} />
              </div>
              <div className="flex items-center gap-2 text-[10px] text-muted-foreground shrink-0">
                <span className="flex items-center gap-0.5"><span className="h-2 w-2 rounded-full bg-green-500" />{Number(overview.sentiment.bullishPercent).toFixed(0)}%</span>
                <span className="flex items-center gap-0.5"><span className="h-2 w-2 rounded-full bg-yellow-500" />{Number(overview.sentiment.neutralPercent).toFixed(0)}%</span>
                <span className="flex items-center gap-0.5"><span className="h-2 w-2 rounded-full bg-red-500" />{Number(overview.sentiment.bearishPercent).toFixed(0)}%</span>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Error Banner */}
      {hasAnyError && (
        <div className="flex items-center gap-3 p-3 rounded-lg border border-destructive/50 bg-destructive/5">
          <AlertCircle className="h-5 w-5 text-destructive shrink-0" />
          <p className="text-sm text-destructive flex-1">일부 시장 데이터를 불러오지 못했습니다</p>
          <Button variant="outline" size="sm" className="h-9 shrink-0" onClick={() => { refetchOverview(); refetchGainers(); refetchLosers(); refetchActive(); refetchFlow(); refetchCalendar(); refetchSectors(); refetchRotation() }}>재시도</Button>
        </div>
      )}

      {/* Stock Tabs */}
      <Tabs value={activeTab} onValueChange={handleTabChange} className="space-y-4 sm:space-y-6">
        <div className="space-y-2">
          {/* Mega-tab selector */}
          <div className="flex gap-1.5 overflow-x-auto scrollbar-thin pb-1">
            {MARKET_TAB_GROUPS.map(group => (
              <Button
                key={group.key}
                variant={activeMegaTab === group.key ? 'default' : 'outline'}
                size="sm"
                className="shrink-0 text-xs sm:text-sm h-8 sm:h-9"
                onClick={() => handleTabChange(group.subs[0])}
              >
                {group.label}
              </Button>
            ))}
          </div>

          {/* Sub-tab selector + controls row */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            {activeGroupSubs.length > 1 && (
              <TabsList className="justify-start overflow-x-auto overflow-y-hidden scrollbar-thin h-11 sm:h-10">
                {activeGroupSubs.map(sub => (
                  <TabsTrigger key={sub} value={sub} className="flex items-center gap-1 shrink-0 text-xs sm:text-sm px-2 sm:px-3">
                    <span>{SUB_TAB_META[sub] ?? sub}</span>
                  </TabsTrigger>
                ))}
              </TabsList>
            )}

          <div className="flex items-center gap-2">
            {/* Search input for stock tabs */}
            {(activeTab === 'gainers' || activeTab === 'losers' || activeTab === 'active') && (
              <div className="relative">
                <Search className="absolute left-2 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
                <input
                  type="text"
                  placeholder="종목 검색..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="h-9 sm:h-7 w-36 sm:w-44 pl-7 pr-2 text-xs border rounded-md bg-background"
                />
              </div>
            )}

            {/* Shared period selector for stock tabs (gainers/losers/active) */}
            {(activeTab === 'gainers' || activeTab === 'losers' || activeTab === 'active') && (
              <PeriodSelector
                value={stockPeriod}
                options={[
                  { value: '1d' as const, label: '1일' },
                  { value: '1w' as const, label: '1주' },
                  { value: '1m' as const, label: '1달' },
                ]}
                onChange={setStockPeriod}
              />
            )}
          </div>
          </div>
        </div>

        <TabsContent value="gainers" className="mt-0">
          <Card><CardContent className="pt-4 sm:pt-6">
            <StockTable stocks={filteredActiveStocks ?? gainers ?? []} isLoading={gainersLoading} realtimePrices={realtimePrices} onSelect={handleSelectStock} />
          </CardContent></Card>
        </TabsContent>
        <TabsContent value="losers" className="mt-0">
          <Card><CardContent className="pt-4 sm:pt-6">
            <StockTable stocks={activeTab === 'losers' ? (filteredActiveStocks ?? losers ?? []) : (losers ?? [])} isLoading={losersLoading} realtimePrices={realtimePrices} onSelect={handleSelectStock} />
          </CardContent></Card>
        </TabsContent>
        <TabsContent value="active" className="mt-0">
          <Card><CardContent className="pt-4 sm:pt-6">
            <StockTable stocks={activeTab === 'active' ? (filteredActiveStocks ?? active ?? []) : (active ?? [])} isLoading={activeLoading} realtimePrices={realtimePrices} onSelect={handleSelectStock} />
          </CardContent></Card>
        </TabsContent>

        {/* Heatmap Tab */}
        <TabsContent value="heatmap" className="mt-0">
          <Card><CardContent className="pt-4 sm:pt-6">
            <MarketHeatmapTab />
          </CardContent></Card>
        </TabsContent>

            {/* Institutional / Foreign Investor Flow */}
            <TabsContent value="flow" className="mt-0">
              <Card><CardContent className="pt-4 sm:pt-6">
              <div className="flex items-center justify-between mb-3">
                <span className="text-sm text-muted-foreground">투자주체별 매매 동향</span>
                <PeriodSelector
                  value={flowDays}
                  options={[
                    { value: 7, label: '1주' },
                    { value: 30, label: '1달' },
                    { value: 90, label: '3달' },
                  ]}
                  onChange={setFlowDays}
                />
              </div>
              {flowLoading ? (
                <div className="space-y-3">
                  {Array.from({ length: 5 }).map((_, i) => (
                    <Skeleton key={i} className="h-10 w-full" />
                  ))}
                </div>
              ) : flowData?.flows?.length ? (
                <div className="space-y-3">
                  <div className="flex items-center justify-between text-sm text-muted-foreground mb-2">
                    <span>최근 {flowData.period_days}일 누적</span>
                    <Badge variant={flowData.net_flow >= 0 ? 'default' : 'destructive'}>
                      순매수 {flowData.net_flow >= 0 ? '+' : ''}{flowData.net_flow.toLocaleString()}
                    </Badge>
                  </div>
                  {/* Flow Summary Totals */}
                  {(() => {
                    const totals = flowData.flows.reduce(
                      (acc, r) => ({
                        foreigners: acc.foreigners + (r.foreigners ?? 0),
                        institutions: acc.institutions + (r.institutions ?? 0),
                        individuals: acc.individuals + (r.individuals ?? 0),
                        net_buy: acc.net_buy + (r.net_buy ?? 0),
                      }),
                      { foreigners: 0, institutions: 0, individuals: 0, net_buy: 0 }
                    );
                    return (
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 mb-3">
                        {([
                          { label: '외국인 합계', value: totals.foreigners },
                          { label: '기관 합계', value: totals.institutions },
                          { label: '개인 합계', value: totals.individuals },
                          { label: '총 순매수', value: totals.net_buy },
                        ] as const).map(({ label, value }) => (
                          <div key={label} className="rounded-md border p-2 text-center">
                            <p className="text-[10px] text-muted-foreground">{label}</p>
                            <p className={cn('text-sm font-semibold tabular-nums', value >= 0 ? 'text-green-500' : 'text-red-500')}>
                              {value >= 0 ? '+' : ''}{value.toLocaleString()}
                            </p>
                          </div>
                        ))}
                      </div>
                    );
                  })()}
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs sm:text-sm">
                      <thead>
                        <tr className="border-b text-muted-foreground">
                          <th className="text-left py-2 font-medium">날짜</th>
                          <th className="text-right py-2 font-medium">외국인</th>
                          <th className="text-right py-2 font-medium">기관</th>
                          <th className="text-right py-2 font-medium">개인</th>
                          <th className="text-right py-2 font-medium">순매수</th>
                        </tr>
                      </thead>
                      <tbody>
                        {flowData.flows.slice(0, 30).map((row) => (
                          <tr key={row.date} className="border-b last:border-0">
                            <td className="py-2 text-xs">{row.date}</td>
                            <td className={cn('py-2 text-right tabular-nums', row.foreigners >= 0 ? 'text-green-500' : 'text-red-500')}>
                              {row.foreigners >= 0 ? '+' : ''}{row.foreigners.toLocaleString()}
                            </td>
                            <td className={cn('py-2 text-right tabular-nums', row.institutions >= 0 ? 'text-green-500' : 'text-red-500')}>
                              {row.institutions >= 0 ? '+' : ''}{row.institutions.toLocaleString()}
                            </td>
                            <td className={cn('py-2 text-right tabular-nums', row.individuals >= 0 ? 'text-green-500' : 'text-red-500')}>
                              {row.individuals >= 0 ? '+' : ''}{row.individuals.toLocaleString()}
                            </td>
                            <td className={cn('py-2 text-right tabular-nums font-medium', row.net_buy >= 0 ? 'text-green-500' : 'text-red-500')}>
                              {row.net_buy >= 0 ? '+' : ''}{row.net_buy.toLocaleString()}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ) : (
                <p className="text-center text-muted-foreground py-8">수급 데이터가 없습니다</p>
              )}
              </CardContent></Card>
            </TabsContent>

            {/* Sector Performance & Rotation */}
            <TabsContent value="sectors" className="mt-0">
              <Card><CardContent className="pt-4 sm:pt-6">
              {(sectorsLoading || rotationLoading) ? (
                <div className="space-y-3">
                  {Array.from({ length: 6 }).map((_, i) => (
                    <Skeleton key={i} className="h-10 w-full" />
                  ))}
                </div>
              ) : (
                <div className="space-y-6">
                  {/* Sector Performance */}
                  {sectorsData?.sectors && sectorsData.sectors.length > 0 && (
                    <div>
                      <div className="flex items-center justify-between mb-3">
                        <h3 className="text-sm font-medium">업종별 수익률</h3>
                        <PeriodSelector
                          value={sectorTimeframe}
                          options={[
                            { value: '1d' as const, label: '1일' },
                            { value: '1w' as const, label: '1주' },
                            { value: '1m' as const, label: '1달' },
                          ]}
                          onChange={setSectorTimeframe}
                        />
                      </div>
                      <div className="space-y-2">
                        {sectorsData.sectors.map((sector, idx: number) => {
                          const perf = sectorTimeframe === '1w'
                            ? sector.performance_1w
                            : sectorTimeframe === '1m'
                              ? sector.performance_1m
                              : sector.performance_1d
                          return (
                            <button key={idx} className="flex items-center justify-between py-1.5 border-b last:border-0 gap-2 w-full text-left hover:bg-muted/50 rounded-sm px-1 -mx-1 transition-colors"
                              onClick={() => { setActiveTab('gainers'); setSearchQuery(sector.name); }}
                              title={`${sector.name} 종목 보기`}
                            >
                              <span className="text-xs sm:text-sm font-medium min-w-0 truncate">{sector.name}</span>
                              <div className="flex items-center gap-2 sm:gap-3 shrink-0">
                                <div className="w-20 sm:w-32 bg-muted rounded-full h-2">
                                  <div
                                    className={cn('h-2 rounded-full', perf >= 0 ? 'bg-green-500' : 'bg-red-500')}
                                    style={{ width: `${Math.min(Math.abs(perf) * 5, 100)}%` }}
                                  />
                                </div>
                                <span className={cn(
                                  'text-xs sm:text-sm tabular-nums font-medium w-14 sm:w-16 text-right',
                                  perf >= 0 ? 'text-green-500' : 'text-red-500'
                                )}>
                                  {perf >= 0 ? '+' : ''}{Number(perf).toFixed(2)}%
                                </span>
                              </div>
                            </button>
                          )
                        })}
                      </div>
                    </div>
                  )}

                  {/* Sector Rotation */}
                  {rotationData?.rotations && rotationData.rotations.length > 0 && (
                    <div>
                      <h3 className="text-sm font-medium mb-3">업종 순환 분석</h3>
                      <div className="overflow-x-auto">
                        <table className="w-full text-xs sm:text-sm">
                          <thead>
                            <tr className="border-b text-muted-foreground">
                              <th className="text-left py-2 font-medium">업종</th>
                              <th className="text-right py-2 font-medium">모멘텀</th>
                              <th className="text-right py-2 font-medium">상대강도</th>
                              <th className="text-center py-2 font-medium">국면</th>
                            </tr>
                          </thead>
                          <tbody>
                            {rotationData.rotations.map((rot: { sector: string; momentum: number; relative_strength: number; phase: string }, idx: number) => (
                              <tr key={idx} className="border-b last:border-0">
                                <td className="py-2 font-medium">{rot.sector}</td>
                                <td className={cn('py-2 text-right tabular-nums', rot.momentum >= 0 ? 'text-green-500' : 'text-red-500')}>
                                  {rot.momentum >= 0 ? '+' : ''}{Number(rot.momentum ?? 0).toFixed(2)}
                                </td>
                                <td className={cn('py-2 text-right tabular-nums', rot.relative_strength >= 0 ? 'text-green-500' : 'text-red-500')}>
                                  {Number(rot.relative_strength ?? 0).toFixed(2)}
                                </td>
                                <td className="py-2 text-center">
                                  <Badge variant={
                                    rot.phase === 'leading' ? 'default' :
                                    rot.phase === 'weakening' ? 'secondary' :
                                    rot.phase === 'lagging' ? 'destructive' : 'outline'
                                  } className="text-xs">
                                    {rot.phase === 'leading' ? '선도' :
                                     rot.phase === 'weakening' ? '약화' :
                                     rot.phase === 'lagging' ? '후행' :
                                     rot.phase === 'improving' ? '개선' : rot.phase}
                                  </Badge>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}

                  {!sectorsData?.sectors?.length && !rotationData?.rotations?.length && (
                    <p className="text-center text-muted-foreground py-8">업종 데이터가 없습니다</p>
                  )}
                </div>
              )}
              </CardContent></Card>
            </TabsContent>

            {/* Economic Calendar */}
            <TabsContent value="calendar" className="mt-0">
              <Card><CardContent className="pt-4 sm:pt-6">
              <div className="flex items-center justify-between mb-3">
                <span className="text-sm text-muted-foreground">경제 캘린더</span>
                <PeriodSelector
                  value={calendarRange}
                  options={[
                    { value: 7, label: '1주' },
                    { value: 30, label: '1달' },
                    { value: 90, label: '3달' },
                  ]}
                  onChange={setCalendarRange}
                />
              </div>
              {calendarLoading ? (
                <div className="space-y-3">
                  {Array.from({ length: 5 }).map((_, i) => (
                    <Skeleton key={i} className="h-12 w-full" />
                  ))}
                </div>
              ) : calendarData?.events?.length ? (
                <div className="space-y-2">
                  {calendarData.events.map((evt, idx) => (
                    <div key={idx} className="flex items-start justify-between border-b last:border-0 py-2.5 gap-3">
                      <div className="flex-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-xs text-muted-foreground">{evt.date} {evt.time}</span>
                          <Badge
                            variant={evt.impact === 'critical' ? 'destructive' : evt.impact === 'high' ? 'default' : 'secondary'}
                            className="text-[10px] px-1.5 py-0"
                          >
                            {evt.impact === 'critical' ? '🔴 중요' : evt.impact === 'high' ? '🟠 높음' : '🟡 보통'}
                          </Badge>
                          <Badge variant="outline" className="text-[10px] px-1.5 py-0">
                            {evt.country}
                          </Badge>
                        </div>
                        <p className="text-sm font-medium mt-1 truncate">{evt.event}</p>
                      </div>
                      <div className="flex gap-3 text-right shrink-0">
                        <div>
                          <p className="text-[10px] text-muted-foreground">예상</p>
                          <p className="text-xs tabular-nums">{evt.forecast || '-'}</p>
                        </div>
                        <div>
                          <p className="text-[10px] text-muted-foreground">이전</p>
                          <p className="text-xs tabular-nums">{evt.previous || '-'}</p>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-center text-muted-foreground py-8">예정된 경제 일정이 없습니다</p>
              )}
              </CardContent></Card>
            </TabsContent>

        {/* Macro Tab — Yield Curve + Historical Spread */}
        <TabsContent value="macro" className="mt-0">
          {(yieldCurveError && spreadError) ? (
            <Card><CardContent className="pt-4 sm:pt-6">
              <div className="flex flex-col items-center gap-2 py-8">
                <AlertCircle className="h-6 w-6 text-destructive" />
                <p className="text-sm text-muted-foreground">매크로 데이터를 불러오지 못했습니다</p>
              </div>
            </CardContent></Card>
          ) : (
          <div className="space-y-4">
            {/* Yield Curve */}
            <Card><CardContent className="pt-4 sm:pt-6">
              <h3 className="text-sm font-medium mb-3 flex items-center gap-2">
                <LineChart className="h-4 w-4" />
                미국 국채 수익률 곡선
                {yieldCurveData?.isInverted && (
                  <Badge variant="destructive" className="text-[10px]">⚠️ 역전</Badge>
                )}
              </h3>
              {yieldCurveLoading ? (
                <div className="space-y-2">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-8 w-full" />)}</div>
              ) : yieldCurveData?.curve?.length ? (
                <div>
                  {/* Visual curve bar chart */}
                  <div className="flex items-end gap-1 h-32 mb-3 px-1">
                    {yieldCurveData.curve.map((pt) => {
                      const rate = Number(pt.yieldRate ?? 0);
                      const maxY = Math.max(...yieldCurveData.curve.map(p => Number(p.yieldRate ?? 0)), 0.1);
                      const h = Math.max((rate / maxY) * 100, 4);
                      return (
                        <div key={pt.maturity} className="flex-1 flex flex-col items-center gap-1">
                          <span className="text-[9px] tabular-nums text-muted-foreground">{Number(rate).toFixed(2)}%</span>
                          <div className={cn('w-full rounded-t', pt.changeFromPrevDay && pt.changeFromPrevDay < 0 ? 'bg-red-400' : 'bg-blue-400')} style={{ height: `${h}%` }} />
                          <span className="text-[9px] text-muted-foreground">{pt.maturity}</span>
                        </div>
                      );
                    })}
                  </div>
                  {/* 10Y-2Y Spread */}
                  {yieldCurveData.spread_10y_2y != null && !isNaN(Number(yieldCurveData.spread_10y_2y)) && (
                    <div className="flex items-center justify-between text-xs border-t pt-2">
                      <span className="text-muted-foreground">10Y - 2Y 스프레드</span>
                      <span className={cn('font-medium tabular-nums', Number(yieldCurveData.spread_10y_2y) < 0 ? 'text-red-500' : 'text-green-500')}>
                        {Number(yieldCurveData.spread_10y_2y) >= 0 ? '+' : ''}{Number(yieldCurveData.spread_10y_2y).toFixed(2)}%
                        {Number(yieldCurveData.spread_10y_2y) < 0 && ' (역전 — 경기침체 시그널)'}
                      </span>
                    </div>
                  )}
                </div>
              ) : (
                <p className="text-center text-muted-foreground py-6 text-sm">수익률 곡선 데이터가 없습니다</p>
              )}
            </CardContent></Card>

            {/* Historical Spread */}
            <Card><CardContent className="pt-4 sm:pt-6">
              <h3 className="text-sm font-medium mb-3">10Y-2Y 스프레드 추이 (30일)</h3>
              {spreadLoading ? (
                <div className="space-y-2">{Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-8 w-full" />)}</div>
              ) : spreadData?.length ? (
                <div className="overflow-x-auto">
                  <div className="flex items-end gap-px h-24 min-w-[300px]">
                    {spreadData.map((d) => {
                      const sp = Number(d.spread ?? 0);
                      const maxSpread = Math.max(...spreadData.map(s => Math.abs(Number(s.spread ?? 0))), 0.01);
                      const h = Math.max((Math.abs(sp) / maxSpread) * 100, 2);
                      return (
                        <div key={d.date} className="flex-1 flex flex-col items-center justify-end h-full group relative">
                          <div className="absolute -top-5 left-1/2 -translate-x-1/2 hidden group-hover:block bg-popover border rounded px-1.5 py-0.5 text-[9px] whitespace-nowrap shadow-sm z-10">
                            {d.date}: {sp >= 0 ? '+' : ''}{Number(sp).toFixed(3)}%
                          </div>
                          <div className={cn('w-full rounded-t min-h-[2px]', sp < 0 ? 'bg-red-400' : 'bg-green-400')} style={{ height: `${h}%` }} />
                        </div>
                      );
                    })}
                  </div>
                  <div className="flex justify-between text-[9px] text-muted-foreground mt-1">
                    <span>{spreadData[0]?.date}</span>
                    <span>{spreadData[spreadData.length - 1]?.date}</span>
                  </div>
                </div>
              ) : (
                <p className="text-center text-muted-foreground py-6 text-sm">스프레드 데이터가 없습니다</p>
              )}
            </CardContent></Card>
          </div>
          )}
        </TabsContent>

        {/* KIS Rankings Tab */}
        <TabsContent value="kis-ranking" className="mt-0">
          <Card><CardContent className="pt-4 sm:pt-6">
            <div className="flex flex-wrap gap-1 mb-4">
              {([
                ['fluctuation', '등락'],
                ['volume', '거래량'],
                ['highlow', '신고저'],
                ['interest', '관심'],
                ['investor', '투자자'],
                ['program', '프로그램'],
                ['bulk', '대량'],
                ['capture', '상하한'],
                ['overtime-fluct', '시간외등락'],
                ['overtime-vol', '시간외거래량'],
              ] as const).map(([key, label]) => (
                <Button
                  key={key}
                  variant={kisRankSub === key ? 'default' : 'outline'}
                  size="sm"
                  className="text-xs h-7"
                  onClick={() => setKisRankSub(key)}
                >
                  {label}
                </Button>
              ))}
            </div>

            {/* Fluctuation Detail */}
            {kisRankSub === 'fluctuation' && (
              kisFluctLoading ? <RankingSkeleton /> : kisFluctuation?.length ? (
                <RankingTable
                  data={kisFluctuation}
                  columns={[
                    { key: 'hts_kor_isnm', label: '종목명' },
                    { key: 'stck_prpr', label: '현재가', align: 'right', format: 'number' },
                    { key: 'prdy_ctrt', label: '등락률', align: 'right', format: 'pct' },
                    { key: 'acml_vol', label: '거래량', align: 'right', format: 'number' },
                  ]}
                  onRowClick={(row) => router.push(`/terminal?symbol=${row.stck_shrn_iscd || row.mksc_shrn_iscd || ''}`)}
                />
              ) : <EmptyRanking />
            )}

            {/* Volume Surge */}
            {kisRankSub === 'volume' && (
              kisVolSurgeLoading ? <RankingSkeleton /> : kisVolumeSurge?.length ? (
                <RankingTable
                  data={kisVolumeSurge}
                  columns={[
                    { key: 'hts_kor_isnm', label: '종목명' },
                    { key: 'stck_prpr', label: '현재가', align: 'right', format: 'number' },
                    { key: 'prdy_ctrt', label: '등락률', align: 'right', format: 'pct' },
                    { key: 'vol_inrt', label: '거래급증률', align: 'right', format: 'pct' },
                  ]}
                  onRowClick={(row) => router.push(`/terminal?symbol=${row.stck_shrn_iscd || row.mksc_shrn_iscd || ''}`)}
                />
              ) : <EmptyRanking />
            )}

            {/* New High/Low */}
            {kisRankSub === 'highlow' && (
              kisHighlowLoading ? <RankingSkeleton /> : kisHighlow?.length ? (
                <RankingTable
                  data={kisHighlow}
                  columns={[
                    { key: 'hts_kor_isnm', label: '종목명' },
                    { key: 'stck_prpr', label: '현재가', align: 'right', format: 'number' },
                    { key: 'prdy_ctrt', label: '등락률', align: 'right', format: 'pct' },
                    { key: 'stck_hgpr', label: '고가', align: 'right', format: 'number' },
                    { key: 'stck_lwpr', label: '저가', align: 'right', format: 'number' },
                  ]}
                  onRowClick={(row) => router.push(`/terminal?symbol=${row.stck_shrn_iscd || row.mksc_shrn_iscd || ''}`)}
                />
              ) : <EmptyRanking />
            )}

            {/* Top Interest */}
            {kisRankSub === 'interest' && (
              kisInterestLoading ? <RankingSkeleton /> : kisTopInterest?.length ? (
                <RankingTable
                  data={kisTopInterest}
                  columns={[
                    { key: 'hts_kor_isnm', label: '종목명' },
                    { key: 'stck_prpr', label: '현재가', align: 'right', format: 'number' },
                    { key: 'prdy_ctrt', label: '등락률', align: 'right', format: 'pct' },
                    { key: 'acml_vol', label: '거래량', align: 'right', format: 'number' },
                  ]}
                  onRowClick={(row) => router.push(`/terminal?symbol=${row.stck_shrn_iscd || row.mksc_shrn_iscd || ''}`)}
                />
              ) : <EmptyRanking />
            )}

            {/* Investor Daily */}
            {kisRankSub === 'investor' && (
              kisInvDailyLoading ? <RankingSkeleton /> : kisInvestorDaily?.length ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b text-muted-foreground">
                        <th className="py-2 text-left font-medium">일자</th>
                        <th className="py-2 text-right font-medium">개인</th>
                        <th className="py-2 text-right font-medium">외국인</th>
                        <th className="py-2 text-right font-medium">기관</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {kisInvestorDaily.slice(0, 20).map((row: Record<string, string>, i: number) => (
                        <tr key={i} className="hover:bg-muted/40">
                          <td className="py-1.5">{row.bsop_date || row.stck_bsop_date || '-'}</td>
                          <td className={cn('py-1.5 text-right tabular-nums', Number(row.prsn_ntby_qty || 0) > 0 ? 'text-red-500' : 'text-blue-500')}>
                            {Number(row.prsn_ntby_qty || 0).toLocaleString()}
                          </td>
                          <td className={cn('py-1.5 text-right tabular-nums', Number(row.frgn_ntby_qty || 0) > 0 ? 'text-red-500' : 'text-blue-500')}>
                            {Number(row.frgn_ntby_qty || 0).toLocaleString()}
                          </td>
                          <td className={cn('py-1.5 text-right tabular-nums', Number(row.orgn_ntby_qty || 0) > 0 ? 'text-red-500' : 'text-blue-500')}>
                            {Number(row.orgn_ntby_qty || 0).toLocaleString()}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <EmptyRanking />
            )}

            {/* Program Trade */}
            {kisRankSub === 'program' && (
              kisProgramLoading ? <RankingSkeleton /> : kisProgramToday?.length ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b text-muted-foreground">
                        <th className="py-2 text-left font-medium">종목명</th>
                        <th className="py-2 text-right font-medium">프로그램 매수</th>
                        <th className="py-2 text-right font-medium">프로그램 매도</th>
                        <th className="py-2 text-right font-medium">순매수</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {kisProgramToday.slice(0, 20).map((row: Record<string, string>, i: number) => {
                        const netBuy = Number(row.pgtr_ntby_qty || 0)
                        return (
                          <tr key={i} className="hover:bg-muted/40">
                            <td className="py-1.5">{row.hts_kor_isnm || '-'}</td>
                            <td className="py-1.5 text-right tabular-nums">{Number(row.pgtr_buy_qty || 0).toLocaleString()}</td>
                            <td className="py-1.5 text-right tabular-nums">{Number(row.pgtr_sll_qty || 0).toLocaleString()}</td>
                            <td className={cn('py-1.5 text-right tabular-nums', netBuy > 0 ? 'text-red-500' : 'text-blue-500')}>
                              {netBuy.toLocaleString()}
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              ) : <EmptyRanking />
            )}

            {/* Bulk Transaction */}
            {kisRankSub === 'bulk' && (
              kisBulkLoading ? <RankingSkeleton /> : kisBulkTrans?.length ? (
                <RankingTable
                  data={kisBulkTrans}
                  columns={[
                    { key: 'hts_kor_isnm', label: '종목명' },
                    { key: 'stck_prpr', label: '현재가', align: 'right', format: 'number' },
                    { key: 'prdy_ctrt', label: '등락률', align: 'right', format: 'pct' },
                    { key: 'acml_vol', label: '거래량', align: 'right', format: 'number' },
                  ]}
                  onRowClick={(row) => router.push(`/terminal?symbol=${row.stck_shrn_iscd || row.mksc_shrn_iscd || ''}`)}
                />
              ) : <EmptyRanking />
            )}

            {/* Capture Up/Low */}
            {kisRankSub === 'capture' && (
              kisCaptureLoading ? <RankingSkeleton /> : kisCaptureUplow?.length ? (
                <RankingTable
                  data={kisCaptureUplow}
                  columns={[
                    { key: 'hts_kor_isnm', label: '종목명' },
                    { key: 'stck_prpr', label: '현재가', align: 'right', format: 'number' },
                    { key: 'prdy_ctrt', label: '등락률', align: 'right', format: 'pct' },
                    { key: 'acml_vol', label: '거래량', align: 'right', format: 'number' },
                  ]}
                  onRowClick={(row) => router.push(`/terminal?symbol=${row.stck_shrn_iscd || row.mksc_shrn_iscd || ''}`)}
                />
              ) : <EmptyRanking />
            )}

            {/* Overtime Fluctuation */}
            {kisRankSub === 'overtime-fluct' && (
              kisOvertimeFluctLoading ? <RankingSkeleton /> : kisOvertimeFluct?.length ? (
                <RankingTable
                  data={kisOvertimeFluct}
                  columns={[
                    { key: 'hts_kor_isnm', label: '종목명' },
                    { key: 'stck_prpr', label: '현재가', align: 'right', format: 'number' },
                    { key: 'prdy_ctrt', label: '등락률', align: 'right', format: 'pct' },
                    { key: 'acml_vol', label: '거래량', align: 'right', format: 'number' },
                  ]}
                  onRowClick={(row) => router.push(`/terminal?symbol=${row.stck_shrn_iscd || row.mksc_shrn_iscd || ''}`)}
                />
              ) : <EmptyRanking />
            )}

            {/* Overtime Volume */}
            {kisRankSub === 'overtime-vol' && (
              kisOvertimeVolLoading ? <RankingSkeleton /> : kisOvertimeVol?.length ? (
                <RankingTable
                  data={kisOvertimeVol}
                  columns={[
                    { key: 'hts_kor_isnm', label: '종목명' },
                    { key: 'stck_prpr', label: '현재가', align: 'right', format: 'number' },
                    { key: 'prdy_ctrt', label: '등락률', align: 'right', format: 'pct' },
                    { key: 'acml_vol', label: '거래량', align: 'right', format: 'number' },
                  ]}
                  onRowClick={(row) => router.push(`/terminal?symbol=${row.stck_shrn_iscd || row.mksc_shrn_iscd || ''}`)}
                />
              ) : <EmptyRanking />
            )}
          </CardContent></Card>
        </TabsContent>

        <TabsContent value="etf-elw" className="mt-0">
          <Card><CardContent className="pt-4 sm:pt-6">
            <EtfElwPanel />
          </CardContent></Card>
        </TabsContent>

        <TabsContent value="short-credit" className="mt-0">
          <Card><CardContent className="pt-4 sm:pt-6">
            <ShortSellCreditPanel />
          </CardContent></Card>
        </TabsContent>

        <TabsContent value="condition-search" className="mt-0">
          <Card><CardContent className="pt-4 sm:pt-6">
            <LsConditionSearchPanel />
          </CardContent></Card>
        </TabsContent>

        <TabsContent value="ws-types" className="mt-0">
          <Card><CardContent className="pt-4 sm:pt-6">
            <WsTypesPanel />
          </CardContent></Card>
        </TabsContent>
      </Tabs>
    </div>
    {/* Hot Stocks Sidebar (desktop only) */}
    <aside className="hidden lg:block w-64 shrink-0 sticky top-4 self-start">
      <HotStocksPanel compact onSelect={(sym) => { setSelectedSymbol(sym); router.push(`/terminal?symbol=${sym}`) }} />
    </aside>
    </div>
  )
}

// =====================================
// KIS Ranking Helper Components
// =====================================

type RankingColumn = {
  key: string
  label: string
  align?: 'left' | 'right'
  format?: 'number' | 'pct'
}

function RankingTable({ data, columns, onRowClick }: {
  data: Record<string, string>[]
  columns: RankingColumn[]
  onRowClick?: (row: Record<string, string>) => void
}) {
  const formatVal = (val: string | undefined, fmt?: 'number' | 'pct') => {
    if (!val) return '-'
    const n = Number(val)
    if (isNaN(n)) return val
    if (fmt === 'pct') return `${n >= 0 ? '+' : ''}${Number(n).toFixed(2)}%`
    if (fmt === 'number') return n.toLocaleString()
    return val
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-xs">
        <thead>
          <tr className="border-b text-muted-foreground">
            <th className="py-2 text-left font-medium w-8">#</th>
            {columns.map((col) => (
              <th key={col.key} className={cn('py-2 font-medium', col.align === 'right' ? 'text-right' : 'text-left')}>
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y">
          {data.slice(0, 30).map((row, i) => (
            <tr
              key={i}
              className={cn('hover:bg-muted/40', onRowClick && 'cursor-pointer')}
              onClick={() => onRowClick?.(row)}
            >
              <td className="py-1.5 text-muted-foreground">{i + 1}</td>
              {columns.map((col) => {
                const val = formatVal(row[col.key], col.format)
                const isNeg = col.format === 'pct' && Number(row[col.key] || 0) < 0
                const isPos = col.format === 'pct' && Number(row[col.key] || 0) > 0
                return (
                  <td
                    key={col.key}
                    className={cn(
                      'py-1.5 tabular-nums',
                      col.align === 'right' ? 'text-right' : 'text-left',
                      isPos && 'text-red-500',
                      isNeg && 'text-blue-500',
                    )}
                  >
                    {val}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function RankingSkeleton() {
  return (
    <div className="space-y-2">
      {Array.from({ length: 10 }).map((_, i) => (
        <Skeleton key={i} className="h-8 w-full" />
      ))}
    </div>
  )
}

function EmptyRanking() {
  return <p className="text-center text-muted-foreground py-8 text-sm">데이터가 없습니다</p>
}
