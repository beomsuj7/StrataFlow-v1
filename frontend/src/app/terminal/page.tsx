'use client'

import { useState, useCallback, useMemo, useRef, useEffect, Suspense } from 'react'
import dynamic from 'next/dynamic'
import { RequireScope } from '@/components/auth/RequireScope'
import { OrderEntryForm } from '@/components/trading/OrderEntryForm'
import { PositionsTable } from '@/components/trading/PositionsTable'
import { OrderBookWidget } from '@/components/trading/OrderBookWidget'
import { TradingModeToggle } from '@/components/trading/TradingModeToggle'
import { OneClickTradingPanel } from '@/components/trading/OneClickTradingPanel'
import { StockSymbolCombobox } from '@/components/trading/StockSymbolCombobox'
import { QuickOrderBar } from '@/components/trading/QuickOrderBar'
import { HotStocksPanel } from '@/components/trading/HotStocksPanel'
import { CardSkeleton, TableSkeleton, Skeleton } from '@/components/ui/skeletons'
import { ErrorBoundary } from '@/components/errors/ErrorBoundary'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { ResizablePanelGroup, ResizablePanel, ResizableHandle } from '@/components/ui/resizable'
import { AlertDialog, AlertDialogContent, AlertDialogHeader, AlertDialogTitle, AlertDialogDescription, AlertDialogFooter, AlertDialogCancel, AlertDialogAction } from '@/components/ui/alert-dialog'
import {
  usePositions,
  useStockHistory,
  useStockNames,
  useOpenOrders,
  useOrderHistory,
  useCancelOrder,
  queryKeys,
  useWatchlist,
  useTradeMarkers,
  useWatchlistGroups,
  useCreateWatchlistGroup,
  useDeleteWatchlistGroup,
  useAddToWatchlistGroup,
  useRemoveFromWatchlistGroup,
  useAddToWatchlist,
  useLatestNews,
  useMarketStatus,
  useVolatility,
  useOrderBook,
  useUnifiedPositions,
  useMarketOverview,
  useMarketGainers,
  useMarketLosers,
  useMarketActive,
  useMultiTimeframe,
  useModifyOrder,
  usePlaceOrder,
} from '@/lib/hooks/use-queries'
import {
  useKisInvestor,
  useKisMember,
  useKisProgramByStock,
  useKisDailyCreditBalance,
  useKisQuote,
  useKisVolumePower,
  useKisConclusionTime,
  useKisQuoteBalance,
  useKisOvertimePrice,
  useKisAsking,
  useKisDaily,
  useKisTimeChart,
  useKisDailyChart,
  useKisQuoteV2,
  useKisInterestGroups,
  useKisInterestStocks,
  useKisOrderCash,
  useKisOrderCancel,
  useKisTradeByAmount,
} from '@/lib/hooks/use-kis-queries'
import { useTradingStore } from '@/stores/trading-store'
import { useRealtimeStore } from '@/stores/realtime-store'
import { useUIStore } from '@/stores/ui-store'
import { useOrderWebSocket, useStockPriceStream } from '@/lib/hooks/useWebSocket'
import { useSocket } from '@/lib/socket'
import { usePredictionBatchScores } from '@/lib/hooks/use-prediction-queries'
import { useCrawlerRecommendations } from '@/lib/hooks/use-intelligence-queries'
import { useQueryClient } from '@tanstack/react-query'
import { FundamentalsPanel } from '@/components/trading/FundamentalsPanel'
import type { CandleResponse, StockSummary, MarketOverview, OrderResponse, NewsArticleResponse, OrderCreateRequest } from '@/types/api-types'
import { OrderSide, OrderType } from '@/types/api-types'
import { cn, formatRelativeTime, formatStockLabel } from '@/lib/utils'
import { calculateAllIndicators } from '@/lib/indicators'
import type { CandlestickData, HistogramData, Time } from 'lightweight-charts'
import {
  TrendingUp, TrendingDown, Zap, Star, Newspaper, Target,
  BarChart3, Globe, Globe2, Users,
  Maximize2, Minimize2, Activity, Settings2, Layers, Landmark,
  FileText,
  Loader2,
  Pencil,
  ArrowUpRight, ArrowDownRight,
  AlertCircle, ChevronDown,
  RotateCcw, ExternalLink,
  LineChart as LineChartIcon,
  Brain, DollarSign,
} from 'lucide-react'
import toast from 'react-hot-toast'

// Lazy-load heavy chart component
const SmartChart = dynamic(
  () => import('@/components/charts/candlestick-chart').then(m => ({ default: m.SmartChart })),
  { ssr: false, loading: () => <div className="flex items-center justify-center h-full bg-muted/20 animate-pulse rounded-lg"><BarChart3 className="h-8 w-8 text-muted-foreground" /></div> }
)

// Lazy-load trading panels
const OverseasTradingPanel = dynamic(() => import('@/components/trading/OverseasTradingPanel'), {
  loading: () => <div className="flex items-center justify-center h-32"><Loader2 className="h-5 w-5 animate-spin" /></div>,
})
const DerivativesTradingPanel = dynamic(() => import('@/components/trading/DerivativesTradingPanel'), {
  loading: () => <div className="flex items-center justify-center h-32"><Loader2 className="h-5 w-5 animate-spin" /></div>,
})
const BondsTradingPanel = dynamic(() => import('@/components/trading/BondsTradingPanel'), {
  loading: () => <div className="flex items-center justify-center h-32"><Loader2 className="h-5 w-5 animate-spin" /></div>,
})
const LsDataPanel = dynamic(() => import('@/components/trading/LsDataPanel'), {
  loading: () => <div className="flex items-center justify-center h-32"><Loader2 className="h-5 w-5 animate-spin" /></div>,
})
const LsTerminalEnhanced = dynamic(() => import('@/components/trading/LsTerminalEnhanced'), {
  loading: () => <div className="flex items-center justify-center h-32"><Loader2 className="h-5 w-5 animate-spin" /></div>,
})

// Korean labels
const SIDE_LABELS: Record<string, string> = { BUY: '매수', SELL: '매도' }
function sideLabel(side?: string): string { return SIDE_LABELS[side ?? ''] ?? '' }
const STATUS_LABELS: Record<string, string> = {
  PENDING: '대기', PARTIALLY_FILLED: '부분체결', FILLED: '체결',
  CANCELLED: '취소', REJECTED: '거부', EXPIRED: '만료',
}

/* WebSocket order event handler — extracted to reduce component complexity */
function handleOrderEvent(
  event: any,
  queryClient: any,
  addOrder: any,
  updateOrder: any,
  addNotification: any,
  stockNames?: Record<string, string>,
) {
  queryClient.invalidateQueries({ queryKey: queryKeys.openOrders() })
  queryClient.invalidateQueries({ queryKey: queryKeys.positions() })

  // Sync to trading store for local state
  if (event.type === 'order_created') {
    addOrder({
      id: event.order_id,
      symbol: event.symbol,
      side: event.side,
      status: event.status || 'PENDING',
      quantity: event.quantity ?? 0,
      filledQuantity: event.filled_quantity ?? 0,
      price: event.average_fill_price ?? 0,
      timestamp: event.timestamp,
    } as any)
  } else if (event.type === 'order_filled' || event.type === 'order_cancelled' || event.type === 'order_rejected' || event.type === 'order_partial_fill' || event.type === 'order_update') {
    updateOrder(event.order_id, {
      status: event.status || event.type.replace('order_', '').toUpperCase(),
      filledQuantity: event.filled_quantity,
    } as any)
  }

  // Persist to notification store for topbar Bell history
  const side = SIDE_LABELS[event.side ?? ''] || event.side || ''
  const label = formatStockLabel(stockNames?.[event.symbol], event.symbol)
  switch (event.type) {
    case 'order_created':
      addNotification({ type: 'info', title: '주문 접수', message: `${side} ${label}` })
      break
    case 'order_filled':
      addNotification({ type: 'success', title: '주문 체결', message: `${side} ${label} -- ${event.filled_quantity}주 @ W${Math.round(event.average_fill_price ?? 0).toLocaleString()}` })
      break
    case 'order_rejected':
      addNotification({ type: 'error', title: '주문 거부', message: `${label} -- ${event.rejection_reason || '알 수 없음'}` })
      break
    case 'order_cancelled':
      addNotification({ type: 'warning', title: '주문 취소', message: `${side} ${label}` })
      break
    case 'trade_executed':
      addNotification({ type: 'success', title: '체결 완료', message: `${side} ${label}` })
      break
  }
}

// Sentiment badge colors
function sentimentBadge(score: number | undefined) {
  if (!score) return null
  if (score > 0.6) return <Badge variant="default" className="bg-green-500 text-[10px]">긍정 {Number(score * 100).toFixed(0)}%</Badge>
  if (score < 0.4) return <Badge variant="destructive" className="text-[10px]">부정 {Number((1 - score) * 100).toFixed(0)}%</Badge>
  return <Badge variant="secondary" className="text-[10px]">중립</Badge>
}

export default function TerminalPage() {
  return (
    <RequireScope scope="trade">
      <ErrorBoundary name="터미널">
        <Suspense fallback={<TerminalSkeleton />}>
          <TerminalContent />
        </Suspense>
      </ErrorBoundary>
    </RequireScope>
  )
}

function TerminalSkeleton() {
  return (
    <div className="grid grid-cols-1 md:grid-cols-12 md:grid-rows-[1fr_auto] gap-1 h-[calc(100dvh-3.5rem)] sm:h-[calc(100dvh-4rem)] p-1">
      <div className="md:col-span-8 md:row-span-1 h-[50vh] md:h-full"><CardSkeleton className="h-full" /></div>
      <div className="md:col-span-4 md:row-span-2"><CardSkeleton className="h-full" /></div>
      <div className="md:col-span-8"><TableSkeleton /></div>
    </div>
  )
}

// Volume display helper
function formatVolume(vol: number | undefined): string {
  if (!vol) return '--'
  if (vol >= 1_000_000) return `${Number(vol / 1_000_000).toFixed(1)}M`
  if (vol >= 1_000) return `${Number(vol / 1_000).toFixed(0)}K`
  return vol.toLocaleString()
}

// Market phase label helper
function getMarketPhaseLabel(phase: string): string {
  switch (phase) {
    case 'OPEN': return '장중'
    case 'PRE_MARKET': return '장전'
    case 'CLOSED': return '장마감'
    default: return phase
  }
}

// Market phase badge color helper
function getMarketPhaseColor(phase: string): string {
  if (phase === '장중' || phase === 'OPEN') return 'border-green-500 text-green-600'
  if (phase === '장전' || phase === 'PRE_MARKET') return 'border-yellow-500 text-yellow-600'
  return 'border-muted-foreground text-muted-foreground'
}

// Volatility badge color helper
function getVolatilityColor(interp: string, value: number): string {
  if (interp === 'HIGH' || value > 40) return 'border-red-500 text-red-600'
  if (interp === 'LOW' || value < 15) return 'border-blue-500 text-blue-600'
  return 'border-yellow-500 text-yellow-600'
}

function getVolumePowerColor(volTnrt: string): string {
  const v = Number(volTnrt)
  if (v > 120) return 'border-red-500 text-red-600'
  if (v < 80) return 'border-blue-500 text-blue-600'
  return 'border-yellow-500 text-yellow-600'
}

// Available indicators for the toolbar
const INDICATOR_OPTIONS = [
  { id: 'sma20', label: 'SMA 20', color: '#3b82f6' },
  { id: 'sma50', label: 'SMA 50', color: '#eab308' },
  { id: 'sma200', label: 'SMA 200', color: '#ef4444' },
  { id: 'ema12', label: 'EMA 12', color: '#06b6d4' },
  { id: 'ema26', label: 'EMA 26', color: '#8b5cf6' },
  { id: 'bollingerBands', label: 'BB', color: '#a855f7' },
  { id: 'rsi', label: 'RSI', color: '#f59e0b' },
  { id: 'macd', label: 'MACD', color: '#10b981' },
  { id: 'vwap', label: 'VWAP', color: '#ec4899' },
  { id: 'atr', label: 'ATR', color: '#6366f1' },
  { id: 'stochastic', label: 'Stoch', color: '#14b8a6' },
  { id: 'sar', label: 'SAR', color: '#06b6d4' },
] as const

type MarketSubTab = 'gainers' | 'losers' | 'active' | 'amount'
type KisInvestorSubTab = 'investor' | 'member' | 'program' | 'credit'

function TerminalContent() {
  const queryClient = useQueryClient()
  const selectedSymbol = useTradingStore((s) => s.selectedSymbol)
  const setSelectedSymbol = useTradingStore((s) => s.setSelectedSymbol)
  const [bottomTab, setBottomTab] = useState<string>('positions-orders')
  const [rightTab, setRightTab] = useState<string>('order')
  const [chartMaximized, setChartMaximized] = useState(false)
  const [chartTimeframe, setChartTimeframe] = useState<string>('D')
  const [enabledIndicators, setEnabledIndicators] = useState<Set<string>>(new Set(['sma20', 'sma50']))
  const [showIndicatorBar, setShowIndicatorBar] = useState(true)
  const [showOneClick, setShowOneClick] = useState(false)
  const mobilePositionsRef = useRef<HTMLDivElement>(null)
  const [isMobile, setIsMobile] = useState(false)
  const [layoutMounted, setLayoutMounted] = useState(false)

  useEffect(() => {
    const mq = globalThis.matchMedia('(max-width: 767px)')
    setIsMobile(mq.matches)
    setLayoutMounted(true)
    const handler = (e: MediaQueryListEvent) => setIsMobile(e.matches)
    mq.addEventListener('change', handler)
    return () => mq.removeEventListener('change', handler)
  }, [])

  // Bottom tab list refs
  const bottomTabListRef = useRef<HTMLDivElement>(null)
  const mobileBottomTabListRef = useRef<HTMLDivElement>(null)

  // Data hooks
  const { data: dbPositions = [], isLoading: posLoading, isError: posError, refetch: refetchPositions } = usePositions()
  const { summary: unifiedSummary } = useUnifiedPositions()

  // KIS-priority positions: KIS is the source of truth when available.
  // DB positions are only used for the position ID (needed for close operations).
  const positions = useMemo(() => {
    const kisPositions = unifiedSummary.positions
    if (kisPositions.length > 0) {
      // KIS data available — show KIS positions only
      const dbIdMap = new Map(dbPositions.filter(p => p.status === 'OPEN').map(p => [p.symbol, p.id]))
      return kisPositions.map(kp => ({
        id: dbIdMap.get(kp.symbol) ?? 0,
        symbol: kp.symbol,
        name: kp.symbolName,
        quantity: kp.quantity,
        average_price: kp.avgPrice,
        current_price: kp.currentPrice,
        unrealized_pnl: kp.profitLoss,
        unrealized_pnl_pct: kp.profitLossPercent,
        side: 'LONG' as const,
        status: 'OPEN' as const,
      } as any))
    }
    // Fallback: no KIS data — show DB positions
    return dbPositions.filter(p => p.status === 'OPEN')
  }, [dbPositions, unifiedSummary.positions])

  const { data: historyData, isError: chartError } = useStockHistory(selectedSymbol, chartTimeframe)
  const { data: openOrders = [], isError: ordersError } = useOpenOrders()
  const { data: orderHistory = [], isError: historyError } = useOrderHistory()
  const orderSymbols = useMemo(() => {
    const syms = new Set<string>()
    openOrders.forEach((o) => o.symbol && syms.add(o.symbol))
    orderHistory.forEach((o) => o.symbol && syms.add(o.symbol))
    return Array.from(syms)
  }, [openOrders, orderHistory])
  const { data: orderStockNames } = useStockNames(orderSymbols)
  const selectedSymbolArr = useMemo(() => selectedSymbol ? [selectedSymbol] : [], [selectedSymbol])
  const { data: selectedStockNames } = useStockNames(selectedSymbolArr)
  const selectedStockName = selectedStockNames?.[selectedSymbol] || ''
  const { prices: selectedRealtimePrices } = useStockPriceStream(selectedSymbolArr)
  const realtimePrice = selectedRealtimePrices[selectedSymbol] ?? useRealtimeStore.getState().prices[selectedSymbol]
  const wsConnected = useRealtimeStore((s) => s.connected)
  const cancelOrder = useCancelOrder()

  // Subscribe selected symbol via global SocketProvider for real-time orderbook/price
  const { subscribe: socketSubscribe, unsubscribe: socketUnsubscribe } = useSocket()
  useEffect(() => {
    if (!selectedSymbol) return
    socketSubscribe(selectedSymbol)
    return () => { socketUnsubscribe(selectedSymbol) }
  }, [selectedSymbol, socketSubscribe, socketUnsubscribe])

  // Market status (open/closed/pre-market/etc.)
  const { data: marketStatus } = useMarketStatus({
    refetchInterval: 60_000,
  })

  // Volatility for selected symbol
  const { data: volatility } = useVolatility(selectedSymbol, {
    staleTime: 120_000,
  })

  // Orderbook — prefer real-time WebSocket data, fall back to REST polling
  const { data: orderBookRest, isLoading: obLoading, dataUpdatedAt: obUpdatedAt } = useOrderBook(selectedSymbol, {
    refetchInterval: 10_000, // slower polling as fallback only
    refetchIntervalInBackground: false,
  })
  const realtimeOrderBook = useRealtimeStore((s) => selectedSymbol ? s.orderBooks[selectedSymbol] : undefined)
  const orderBook = realtimeOrderBook || orderBookRest

  // News (latest) -- centralized hook
  const { data: newsData } = useLatestNews(1, 24, 20, {
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
  })

  // Watchlist
  const { data: watchlistData } = useWatchlist()
  const addToWatchlist = useAddToWatchlist({
    onSuccess: () => toast.success('관심종목에 추가되었습니다'),
    onError: () => toast.error('관심종목 추가 실패'),
  })

  // --- Market Overview data (for integrated market tab) ---
  const [marketSubTab, setMarketSubTab] = useState<MarketSubTab>('gainers')
  const { data: marketOverview } = useMarketOverview({
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
    enabled: bottomTab === 'market',
  })
  const { data: marketGainers } = useMarketGainers(20, '1d', {
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
    enabled: bottomTab === 'market' && marketSubTab === 'gainers',
  })
  const { data: marketLosers } = useMarketLosers(20, '1d', {
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
    enabled: bottomTab === 'market' && marketSubTab === 'losers',
  })
  const { data: marketActive } = useMarketActive(20, '1d', {
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
    enabled: bottomTab === 'market' && marketSubTab === 'active',
  })
  const { data: kisTradeByAmountRaw } = useKisTradeByAmount({
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
    enabled: bottomTab === 'market' && marketSubTab === 'amount',
  })
  // Transform KIS trade-by-amount records to StockSummary format
  const marketByAmount: StockSummary[] | undefined = useMemo(() => {
    if (!kisTradeByAmountRaw) return undefined
    const raw = (kisTradeByAmountRaw as Record<string, string>[]) ?? []
    return raw.slice(0, 20).map((r) => ({
      symbol: r.mksc_shrn_iscd ?? r.stck_shrn_iscd ?? r.symbol ?? '',
      name: r.hts_kor_isnm ?? r.name ?? '',
      price: Number(r.stck_prpr ?? r.price ?? 0),
      change: Number(r.prdy_vrss ?? r.change ?? 0),
      changePercent: Number(r.prdy_ctrt ?? r.rate ?? 0),
      volume: Number(r.acml_vol ?? r.volume ?? 0),
      market: r.bstp_cls_code === '2' ? 'KOSDAQ' : 'KOSPI',
    }))
  }, [kisTradeByAmountRaw])

  // --- AI 추천 종목 30 (for AI tab) ---
  const { data: aiRecommendations, isLoading: aiRecsLoading } = useCrawlerRecommendations(30, {
    staleTime: 300_000,
    enabled: bottomTab === 'ai-picks',
  })
  const aiRecSymbols = useMemo(() => (aiRecommendations ?? []).map((r: { symbol: string }) => r.symbol), [aiRecommendations])
  const { data: aiBatchScores } = usePredictionBatchScores(aiRecSymbols, 30, {
    enabled: bottomTab === 'ai-picks' && aiRecSymbols.length > 0,
    staleTime: 300_000,
  })
  const { data: aiStockNames } = useStockNames(aiRecSymbols)

  // KIS Investor / Member / Program data for current symbol
  type KisRec = Record<string, string>
  type KisArr = KisRec[]
  const { data: kisInvestorData, isLoading: kisInvLoading } = useKisInvestor(selectedSymbol, {
    enabled: bottomTab === 'kis-investor' && !!selectedSymbol,
  }) as { data: KisArr | undefined; isLoading: boolean }
  const { data: kisMemberData, isLoading: kisMemberLoading } = useKisMember(selectedSymbol, {
    enabled: bottomTab === 'kis-investor' && !!selectedSymbol,
  }) as { data: KisArr | undefined; isLoading: boolean }
  const { data: kisProgramData, isLoading: kisProgramLoading } = useKisProgramByStock(selectedSymbol, {
    enabled: bottomTab === 'kis-investor' && !!selectedSymbol,
  }) as { data: KisArr | undefined; isLoading: boolean }
  const { data: kisCreditData, isLoading: kisCreditLoading } = useKisDailyCreditBalance(selectedSymbol, {
    enabled: bottomTab === 'kis-investor' && !!selectedSymbol,
  }) as { data: KisArr | undefined; isLoading: boolean }
  // KIS 추가 데이터 (시세/호가/체결강도)
  const { data: kisQuoteData } = useKisQuote(selectedSymbol, {
    enabled: !!selectedSymbol,
    staleTime: 10_000,
    refetchInterval: 15_000,
  }) as { data: KisRec | undefined }
  const { data: kisVolumePower } = useKisVolumePower(selectedSymbol, {
    enabled: bottomTab === 'fundamentals' && !!selectedSymbol,
    staleTime: 15_000,
  }) as { data: KisRec | undefined }
  const { data: kisConclusionTime } = useKisConclusionTime(selectedSymbol, {
    enabled: bottomTab === 'fundamentals' && !!selectedSymbol,
    staleTime: 15_000,
  }) as { data: KisArr | undefined }
  const { data: kisQuoteBalance } = useKisQuoteBalance(selectedSymbol, {
    enabled: bottomTab === 'fundamentals' && !!selectedSymbol,
    staleTime: 15_000,
  }) as { data: KisRec | undefined }
  const { data: kisOvertimePrice } = useKisOvertimePrice(selectedSymbol, {
    enabled: (bottomTab === 'overtime' || bottomTab === 'kis-investor') && !!selectedSymbol,
    staleTime: 30_000,
  }) as { data: KisRec | undefined }
  // KIS 호가/일봉/분봉/차트/V2
  const { data: kisAskingData } = useKisAsking(selectedSymbol, {
    enabled: bottomTab === 'fundamentals' && !!selectedSymbol,
    staleTime: 5_000,
  }) as { data: KisRec | undefined }
  const { data: kisDailyData } = useKisDaily(selectedSymbol, {
    enabled: bottomTab === 'fundamentals' && !!selectedSymbol,
    staleTime: 30_000,
  }) as { data: KisArr | undefined }
  const { data: kisTimeChartData } = useKisTimeChart(selectedSymbol, {
    enabled: bottomTab === 'fundamentals' && !!selectedSymbol,
    staleTime: 10_000,
  }) as { data: KisArr | undefined }
  const { data: kisDailyChartData } = useKisDailyChart(selectedSymbol, {
    enabled: bottomTab === 'fundamentals' && !!selectedSymbol,
    staleTime: 60_000,
  }) as { data: KisArr | undefined }
  const { data: kisQuoteV2 } = useKisQuoteV2(selectedSymbol, {
    enabled: !!selectedSymbol,
    staleTime: 10_000,
  }) as { data: KisRec | undefined }
  // KIS 관심종목
  const { data: kisInterestGroups } = useKisInterestGroups({
    staleTime: 60_000,
  }) as { data: KisArr | undefined }
  const [kisGroupId, setKisGroupId] = useState('')
  const { data: kisInterestStocks } = useKisInterestStocks(kisGroupId, {
    enabled: !!kisGroupId,
    staleTime: 30_000,
  }) as { data: KisArr | undefined }
  // KIS 주문 mutations
  const kisOrderCash = useKisOrderCash()
  const kisOrderCancel = useKisOrderCancel()
  const [kisInvSub, setKisInvSub] = useState<KisInvestorSubTab>('investor')

  const marketStockSymbols = useMemo(() => {
    let stocks: StockSummary[] | undefined
    if (marketSubTab === 'gainers') stocks = marketGainers
    else if (marketSubTab === 'losers') stocks = marketLosers
    else if (marketSubTab === 'amount') stocks = marketByAmount
    else stocks = marketActive
    return (stocks ?? []).slice(0, 20).map(s => s.symbol)
  }, [marketSubTab, marketGainers, marketLosers, marketActive, marketByAmount])
  const { prices: marketRealtimePrices } = useStockPriceStream(
    bottomTab === 'market' ? marketStockSymbols : []
  )

  // WebSocket order events
  const addNotification = useUIStore((s) => s.addNotification)
  const addOrder = useTradingStore((s) => s.addOrder)
  const updateOrder = useTradingStore((s) => s.updateOrder)
  useOrderWebSocket({
    onOrderEvent: (event) => handleOrderEvent(event, queryClient, addOrder, updateOrder, addNotification, orderStockNames),
  })


  // Chart data preparation
  const candles = historyData || []
  const chartData: CandlestickData[] = useMemo(
    () => candles.map((c: CandleResponse) => ({
      time: (new Date(c.timestamp).getTime() / 1000) as any,
      open: c.open, high: c.high, low: c.low, close: c.close,
    })),
    [candles]
  )
  const volumeData: HistogramData[] = useMemo(
    () => candles.map((c: CandleResponse) => ({
      time: (new Date(c.timestamp).getTime() / 1000) as any,
      value: c.volume,
      color: c.close >= c.open ? 'rgba(34,197,94,0.3)' : 'rgba(239,68,68,0.3)',
    })),
    [candles]
  )

  // Compute indicators from chart data
  const indicators = useMemo(() => {
    if (!chartData.length) return undefined
    const all = calculateAllIndicators(chartData, volumeData)
    return { enabled: enabledIndicators, ...all }
  }, [chartData, volumeData, enabledIndicators])

  // Trade markers (bot buy/sell signals) for chart overlay
  const { data: tradeMarkerData } = useTradeMarkers(selectedSymbol)
  const tradeMarkers = useMemo(() =>
    (tradeMarkerData ?? []).map(m => ({ ...m, time: m.time as Time })),
    [tradeMarkerData],
  )

  // Total unrealized P&L for mobile floating bar
  const totalUnrealizedPnL = useMemo(
    () => unifiedSummary.totalPL,
    [unifiedSummary],
  )

  // Positions with ±3% move — alert-worthy
  const alertPositionCount = useMemo(
    () => unifiedSummary.positions.filter(p => Math.abs(p.profitLossPercent ?? 0) >= 3).length,
    [unifiedSummary],
  )

  const toggleIndicator = useCallback((id: string) => {
    setEnabledIndicators(prev => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }, [])

  const scrollToPositions = useCallback(() => {
    setBottomTab('positions-orders')
    mobilePositionsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [])

  // Current price display
  const lastCandle = candles.at(-1)
  const currentPrice = realtimePrice?.price || lastCandle?.close || 0
  const priceChange = realtimePrice?.change ?? (lastCandle?.close ?? 0) - (lastCandle?.open ?? 0)
  const priceChangePercent = realtimePrice?.changePercent ?? (currentPrice > 0 ? (priceChange / (currentPrice - priceChange)) * 100 : 0)
  const isUp = priceChange >= 0

  const handleCancelOrder = useCallback((orderId: string) => {
    cancelOrder.mutate(
      { order_id: orderId },
      {
        onSuccess: () => toast.success('주문이 취소되었습니다'),
        onError: () => toast.error('주문 취소 실패'),
      }
    )
  }, [cancelOrder])

  const modifyOrder = useModifyOrder({
    onSuccess: () => toast.success('주문이 수정되었습니다'),
    onError: () => toast.error('주문 수정 실패'),
  })

  const handleModifyOrder = useCallback((orderId: string, data: { price?: number; quantity?: number }) => {
    modifyOrder.mutate({ orderId, data })
  }, [modifyOrder])

  // #4: Pre-fill order form for limit close from position
  const handleLimitClose = useCallback((symbol: string, side: 'BUY' | 'SELL', quantity: number) => {
    setSelectedSymbol(symbol)
    useTradingStore.getState().setOrderSide(side)
    useTradingStore.getState().setQuantity(quantity)
    useTradingStore.getState().setOrderType('LIMIT')
    setRightTab('order')
    toast.success(`${formatStockLabel(orderStockNames?.[symbol], symbol)} 지정가 청산 설정`, { duration: 1500 })
  }, [setSelectedSymbol])

  // Reorder from history
  const handleReorder = useCallback((o: OrderResponse) => {
    setSelectedSymbol(o.symbol)
    useTradingStore.getState().setOrderSide(o.side as 'BUY' | 'SELL')
    if (o.price) useTradingStore.getState().setPrice(o.price)
    useTradingStore.getState().setOrderType((o.order_type || 'LIMIT') as any)
    setRightTab('order')
    toast.success('재주문 설정 완료', { duration: 1500 })
  }, [setSelectedSymbol])

  // OrderBook price click → set limit order
  const handlePriceClick = useCallback((price: number, suggestedSide?: string) => {
    useTradingStore.getState().setPrice(price)
    useTradingStore.getState().setOrderType('LIMIT')
    if (suggestedSide) useTradingStore.getState().setOrderSide(suggestedSide as any)
    toast.success(`지정가 ${Math.round(price).toLocaleString('ko-KR')}원 ${sideLabel(suggestedSide)} 설정`, { duration: 1500 })
  }, [])

  const handlePriceClickMobile = useCallback((price: number, suggestedSide?: string) => {
    handlePriceClick(price, suggestedSide)
    setRightTab('order')
  }, [handlePriceClick])

  // Close all positions with market orders
  const placeOrder = usePlaceOrder()
  const handleCloseAllPositions = useCallback(() => {
    if (!positions.length) return
    if (!confirm(`보유 포지션 ${positions.length}개를 모두 시장가로 청산하시겠습니까?`)) return
    positions.forEach((pos) => {
      placeOrder.mutate({
        symbol: pos.symbol,
        side: OrderSide.SELL,
        order_type: OrderType.MARKET,
        quantity: pos.quantity,
      } as OrderCreateRequest)
    })
    toast.success(`${positions.length}개 포지션 시장가 청산 주문 제출`)
  }, [positions, placeOrder])

  if (chartMaximized) {
    return (
      <div className="h-[calc(100dvh-3.5rem)] sm:h-[calc(100dvh-4rem)] p-1 relative">
        <Button
          size="icon"
          variant="ghost"
          className="absolute top-3 right-3 z-50"
          onClick={() => setChartMaximized(false)}
        >
          <Minimize2 className="h-4 w-4" />
        </Button>
        <Card className="h-full">
          <CardContent className="p-0 h-full">
            <SmartChart
              symbol={selectedSymbol}
              stockName={selectedStockName}
              data={chartData}
              volumeData={volumeData}
              interval={chartTimeframe}
              indicators={indicators}
              onIndicatorToggle={toggleIndicator}
              realtimeTick={realtimePrice ? { price: realtimePrice.price, volume: realtimePrice.volume } : undefined}
              tradeMarkers={tradeMarkers}
            />
          </CardContent>
        </Card>
      </div>
    )
  }

  return (
    <div className="flex flex-col h-[calc(100dvh-3.5rem)] sm:h-[calc(100dvh-4rem)] overflow-hidden" data-testid="terminal-page">
      <TerminalTopBar
        selectedSymbol={selectedSymbol}
        setSelectedSymbol={setSelectedSymbol}
        selectedStockName={selectedStockName}
        currentPrice={currentPrice}
        priceChange={priceChange}
        priceChangePercent={priceChangePercent}
        isUp={isUp}
        lastCandle={lastCandle}
        wsConnected={wsConnected}
        marketStatus={marketStatus}
        volatility={volatility}
        kisQuoteData={kisQuoteData}
        positions={positions}
        totalUnrealizedPnL={totalUnrealizedPnL}
        showOneClick={showOneClick}
        setShowOneClick={setShowOneClick}
        showIndicatorBar={showIndicatorBar}
        setShowIndicatorBar={setShowIndicatorBar}
        setChartMaximized={setChartMaximized}
        scrollToPositions={scrollToPositions}
        chartTimeframe={chartTimeframe}
        setChartTimeframe={setChartTimeframe}
        enabledIndicators={enabledIndicators}
        toggleIndicator={toggleIndicator}
        chartDataLength={chartData.length}
      />

      {/* =========== MAIN GRID LAYOUT (Desktop) / STACKED LAYOUT (Mobile) =========== */}
      <DataErrorBanner
        posError={posError}
        chartError={chartError}
        ordersError={ordersError}
        historyError={historyError}
        onRetry={() => {
          refetchPositions()
          queryClient.invalidateQueries({ queryKey: queryKeys.openOrders() })
          queryClient.invalidateQueries({ queryKey: queryKeys.orderHistory() })
        }}
      />
      {/* Desktop: 2-column ResizablePanel — Left: Chart+Tabs / Right: Orderbook+OrderForm */}
      {(!layoutMounted || !isMobile) && (
      <div className="hidden md:flex flex-1 min-h-0">
        <ResizablePanelGroup direction="horizontal">
          {/* LEFT PANEL: Chart + Bottom Tabs */}
          <ResizablePanel defaultSize={75} minSize={40}>
            <div className="flex flex-col h-full gap-1.5">
              {/* Chart area */}
              <div className="flex-[3] min-h-[280px] flex flex-col gap-1">
                <QuickOrderBar />
                <Card className="flex-1 min-h-0 overflow-hidden">
                  <CardContent className="p-0 h-full">
                    <SmartChart
                      symbol={selectedSymbol}
                      stockName={selectedStockName}
                      data={chartData}
                      volumeData={volumeData}
                      interval={chartTimeframe}
                      indicators={indicators}
                      onIndicatorToggle={toggleIndicator}
                      realtimeTick={realtimePrice ? { price: realtimePrice.price, volume: realtimePrice.volume } : undefined}
                      tradeMarkers={tradeMarkers}
                    />
                  </CardContent>
                </Card>
              </div>

              {/* Bottom tabs */}
              <Card className="flex-[2] min-h-0 flex flex-col relative">
          <Tabs value={bottomTab} onValueChange={setBottomTab} className="flex flex-col h-full">
            <div className="relative shrink-0">
              {/* Flat 12 tabs per spec §5.2 */}
            <TabsList ref={bottomTabListRef} className="w-full justify-start rounded-none border-b bg-transparent px-2 shrink-0 overflow-x-auto overflow-y-hidden scrollbar-thin h-9">
              <TabsTrigger value="positions-orders" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">
                포지션·주문
                {(positions.length > 0 || openOrders.length > 0) && (
                  <Badge variant="secondary" className="ml-1 text-[10px]">{positions.length + openOrders.length}</Badge>
                )}
                {alertPositionCount > 0 && (
                  <span className="ml-0.5 h-1.5 w-1.5 rounded-full bg-red-500 animate-pulse" />
                )}
              </TabsTrigger>
              <TabsTrigger value="market" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">
                <Globe className="h-3 w-3 mr-1" />시장
              </TabsTrigger>
              <TabsTrigger value="fundamentals" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">
                <FileText className="h-3 w-3 mr-1" />재무
              </TabsTrigger>
              <TabsTrigger value="kis-investor" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">
                <Users className="h-3 w-3 mr-1" />투자자
              </TabsTrigger>
              <TabsTrigger value="kis-data" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">
                <Star className="h-3 w-3 mr-1" />KIS데이터
              </TabsTrigger>
              <TabsTrigger value="orderbook-tab" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">
                <BarChart3 className="h-3 w-3 mr-1" />호가
              </TabsTrigger>
              <TabsTrigger value="overtime" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">
                <Activity className="h-3 w-3 mr-1" />시간외
              </TabsTrigger>
              <TabsTrigger value="overseas" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">
                <Globe2 className="h-3 w-3 mr-1" />해외
              </TabsTrigger>
              <TabsTrigger value="derivatives" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">
                <LineChartIcon className="h-3 w-3 mr-1" />파생
              </TabsTrigger>
              <TabsTrigger value="bonds" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">
                <Landmark className="h-3 w-3 mr-1" />채권
              </TabsTrigger>
              <TabsTrigger value="ls-terminal" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">
                <Zap className="h-3 w-3 mr-1" />LS터미널
              </TabsTrigger>
              <TabsTrigger value="ls-data" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">
                <Layers className="h-3 w-3 mr-1" />LS데이터
              </TabsTrigger>
              <TabsTrigger value="ai-picks" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">
                <Brain className="h-3 w-3 mr-1" />AI추천
              </TabsTrigger>
            </TabsList>
            </div>
              <TabsContent value="positions-orders" className="flex-1 overflow-hidden mt-0">
                <div className="flex flex-col h-full">
                  <DesktopPositionsContent
                    positions={positions}
                    openOrders={openOrders}
                    posLoading={posLoading}
                    alertPositionCount={alertPositionCount}
                    isPlaceOrderPending={placeOrder.isPending}
                    isCancelPending={cancelOrder.isPending}
                    onCloseAll={handleCloseAllPositions}
                    onCancel={handleCancelOrder}
                    onModify={handleModifyOrder}
                    onLimitClose={handleLimitClose}
                    onSymbolSelect={(sym) => setSelectedSymbol(sym)}
                    stockNames={orderStockNames}
                  />
                  <div className="border-t mt-2">
                    <OrderHistoryPanel orders={orderHistory} stockNames={orderStockNames} onReorder={handleReorder} />
                  </div>
                </div>
              </TabsContent>

              <TabsContent value="fundamentals" className="flex-1 overflow-auto mt-0 p-2">
                <FundamentalsPanel symbol={selectedSymbol} />
                <KisFundamentalsSupplementary
                  kisVolumePower={kisVolumePower}
                  kisConclusionTime={kisConclusionTime}
                  kisQuoteBalance={kisQuoteBalance}
                  kisAskingData={kisAskingData}
                  kisQuoteV2={kisQuoteV2}
                  kisDailyData={kisDailyData}
                  kisTimeChartData={kisTimeChartData}
                  kisDailyChartData={kisDailyChartData}
                />
              </TabsContent>

              <TabsContent value="market" className="flex-1 overflow-auto mt-0 p-2">
                <MarketOverviewPanel
                  overview={marketOverview}
                  gainers={marketGainers}
                  losers={marketLosers}
                  active={marketActive}
                  byAmount={marketByAmount}
                  subTab={marketSubTab}
                  onSubTabChange={setMarketSubTab}
                  realtimePrices={marketRealtimePrices}
                  onSelectSymbol={(sym) => setSelectedSymbol(sym)}
                  onAddToWatchlist={(sym) => addToWatchlist.mutate(sym)}
                />
              </TabsContent>

              <TabsContent value="kis-investor" className="flex-1 overflow-auto mt-0 p-2">
                <KisInvestorPanel
                  symbol={selectedSymbol}
                  subTab={kisInvSub}
                  onSubTabChange={setKisInvSub}
                  investorData={kisInvestorData as Record<string, string>[] | undefined}
                  memberData={kisMemberData as Record<string, string>[] | undefined}
                  programData={kisProgramData as Record<string, string>[] | undefined}
                  creditData={kisCreditData as Record<string, string>[] | undefined}
                  loading={kisInvLoading || kisMemberLoading || kisProgramLoading || kisCreditLoading}
                />
              </TabsContent>

              <TabsContent value="overseas" className="flex-1 overflow-auto mt-0 p-2">
                <OverseasTradingPanel />
              </TabsContent>

              <TabsContent value="derivatives" className="flex-1 overflow-auto mt-0 p-2">
                <DerivativesTradingPanel />
              </TabsContent>

              <TabsContent value="bonds" className="flex-1 overflow-auto mt-0 p-2">
                <BondsTradingPanel />
              </TabsContent>

              <TabsContent value="kis-data" className="flex-1 overflow-auto mt-0 p-2">
                <KisInterestPanel
                  groups={kisInterestGroups}
                  stocks={kisInterestStocks}
                  groupId={kisGroupId}
                  onGroupChange={setKisGroupId}
                  onSymbolSelect={(sym) => setSelectedSymbol(sym)}
                />
              </TabsContent>

              <TabsContent value="orderbook-tab" className="flex-1 overflow-auto mt-0 p-2">
                {obLoading ? (
                  <CardSkeleton className="h-full" />
                ) : (
                  <OrderBookWidget
                    bids={orderBook?.bids || []}
                    asks={orderBook?.asks || []}
                    lastPrice={currentPrice}
                    onPriceClick={handlePriceClick}
                  />
                )}
              </TabsContent>

              <TabsContent value="overtime" className="flex-1 overflow-auto mt-0 p-2">
                <KisOvertimePricePanel data={kisOvertimePrice} />
              </TabsContent>

              <TabsContent value="ls-terminal" className="flex-1 overflow-auto mt-0 p-2">
                <LsTerminalEnhanced symbol={selectedSymbol} />
              </TabsContent>

              <TabsContent value="ls-data" className="flex-1 overflow-auto mt-0 p-2">
                <LsDataPanel symbol={selectedSymbol} />
              </TabsContent>

              <TabsContent value="ai-picks" className="flex-1 overflow-auto mt-0 p-2">
                <AIPicksPanel
                  recommendations={aiRecommendations}
                  batchScores={aiBatchScores}
                  stockNames={aiStockNames}
                  isLoading={aiRecsLoading}
                  onSelectSymbol={(sym) => setSelectedSymbol(sym)}
                  onAddToWatchlist={(sym) => addToWatchlist.mutate(sym)}
                />
              </TabsContent>

          </Tabs>
              </Card>
            </div>
          </ResizablePanel>

          <ResizableHandle withHandle />

          {/* RIGHT PANEL: Order / Orderbook / Watchlist / News (spec §5.2) */}
          <ResizablePanel defaultSize={25} minSize={15}>
            <div className="flex flex-col h-full">
              <Card className="flex-1 flex flex-col min-h-0">
                <Tabs value={rightTab} onValueChange={setRightTab} className="flex flex-col h-full">
                  <TabsList className="w-full justify-start rounded-none border-b bg-transparent px-2 shrink-0 h-9">
                    <TabsTrigger value="order" className="text-xs rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">주문</TabsTrigger>
                    <TabsTrigger value="orderbook" className="text-xs rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">호가</TabsTrigger>
                    <TabsTrigger value="hot" className="text-xs rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent"><Target className="h-3 w-3 mr-1" />핫종목</TabsTrigger>
                    <TabsTrigger value="watchlist" className="text-xs rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent"><Star className="h-3 w-3 mr-1" />관심</TabsTrigger>
                    <TabsTrigger value="news" className="text-xs rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent"><Newspaper className="h-3 w-3 mr-1" />뉴스</TabsTrigger>
                  </TabsList>

                  <TabsContent value="order" className="flex-1 overflow-y-auto p-2 mt-0">
                    <OrderEntryForm />
                    {selectedSymbol && (
                      <KisDirectOrderPanel
                        symbol={selectedSymbol}
                        kisOrderCash={kisOrderCash}
                        kisOrderCancel={kisOrderCancel}
                      />
                    )}
                  </TabsContent>

                  <TabsContent value="hot" className="flex-1 overflow-y-auto mt-0 p-1">
                    <HotStocksPanel
                      onSelect={(sym) => setSelectedSymbol(sym)}
                      compact={false}
                    />
                  </TabsContent>

                  <TabsContent value="orderbook" className="flex-1 overflow-y-auto mt-0 relative">
                    {(realtimeOrderBook?.timestamp || obUpdatedAt > 0) && (
                      <div className="absolute top-1 right-1 z-10 text-[9px] text-muted-foreground/60 tabular-nums">
                        {realtimeOrderBook?.timestamp
                          ? new Date(realtimeOrderBook.timestamp).toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
                          : new Date(obUpdatedAt).toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                      </div>
                    )}
                    {obLoading ? (
                      <CardSkeleton className="h-full" />
                    ) : (
                      <OrderBookWidget
                        bids={orderBook?.bids || []}
                        asks={orderBook?.asks || []}
                        lastPrice={currentPrice}
                        onPriceClick={handlePriceClick}
                      />
                    )}
                  </TabsContent>

                  <TabsContent value="watchlist" className="flex-1 overflow-y-auto p-2 mt-0">
                    <WatchlistPanel data={watchlistData} onSelect={(sym) => setSelectedSymbol(sym)} />
                  </TabsContent>

                  <TabsContent value="news" className="flex-1 overflow-y-auto p-2 mt-0">
                    <NewsPanel articles={newsData?.articles || []} symbol={selectedSymbol} onSymbolSelect={(sym) => setSelectedSymbol(sym)} />
                  </TabsContent>
                </Tabs>
              </Card>
            </div>
          </ResizablePanel>
        </ResizablePanelGroup>
      </div>
      )}

      {/* Mobile: Stacked layout with sticky quick-order bar */}
      {(layoutMounted && isMobile) && (
      <div className="flex md:hidden flex-col flex-1 min-h-0 overflow-auto gap-1">
        {/* Sticky Quick Order Bar at top */}
        <div className="shrink-0 sticky top-0 z-10 shadow-sm">
          <QuickOrderBar />
        </div>

        {/* Chart */}
        <Card className="shrink-0" style={{ height: 'clamp(180px, 33vh, 300px)' }}>
          <CardContent className="p-0 h-full">
            <SmartChart
              symbol={selectedSymbol}
              stockName={selectedStockName}
              data={chartData}
              volumeData={volumeData}
              interval={chartTimeframe}
              indicators={indicators}
              onIndicatorToggle={toggleIndicator}
              realtimeTick={realtimePrice ? { price: realtimePrice.price, volume: realtimePrice.volume } : undefined}
              tradeMarkers={tradeMarkers}
            />
          </CardContent>
        </Card>

        {/* Orderbook + Order Form / Watchlist */}
        <Card className="shrink-0">
          <Tabs value={rightTab} onValueChange={setRightTab}>
            <TabsList className="w-full justify-start rounded-none border-b bg-transparent px-1.5 overflow-x-auto scrollbar-thin">
              <TabsTrigger value="order" className="text-xs shrink-0 px-2.5 py-1.5">주문</TabsTrigger>
              <TabsTrigger value="orderbook" className="text-xs shrink-0 px-2.5 py-1.5">호가</TabsTrigger>
              <TabsTrigger value="hot" className="text-xs shrink-0 px-2.5 py-1.5">핫종목</TabsTrigger>
              <TabsTrigger value="watchlist" className="text-xs shrink-0 px-2.5 py-1.5">관심</TabsTrigger>
              <TabsTrigger value="news" className="text-xs shrink-0 px-2.5 py-1.5">뉴스</TabsTrigger>
            </TabsList>
            <TabsContent value="order" className="p-2 max-h-[55vh] overflow-auto">
              <OrderEntryForm />
            </TabsContent>
            <TabsContent value="hot" className="p-1 max-h-[55vh] overflow-auto">
              <HotStocksPanel
                onSelect={(sym) => setSelectedSymbol(sym)}
                compact
              />
            </TabsContent>
            <TabsContent value="orderbook" className="max-h-[60vh] overflow-auto">
              {obLoading ? (
                <CardSkeleton className="h-40" />
              ) : (
                <OrderBookWidget
                  bids={orderBook?.bids || []}
                  asks={orderBook?.asks || []}
                  lastPrice={currentPrice}
                  onPriceClick={handlePriceClickMobile}
                />
              )}
            </TabsContent>
            <TabsContent value="watchlist" className="p-2 max-h-[60vh] overflow-auto">
              <WatchlistPanel data={watchlistData} onSelect={(sym) => setSelectedSymbol(sym)} />
            </TabsContent>
            <TabsContent value="news" className="p-2 max-h-[60vh] overflow-auto">
              <NewsPanel articles={newsData?.articles || []} symbol={selectedSymbol} onSymbolSelect={(sym) => setSelectedSymbol(sym)} />
            </TabsContent>
          </Tabs>
        </Card>

        {/* Positions / Orders / News tabs */}
        <Card ref={mobilePositionsRef} className="shrink-0">
          <Tabs value={bottomTab} onValueChange={setBottomTab}>
            <div className="relative shrink-0">
              {/* Flat 12 tabs per spec §5.2 (mobile) */}
            <TabsList ref={mobileBottomTabListRef} className="w-full justify-start rounded-none border-b bg-transparent px-2 overflow-x-auto scrollbar-thin h-9">
              <TabsTrigger value="positions-orders" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">
                포지션·주문
                {(positions.length > 0 || openOrders.length > 0) && (
                  <Badge variant="secondary" className="ml-1 text-[10px]">{positions.length + openOrders.length}</Badge>
                )}
              </TabsTrigger>
              <TabsTrigger value="market" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">시장</TabsTrigger>
              <TabsTrigger value="fundamentals" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">재무</TabsTrigger>
              <TabsTrigger value="kis-investor" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">투자자</TabsTrigger>
              <TabsTrigger value="kis-data" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">KIS데이터</TabsTrigger>
              <TabsTrigger value="orderbook-tab" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">호가</TabsTrigger>
              <TabsTrigger value="overtime" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">시간외</TabsTrigger>
              <TabsTrigger value="overseas" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">해외</TabsTrigger>
              <TabsTrigger value="derivatives" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">파생</TabsTrigger>
              <TabsTrigger value="bonds" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">채권</TabsTrigger>
              <TabsTrigger value="ls-terminal" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">LS터미널</TabsTrigger>
              <TabsTrigger value="ls-data" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">LS데이터</TabsTrigger>
              <TabsTrigger value="ai-picks" className="text-xs shrink-0 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none data-[state=active]:bg-transparent">AI추천</TabsTrigger>
            </TabsList>
            </div>
            <TabsContent value="positions-orders" className="max-h-[50vh] overflow-auto">
              <Tabs defaultValue="positions" className="w-full">
                <TabsList className="w-full justify-start h-7 rounded-none bg-transparent border-b px-2">
                  <TabsTrigger value="positions" className="text-xs h-6 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none">보유종목 ({positions.length})</TabsTrigger>
                  <TabsTrigger value="active-orders" className="text-xs h-6 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none">활성 주문/미체결 ({openOrders.length})</TabsTrigger>
                  <TabsTrigger value="order-history" className="text-xs h-6 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none">주문내역</TabsTrigger>
                </TabsList>
                <TabsContent value="positions">
              {(() => {
                if (posLoading) return <TableSkeleton />
                if (positions.length === 0) return <div className="flex items-center justify-center h-16 text-xs text-muted-foreground">포지션 없음</div>
                return <PositionsTable positions={positions} onClose={(posId) => handleCancelOrder(posId)} onSymbolSelect={(sym) => setSelectedSymbol(sym)} onLimitClose={handleLimitClose} />
              })()}
                </TabsContent>
                <TabsContent value="active-orders">
              <OpenOrdersPanel orders={openOrders} onCancel={handleCancelOrder} onModify={handleModifyOrder} stockNames={orderStockNames} isCancelling={cancelOrder.isPending} onSymbolSelect={(sym) => setSelectedSymbol(sym)} />
                </TabsContent>
                <TabsContent value="order-history">
                  <OrderHistoryPanel orders={orderHistory} stockNames={orderStockNames} onReorder={handleReorder} />
                </TabsContent>
              </Tabs>
            </TabsContent>
            <TabsContent value="market" className="max-h-[60vh] overflow-auto p-2">
              <MarketOverviewPanel
                overview={marketOverview}
                gainers={marketGainers}
                losers={marketLosers}
                active={marketActive}
                byAmount={marketByAmount}
                subTab={marketSubTab}
                onSubTabChange={setMarketSubTab}
                realtimePrices={marketRealtimePrices}
                onSelectSymbol={(sym) => setSelectedSymbol(sym)}
                onAddToWatchlist={(sym) => addToWatchlist.mutate(sym)}
              />
            </TabsContent>
            <TabsContent value="fundamentals" className="max-h-[60vh] overflow-auto p-2">
              <FundamentalsPanel symbol={selectedSymbol} />
              <KisFundamentalsSupplementary
                kisVolumePower={kisVolumePower}
                kisConclusionTime={kisConclusionTime}
                kisQuoteBalance={kisQuoteBalance}
                kisAskingData={kisAskingData}
                kisQuoteV2={kisQuoteV2}
                kisDailyData={kisDailyData}
                kisTimeChartData={kisTimeChartData}
                kisDailyChartData={kisDailyChartData}
              />
            </TabsContent>
            <TabsContent value="kis-investor" className="max-h-[60vh] overflow-auto p-2">
              <KisInvestorPanel
                symbol={selectedSymbol}
                subTab={kisInvSub}
                onSubTabChange={setKisInvSub}
                investorData={kisInvestorData as Record<string, string>[] | undefined}
                memberData={kisMemberData as Record<string, string>[] | undefined}
                programData={kisProgramData as Record<string, string>[] | undefined}
                creditData={kisCreditData as Record<string, string>[] | undefined}
                loading={kisInvLoading || kisMemberLoading || kisProgramLoading || kisCreditLoading}
              />
            </TabsContent>
            <TabsContent value="kis-data" className="max-h-[60vh] overflow-auto p-2">
              <KisInterestPanel
                groups={kisInterestGroups}
                stocks={kisInterestStocks}
                groupId={kisGroupId}
                onGroupChange={setKisGroupId}
                onSymbolSelect={(sym) => setSelectedSymbol(sym)}
              />
            </TabsContent>
            <TabsContent value="orderbook-tab" className="max-h-[60vh] overflow-auto p-2">
              {obLoading ? (
                <CardSkeleton className="h-40" />
              ) : (
                <OrderBookWidget
                  bids={orderBook?.bids || []}
                  asks={orderBook?.asks || []}
                  lastPrice={currentPrice}
                  onPriceClick={handlePriceClickMobile}
                />
              )}
            </TabsContent>
            <TabsContent value="overtime" className="max-h-[60vh] overflow-auto p-2">
              <KisOvertimePricePanel data={kisOvertimePrice} />
            </TabsContent>

            <TabsContent value="overseas" className="max-h-[60vh] overflow-auto p-2">
              <OverseasTradingPanel />
            </TabsContent>

            <TabsContent value="derivatives" className="max-h-[60vh] overflow-auto p-2">
              <DerivativesTradingPanel />
            </TabsContent>

            <TabsContent value="bonds" className="max-h-[60vh] overflow-auto p-2">
              <BondsTradingPanel />
            </TabsContent>

            <TabsContent value="ls-terminal" className="max-h-[60vh] overflow-auto p-2">
              <LsTerminalEnhanced symbol={selectedSymbol} />
            </TabsContent>

            <TabsContent value="ls-data" className="max-h-[60vh] overflow-auto p-2">
              <LsDataPanel symbol={selectedSymbol} />
            </TabsContent>

            <TabsContent value="ai-picks" className="max-h-[60vh] overflow-auto p-2">
              <AIPicksPanel
                recommendations={aiRecommendations}
                batchScores={aiBatchScores}
                stockNames={aiStockNames}
                isLoading={aiRecsLoading}
                onSelectSymbol={(sym) => setSelectedSymbol(sym)}
                onAddToWatchlist={(sym) => addToWatchlist.mutate(sym)}
              />
            </TabsContent>
          </Tabs>
        </Card>
      </div>
      )}

      {/* Mobile: Floating position summary bar */}
      {positions.length > 0 && (
        <button
          onClick={scrollToPositions}
          className="fixed left-2 right-2 z-20 md:hidden flex items-center justify-between rounded-lg border bg-card/95 backdrop-blur px-3 py-2 shadow-lg"
          style={{ bottom: 'calc(env(safe-area-inset-bottom, 0px) + 4rem)' }}
        >
          <div className="flex items-center gap-2 text-xs font-medium">
            <Layers className="h-3.5 w-3.5 text-muted-foreground" />
            <span>포지션 {positions.length}개</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className={cn('text-xs font-semibold tabular-nums', totalUnrealizedPnL >= 0 ? 'text-green-500' : 'text-red-500')}>
              {totalUnrealizedPnL >= 0 ? '+' : ''}{totalUnrealizedPnL.toLocaleString('ko-KR')}원
            </span>
            <ChevronDown className="h-3 w-3 text-muted-foreground" />
          </div>
        </button>
      )}

      {/* One-Click Trading Panel (floating) */}
      {showOneClick && selectedSymbol && (
        <OneClickTradingPanel symbol={selectedSymbol} />
      )}
    </div>
  )
}

/* ---- Terminal Top Bar ---- */
function TerminalTopBar({
  selectedSymbol, setSelectedSymbol, selectedStockName,
  currentPrice, priceChange, priceChangePercent, isUp, lastCandle,
  wsConnected, marketStatus, volatility, kisQuoteData,
  positions, totalUnrealizedPnL,
  showOneClick, setShowOneClick, showIndicatorBar, setShowIndicatorBar,
  setChartMaximized, scrollToPositions,
  chartTimeframe, setChartTimeframe, enabledIndicators, toggleIndicator,
  chartDataLength,
}: Readonly<{
  selectedSymbol: string; setSelectedSymbol: (s: string) => void; selectedStockName: string | undefined
  currentPrice: number; priceChange: number; priceChangePercent: number; isUp: boolean
  lastCandle: { high?: number; low?: number; volume?: number } | undefined
  wsConnected: boolean
  marketStatus: { current_phase: string; is_trading_day: boolean } | undefined
  volatility: { volatility_interpretation: string; annualized_volatility: number } | undefined
  kisQuoteData: Record<string, string> | undefined
  positions: unknown[]; totalUnrealizedPnL: number
  showOneClick: boolean; setShowOneClick: (fn: (v: boolean) => boolean) => void
  showIndicatorBar: boolean; setShowIndicatorBar: (fn: (v: boolean) => boolean) => void
  setChartMaximized: (v: boolean) => void; scrollToPositions: () => void
  chartTimeframe: string; setChartTimeframe: (v: string) => void
  enabledIndicators: Set<string>; toggleIndicator: (id: string) => void
  chartDataLength: number
}>) {
  return (
    <>
      <div className="flex flex-wrap items-center gap-1.5 sm:gap-2 md:gap-3 px-1.5 sm:px-3 py-1.5 bg-card border rounded-lg shrink-0 mb-1 shadow-sm">
        <StockSymbolCombobox
          value={selectedSymbol}
          onChange={(sym: string) => setSelectedSymbol(sym)}
        />
        {selectedStockName && (
          <span className="text-sm sm:text-base font-semibold truncate max-w-[120px] sm:max-w-[180px]">{formatStockLabel(selectedStockName, selectedSymbol)}</span>
        )}
        <div className="flex items-center gap-1 sm:gap-2 min-w-0">
          <span className="text-sm sm:text-lg md:text-xl font-bold tabular-nums">
            {currentPrice > 0 ? currentPrice.toLocaleString('ko-KR') : '--'}
          </span>
          <span className={cn('text-[10px] sm:text-xs md:text-sm font-medium', isUp ? 'text-green-500' : 'text-red-500')}>
            {isUp ? '+' : ''}{priceChange.toLocaleString('ko-KR', { maximumFractionDigits: 0 })}
            ({isUp ? '+' : ''}{Number(priceChangePercent).toFixed(2)}%)
          </span>
          {isUp ? <TrendingUp className="h-3.5 w-3.5 sm:h-4 sm:w-4 text-green-500" /> : <TrendingDown className="h-3.5 w-3.5 sm:h-4 sm:w-4 text-red-500" />}
        </div>
        {lastCandle && (
          <div className="flex items-center gap-2 text-[10px] text-muted-foreground hidden lg:flex">
            <span>고 <span className="text-red-500 font-medium tabular-nums">{lastCandle.high?.toLocaleString('ko-KR')}</span></span>
            <span>저 <span className="text-blue-500 font-medium tabular-nums">{lastCandle.low?.toLocaleString('ko-KR')}</span></span>
            <span>량 <span className="font-medium tabular-nums">{formatVolume(lastCandle.volume)}</span></span>
          </div>
        )}
        <div
          className={cn('h-2 w-2 rounded-full shrink-0', wsConnected ? 'bg-green-500' : 'bg-red-500 animate-pulse')}
          title={wsConnected ? '실시간 연결됨' : '실시간 연결 끊김'}
          data-testid="ws-status-indicator"
        />
        <TradingModeToggle />
        {marketStatus && (
          <Badge
            variant="outline"
            className={cn('text-[10px] shrink-0 hidden sm:inline-flex', getMarketPhaseColor(marketStatus.current_phase))}
          >
            {marketStatus.is_trading_day ? getMarketPhaseLabel(marketStatus.current_phase) : '휴장'}
          </Badge>
        )}
        {volatility && (
          <Badge
            variant="outline"
            className={cn('text-[10px] shrink-0 hidden sm:inline-flex', getVolatilityColor(volatility.volatility_interpretation, volatility.annualized_volatility))}
          >
            변동성 {Number(volatility.annualized_volatility).toFixed(1)}%
          </Badge>
        )}
        {kisQuoteData?.vol_tnrt && (
          <Badge
            variant="outline"
            className={cn('text-[10px] shrink-0 hidden sm:inline-flex', getVolumePowerColor(kisQuoteData.vol_tnrt))}
          >
            체결강도 {kisQuoteData.vol_tnrt}
          </Badge>
        )}
        {positions.length > 0 && (
          <button
            type="button"
            className="flex items-center gap-1.5 text-xs cursor-pointer border rounded-md px-2 py-0.5 hidden sm:flex hover:bg-accent transition-colors"
            onClick={scrollToPositions}
            title="포지션 영역으로 이동"
          >
            <span className="text-muted-foreground">포지션</span>
            <Badge variant="secondary" className="text-[10px]">{positions.length}</Badge>
            <span className={cn('font-bold tabular-nums', totalUnrealizedPnL >= 0 ? 'text-green-500' : 'text-red-500')}>
              {totalUnrealizedPnL >= 0 ? '+' : ''}{totalUnrealizedPnL.toLocaleString('ko-KR', { maximumFractionDigits: 0 })}원
            </span>
          </button>
        )}
        <div className="ml-auto flex items-center gap-0.5 sm:gap-1">
          <Button size="sm" variant={showOneClick ? 'default' : 'ghost'} className={cn('h-7 sm:h-8 w-7 sm:w-8 p-0 sm:px-2 sm:w-auto', showOneClick && 'bg-yellow-500 hover:bg-yellow-600 border-yellow-500')} onClick={() => setShowOneClick(v => !v)} title="원클릭 매매">
            <Zap className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
          </Button>
          <Button size="sm" variant={showIndicatorBar ? 'secondary' : 'ghost'} className="h-7 sm:h-8 w-7 sm:w-8 p-0 sm:px-2 sm:w-auto" onClick={() => setShowIndicatorBar(v => !v)} title="지표 도구모음">
            <Activity className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
          </Button>
          <Button size="sm" variant="ghost" className="h-7 sm:h-8 hidden sm:flex" onClick={() => setChartMaximized(true)}>
            <Maximize2 className="h-4 w-4 mr-1" /> 차트 확대
          </Button>
        </div>
      </div>
      {showIndicatorBar && (
        <div className="flex items-center gap-1 px-2 py-1 bg-muted/30 border rounded-md shrink-0 mb-1 overflow-x-auto">
          {[
            { value: '1m', label: '1분' }, { value: '5m', label: '5분' }, { value: '15m', label: '15분' },
            { value: '1h', label: '1시간' }, { value: 'D', label: '일' }, { value: 'W', label: '주' }, { value: 'M', label: '월' },
          ].map(tf => (
            <Button key={tf.value} size="sm" variant={chartTimeframe === tf.value ? 'default' : 'ghost'} className="h-6 text-[11px] px-2 shrink-0" onClick={() => setChartTimeframe(tf.value)}>
              {tf.label}
            </Button>
          ))}
          <div className="w-px h-4 bg-border mx-0.5 shrink-0" />
          <Settings2 className="h-3.5 w-3.5 text-muted-foreground shrink-0 mr-1" />
          {INDICATOR_OPTIONS.map(ind => {
            const dataLen = chartDataLength
            let needsData = 20
            if (ind.id === 'sma200') needsData = 200
            else if (['sma50', 'macd'].includes(ind.id)) needsData = 50
            const insufficient = dataLen < needsData
            return (
              <Button
                key={ind.id} size="sm"
                variant={enabledIndicators.has(ind.id) ? 'default' : 'outline'}
                className={cn('h-6 text-[11px] px-2', enabledIndicators.has(ind.id) && 'shadow-sm', insufficient && 'opacity-50')}
                style={enabledIndicators.has(ind.id) && !insufficient ? { backgroundColor: ind.color, borderColor: ind.color } : undefined}
                onClick={() => toggleIndicator(ind.id)}
                title={insufficient ? `데이터 ${needsData}개 이상 필요 (현재 ${dataLen}개)` : ind.label}
              >
                {ind.label}
              </Button>
            )
          })}
          <span className="text-[10px] text-muted-foreground ml-auto shrink-0">{enabledIndicators.size}개 활성 · {chartDataLength}봉</span>
        </div>
      )}
    </>
  )
}

/* ---- Desktop Positions/Orders Content ---- */
function DesktopPositionsContent({ positions, openOrders, posLoading, alertPositionCount, isPlaceOrderPending, isCancelPending, onCloseAll, onCancel, onModify, onLimitClose, onSymbolSelect, stockNames }: Readonly<{
  positions: any[]; openOrders: any[]; posLoading: boolean; alertPositionCount: number
  isPlaceOrderPending: boolean; isCancelPending: boolean
  onCloseAll: () => void; onCancel: (id: string) => void; onModify: (id: string, data: { price?: number; quantity?: number }) => void
  onLimitClose: (symbol: string, side: 'BUY' | 'SELL', quantity: number) => void; onSymbolSelect: (sym: string) => void; stockNames?: Record<string, string>
}>) {
  return (
    <Tabs defaultValue="positions" className="h-full flex flex-col">
      <TabsList className="w-full justify-start h-7 rounded-none bg-transparent border-b px-2 shrink-0">
        <TabsTrigger value="positions" className="text-xs h-6 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none">
          보유종목 ({positions.length})
        </TabsTrigger>
        <TabsTrigger value="active-orders" className="text-xs h-6 rounded-none data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:shadow-none">
          활성 주문/미체결 ({openOrders.length})
        </TabsTrigger>
      </TabsList>
      <TabsContent value="positions" className="flex-1 overflow-auto mt-0">
        {(() => {
          if (posLoading) return <TableSkeleton />
          if (positions.length === 0) return <div className="flex items-center justify-center h-20 text-xs text-muted-foreground">포지션 없음</div>
          return <PositionsTable positions={positions} onClose={onCancel} onCloseAll={onCloseAll} onSymbolSelect={onSymbolSelect} onLimitClose={onLimitClose} />
        })()}
      </TabsContent>
      <TabsContent value="active-orders" className="flex-1 overflow-auto mt-0">
        <OpenOrdersPanel orders={openOrders} onCancel={onCancel} onModify={onModify} stockNames={stockNames} isCancelling={isCancelPending} onSymbolSelect={onSymbolSelect} />
      </TabsContent>
    </Tabs>
  )
}

/* ---- Data Error Banner ---- */
function DataErrorBanner({ posError, chartError, ordersError, historyError, onRetry }: Readonly<{
  posError: unknown; chartError: unknown; ordersError: unknown; historyError: unknown; onRetry: () => void
}>) {
  if (!posError && !chartError && !ordersError && !historyError) return null
  return (
    <div className="flex items-center gap-2 px-2 py-1.5 rounded-md border border-destructive/50 bg-destructive/5 shrink-0 mb-1">
      <AlertCircle className="h-4 w-4 text-destructive shrink-0" />
      <span className="text-xs text-destructive flex-1">
        일부 데이터를 불러오지 못했습니다
        {posError ? ' (포지션)' : ''}{chartError ? ' (차트)' : ''}{ordersError ? ' (주문)' : ''}
      </span>
      <button className="text-xs text-primary hover:underline shrink-0" onClick={onRetry}>모두 재시도</button>
    </div>
  )
}

/* ---- KIS Direct Order Panel ---- */
function KisDirectOrderPanel({ symbol, kisOrderCash, kisOrderCancel }: Readonly<{
  symbol: string
  kisOrderCash: ReturnType<typeof useKisOrderCash>
  kisOrderCancel: ReturnType<typeof useKisOrderCancel>
}>) {
  return (
    <div className="mt-3 pt-3 border-t space-y-2">
      <p className="text-[11px] text-muted-foreground font-medium">KIS 직접주문</p>
      <div className="flex gap-2">
        <Button
          size="sm"
          variant="destructive"
          className="flex-1 text-xs h-7"
          disabled={kisOrderCash.isPending}
          onClick={() => {
            const price = useTradingStore.getState().price
            const qty = useTradingStore.getState().quantity
            if (!price || !qty) return toast.error('가격/수량을 입력하세요')
            kisOrderCash.mutate(
              { PDNO: symbol, ORD_DVSN: '00', ORD_QTY: String(qty), ORD_UNPR: String(price), SLL_BUY_DVSN_CD: '02' },
              { onSuccess: () => toast.success('KIS 매수 주문 전송'), onError: (e) => toast.error(`주문 실패: ${e.message}`) }
            )
          }}
        >
          KIS 매수
        </Button>
        <Button
          size="sm"
          variant="default"
          className="flex-1 text-xs h-7"
          disabled={kisOrderCash.isPending}
          onClick={() => {
            const price = useTradingStore.getState().price
            const qty = useTradingStore.getState().quantity
            if (!price || !qty) return toast.error('가격/수량을 입력하세요')
            kisOrderCash.mutate(
              { PDNO: symbol, ORD_DVSN: '00', ORD_QTY: String(qty), ORD_UNPR: String(price), SLL_BUY_DVSN_CD: '01' },
              { onSuccess: () => toast.success('KIS 매도 주문 전송'), onError: (e) => toast.error(`주문 실패: ${e.message}`) }
            )
          }}
        >
          KIS 매도
        </Button>
      </div>
      <Button
        size="sm"
        variant="outline"
        className="w-full text-xs h-7 mt-1"
        disabled={kisOrderCancel.isPending}
        onClick={() => {
          const ordNo = prompt('취소할 KIS 주문번호를 입력하세요')
          if (!ordNo) return
          kisOrderCancel.mutate(
            { ORGN_ODNO: ordNo, PDNO: symbol, ORD_DVSN: '00' },
            { onSuccess: () => toast.success('KIS 주문취소 전송'), onError: (e) => toast.error(`취소 실패: ${e.message}`) }
          )
        }}
      >
        KIS 주문취소
      </Button>
    </div>
  )
}

/* ---- KIS Overtime Price ---- */
function KisOvertimePricePanel({ data }: Readonly<{ data: KisRow | undefined }>) {
  if (!data) return null
  return (
    <div className="mt-2 p-2 rounded border text-xs">
      <div className="font-medium text-muted-foreground mb-1">시간외 시세</div>
      <div className="grid grid-cols-3 gap-2 text-center">
        {data.ovtm_untp_prpr && (
          <div>
            <div className="text-muted-foreground">시간외단가</div>
            <div className="font-mono font-semibold">{Math.round(Number(data.ovtm_untp_prpr)).toLocaleString()}</div>
          </div>
        )}
        {data.ovtm_untp_prdy_ctrt && (
          <div>
            <div className="text-muted-foreground">등락률</div>
            <div className={cn('font-mono font-semibold', Number(data.ovtm_untp_prdy_ctrt) >= 0 ? 'text-red-500' : 'text-blue-500')}>
              {Number(data.ovtm_untp_prdy_ctrt) > 0 ? '+' : ''}{Number(data.ovtm_untp_prdy_ctrt).toFixed(2)}%
            </div>
          </div>
        )}
        {data.ovtm_untp_vol && (
          <div>
            <div className="text-muted-foreground">시간외거래량</div>
            <div className="font-mono font-semibold">{Number(data.ovtm_untp_vol).toLocaleString()}</div>
          </div>
        )}
      </div>
    </div>
  )
}

/* ---- KIS Interest Groups ---- */
function KisInterestPanel({ groups, stocks, groupId, onGroupChange, onSymbolSelect }: Readonly<{
  groups: KisRow[] | undefined
  stocks: KisRow[] | undefined
  groupId: string
  onGroupChange: (id: string) => void
  onSymbolSelect: (sym: string) => void
}>) {
  return (
    <div className="space-y-2">
      <p className="text-xs font-medium text-muted-foreground">KIS 관심종목 그룹</p>
      {groups && Array.isArray(groups) && groups.length > 0 ? (
        <>
          <div className="flex flex-wrap gap-1">
            {groups.map((g, i) => {
              const gid = g.inter_grp_cd || g.group_id || String(i)
              return (
                <button
                  key={g.inter_grp_cd || g.group_id || `grp-${i}`}
                  onClick={() => onGroupChange(gid)}
                  className={cn(
                    'text-[11px] px-2 py-1 rounded-md transition-colors',
                    groupId === gid ? 'bg-primary text-primary-foreground' : 'hover:bg-accent text-muted-foreground'
                  )}
                >
                  {g.inter_grp_name || g.group_name || `그룹${i + 1}`}
                </button>
              )
            })}
          </div>
          {stocks && Array.isArray(stocks) && stocks.length > 0 ? (
            <div className="space-y-1">
              {stocks.map((s, i) => (
                <button
                  key={s.stck_shrn_iscd || s.pdno || `stk-${i}`}
                  onClick={() => {
                    const sym = s.stck_shrn_iscd || s.pdno
                    if (sym) onSymbolSelect(sym)
                  }}
                  className="flex items-center justify-between w-full py-1 px-1 rounded hover:bg-accent text-xs"
                >
                  <span className="font-medium">{s.hts_kor_isnm || s.prdt_name || s.stck_shrn_iscd || '-'}</span>
                  <span className="text-muted-foreground">{s.stck_shrn_iscd || ''}</span>
                </button>
              ))}
            </div>
          ) : groupId && (
            <p className="text-xs text-muted-foreground text-center py-4">그룹을 선택하세요</p>
          )}
        </>
      ) : (
        <p className="text-xs text-muted-foreground text-center py-4">KIS 관심종목 그룹이 없습니다</p>
      )}
    </div>
  )
}

/* ---- KIS Fundamentals supplementary data ---- */
function KisFundamentalsSupplementary({
  kisVolumePower, kisConclusionTime, kisQuoteBalance, kisAskingData,
  kisQuoteV2, kisDailyData, kisTimeChartData, kisDailyChartData,
}: Readonly<{
  kisVolumePower: KisRow | undefined
  kisConclusionTime: KisRow[] | undefined
  kisQuoteBalance: KisRow | undefined
  kisAskingData: KisRow | undefined
  kisQuoteV2: KisRow | undefined
  kisDailyData: KisRow[] | undefined
  kisTimeChartData: KisRow[] | undefined
  kisDailyChartData: KisRow[] | undefined
}>) {
  return (
    <>
      {kisVolumePower && (
        <div className="mt-2 p-2 rounded border text-xs space-y-1">
          <div className="font-medium text-muted-foreground">KIS 체결강도</div>
          <div className="grid grid-cols-3 gap-2 text-center">
            <div>
              <div className="text-muted-foreground">매수체결</div>
              <div className="font-mono font-semibold text-red-500">{Number(kisVolumePower.seln_cnqn_smtn || 0).toLocaleString()}</div>
            </div>
            <div>
              <div className="text-muted-foreground">매도체결</div>
              <div className="font-mono font-semibold text-blue-500">{Number(kisVolumePower.shnu_cnqn_smtn || 0).toLocaleString()}</div>
            </div>
            <div>
              <div className="text-muted-foreground">체결강도</div>
              <div className="font-mono font-semibold">{kisVolumePower.vol_tnrt || '-'}</div>
            </div>
          </div>
        </div>
      )}
      {kisConclusionTime && Array.isArray(kisConclusionTime) && kisConclusionTime.length > 0 && (
        <div className="mt-2 p-2 rounded border text-xs space-y-1">
          <div className="font-medium text-muted-foreground">시간별 체결</div>
          <div className="max-h-32 overflow-y-auto space-y-0.5">
            {kisConclusionTime.slice(0, 10).map((row, i) => (
              <div key={row.stck_cntg_hour ?? `ct-${i}`} className="flex items-center justify-between">
                <span className="text-muted-foreground">{row.stck_cntg_hour || '-'}</span>
                <span className="font-mono">{Number(row.stck_prpr || 0).toLocaleString()}</span>
                <span className="font-mono text-muted-foreground">{Number(row.cntg_vol || 0).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </div>
      )}
      {kisQuoteBalance && (
        <div className="mt-2 p-2 rounded border text-xs space-y-1">
          <div className="font-medium text-muted-foreground">호가잔량 합계</div>
          <div className="grid grid-cols-2 gap-2 text-center">
            <div>
              <div className="text-muted-foreground">총 매도잔량</div>
              <div className="font-mono font-semibold text-blue-500">{Number(kisQuoteBalance.total_askp_rsqn || 0).toLocaleString()}</div>
            </div>
            <div>
              <div className="text-muted-foreground">총 매수잔량</div>
              <div className="font-mono font-semibold text-red-500">{Number(kisQuoteBalance.total_bidp_rsqn || 0).toLocaleString()}</div>
            </div>
          </div>
        </div>
      )}
      {kisAskingData && (
        <div className="mt-2 p-2 rounded border text-xs space-y-1">
          <div className="font-medium text-muted-foreground">KIS 10호가</div>
          {(() => {
            const d = kisAskingData
            const asks = Array.from({ length: 5 }, (_, i) => ({
              price: Number(d[`askp${i + 1}`] || 0),
              qty: Number(d[`askp_rsqn${i + 1}`] || 0),
            })).reverse()
            const bids = Array.from({ length: 5 }, (_, i) => ({
              price: Number(d[`bidp${i + 1}`] || 0),
              qty: Number(d[`bidp_rsqn${i + 1}`] || 0),
            }))
            return (
              <div className="space-y-0.5">
                {asks.map((a) => (
                  <div key={`ask-${a.price}`} className="flex justify-between">
                    <span className="text-blue-500 font-mono w-20 text-right">{a.qty.toLocaleString()}</span>
                    <span className="font-mono font-semibold text-blue-500">{a.price.toLocaleString()}</span>
                    <span className="w-20" />
                  </div>
                ))}
                <div className="border-t my-0.5" />
                {bids.map((b) => (
                  <div key={`bid-${b.price}`} className="flex justify-between">
                    <span className="w-20" />
                    <span className="font-mono font-semibold text-red-500">{b.price.toLocaleString()}</span>
                    <span className="text-red-500 font-mono w-20 text-left">{b.qty.toLocaleString()}</span>
                  </div>
                ))}
              </div>
            )
          })()}
        </div>
      )}
      {kisQuoteV2 && (
        <div className="mt-2 p-2 rounded border text-xs space-y-1">
          <div className="font-medium text-muted-foreground">KIS 시세 V2</div>
          <div className="grid grid-cols-2 gap-x-4 gap-y-0.5">
            {kisQuoteV2.stck_prpr && <div>현재가: <span className="font-mono font-semibold">{Math.round(Number(kisQuoteV2.stck_prpr)).toLocaleString()}</span></div>}
            {kisQuoteV2.w52_hgpr && <div>52주고가: <span className="font-mono text-red-500">{Math.round(Number(kisQuoteV2.w52_hgpr)).toLocaleString()}</span></div>}
            {kisQuoteV2.w52_lwpr && <div>52주저가: <span className="font-mono text-blue-500">{Math.round(Number(kisQuoteV2.w52_lwpr)).toLocaleString()}</span></div>}
            {kisQuoteV2.per && <div>PER: <span className="font-mono">{Number(kisQuoteV2.per).toFixed(2)}</span></div>}
            {kisQuoteV2.pbr && <div>PBR: <span className="font-mono">{Number(kisQuoteV2.pbr).toFixed(2)}</span></div>}
            {kisQuoteV2.eps && <div>EPS: <span className="font-mono">{Math.round(Number(kisQuoteV2.eps)).toLocaleString()}</span></div>}
            {kisQuoteV2.hts_avls && <div>시가총액: <span className="font-mono">{Number(Number(kisQuoteV2.hts_avls) / 100000000).toFixed(0)}억</span></div>}
          </div>
        </div>
      )}
      {kisDailyData && Array.isArray(kisDailyData) && kisDailyData.length > 0 && (
        <div className="mt-2 p-2 rounded border text-xs space-y-1">
          <div className="font-medium text-muted-foreground">KIS 일봉 (최근 5일)</div>
          <div className="max-h-28 overflow-y-auto space-y-0.5">
            {kisDailyData.slice(0, 5).map((row, i) => (
              <div key={row.stck_bsop_date ?? `dd-${i}`} className="flex items-center justify-between">
                <span className="text-muted-foreground">{row.stck_bsop_date || '-'}</span>
                <span className="font-mono">{Number(row.stck_clpr || 0).toLocaleString()}</span>
                <span className={cn('font-mono', Number(row.prdy_vrss || 0) >= 0 ? 'text-red-500' : 'text-blue-500')}>
                  {Number(row.prdy_vrss || 0) > 0 ? '+' : ''}{Number(row.prdy_vrss || 0).toLocaleString()}
                </span>
                <span className="font-mono text-muted-foreground">{Number(row.acml_vol || 0).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </div>
      )}
      {kisTimeChartData && Array.isArray(kisTimeChartData) && kisTimeChartData.length > 0 && (
        <div className="mt-2 p-2 rounded border text-xs space-y-1">
          <div className="font-medium text-muted-foreground">KIS 분봉 (최근 10건)</div>
          <div className="max-h-32 overflow-y-auto space-y-0.5">
            {kisTimeChartData.slice(0, 10).map((row, i) => (
              <div key={row.stck_cntg_hour ?? `tc-${i}`} className="flex items-center justify-between">
                <span className="text-muted-foreground">{row.stck_cntg_hour?.slice(0, 2)}:{row.stck_cntg_hour?.slice(2, 4)}</span>
                <span className="font-mono">{Number(row.stck_prpr || 0).toLocaleString()}</span>
                <span className="font-mono text-muted-foreground">vol {Number(row.cntg_vol || 0).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </div>
      )}
      {kisDailyChartData && Array.isArray(kisDailyChartData) && kisDailyChartData.length > 0 && (
        <div className="mt-2 p-2 rounded border text-xs space-y-1">
          <div className="font-medium text-muted-foreground">KIS 일봉차트 요약</div>
          <div className="grid grid-cols-4 gap-1 text-center text-muted-foreground">
            <span>날짜</span><span>시가</span><span>고가</span><span>저가</span>
          </div>
          <div className="max-h-28 overflow-y-auto space-y-0.5">
            {kisDailyChartData.slice(0, 5).map((row, i) => (
              <div key={row.stck_bsop_date ?? `dc-${i}`} className="grid grid-cols-4 gap-1 text-center font-mono">
                <span className="text-muted-foreground">{row.stck_bsop_date?.slice(4) || '-'}</span>
                <span>{Number(row.stck_oprc || 0).toLocaleString()}</span>
                <span className="text-red-500">{Number(row.stck_hgpr || 0).toLocaleString()}</span>
                <span className="text-blue-500">{Number(row.stck_lwpr || 0).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </>
  )
}

/* =========== SUB-COMPONENTS =========== */

function WatchlistPanel({ data, onSelect }: Readonly<{ data: { symbols?: string[]; items?: Array<{ symbol: string; name?: string }> } | undefined; onSelect: (sym: string) => void }>) {
  const prices = useRealtimeStore((s) => s.prices)
  const [activeGroup, setActiveGroup] = useState<string | null>(null)
  const [showNewGroup, setShowNewGroup] = useState(false)
  const [newGroupName, setNewGroupName] = useState('')

  const { data: groups = [] } = useWatchlistGroups()
  const createGroup = useCreateWatchlistGroup()
  const deleteGroup = useDeleteWatchlistGroup()
  const addToGroup = useAddToWatchlistGroup()
  const removeFromGroup = useRemoveFromWatchlistGroup()

  // Items: either from a selected group or the default watchlist
  const activeGroupData = activeGroup ? groups.find((g: { list_id: string }) => g.list_id === activeGroup) : null
  const rawItems = activeGroupData ? activeGroupData.symbols : (data?.symbols || data?.items || [])
  const items = rawItems || []

  const handleCreateGroup = () => {
    const trimmed = newGroupName.trim()
    if (!trimmed) return
    createGroup.mutate({ name: trimmed }, {
      onSuccess: () => { setNewGroupName(''); setShowNewGroup(false) },
    })
  }

  return (
    <div className="space-y-2">
      {/* Group tabs */}
      <div className="flex items-center gap-1 overflow-x-auto pb-1 border-b">
        <button
          onClick={() => setActiveGroup(null)}
          className={cn(
            'text-[11px] px-2 py-1 rounded-md whitespace-nowrap transition-colors',
            activeGroup ? 'hover:bg-accent text-muted-foreground' : 'bg-primary text-primary-foreground'
          )}
        >
          기본
        </button>
        {groups.map((g: { list_id: string; name: string; color?: string; count?: number; symbols?: string[] }) => (
          <button
            key={g.list_id}
            onClick={() => setActiveGroup(g.list_id)}
            onDoubleClick={() => {
              if (confirm(`"${g.name}" 그룹을 삭제하시겠습니까?`)) {
                deleteGroup.mutate(g.list_id)
                if (activeGroup === g.list_id) setActiveGroup(null)
              }
            }}
            className={cn(
              'text-[11px] px-2 py-1 rounded-md whitespace-nowrap transition-colors',
              activeGroup === g.list_id ? 'bg-primary text-primary-foreground' : 'hover:bg-accent text-muted-foreground'
            )}
            title="더블클릭하여 삭제"
          >
            {g.color && <span className="mr-1">{g.color}</span>}
            {g.name}
            <span className="ml-1 opacity-60">({g.count ?? g.symbols?.length ?? 0})</span>
          </button>
        ))}
        {showNewGroup ? (
          <div className="flex items-center gap-1">
            <input
              value={newGroupName}
              onChange={(e) => setNewGroupName(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleCreateGroup()}
              placeholder="그룹명"
              className="w-20 text-[11px] px-1.5 py-0.5 border rounded bg-background"
              autoFocus
            />
            <button onClick={handleCreateGroup} className="text-[11px] text-primary hover:underline">확인</button>
            <button onClick={() => setShowNewGroup(false)} className="text-[11px] text-muted-foreground">취소</button>
          </div>
        ) : (
          <button
            onClick={() => setShowNewGroup(true)}
            className="text-[11px] px-1.5 py-1 rounded-md hover:bg-accent text-muted-foreground"
          >
            +
          </button>
        )}
      </div>

      {/* Symbols list */}
      {items.length === 0 ? (
        <div className="flex flex-col items-center justify-center h-32 text-sm text-muted-foreground gap-1">
          <Star className="h-6 w-6 opacity-30" />
          <p>관심종목을 추가해주세요</p>
          <p className="text-xs">상단 + 버튼으로 종목코드를 입력하세요</p>
        </div>
      ) : (
        <div className="space-y-1">
          {items.map((item: string | { symbol: string; name?: string }) => {
            const sym = typeof item === 'string' ? item : item.symbol
            const name = typeof item === 'string' ? item : item.name || item.symbol
            const rt = prices[sym]
            const price = rt?.price || 0
            const change = rt?.changePercent || 0
            return (
              <div key={sym} className="flex items-center gap-1">
                <button
                  onClick={() => onSelect(sym)}
                  className="flex-1 flex items-center justify-between p-2 rounded-md hover:bg-accent transition-colors text-left gap-2 min-w-0"
                >
                  <div className="min-w-0 flex-1">
                    <span className="font-medium text-sm">{formatStockLabel(name === sym ? undefined : name, sym)}</span>
                  </div>
                  <div className="text-right shrink-0">
                    <span className="text-sm tabular-nums">{price > 0 ? price.toLocaleString('ko-KR') : '--'}</span>
                    <span className={cn('text-xs ml-1', change >= 0 ? 'text-green-500' : 'text-red-500')}>
                      {change >= 0 ? '+' : ''}{Number(change).toFixed(2)}%
                    </span>
                    {/* #12: Volume display */}
                    {rt?.volume ? (
                      <span className="block text-[9px] text-muted-foreground tabular-nums">
                        {formatVolume(rt.volume)}
                      </span>
                    ) : null}
                  </div>
                </button>
                {activeGroup ? (
                  <button
                    onClick={() => removeFromGroup.mutate({ listId: activeGroup, symbol: sym })}
                    className="shrink-0 p-1 text-muted-foreground hover:text-destructive transition-colors"
                    title="그룹에서 제거"
                  >
                    <span className="text-xs">✕</span>
                  </button>
                ) : groups.length > 0 && (
                  <select
                    className="shrink-0 w-6 h-6 text-[10px] bg-transparent border-none cursor-pointer text-muted-foreground opacity-0 hover:opacity-100 focus:opacity-100 transition-opacity"
                    value=""
                    onChange={(e) => {
                      if (e.target.value) addToGroup.mutate({ listId: e.target.value, symbol: sym })
                      e.target.value = ''
                    }}
                    title="그룹에 추가"
                  >
                    <option value="">+</option>
                    {groups.map((g: { list_id: string; name: string }) => (
                      <option key={g.list_id} value={g.list_id}>{g.name}</option>
                    ))}
                  </select>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

function OpenOrdersPanel({ orders, onCancel, onModify, stockNames, isCancelling, onSymbolSelect }: Readonly<{ orders: OrderResponse[]; onCancel: (id: string) => void; onModify?: (id: string, data: { price?: number; quantity?: number }) => void; stockNames?: Record<string, string>; isCancelling?: boolean; onSymbolSelect?: (sym: string) => void }>) {
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editPrice, setEditPrice] = useState('')
  const [editQty, setEditQty] = useState('')
  const [cancelTargetId, setCancelTargetId] = useState<string | null>(null)

  if (!orders.length) {
    return <div className="flex items-center justify-center h-32 text-sm text-muted-foreground">활성 주문이 없습니다</div>
  }

  const handleStartEdit = (order: OrderResponse) => {
    setEditingId(order.id)
    setEditPrice(order.price?.toString() || '')
    setEditQty(order.quantity?.toString() || '')
  }

  const handleConfirmEdit = () => {
    if (!editingId || !onModify) return
    const updates: { price?: number; quantity?: number } = {}
    if (editPrice) updates.price = Number(editPrice)
    if (editQty) updates.quantity = Number(editQty)
    onModify(editingId, updates)
    setEditingId(null)
  }

  return (
    <>
    <table className="w-full text-xs" aria-label="활성 주문 목록">
      <thead className="sticky top-0 bg-background border-b">
        <tr className="text-muted-foreground">
          <th className="text-left p-2">종목</th>
          <th className="text-left p-2">구분</th>
          <th className="text-right p-2">수량</th>
          <th className="text-right p-2">가격</th>
          <th className="text-left p-2">상태</th>
          <th className="text-center p-2">액션</th>
        </tr>
      </thead>
      <tbody>
        {orders.map((o) => (
          <tr key={o.id} className="border-b hover:bg-muted/50">
            <td className="p-2">
              {onSymbolSelect ? (
                <button type="button" className="font-medium cursor-pointer hover:underline bg-transparent border-none p-0 text-left text-inherit" onClick={() => onSymbolSelect(o.symbol)}>{formatStockLabel(stockNames?.[o.symbol], o.symbol)}</button>
              ) : (
                <div className="font-medium">{formatStockLabel(stockNames?.[o.symbol], o.symbol)}</div>
              )}
            </td>
            <td className={cn('p-2', o.side === 'BUY' ? 'text-green-500' : 'text-red-500')}>
              {SIDE_LABELS[o.side] || o.side}
            </td>
            <td className="p-2 text-right tabular-nums">
              {editingId === o.id ? (
                <input
                  type="number"
                  className="w-16 text-right rounded border px-1 py-0.5 text-xs bg-background"
                  value={editQty}
                  onChange={(e) => setEditQty(e.target.value)}
                  min={1}
                />
              ) : (
                o.quantity?.toLocaleString('ko-KR')
              )}
            </td>
            <td className="p-2 text-right tabular-nums">
              {editingId === o.id ? (
                <input
                  type="number"
                  className="w-20 text-right rounded border px-1 py-0.5 text-xs bg-background"
                  value={editPrice}
                  onChange={(e) => setEditPrice(e.target.value)}
                  min={0}
                  step="any"
                />
              ) : (
                o.price?.toLocaleString('ko-KR') || '시장가'
              )}
            </td>
            <td className="p-2">{STATUS_LABELS[o.status] || o.status}</td>
            <td className="p-2 text-center">
              <div className="flex items-center justify-center gap-1">
                {editingId === o.id ? (
                  <>
                    <Button size="sm" variant="default" className="h-6 text-xs" onClick={handleConfirmEdit}>확인</Button>
                    <Button size="sm" variant="ghost" className="h-6 text-xs" onClick={() => setEditingId(null)}>취소</Button>
                  </>
                ) : (
                  <>
                    {onModify && o.order_type !== 'MARKET' && (
                      <Button size="sm" variant="ghost" className="h-6 text-xs" onClick={() => handleStartEdit(o)} title="주문 수정">
                        <Pencil className="h-3 w-3" />
                      </Button>
                    )}
                    <Button size="sm" variant="ghost" className="h-6 text-xs text-destructive" disabled={isCancelling} onClick={() => setCancelTargetId(o.id)} aria-label="주문 취소">
                      {isCancelling ? <Loader2 className="h-3 w-3 animate-spin" /> : '주문 취소'}
                    </Button>
                  </>
                )}
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
    <AlertDialog open={!!cancelTargetId} onOpenChange={(open) => { if (!open) setCancelTargetId(null) }}>
      <AlertDialogContent data-testid="cancel-order-dialog">
        <AlertDialogHeader>
          <AlertDialogTitle>주문 취소 확인</AlertDialogTitle>
          <AlertDialogDescription>이 주문을 취소하시겠습니까? 이 작업은 되돌릴 수 없습니다.</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel onClick={() => setCancelTargetId(null)}>돌아가기</AlertDialogCancel>
          <AlertDialogAction onClick={() => { if (cancelTargetId) { onCancel(cancelTargetId); setCancelTargetId(null) } }}>주문 취소</AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
    </>
  )
}

function OrderHistoryPanel({ orders, stockNames, onReorder }: Readonly<{ orders: OrderResponse[]; stockNames?: Record<string, string>; onReorder?: (order: OrderResponse) => void }>) {
  const [showAll, setShowAll] = useState(false)

  // Frequently traded symbols (top 5 by order count) — must be before early return
  const frequentSymbols = useMemo(() => {
    const counts: Record<string, { count: number; lastOrder: OrderResponse }> = {}
    orders.forEach((o) => {
      if (!o.symbol) return
      if (!counts[o.symbol]) counts[o.symbol] = { count: 0, lastOrder: o }
      counts[o.symbol].count++
      // Keep the most recent filled order for re-order
      if (o.status === 'FILLED' && (!counts[o.symbol].lastOrder || (o.created_at || '') > (counts[o.symbol].lastOrder.created_at || ''))) {
        counts[o.symbol].lastOrder = o
      }
    })
    return Object.entries(counts)
      .sort(([, a], [, b]) => b.count - a.count)
      .slice(0, 5)
      .map(([symbol, data]) => ({ symbol, ...data }))
  }, [orders])

  if (!orders.length) {
    return <div className="flex items-center justify-center h-32 text-sm text-muted-foreground">주문 내역이 없습니다</div>
  }

  const displayOrders = showAll ? orders : orders.slice(0, 50)

  // #10: Aggregated P&L summary for filled orders
  const filledOrders = orders.filter(o => o.status === 'FILLED')
  const filledBuys = filledOrders.filter(o => o.side === 'BUY').length
  const filledSells = filledOrders.filter(o => o.side === 'SELL').length
  const totalFilledValue = filledOrders.reduce((sum, o) => sum + (o.price ?? 0) * (o.quantity ?? 0), 0)

  return (
    <div>
    {/* Frequent symbols quick-reorder bar */}
    {onReorder && frequentSymbols.length > 0 && (
      <div className="flex items-center gap-1.5 px-2 py-1.5 border-b bg-accent/30 overflow-x-auto">
        <span className="text-[10px] text-muted-foreground shrink-0">자주 거래:</span>
        {frequentSymbols.map(({ symbol, count, lastOrder }) => (
          <button
            key={symbol}
            onClick={() => onReorder(lastOrder)}
            className="flex items-center gap-1 px-2 py-0.5 rounded-md border bg-background hover:bg-accent text-[11px] shrink-0 transition-colors"
            title={`${formatStockLabel(stockNames?.[symbol], symbol)} — ${count}건, 클릭하여 재주문`}
          >
            <RotateCcw className="h-2.5 w-2.5 text-muted-foreground" />
            <span className="font-medium">{formatStockLabel(stockNames?.[symbol], symbol)}</span>
            <Badge variant="secondary" className="text-[9px] px-1 py-0">{count}</Badge>
          </button>
        ))}
      </div>
    )}
    {/* Summary bar */}
    {filledOrders.length > 0 && (
      <div className="flex items-center gap-3 px-2 py-1.5 border-b bg-muted/30 text-xs">
        <span className="text-muted-foreground">체결 <span className="font-medium text-foreground">{filledOrders.length}건</span></span>
        <span className="text-green-500">매수 {filledBuys}</span>
        <span className="text-red-500">매도 {filledSells}</span>
        <span className="text-muted-foreground ml-auto">체결금액 <span className="font-medium tabular-nums">₩{Math.round(totalFilledValue).toLocaleString()}</span></span>
      </div>
    )}
    <table className="w-full text-xs">
      <thead className="sticky top-0 bg-background border-b">
        <tr className="text-muted-foreground">
          <th className="text-left p-2">시간</th>
          <th className="text-left p-2">종목</th>
          <th className="text-left p-2">구분</th>
          <th className="text-right p-2">수량</th>
          <th className="text-right p-2">가격</th>
          <th className="text-left p-2">상태</th>
          {onReorder && <th className="text-center p-2">액션</th>}
        </tr>
      </thead>
      <tbody>
        {displayOrders.map((o) => (
          <tr key={o.id} className="border-b hover:bg-muted/50">
            <td className="p-2 text-muted-foreground">{formatRelativeTime(o.created_at || o.updated_at || '')}</td>
            <td className="p-2">
              <div className="font-medium">{formatStockLabel(stockNames?.[o.symbol], o.symbol)}</div>
            </td>
            <td className={cn('p-2', o.side === 'BUY' ? 'text-green-500' : 'text-red-500')}>
              {SIDE_LABELS[o.side] || o.side}
            </td>
            <td className="p-2 text-right tabular-nums">{o.quantity?.toLocaleString('ko-KR')}</td>
            <td className="p-2 text-right tabular-nums">{o.price?.toLocaleString('ko-KR') || '시장가'}</td>
            <td className="p-2">
              <Badge variant={{ FILLED: 'default' as const, CANCELLED: 'secondary' as const }[o.status] ?? 'outline'} className="text-[10px]">
                {STATUS_LABELS[o.status] || o.status}
              </Badge>
            </td>
            {onReorder && (
              <td className="p-2 text-center">
                <Button size="sm" variant="ghost" className="h-6 text-xs" onClick={() => onReorder(o)} title="재주문">
                  <RotateCcw className="h-3 w-3" />
                </Button>
              </td>
            )}
          </tr>
        ))}
      </tbody>
    </table>
    {!showAll && orders.length > 50 && (
      <div className="flex justify-center py-2 border-t">
        <button className="text-xs text-primary hover:underline" onClick={() => setShowAll(true)}>
          더 보기 ({orders.length - 50}건 더)
        </button>
      </div>
    )}
    </div>
  )
}

function NewsPanel({ articles, symbol, onSymbolSelect }: Readonly<{ articles: NewsArticleResponse[]; symbol: string; onSymbolSelect?: (sym: string) => void }>) {
  const { data: newsStockNames } = useStockNames(symbol ? [symbol] : [])
  const [sentimentFilter, setSentimentFilter] = useState<'all' | 'positive' | 'neutral' | 'negative'>('all')
  const [symbolFilter, setSymbolFilter] = useState(false)

  // Filter articles by sentiment and optionally by symbol
  const filteredArticles = useMemo(() => {
    let result = articles
    // Symbol filter: check if article mentions the symbol (in title, symbols array, or content)
    if (symbolFilter && symbol) {
      result = result.filter((a) => {
        const title = (a.title || '').toLowerCase()
        const syms = a.symbols || []
        return syms.includes(symbol) || title.includes(symbol.toLowerCase())
      })
    }
    // Sentiment filter
    if (sentimentFilter !== 'all') {
      result = result.filter((a) => {
        const score = a.sentiment_score ?? 0.5
        if (sentimentFilter === 'positive') return score > 0.6
        if (sentimentFilter === 'negative') return score < 0.4
        return score >= 0.4 && score <= 0.6 // neutral
      })
    }
    return result
  }, [articles, symbol, symbolFilter, sentimentFilter])

  if (!articles.length) {
    return (
      <div className="flex flex-col items-center justify-center h-32 text-sm text-muted-foreground">
        <Newspaper className="h-6 w-6 mb-2" />
        {symbol ? `${formatStockLabel(newsStockNames?.[symbol], symbol)} 관련 뉴스가 없습니다` : '종목을 선택하세요'}
      </div>
    )
  }

  return (
    <div className="space-y-2">
      {/* Filter Toolbar */}
      <div className="flex items-center gap-1 flex-wrap sticky top-0 bg-background z-10 pb-1 border-b">
        <Button
          size="sm" variant={symbolFilter ? 'default' : 'outline'}
          className="h-6 text-[11px] px-2"
          onClick={() => setSymbolFilter(v => !v)}
          data-testid="news-filter-symbol"
        >
          <Star className="h-3 w-3 mr-1" />
          {symbol || '종목'} 필터
        </Button>
        <div className="w-px h-4 bg-border mx-1" />
        {(['all', 'positive', 'neutral', 'negative'] as const).map((f) => (
          <Button
            key={f}
            size="sm"
            variant={sentimentFilter === f ? 'default' : 'outline'}
            className={cn('h-6 text-[11px] px-2',
              sentimentFilter === f && f === 'positive' && 'bg-green-500 hover:bg-green-600 border-green-500',
              sentimentFilter === f && f === 'negative' && 'bg-red-500 hover:bg-red-600 border-red-500',
              sentimentFilter === f && f === 'neutral' && 'bg-yellow-500 hover:bg-yellow-600 border-yellow-500',
            )}
            onClick={() => setSentimentFilter(f)}
            data-testid={`news-filter-${f}`}
          >
            {{ all: '전체', positive: '긍정', neutral: '중립', negative: '부정' }[f]}
          </Button>
        ))}
        <span className="text-[10px] text-muted-foreground ml-auto">
          {filteredArticles.length}/{articles.length}건
        </span>
      </div>

      {/* Article List */}
      {filteredArticles.length === 0 ? (
        <div className="flex items-center justify-center h-20 text-sm text-muted-foreground">
          필터 조건에 맞는 뉴스가 없습니다
        </div>
      ) : (
        filteredArticles.slice(0, 30).map((article, i: number) => (
          <div key={article.id || i} className="flex items-start gap-2 p-2 rounded-md hover:bg-muted/50 transition-colors">
            <div className="flex-1 min-w-0">
              {/* #8: Article title as link if URL exists */}
              {(article as any).url ? (
                <a href={(article as any).url} target="_blank" rel="noopener noreferrer" className="text-sm font-medium leading-tight truncate block hover:underline">
                  {article.title}
                  <ExternalLink className="h-2.5 w-2.5 inline ml-1 text-muted-foreground" />
                </a>
              ) : (
                <p className="text-sm font-medium leading-tight truncate">{article.title}</p>
              )}
              <div className="flex items-center gap-2 mt-1 flex-wrap">
                <span className="text-[10px] text-muted-foreground">{article.source || '뉴스'}</span>
                <span className="text-[10px] text-muted-foreground">{formatRelativeTime(article.published_at)}</span>
                {sentimentBadge(article.sentiment_score ?? undefined)}
                {/* #9: Clickable symbol badges */}
                {article.symbols?.map((sym: string) => (
                  <Badge key={sym} variant="outline" className="text-[9px] cursor-pointer hover:bg-accent px-1 py-0"
                    onClick={() => onSymbolSelect?.(sym)}>
                    {sym}
                  </Badge>
                ))}
              </div>
            </div>
          </div>
        ))
      )}
    </div>
  )
}

/* =========== MULTI-TIMEFRAME PANEL =========== */

const MTF_TIMEFRAMES = ['1m', '5m', '15m', '1h', '1d']
const MTF_TF_LABELS: Record<string, string> = { '1m': '1분', '5m': '5분', '15m': '15분', '1h': '1시간', '1d': '일봉' }

function getSignal(ind: { rsi?: number; macd_hist?: number } | undefined): { label: string; color: string } {
  if (!ind) return { label: '--', color: 'text-muted-foreground' }
  const rsi = ind.rsi ?? 50
  const macdHist = ind.macd_hist ?? 0
  const bullish = rsi < 70 && macdHist > 0
  const bearish = rsi > 30 && macdHist < 0
  if (bullish) return { label: '매수', color: 'text-green-500' }
  if (bearish) return { label: '매도', color: 'text-red-500' }
  return { label: '중립', color: 'text-yellow-500' }
}

function MultiTimeframePanel({ symbol }: Readonly<{ symbol: string }>) {
  const { data, isLoading } = useMultiTimeframe(symbol, MTF_TIMEFRAMES, {
    refetchInterval: 60_000,
    retry: 1,
  })

  if (isLoading) return <div className="flex items-center justify-center h-20 text-sm text-muted-foreground animate-pulse">MTF 분석 로딩 중...</div>
  if (!data?.data?.length) return <div className="flex items-center justify-center h-20 text-sm text-muted-foreground">MTF 데이터 없음</div>

  const signals = data.data.map((d: { timeframe: string; indicators?: { rsi?: number; macd_hist?: number } }) => ({ ...d, signal: getSignal(d.indicators) }))
  const bullCount = signals.filter((s) => s.signal.label === '매수').length
  const bearCount = signals.filter((s) => s.signal.label === '매도').length
  const confluence = (() => {
    if (bullCount >= 4) return '강한 매수'
    if (bearCount >= 4) return '강한 매도'
    if (bullCount >= 3) return '매수 우세'
    if (bearCount >= 3) return '매도 우세'
    return '혼조'
  })()
  const confluenceColor = (() => {
    if (bullCount >= 3) return 'text-green-500'
    if (bearCount >= 3) return 'text-red-500'
    return 'text-yellow-500'
  })()

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-muted-foreground">멀티타임프레임 시그널</span>
        <Badge variant="outline" className={cn('text-xs font-bold', confluenceColor)}>{confluence}</Badge>
      </div>
      <div className="grid grid-cols-5 gap-2">
        {signals.map((s) => (
          <div key={s.timeframe} className="rounded-lg border bg-card p-2 text-center space-y-1">
            <div className="text-[10px] font-medium text-muted-foreground">{MTF_TF_LABELS[s.timeframe] || s.timeframe}</div>
            <div className={cn('text-sm font-bold', s.signal.color)}>{s.signal.label}</div>
            <div className="text-[10px] text-muted-foreground">
              RSI {Number(s.indicators?.rsi ?? 0).toFixed(0) ?? '--'}
            </div>
            <div className="text-[10px] text-muted-foreground">
              MACD {Number(s.indicators?.macd_hist ?? 0).toFixed(2) ?? '--'}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

/* =========== FUNDAMENTALS PANEL =========== */

// FundamentalsPanel extracted to @/components/trading/FundamentalsPanel

/* =========== MARKET OVERVIEW PANEL (Integrated) =========== */

function MarketOverviewPanel({
  overview,
  gainers,
  losers,
  active,
  byAmount,
  subTab,
  onSubTabChange,
  realtimePrices,
  onSelectSymbol,
  onAddToWatchlist,
}: Readonly<{
  overview?: MarketOverview
  gainers?: StockSummary[]
  losers?: StockSummary[]
  active?: StockSummary[]
  byAmount?: StockSummary[]
  subTab: 'gainers' | 'losers' | 'active' | 'amount'
  onSubTabChange: (t: 'gainers' | 'losers' | 'active' | 'amount') => void
  realtimePrices: Record<string, { price: number; changePercent: number; volume: number }>
  onSelectSymbol: (symbol: string) => void
  onAddToWatchlist?: (symbol: string) => void
}>) {
  let stocks: StockSummary[] | undefined
  if (subTab === 'gainers') stocks = gainers
  else if (subTab === 'losers') stocks = losers
  else if (subTab === 'amount') stocks = byAmount
  else stocks = active

  return (
    <div className="space-y-3">
      {/* Mini Indices */}
      {overview?.indices && overview.indices.length > 0 && (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2">
          {overview.indices.map((idx) => {
            const isUp = (idx.changePercent ?? 0) >= 0
            return (
              <div key={idx.code} className="rounded-lg border bg-card p-2 text-center">
                <p className="text-[10px] text-muted-foreground truncate">{idx.name}</p>
                <p className="text-sm font-bold tabular-nums">{idx.value?.toLocaleString(undefined, { maximumFractionDigits: 2 })}</p>
                <span className={cn('text-[10px] tabular-nums', isUp ? 'text-green-500' : 'text-red-500')}>
                  {isUp ? '+' : ''}{Number(idx.changePercent ?? 0).toFixed(2)}%
                </span>
              </div>
            )
          })}
        </div>
      )}

      {/* Sub-tab selector */}
      <div className="flex items-center gap-1 border-b pb-1">
        {([
          { key: 'gainers' as const, label: '상승', icon: TrendingUp },
          { key: 'losers' as const, label: '하락', icon: TrendingDown },
          { key: 'active' as const, label: '거래량', icon: Activity },
          { key: 'amount' as const, label: '거래대금', icon: DollarSign },
        ]).map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            onClick={() => onSubTabChange(key)}
            className={cn(
              'text-[11px] px-2.5 py-1 rounded-md flex items-center gap-1 transition-colors',
              subTab === key
                ? 'bg-primary text-primary-foreground'
                : 'hover:bg-accent text-muted-foreground'
            )}
          >
            <Icon className="h-3 w-3" />
            {label}
          </button>
        ))}
        <span className="text-[10px] text-muted-foreground ml-auto">
          클릭하여 종목 선택
        </span>
      </div>

      {/* Stock List (compact, clickable) */}
      {stocks == null || stocks.length === 0 ? (
        <div className="flex items-center justify-center h-20 text-sm text-muted-foreground">
          데이터 로딩 중...
        </div>
      ) : (
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b text-muted-foreground">
              <th className="text-left py-1 px-2 font-medium">#</th>
              <th className="text-left py-1 px-2 font-medium">종목</th>
              <th className="text-right py-1 px-2 font-medium">현재가</th>
              <th className="text-right py-1 px-2 font-medium">등락률</th>
              <th className="text-right py-1 px-2 font-medium">거래량</th>
              {onAddToWatchlist && <th className="text-center py-1 px-1 font-medium w-8"></th>}
            </tr>
          </thead>
          <tbody>
            {stocks.map((stock, i) => {
              const rt = realtimePrices?.[stock.symbol]
              const displayPrice = rt?.price ?? stock.price
              const displayChange = rt?.changePercent ?? stock.changePercent
              const displayVolume = rt?.volume ?? stock.volume
              const isUp = displayChange >= 0
              return (
                <tr
                  key={stock.symbol}
                  className="border-b hover:bg-accent/50 cursor-pointer transition-colors"
                  onClick={() => onSelectSymbol(stock.symbol)}
                >
                  <td className="py-1.5 px-2 text-muted-foreground">{i + 1}</td>
                  <td className="py-1.5 px-2">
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
                  </td>
                  <td className="py-1.5 px-2 text-right font-mono font-medium">
                    {displayPrice?.toLocaleString() ?? '-'}
                  </td>
                  <td className={cn('py-1.5 px-2 text-right font-mono', isUp ? 'text-green-500' : 'text-red-500')}>
                    <span className="inline-flex items-center gap-0.5">
                      {isUp ? <ArrowUpRight className="h-2.5 w-2.5" /> : <ArrowDownRight className="h-2.5 w-2.5" />}
                      {isUp ? '+' : ''}{Number(displayChange ?? 0).toFixed(2)}%
                    </span>
                  </td>
                  <td className="py-1.5 px-2 text-right text-muted-foreground">
                    {formatVolume(displayVolume)}
                  </td>
                  {onAddToWatchlist && (
                    <td className="py-1 px-1 text-center">
                      <button onClick={(e) => { e.stopPropagation(); onAddToWatchlist(stock.symbol) }} className="text-muted-foreground hover:text-yellow-500 transition-colors" title="관심 추가">
                        <Star className="h-3 w-3" />
                      </button>
                    </td>
                  )}
                </tr>
              )
            })}
          </tbody>
        </table>
      )}
    </div>
  )
}

/* =========== AI Picks Panel =========== */

function AIPicksPanel({
  recommendations,
  batchScores,
  stockNames,
  isLoading,
  onSelectSymbol,
  onAddToWatchlist,
}: Readonly<{
  recommendations?: Array<{ rank: number; symbol: string; name: string; total_score: number; keywords: string[]; current_price: number | null; price_change_pct: number | null }>
  batchScores?: Array<{ symbol: string; total_score: number; action: string; confidence: number; risk_flags: string[] }>
  stockNames?: Record<string, string>
  isLoading?: boolean
  onSelectSymbol: (symbol: string) => void
  onAddToWatchlist?: (symbol: string) => void
}>) {
  const scoreMap = useMemo(() => {
    const map: Record<string, { total_score: number; action: string; confidence: number }> = {}
    for (const s of batchScores ?? []) {
      map[s.symbol] = { total_score: s.total_score, action: s.action, confidence: s.confidence }
    }
    return map
  }, [batchScores])

  // Merge recommendations and scores, sort by AI score descending
  const items = useMemo(() => {
    const recs = recommendations ?? []
    return recs.map((r) => ({
      ...r,
      aiScore: scoreMap[r.symbol]?.total_score ?? r.total_score ?? 0,
      action: scoreMap[r.symbol]?.action ?? 'hold',
      confidence: scoreMap[r.symbol]?.confidence ?? 0,
      displayName: stockNames?.[r.symbol] ?? r.name ?? r.symbol,
    })).sort((a, b) => b.aiScore - a.aiScore)
  }, [recommendations, scoreMap, stockNames])

  function actionBadge(action: string) {
    if (action === 'buy' || action === 'strong_buy') return { label: '매수', cls: 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300' }
    if (action === 'sell' || action === 'strong_sell') return { label: '매도', cls: 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300' }
    return { label: '관망', cls: 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/40 dark:text-yellow-300' }
  }

  if (isLoading) {
    return (
      <div className="flex flex-col items-center justify-center h-32 text-sm text-muted-foreground gap-2">
        <Loader2 className="h-6 w-6 animate-spin text-purple-500" />
        <span>AI 추천 데이터를 분석하고 있습니다...</span>
      </div>
    )
  }

  if (!recommendations || recommendations.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-32 text-sm text-muted-foreground gap-2">
        <Brain className="h-6 w-6 text-muted-foreground/50" />
        <span>AI 추천 데이터가 없습니다</span>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-xs font-semibold flex items-center gap-1.5">
          <Brain className="h-3.5 w-3.5 text-purple-500" /> AI 관심종목 TOP {items.length}
        </h3>
        <span className="text-[10px] text-muted-foreground">AI 점수순 · 클릭하여 종목 선택</span>
      </div>
      <table className="w-full text-xs">
        <thead>
          <tr className="border-b text-muted-foreground">
            <th className="text-left py-1 px-2 font-medium w-8">#</th>
            <th className="text-left py-1 px-2 font-medium">종목</th>
            <th className="text-right py-1 px-2 font-medium">AI점수</th>
            <th className="text-center py-1 px-2 font-medium">추천</th>
            <th className="text-right py-1 px-2 font-medium">현재가</th>
            <th className="text-right py-1 px-2 font-medium">등락률</th>
            {onAddToWatchlist && <th className="text-center py-1 px-1 font-medium w-8"></th>}
          </tr>
        </thead>
        <tbody>
          {items.map((item, i) => {
            const { label, cls } = actionBadge(item.action)
            const isUp = (item.price_change_pct ?? 0) >= 0
            return (
              <tr
                key={item.symbol}
                className="border-b hover:bg-accent/50 cursor-pointer transition-colors"
                onClick={() => onSelectSymbol(item.symbol)}
              >
                <td className="py-1.5 px-2 text-muted-foreground font-mono">{i + 1}</td>
                <td className="py-1.5 px-2">
                  <span className="font-medium">{formatStockLabel(item.displayName, item.symbol)}</span>
                  {item.keywords?.length > 0 && (
                    <div className="flex flex-wrap gap-0.5 mt-0.5">
                      {item.keywords.slice(0, 2).map((kw) => (
                        <span key={kw} className="inline-flex items-center rounded bg-muted px-1 py-0.5 text-[9px] text-muted-foreground">{kw}</span>
                      ))}
                    </div>
                  )}
                </td>
                <td className="py-1.5 px-2 text-right">
                  <span className={cn(
                    'font-mono font-bold tabular-nums',
                    item.aiScore >= 70 ? 'text-green-500' : item.aiScore >= 40 ? 'text-yellow-600' : 'text-red-500',
                  )}>
                    {Number(item.aiScore).toFixed(0)}
                  </span>
                </td>
                <td className="py-1.5 px-2 text-center">
                  <span className={cn('inline-flex items-center rounded px-1.5 py-0.5 text-[10px] font-semibold leading-none', cls)}>
                    {label}
                  </span>
                </td>
                <td className="py-1.5 px-2 text-right font-mono">
                  {item.current_price?.toLocaleString() ?? '-'}
                </td>
                <td className={cn('py-1.5 px-2 text-right font-mono', isUp ? 'text-green-500' : 'text-red-500')}>
                  <span className="inline-flex items-center gap-0.5">
                    {isUp ? <ArrowUpRight className="h-2.5 w-2.5" /> : <ArrowDownRight className="h-2.5 w-2.5" />}
                    {isUp ? '+' : ''}{Number(item.price_change_pct ?? 0).toFixed(2)}%
                  </span>
                </td>
                {onAddToWatchlist && (
                  <td className="py-1 px-1 text-center">
                    <button onClick={(e) => { e.stopPropagation(); onAddToWatchlist(item.symbol) }} className="text-muted-foreground hover:text-yellow-500 transition-colors" title="관심 추가">
                      <Star className="h-3 w-3" />
                    </button>
                  </td>
                )}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

/* =========== KIS Investor Panel =========== */

function KisInvestorPanel({
  symbol,
  subTab,
  onSubTabChange,
  investorData,
  memberData,
  programData,
  creditData,
  loading,
}: Readonly<{
  symbol: string
  subTab: 'investor' | 'member' | 'program' | 'credit'
  onSubTabChange: (tab: 'investor' | 'member' | 'program' | 'credit') => void
  investorData: Record<string, string>[] | undefined
  memberData: Record<string, string>[] | undefined
  programData: Record<string, string>[] | undefined
  creditData: Record<string, string>[] | undefined
  loading: boolean
}>) {
  if (!symbol) {
    return <div className="flex items-center justify-center h-full text-xs text-muted-foreground py-8">종목을 선택하세요</div>
  }

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-1 border-b pb-1">
        {([
          { key: 'investor' as const, label: '투자자' },
          { key: 'member' as const, label: '회원사' },
          { key: 'program' as const, label: '프로그램' },
          { key: 'credit' as const, label: '신용잔고' },
        ]).map(({ key, label }) => (
          <button
            key={key}
            onClick={() => onSubTabChange(key)}
            className={cn(
              'text-[11px] px-2 py-1 rounded-md transition-colors',
              subTab === key ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:bg-muted/60'
            )}
          >
            {label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="space-y-2">{['sk-a','sk-b','sk-c','sk-d','sk-e'].map(id => <Skeleton key={id} className="h-7 w-full" />)}</div>
      ) : (
        <KisInvestorTabContent subTab={subTab} investorData={investorData} memberData={memberData} programData={programData} creditData={creditData} />
      )}
    </div>
  )
}

type KisRow = Record<string, string>

function KisInvestorTabContent({ subTab, investorData, memberData, programData, creditData }: Readonly<{
  subTab: KisInvestorSubTab
  investorData: KisRow[] | undefined
  memberData: KisRow[] | undefined
  programData: KisRow[] | undefined
  creditData: KisRow[] | undefined
}>) {
  if (subTab === 'investor' && investorData?.length) {
    return (
      <div className="overflow-auto max-h-[300px]">
        <table className="w-full text-[11px]">
          <thead className="sticky top-0 bg-background">
            <tr className="border-b text-muted-foreground">
              <th className="py-1 text-left font-medium">일자</th>
              <th className="py-1 text-right font-medium">개인</th>
              <th className="py-1 text-right font-medium">외국인</th>
              <th className="py-1 text-right font-medium">기관</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {investorData.slice(0, 30).map((row) => (
              <tr key={row.stck_bsop_date || row.bsop_date} className="hover:bg-muted/40">
                <td className="py-1">{row.stck_bsop_date || row.bsop_date || '-'}</td>
                <td className={cn('py-1 text-right tabular-nums', Number(row.prsn_ntby_qty || 0) > 0 ? 'text-red-500' : 'text-blue-500')}>
                  {Number(row.prsn_ntby_qty || 0).toLocaleString()}
                </td>
                <td className={cn('py-1 text-right tabular-nums', Number(row.frgn_ntby_qty || 0) > 0 ? 'text-red-500' : 'text-blue-500')}>
                  {Number(row.frgn_ntby_qty || 0).toLocaleString()}
                </td>
                <td className={cn('py-1 text-right tabular-nums', Number(row.orgn_ntby_qty || 0) > 0 ? 'text-red-500' : 'text-blue-500')}>
                  {Number(row.orgn_ntby_qty || 0).toLocaleString()}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    )
  }
  if (subTab === 'member' && memberData?.length) {
    return (
      <div className="overflow-auto max-h-[300px]">
        <table className="w-full text-[11px]">
          <thead className="sticky top-0 bg-background">
            <tr className="border-b text-muted-foreground">
              <th className="py-1 text-left font-medium">회원사</th>
              <th className="py-1 text-right font-medium">매수</th>
              <th className="py-1 text-right font-medium">매도</th>
              <th className="py-1 text-right font-medium">순매수</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {memberData.slice(0, 30).map((row) => {
              const buy = Number(row.total_seln_qty || row.seln_qty || 0)
              const sell = Number(row.total_shnu_qty || row.shnu_qty || 0)
              const net = buy - sell
              return (
                <tr key={row.scts_cmpn_nm || row.mbcr_name} className="hover:bg-muted/40">
                  <td className="py-1">{row.scts_cmpn_nm || row.mbcr_name || '-'}</td>
                  <td className="py-1 text-right tabular-nums text-red-500">{buy.toLocaleString()}</td>
                  <td className="py-1 text-right tabular-nums text-blue-500">{sell.toLocaleString()}</td>
                  <td className={cn('py-1 text-right tabular-nums font-medium', net > 0 ? 'text-red-500' : 'text-blue-500')}>
                    {net.toLocaleString()}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    )
  }
  if (subTab === 'program' && programData?.length) {
    return (
      <div className="overflow-auto max-h-[300px]">
        <table className="w-full text-[11px]">
          <thead className="sticky top-0 bg-background">
            <tr className="border-b text-muted-foreground">
              <th className="py-1 text-left font-medium">일자</th>
              <th className="py-1 text-right font-medium">매수</th>
              <th className="py-1 text-right font-medium">매도</th>
              <th className="py-1 text-right font-medium">순매수</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {programData.slice(0, 30).map((row) => {
              const buy = Number(row.pgtr_ntby_qty || row.pgmg_buy_qty || 0)
              const sell = Number(row.pgtr_sll_qty || row.pgmg_sll_qty || 0)
              const net = buy - sell
              return (
                <tr key={row.stck_bsop_date || row.bsop_date} className="hover:bg-muted/40">
                  <td className="py-1">{row.stck_bsop_date || row.bsop_date || '-'}</td>
                  <td className="py-1 text-right tabular-nums text-red-500">{buy.toLocaleString()}</td>
                  <td className="py-1 text-right tabular-nums text-blue-500">{sell.toLocaleString()}</td>
                  <td className={cn('py-1 text-right tabular-nums font-medium', net > 0 ? 'text-red-500' : 'text-blue-500')}>
                    {net.toLocaleString()}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    )
  }
  if (subTab === 'credit' && creditData?.length) {
    return (
      <div className="overflow-auto max-h-[300px]">
        <table className="w-full text-[11px]">
          <thead className="sticky top-0 bg-background">
            <tr className="border-b text-muted-foreground">
              <th className="py-1 text-left font-medium">일자</th>
              <th className="py-1 text-right font-medium">신용잔고</th>
              <th className="py-1 text-right font-medium">증감</th>
              <th className="py-1 text-right font-medium">공매도</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {creditData.slice(0, 30).map((row) => (
              <tr key={row.stck_bsop_date} className="hover:bg-muted/40">
                <td className="py-1">{row.stck_bsop_date || '-'}</td>
                <td className="py-1 text-right tabular-nums">{Number(row.crdt_ldng_remn || 0).toLocaleString()}</td>
                <td className={cn('py-1 text-right tabular-nums', Number(row.crdt_ldng_incs || 0) > 0 ? 'text-red-500' : 'text-blue-500')}>
                  {Number(row.crdt_ldng_incs || 0).toLocaleString()}
                </td>
                <td className="py-1 text-right tabular-nums">{Number(row.shsl_remn || 0).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    )
  }
  return <div className="flex items-center justify-center py-8 text-xs text-muted-foreground">데이터가 없습니다</div>
}
