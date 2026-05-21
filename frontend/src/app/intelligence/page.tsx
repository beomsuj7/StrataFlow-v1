'use client'

import { Suspense, useState, useRef, useEffect, useCallback, useMemo } from 'react'
import dynamic from 'next/dynamic'
import { useRouter, useSearchParams } from 'next/navigation'
import { ErrorBoundary } from '@/components/errors/ErrorBoundary'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Input } from '@/components/ui/input'
import { CardSkeleton } from '@/components/ui/skeletons'
import { useNewsSuggest, useMarketStatus, useMarketOverview, useMarketSentiment, useSearchStocks, useAILatestNews } from '@/lib/hooks/use-queries'
import { useWatchlist } from '@/lib/hooks/use-social-queries'
import { usePredictionBatchScores } from '@/lib/hooks/use-prediction-queries'
import { useCrawlerRecommendations } from '@/lib/hooks/use-intelligence-queries'
import { useStockNames } from '@/lib/hooks/use-stock-queries'
import { Badge } from '@/components/ui/badge'
import { cn, formatStockLabel } from '@/lib/utils'
import { HotStocksPanel } from '@/components/trading/HotStocksPanel'
import {
  Brain,
} from 'lucide-react'
import { Button } from '@/components/ui/button'

const IntelligenceDashboard = dynamic(() => import('@/components/intelligence/widgets/IntelligenceDashboard'), { loading: () => <CardSkeleton className="h-32" /> })
const NewsTab = dynamic(() => import('@/components/intelligence/tabs/NewsTab'), { loading: () => <CardSkeleton className="h-64" /> })
const AIAnalysisTab = dynamic(() => import('@/components/intelligence/tabs/AIAnalysisTab'), { loading: () => <CardSkeleton className="h-64" /> })
const ScannerTab = dynamic(() => import('@/components/intelligence/tabs/ScannerTab'), { loading: () => <div className="p-3 space-y-3"><div className="py-3 px-4"><p className="text-sm font-semibold">종목 스캐너</p></div><CardSkeleton className="h-48" /></div> })
const OpportunitiesTab = dynamic(() => import('@/components/intelligence/tabs/OpportunitiesTab'), { loading: () => <CardSkeleton className="h-64" /> })
const BriefingTab = dynamic(() => import('@/components/intelligence/tabs/BriefingTab'), { loading: () => <div className="p-3 space-y-3"><p className="text-sm font-semibold">AI 일일 마켓 브리핑</p><CardSkeleton className="h-48" /></div> })
const ConsensusTab = dynamic(() => import('@/components/intelligence/tabs/ConsensusTab'), { loading: () => <CardSkeleton className="h-64" /> })
const CalendarTab = dynamic(() => import('@/components/intelligence/tabs/CalendarTab'), { loading: () => <CardSkeleton className="h-64" /> })
const SentimentTrendChart = dynamic(() => import('@/components/intelligence/widgets/SentimentTrendChart'), { loading: () => <CardSkeleton className="h-40" /> })
const ESSentimentTrendWidget = dynamic(() => import('@/components/intelligence/widgets/ESSentimentTrendWidget'), { loading: () => <CardSkeleton className="h-64" /> })
const JournalSearchWidget = dynamic(() => import('@/components/intelligence/widgets/JournalSearchWidget'), { loading: () => <CardSkeleton className="h-48" /> })
const ESAnomalyAlertsWidget = dynamic(() => import('@/components/intelligence/widgets/ESAnomalyAlertsWidget'), { loading: () => <CardSkeleton className="h-48" /> })
const MarketStatsWidget = dynamic(() => import('@/components/intelligence/widgets/MarketStatsWidget'), { loading: () => <CardSkeleton className="h-48" /> })
const WatchlistAISummary = dynamic(() => import('@/components/intelligence/widgets/WatchlistAISummary'), { loading: () => <CardSkeleton className="h-40" /> })
const SignalRadarChart = dynamic(() => import('@/components/intelligence/widgets/SignalRadarChart'), { loading: () => <CardSkeleton className="h-64" /> })
const StockComparisonView = dynamic(() => import('@/components/intelligence/widgets/StockComparisonView'), { loading: () => <CardSkeleton className="h-64" /> })
const ForecastChart = dynamic(() => import('@/components/intelligence/widgets/ForecastChart'), { loading: () => <CardSkeleton className="h-48" /> })
const AnomalyAlertPanel = dynamic(() => import('@/components/intelligence/widgets/AnomalyAlertPanel'), { loading: () => <CardSkeleton className="h-40" /> })
const CandlestickMiniChart = dynamic(() => import('@/components/intelligence/widgets/CandlestickMiniChart'), { loading: () => <CardSkeleton className="h-48" /> })
const InstitutionalFlowChart = dynamic(() => import('@/components/intelligence/widgets/InstitutionalFlowChart'), { loading: () => <CardSkeleton className="h-48" /> })
const MultiTimeframePanel = dynamic(() => import('@/components/intelligence/widgets/MultiTimeframePanel'), { loading: () => <CardSkeleton className="h-40" /> })
const OrderBookDepth = dynamic(() => import('@/components/intelligence/widgets/OrderBookDepth'), { loading: () => <CardSkeleton className="h-48" /> })
const DisclosureTimeline = dynamic(() => import('@/components/intelligence/widgets/DisclosureTimeline'), { loading: () => <CardSkeleton className="h-40" /> })
const VolatilityBand = dynamic(() => import('@/components/intelligence/widgets/VolatilityBand'), { loading: () => <CardSkeleton className="h-24" /> })
const RecommendationsContent = dynamic(() => import('@/app/recommendations/page'), { loading: () => <CardSkeleton className="h-64" /> })
const PredictionContent = dynamic(() => import('@/app/prediction/page'), { loading: () => <CardSkeleton className="h-64" /> })

export default function IntelligencePage() {
  return (
    <ErrorBoundary>
      <Suspense fallback={<CardSkeleton className="h-[calc(100vh-6rem)]" />}>
        <IntelligenceContent />
      </Suspense>
    </ErrorBoundary>
  )
}

function TabErrorFallback({ children }: Readonly<{ children: React.ReactNode }>) {
  return <ErrorBoundary>{children}</ErrorBoundary>
}

function IntelligenceContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const [activeTab, setActiveTab] = useState(searchParams.get('tab') || 'briefing')
  const [searchQuery, setSearchQuery] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')
  const [showSuggest, setShowSuggest] = useState(false)
  const suggestRef = useRef<HTMLDivElement>(null)

  const handleTabChange = useCallback((tab: string) => {
    setActiveTab(tab)
    router.replace(`/intelligence?tab=${tab}`, { scroll: false })
  }, [router])

  // Navigate to AI tab with a symbol for deep analysis
  const handleSelectSymbol = useCallback((symbol: string) => {
    setSearchQuery(symbol)
    handleTabChange('ai')
  }, [handleTabChange])

  // 추천 종목 기반 기본 심볼 (검색어가 없을 때 첫 번째 추천 종목 사용)
  const { data: recommendations } = useCrawlerRecommendations(30)
  const defaultSymbol = useMemo(() => recommendations?.[0]?.symbol || '005930', [recommendations])

  // 종목 상세 분석용 심볼 (종합 영역에서 클릭 시 전환)
  const analysisSymbol = searchQuery || defaultSymbol
  const { data: nameMap } = useStockNames(analysisSymbol ? [analysisSymbol] : [])
  const analysisSymbolName = nameMap?.[analysisSymbol] || ''

  // 종합 영역에서 종목 선택 → 상세 분석 전환
  const handleAnalysisSelect = useCallback((symbol: string) => {
    setSearchQuery(symbol)
  }, [])

  // Debounce search query
  useEffect(() => {
    const t = setTimeout(() => setDebouncedQuery(searchQuery), 300)
    return () => clearTimeout(t)
  }, [searchQuery])

  // Close dropdown on outside click
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (suggestRef.current && !suggestRef.current.contains(e.target as Node)) setShowSuggest(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  // Autocomplete query -- lightweight suggest endpoint
  const { data: suggestions } = useNewsSuggest(debouncedQuery, {
    enabled: debouncedQuery.length >= 2 && activeTab === 'news',
  })

  // Universal symbol search for non-news tabs
  const { data: symbolResults } = useSearchStocks(debouncedQuery, 8, {
    enabled: debouncedQuery.length >= 1 && activeTab !== 'news',
  })

  // Market Pulse data
  const { data: marketStatus } = useMarketStatus({ refetchInterval: 60_000, refetchIntervalInBackground: false })
  const { data: overview } = useMarketOverview({ refetchInterval: 30_000, refetchIntervalInBackground: false })
  const { data: sentiment } = useMarketSentiment({ refetchInterval: 60_000, refetchIntervalInBackground: false })

  // Watchlist integration for AI alerts
  const { data: watchlist } = useWatchlist({ staleTime: 60_000 })
  const watchlistSymbols = useMemo(() => watchlist?.symbols || [], [watchlist])
  const { data: batchScores } = usePredictionBatchScores(watchlistSymbols, 30, {
    enabled: watchlistSymbols.length > 0,
    staleTime: 300_000,
    refetchInterval: 300_000,
    refetchIntervalInBackground: false,
  })

  // Alert badge: count of high-confidence signals in watchlist
  const { data: latestNewsForBadge } = useAILatestNews({ limit: 5, hours: 6 }, { staleTime: 120_000 })
  const alertCounts = useMemo(() => {
    const scores = batchScores || []
    const highConf = scores.filter((s: { confidence?: number }) => (s.confidence ?? 0) >= 0.75).length
    const newNewsCount = latestNewsForBadge?.articles?.length ?? 0
    return {
      'market-news': newNewsCount > 0 ? newNewsCount : 0,
      'ai-analysis': highConf,
    } as Record<string, number>
  }, [batchScores, latestNewsForBadge])

  // ── Two-tier tab grouping — 2 mega-tabs, 3 sub-tabs ─────────
  const INTEL_TAB_GROUPS = [
    { key: 'market-news', label: '시장·뉴스', subs: ['briefing', 'news'] },
    { key: 'ai-analysis', label: 'AI·분석', subs: ['ai'] },
  ] as const

  const INTEL_SUB_META: Record<string, string> = {
    briefing: '브리핑',
    news: '뉴스·공시',
    ai: 'AI 분석',
  }

  const activeMegaTab = INTEL_TAB_GROUPS.find(g => (g.subs as readonly string[]).includes(activeTab))?.key ?? 'market-news'
  const activeGroup = INTEL_TAB_GROUPS.find(g => g.key === activeMegaTab)!

  return (
    <div className="h-[calc(100dvh-3.5rem)] sm:h-[calc(100dvh-4rem)] flex flex-col p-2 gap-2" data-testid="intelligence-page">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between px-2 gap-2">
        <div>
          <div className="text-xl sm:text-2xl font-bold tracking-tight flex items-center gap-2">
            <Brain className="h-5 w-5 sm:h-6 sm:w-6 text-primary" />
            인텔리전스
          </div>
        </div>
        <div className="relative w-full sm:w-auto" ref={suggestRef}>
          <Input
            placeholder={activeTab === 'news' ? '뉴스 검색...' : '종목명 또는 코드 검색...'}
            className="w-full sm:w-64 h-8 text-sm"
            aria-label="검색"
            role="combobox"
            aria-expanded={showSuggest && debouncedQuery.length >= 1}
            aria-autocomplete="list"
            aria-controls="search-suggestions"
            value={searchQuery}
            onChange={(e) => { setSearchQuery(e.target.value); setShowSuggest(true) }}
            onFocus={() => setShowSuggest(true)}
          />
          {/* News Autocomplete Dropdown (news tab only) */}
          {activeTab === 'news' && showSuggest && debouncedQuery.length >= 2 && suggestions && suggestions.suggestions.length > 0 && (
            <div id="search-suggestions" className="absolute top-full mt-1 w-full sm:w-80 z-50 bg-popover border rounded-md shadow-lg max-h-56 overflow-auto">
              <div className="px-2 py-1 text-[10px] text-muted-foreground border-b">
                추천 검색어
              </div>
              {suggestions.suggestions.map((text: string) => (
                <button
                  key={text}
                  className="w-full text-left px-3 py-2 text-xs hover:bg-muted/60 border-b last:border-0"
                  onClick={() => {
                    setSearchQuery(text)
                    setShowSuggest(false)
                  }}
                >
                  <span className="font-medium line-clamp-1">{text}</span>
                </button>
              ))}
            </div>
          )}
          {/* Symbol Search Dropdown with action buttons (non-news tabs) */}
          {activeTab !== 'news' && showSuggest && debouncedQuery.length >= 1 && symbolResults && symbolResults.length > 0 && (
            <div id="search-suggestions" className="absolute top-full mt-1 w-full sm:w-80 z-50 bg-popover border rounded-md shadow-lg max-h-56 overflow-auto">
              <div className="px-2 py-1 text-[10px] text-muted-foreground border-b">
                종목 검색 결과
              </div>
              {symbolResults.map((stock: { symbol: string; name: string }) => (
                <div
                  key={stock.symbol}
                  className="w-full px-3 py-2 text-xs border-b last:border-0 hover:bg-muted/60"
                >
                  <div className="font-medium truncate mb-1">{formatStockLabel(stock.name, stock.symbol)}</div>
                  <div className="flex items-center gap-1">
                    <button
                      className="px-1.5 py-0.5 rounded text-[10px] bg-primary/10 hover:bg-primary/20 text-primary"
                      onClick={() => { handleTabChange('ai'); setSearchQuery(stock.symbol); setShowSuggest(false) }}
                    >
                      AI 분석
                    </button>
                    <button
                      className="px-1.5 py-0.5 rounded text-[10px] bg-blue-500/10 hover:bg-blue-500/20 text-blue-600"
                      onClick={() => { handleTabChange('news'); setSearchQuery(stock.name); setShowSuggest(false) }}
                    >
                      뉴스·공시
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Market Pulse Strip */}
      {(marketStatus || overview || sentiment) && (
        <div className="flex items-center gap-2 sm:gap-3 px-2 py-1.5 bg-muted/30 rounded-md overflow-x-auto scrollbar-thin text-xs">
          {/* Market Status */}
          {marketStatus && (
            <Badge variant={marketStatus.is_trading_day && marketStatus.current_phase === 'trading' ? 'default' : 'secondary'} className="text-[10px] shrink-0">
              {marketStatus.is_trading_day
                ? marketStatus.current_phase === 'trading' ? '🟢 장중' : marketStatus.current_phase === 'pre_market' ? '🟡 장전' : '🔴 장후'
                : '⚪ 휴장'}
            </Badge>
          )}
          {/* Indices */}
          {overview?.indices?.slice(0, 2).map((idx) => (
            <span key={idx.code} className="flex items-center gap-1 shrink-0 tabular-nums">
              <span className="text-muted-foreground">{idx.name}</span>
              <span className={cn('font-medium', idx.changePercent >= 0 ? 'text-green-500' : 'text-red-500')}>
                {Number(idx.changePercent) >= 0 ? '+' : ''}{Number(idx.changePercent || 0).toFixed(2)}%
              </span>
            </span>
          ))}
          {/* Sentiment */}
          {sentiment && (
            <span className="flex items-center gap-1 shrink-0">
              <span className="text-muted-foreground">감성</span>
              <Badge variant={sentiment.overall === 'bullish' ? 'default' : sentiment.overall === 'bearish' ? 'destructive' : 'secondary'} className="text-[10px]">
                {sentiment.overall === 'bullish' ? '🐂 강세' : sentiment.overall === 'bearish' ? '🐻 약세' : '⚖️ 중립'}
              </Badge>
            </span>
          )}
          {/* Top Gainer / Loser from overview */}
          {overview?.topGainers?.[0] && (
            <span className="flex items-center gap-1 shrink-0">
              <span className="text-muted-foreground">상승1위</span>
              <button className="text-green-500 font-medium hover:underline" onClick={() => { setSearchQuery(overview.topGainers[0].symbol); handleTabChange('ai') }}>
                {overview.topGainers[0].name}
              </button>
            </span>
          )}
          {overview?.topLosers?.[0] && (
            <span className="flex items-center gap-1 shrink-0">
              <span className="text-muted-foreground">하락1위</span>
              <button className="text-red-500 font-medium hover:underline" onClick={() => { setSearchQuery(overview.topLosers[0].symbol); handleTabChange('ai') }}>
                {overview.topLosers[0].name}
              </button>
            </span>
          )}
        </div>
      )}

      {/* AI Summary Dashboard */}
      {activeMegaTab === 'market-news' && (
        <IntelligenceDashboard onNavigateTab={handleTabChange} onSelectSymbol={handleSelectSymbol} />
      )}

      {/* Tabs */}
      <div className="flex-1 min-h-0 flex gap-2">
        {/* Main content */}
        <Tabs value={activeTab} onValueChange={handleTabChange} className="flex-1 flex flex-col min-h-0">
        <div className="relative shrink-0 space-y-2">
          {/* Mega-tab selector */}
          <div className="flex gap-1.5 overflow-x-auto scrollbar-thin pb-1 px-2">
            {INTEL_TAB_GROUPS.map(group => (
              <Button
                key={group.key}
                variant={activeMegaTab === group.key ? 'default' : 'outline'}
                size="sm"
                className="shrink-0 text-xs sm:text-sm h-8 sm:h-9 relative"
                onClick={() => handleTabChange(group.subs[0])}
              >
                {group.label}
                {(alertCounts[group.key] ?? 0) > 0 && activeMegaTab !== group.key && (
                  <span className="absolute -top-1 -right-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-red-500 text-[9px] font-bold text-white px-1">
                    {alertCounts[group.key]}
                  </span>
                )}
              </Button>
            ))}
          </div>
          {/* Sub-tab selector */}
          {activeGroup.subs.length > 1 && (
            <TabsList className="w-full justify-start bg-transparent border-b rounded-none px-2 shrink-0 overflow-x-auto overflow-y-hidden scrollbar-thin" aria-label="인텔리전스 탭">
              {activeGroup.subs.map(sub => (
                <TabsTrigger key={sub} value={sub} className="text-xs gap-1 shrink-0 px-2 sm:px-3">
                  {INTEL_SUB_META[sub] ?? sub}
                </TabsTrigger>
              ))}
            </TabsList>
          )}
        </div>

        <TabsContent value="briefing" className="flex-1 overflow-auto mt-0">
          <TabErrorFallback>
            <BriefingTab />
            <SentimentTrendChart />
            <div className="p-3 grid grid-cols-1 lg:grid-cols-2 gap-3">
              <ESSentimentTrendWidget days={14} />
              <ESAnomalyAlertsWidget />
            </div>
          </TabErrorFallback>
        </TabsContent>
        <TabsContent value="news" className="flex-1 overflow-auto mt-0">
          <TabErrorFallback>
            <NewsTab query={searchQuery} onSelectSymbol={handleSelectSymbol} />
            <div className="p-3 space-y-4">
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                <div>
                  <h3 className="text-xs font-semibold text-muted-foreground mb-2 px-1">📅 경제 캘린더</h3>
                  <CalendarTab />
                </div>
                <div>
                  <h3 className="text-xs font-semibold text-muted-foreground mb-2 px-1">📋 공시 타임라인</h3>
                  <DisclosureTimeline symbol={searchQuery || defaultSymbol} />
                </div>
              </div>
            </div>
          </TabErrorFallback>
        </TabsContent>
        <TabsContent value="scanner" className="hidden" />
        <TabsContent value="picks" className="hidden" />
        {/* AI 분석 — 종합 → 종목 상세 플로우 */}
        <TabsContent value="ai" className="flex-1 overflow-auto mt-0">
          <TabErrorFallback>
            {/* ═══ 종합 분석 영역 (종목 불필요) ═══ */}
            <div className="px-3 pt-2 pb-1">
              <h3 className="text-sm font-semibold flex items-center gap-1.5">🎯 종합 분석</h3>
              <p className="text-[10px] text-muted-foreground">종목을 클릭하면 아래 상세 분석이 자동 전환됩니다</p>
            </div>
            <div className="p-3">
              <WatchlistAISummary onSelectSymbol={handleAnalysisSelect} />
            </div>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 px-3 pb-3">
              <div><RecommendationsContent /></div>
              <div><OpportunitiesTab onSelectSymbol={handleAnalysisSelect} /></div>
            </div>
            <div className="px-3 pb-3">
              <ScannerTab onSelectSymbol={handleAnalysisSelect} />
            </div>

            {/* ═══ 종목 상세 분석 영역 (선택된 종목 기반) ═══ */}
            <div className="border-t bg-muted/20">
              <div className="px-3 pt-3 pb-1 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-semibold flex items-center gap-1.5">📌 종목 상세</h3>
                  <Badge variant="outline" className="text-xs font-medium">
                    {formatStockLabel(analysisSymbolName, analysisSymbol)}
                  </Badge>
                </div>
              </div>

              {/* AI 종합분석 */}
              <AIAnalysisTab initialSymbol={analysisSymbol} />

              {/* 컨센서스 */}
              <div className="px-3 pt-4">
                <h3 className="text-xs font-semibold text-muted-foreground flex items-center gap-1.5 mb-2">📊 컨센서스</h3>
              </div>
              <ConsensusTab initialSymbol={analysisSymbol} />

              {/* AI 주가예측 */}
              <div className="px-3 pt-4">
                <h3 className="text-xs font-semibold text-muted-foreground flex items-center gap-1.5 mb-2">📈 AI 주가예측</h3>
              </div>
              <PredictionContent onSelectSymbol={setSearchQuery} />

              {/* 분석 위젯 */}
              <div className="p-3 space-y-3">
                <CandlestickMiniChart symbol={analysisSymbol} />
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <SignalRadarChart symbol={analysisSymbol} />
                  <ForecastChart symbol={analysisSymbol} />
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <VolatilityBand symbol={analysisSymbol} />
                  <OrderBookDepth symbol={analysisSymbol} />
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <AnomalyAlertPanel symbol={analysisSymbol} />
                  <MultiTimeframePanel symbol={analysisSymbol} />
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <JournalSearchWidget />
                  <MarketStatsWidget symbols={[analysisSymbol]} days={30} />
                </div>
                <InstitutionalFlowChart symbol={analysisSymbol} />
                <StockComparisonView onSelectSymbol={handleAnalysisSelect} />
              </div>
            </div>
          </TabErrorFallback>
        </TabsContent>
      </Tabs>

        {/* Hot Stocks Sidebar (desktop only) */}
        <aside className="hidden lg:block w-64 shrink-0">
          <HotStocksPanel
            onSelect={handleSelectSymbol}
            compact={false}
          />
        </aside>
      </div>
    </div>
  )
}
