'use client'

import { Suspense, useMemo, useEffect } from 'react'
import { useSearchParams } from 'next/navigation'
import Link from 'next/link'
import { StatCard } from '@/components/dashboard/stat-card'
import { PortfolioHeatmap } from '@/components/dashboard/portfolio-heatmap'
import { FavoritesWidget } from '@/components/dashboard/favorites-widget'
import { QuickActions } from '@/components/dashboard/quick-actions'
import { TopMovers } from '@/components/dashboard/TopMovers'
import { MarketOverview } from '@/components/dashboard/MarketOverview'
import { CrawlerStatus } from '@/components/dashboard/CrawlerStatus'
import { SparklineChart } from '@/components/dashboard/sparkline-chart'
import { DashboardWidgetGrid } from '@/components/dashboard/dashboard-widget-grid'
import { HotStocksPanel } from '@/components/trading/HotStocksPanel'
import { DashboardSkeleton } from '@/components/ui/skeletons'
import { ErrorBoundary } from '@/components/errors/ErrorBoundary'
import { useServiceStatus } from '@/stores/connection-store'
import { useTradingStore } from '@/stores/trading-store'
import { useRealtimeStore } from '@/stores/realtime-store'
import { useStrategies, useBotStatus, useLatestNews, useEquityCurve, useFilledOrders, useOrderHistory, useMarketSentiment, useStockNames, useUnifiedPositions } from '@/lib/hooks/use-queries'
import { useKisBalance, useKisCcnl, useKisAccountFull } from '@/lib/hooks/use-kis-queries'
import { useLsManagedStocks, useLsWarningStocks } from '@/lib/hooks/use-ls-queries'
import { toast } from 'react-hot-toast'
import {
  Wallet,
  TrendingUp,
  Bot,
  Activity,
  ArrowUpRight,
  ArrowDownRight,
  Clock,
  Newspaper,
  Shield,
  AlertCircle,
  Loader2,
  WifiOff,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { cn, formatStockLabel } from '@/lib/utils'

function DashboardContent() {
  const { setSelectedSymbol } = useTradingStore()
  const realtimeConnected = useRealtimeStore((s) => s.connected)
  const wsState = useServiceStatus('websocket')
  const wsConnected = wsState.status === 'connected'
  const botState = useServiceStatus('tradingBot')
  const { summary: unifiedPortfolio, accountSummary, source: positionSource, isLoading: unifiedLoading, isError: unifiedError } = useUnifiedPositions()
  const portfolioLoading = unifiedLoading
  const { data: strategies } = useStrategies()

  const hasCriticalError = unifiedError

  // Compute derived portfolio summary from unified positions (KIS-priority)
  const portfolioSummary = useMemo(() => {
    const positionsValue = accountSummary.securitiesValue || unifiedPortfolio.totalValue
    const cashBalance = accountSummary.cashBalance
    const totalValue = accountSummary.totalEvaluation || (cashBalance + positionsValue)
    const totalPnl = accountSummary.totalPnL
    const totalPnlPct = unifiedPortfolio.totalPLPercent
    return {
      total_value: totalValue,
      positions_value: positionsValue,
      total_pnl: totalPnl,
      total_pnl_pct: totalPnlPct,
      available_cash: accountSummary.availableCash,
      cash_balance: cashBalance,
      position_count: unifiedPortfolio.positions.length,
    }
  }, [accountSummary, unifiedPortfolio])

  // Fetch recent completed orders for win-rate calculation
  const { data: completedOrders, isError: completedOrdersError, isLoading: completedOrdersLoading } = useFilledOrders(200)

  // Recent trades (last 5)
  const { data: recentOrders, isError: recentOrdersError, isLoading: recentOrdersLoading } = useOrderHistory(5, {
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
  })

  // Market sentiment
  const { data: sentiment, isError: sentimentError, isLoading: sentimentLoading } = useMarketSentiment({
    staleTime: 120_000,
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
  })

  // Bot status for dashboard -- centralized hook, store provides connection state
  const { data: botStatus } = useBotStatus({
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
    enabled: botState.status !== 'disconnected',
  })
  const botStatusLoading = botState.lastChecked === null
  const botStatusError = botState.status === 'disconnected'

  // Latest news for dashboard widget -- centralized hook
  const { data: latestNews, isError: latestNewsError, isLoading: latestNewsLoading } = useLatestNews(1, 48, 5, {
    staleTime: 120_000,
  })

  // Resolve stock names for news article symbols
  const newsSymbols = useMemo(() => {
    if (!latestNews?.articles) return []
    const syms = new Set<string>()
    latestNews.articles.forEach((a) => a.symbols?.forEach((s: string) => syms.add(s)))
    return Array.from(syms)
  }, [latestNews])
  const { data: newsStockNames } = useStockNames(newsSymbols)

  // KIS market data
  const { data: kisBalance } = useKisBalance({ staleTime: 120_000 }) as { data: Record<string, string>[] | undefined }
  const { data: kisCcnl } = useKisCcnl({ staleTime: 60_000 }) as { data: Record<string, string>[] | undefined }
  const { data: kisAccountFull } = useKisAccountFull({ staleTime: 120_000 }) as { data: { positions: Record<string, string>[]; summary: Record<string, string> } | undefined }

  // LS managed/warning stocks
  const { data: managedStocks } = useLsManagedStocks({ staleTime: 300_000 })
  const { data: warningStocks } = useLsWarningStocks({ staleTime: 300_000 })

  const heldSymbolSet = useMemo(() => {
    return new Set(unifiedPortfolio.positions.map(p => p.symbol).filter(Boolean))
  }, [unifiedPortfolio.positions])

  const managedOverlap = useMemo(() => {
    const list = Array.isArray(managedStocks) ? managedStocks : (managedStocks as Record<string, unknown>)?.output1 ? (managedStocks as Record<string, unknown[]>).output1 : []
    return (list as Record<string, string>[]).filter(s => heldSymbolSet.has(s.shcode || s.code || ''))
  }, [managedStocks, heldSymbolSet])

  const warningOverlap = useMemo(() => {
    const list = Array.isArray(warningStocks) ? warningStocks : (warningStocks as Record<string, unknown>)?.output1 ? (warningStocks as Record<string, unknown[]>).output1 : []
    return (list as Record<string, string>[]).filter(s => heldSymbolSet.has(s.shcode || s.code || ''))
  }, [warningStocks, heldSymbolSet])

  // Equity curve for mini sparkline (30 days) -- centralized hook
  const { data: equityCurve } = useEquityCurve(30, {
    staleTime: 300_000,
  })

  const equitySparkData = useMemo(() => {
    if (!equityCurve?.length) return []
    return equityCurve.map((p) => ({ value: p.equity || p.new_balance || p.cash_balance }))
  }, [equityCurve])

  const equityChange = useMemo(() => {
    if (!equityCurve || equityCurve.length < 2) return 0
    const first = equityCurve[0].equity || equityCurve[0].new_balance
    const last = equityCurve.at(-1)!.equity || equityCurve.at(-1)!.new_balance
    return first > 0 ? ((last - first) / first) * 100 : 0
  }, [equityCurve])

  // Calculate win rate + risk/reward from filled SELL orders
  const winRateInfo = useMemo(() => {
    if (!completedOrders || completedOrders.length === 0) return null
    let wins = 0
    let losses = 0
    let totalWinAmount = 0
    let totalLossAmount = 0
    completedOrders.forEach((order) => {
      const fillPrice = order.average_fill_price ?? 0
      const orderPrice = order.price ?? 0
      const isSell = order.side?.toUpperCase() === 'SELL'
      // Only count SELL orders where both prices are meaningful (non-zero)
      if (!isSell || fillPrice <= 0 || orderPrice <= 0) return
      const pnl = fillPrice - orderPrice
      if (pnl > 0) {
        wins++
        totalWinAmount += pnl
      } else if (pnl < 0) {
        losses++
        totalLossAmount += Math.abs(pnl)
      }
    })
    const total = wins + losses
    if (total === 0) return null
    const avgWin = wins > 0 ? totalWinAmount / wins : 0
    const avgLoss = losses > 0 ? totalLossAmount / losses : 0
    const riskReward = avgLoss > 0 ? Number(avgWin / avgLoss).toFixed(1) : null
    return {
      rate: Number((wins / total) * 100).toFixed(1),
      wins,
      losses,
      total,
      riskReward,
    }
  }, [completedOrders])

  // Transform unified positions data for heatmap
  const heatmapData = unifiedPortfolio.positions.map((position) => ({
    symbol: position.symbol,
    name: position.symbolName || undefined,
    value: position.currentPrice * position.quantity,
    change: position.profitLoss,
    changePercent: position.profitLossPercent,
    size: unifiedPortfolio.totalValue > 0 ? (position.currentPrice * position.quantity / unifiedPortfolio.totalValue * 100) : 0,
  }))

  const activeStrategies = strategies?.filter((s) => s.status?.toLowerCase() === 'active').length ?? 0

  // Positions that need attention (big movers)
  const alertPositions = useMemo(() => {
    if (unifiedPortfolio.positions.length === 0) return []
    return unifiedPortfolio.positions
      .filter((p) => Math.abs(p.profitLossPercent) >= 3)
      .sort((a, b) => Math.abs(b.profitLossPercent) - Math.abs(a.profitLossPercent))
      .slice(0, 5)
  }, [unifiedPortfolio.positions])

  return (
    <div className="space-y-4 sm:space-y-6 animate-in fade-in duration-500" data-testid="dashboard-page">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2" data-testid="dashboard-header">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight flex items-center gap-2">
            <Activity className="h-5 w-5 sm:h-6 sm:w-6" />
            대시보드
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">
            돌아오셨군요! 거래 개요입니다.
          </p>
        </div>
        <div className="flex items-center gap-1.5">
          {wsConnected ? (
            <Activity className="h-4 w-4 text-green-500 dark:text-green-400 animate-pulse" />
          ) : (
            <WifiOff className="h-4 w-4 text-amber-500 dark:text-amber-400" />
          )}
          <span
            className={cn(
              "text-xs sm:text-sm",
              wsConnected ? "text-muted-foreground" : "text-amber-600 dark:text-amber-400 font-medium"
            )}
            data-testid="live-indicator"
            role="status"
            aria-live="polite"
          >
            {wsConnected ? '실시간' : '실시간 끊김'}
          </span>
        </div>
      </div>

      {/* Error Banner */}
      {hasCriticalError && (
        <div className="flex items-start sm:items-center gap-3 p-3 sm:p-4 rounded-lg border border-destructive/50 bg-destructive/10 text-destructive">
          <Shield className="h-5 w-5 flex-shrink-0 mt-0.5 sm:mt-0" />
          <div className="flex-1 min-w-0">
            <p className="font-medium text-sm">포트폴리오 데이터를 불러올 수 없습니다</p>
            <p className="text-xs opacity-80 hidden sm:block break-words">일부 항목이 표시되지 않을 수 있습니다. 연결 상태를 확인하고 새로고침해 주세요.</p>
          </div>
          <button
            onClick={() => window.location.reload()}
            className="text-xs font-medium px-3 py-1.5 rounded-md border border-destructive/30 hover:bg-destructive/20 transition-colors shrink-0"
          >
            다시 시도
          </button>
        </div>
      )}

      {/* Portfolio Overview Cards - 2 cols on mobile, 4 cols on desktop */}
      <div data-testid="stats-row">
      <div className="grid gap-3 sm:gap-4 grid-cols-2 md:grid-cols-4 tabular-nums" data-testid="stat-cards">
        <div className="relative">
          <StatCard
            title="총 자산"
            value={unifiedError ? '--' : (portfolioSummary?.total_value ?? 0)}
            prefix={unifiedError ? '' : '₩'}
            icon={<Wallet className="h-5 w-5" />}
            loading={portfolioLoading}
          />
          {equitySparkData.length > 2 && (
            <div className="absolute bottom-2 right-3 w-20 h-8 opacity-60">
              <SparklineChart
                data={equitySparkData}
                color={equityChange >= 0 ? '#22c55e' : '#ef4444'}
              />
            </div>
          )}
        </div>
        <StatCard
          title="오늘 P&L"
          value={unifiedError ? '--' : (portfolioSummary?.total_pnl ?? 0)}
          changePercent={unifiedError ? undefined : portfolioSummary?.total_pnl_pct}
          prefix={unifiedError ? '' : '₩'}
          icon={<TrendingUp className="h-5 w-5" />}
          trend={unifiedError ? 'neutral' : (portfolioSummary?.total_pnl ? (portfolioSummary.total_pnl >= 0 ? 'up' : 'down') : 'neutral')}
          loading={portfolioLoading}
        />
        <StatCard
          title="가용 현금"
          value={unifiedError ? '--' : (portfolioSummary?.available_cash ?? 0)}
          prefix={unifiedError ? '' : '₩'}
          suffix={!unifiedError && portfolioSummary?.total_value && portfolioSummary.available_cash != null
            ? ` (${Number((portfolioSummary.available_cash / portfolioSummary.total_value) * 100).toFixed(0)}%)`
            : ''}
          icon={<Wallet className="h-5 w-5" />}
          loading={portfolioLoading}
        />
        <StatCard
          title="승률"
          value={completedOrdersError ? '--' : (winRateInfo ? `${winRateInfo.rate}%` : 'N/A')}
          icon={<Shield className="h-5 w-5" />}
          loading={completedOrdersLoading}
          suffix={winRateInfo ? ` (${winRateInfo.wins}W/${winRateInfo.losses}L${winRateInfo.riskReward ? ' · R:R '.concat(winRateInfo.riskReward) : ''})` : ''}
        />
      </div>

      </div>

      {/* Main Content Grid: Equity Curve + Portfolio Heatmap */}
      <div className="grid gap-6 md:grid-cols-3">
        {/* Left Column: Equity Curve (30-day) */}
        <div className="md:col-span-2">
          <div className="rounded-lg border bg-card p-4" data-testid="equity-curve-panel">
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-semibold flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-muted-foreground" />
                자산 추이 (30일)
              </h3>
              {equityChange !== 0 && (
                <span className={cn(
                  'text-sm font-medium tabular-nums',
                  equityChange >= 0 ? 'text-green-500' : 'text-red-500'
                )}>
                  {equityChange >= 0 ? '+' : ''}{Number(equityChange).toFixed(1)}%
                </span>
              )}
            </div>
            {equitySparkData.length > 2 ? (
              <div className="h-40">
                <SparklineChart
                  data={equitySparkData}
                  color={equityChange >= 0 ? '#22c55e' : '#ef4444'}
                  className="h-40"
                />
              </div>
            ) : (
              <div className="h-40 flex items-center justify-center text-sm text-muted-foreground">
                자산 추이 데이터가 부족합니다
              </div>
            )}
          </div>
        </div>

        {/* Right Column: Heatmap */}
        <div className="md:col-span-1">
          <PortfolioHeatmap
            data={heatmapData}
            loading={portfolioLoading}
          />
        </div>
      </div>

      {/* Favorites + Hot Stocks + TopMovers Row */}
      <div className="grid gap-6 md:grid-cols-3">
        {/* Left Column: Favorites */}
        <div className="md:col-span-1">
          <FavoritesWidget />
        </div>

        {/* Center Column: Hot Stocks — AI 추천 Top 30 + 보유 종목 */}
        <div className="md:col-span-1">
          <HotStocksPanel compact />
        </div>

        {/* Right Column: TopMovers */}
        <div className="md:col-span-1">
          <TopMovers />
        </div>
      </div>

      {/* Market Overview + Quick Actions Row */}
      <div className="grid gap-6 md:grid-cols-3">
        <div className="md:col-span-2">
          <MarketOverview />

        {/* Inline Sentiment (replaced CrawlerStatus) */}
        <div className="rounded-lg border bg-card" data-testid="market-sentiment">
          <div className="p-4 border-b flex items-center justify-between">
            <h3 className="font-semibold flex items-center gap-2">
              <Newspaper className="h-4 w-4 text-muted-foreground" />
              시장 감성
            </h3>
            <Link href="/market" className="text-xs text-primary hover:underline">모두 보기</Link>
          </div>
          <div className="p-4 space-y-4">
            {sentimentLoading ? (
              <div className="flex justify-center py-4">
                <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
              </div>
            ) : sentimentError ? (
              <div className="text-center text-sm text-destructive py-4">
                <AlertCircle className="h-5 w-5 mx-auto mb-2 opacity-60" />
                <p>감성 데이터를 불러올 수 없습니다</p>
              </div>
            ) : !sentiment ? (
              <div className="text-center text-sm text-muted-foreground py-4">
                감성 데이터가 없습니다
              </div>
            ) : (
              <>
                <div className="flex items-center justify-between">
                  <span className="text-sm text-muted-foreground">종합</span>
                  <Badge variant={
                    sentiment.overall === 'bullish' ? 'default' :
                    sentiment.overall === 'bearish' ? 'destructive' : 'secondary'
                  }>
                    {{
                      bullish: '상승세',
                      bearish: '하락세',
                      neutral: '중립',
                    }[sentiment.overall] || '중립'}
                  </Badge>
                </div>
                {sentiment.fearGreedIndex !== undefined && (
                  <div>
                    <div className="flex items-center justify-between text-sm mb-1">
                      <span className="text-muted-foreground">공포 & 탐욕 지수</span>
                      <span className="font-bold">
                        {sentiment.fearGreedIndex}
                        <span className="ml-1.5 text-xs font-normal text-muted-foreground">
                          {sentiment.fearGreedIndex <= 20 ? '극도의 공포' :
                           sentiment.fearGreedIndex <= 40 ? '공포' :
                           sentiment.fearGreedIndex <= 60 ? '중립' :
                           sentiment.fearGreedIndex <= 80 ? '탐욕' : '극도의 탐욕'}
                        </span>
                      </span>
                    </div>
                    <div
                      className="h-2 bg-muted rounded-full overflow-hidden"
                      role="progressbar"
                      aria-valuenow={sentiment.fearGreedIndex}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-label="공포 & 탐욕 지수"
                    >
                      <div
                        className={cn(
                          'h-full transition-all',
                          sentiment.fearGreedIndex > 60 ? 'bg-green-500' :
                          sentiment.fearGreedIndex > 40 ? 'bg-yellow-500' : 'bg-red-500'
                        )}
                        style={{ width: `${Math.min(sentiment.fearGreedIndex, 100)}%` }}
                      />
                    </div>
                  </div>
                )}
                {sentiment.vix !== undefined && (
                  <div className="flex items-center justify-between text-sm">
                    <span className="text-muted-foreground">VIX</span>
                    <span className={cn(
                      'font-bold',
                      sentiment.vix > 30 ? 'text-red-500 dark:text-red-400' :
                      sentiment.vix > 20 ? 'text-yellow-500 dark:text-yellow-400' : 'text-green-500 dark:text-green-400'
                    )}>
                      {Number(sentiment.vix ?? 0).toFixed(1)}
                    </span>
                  </div>
                )}
                {/* 감성 근거 분석 */}
                <div className="rounded-md bg-muted/50 p-2.5 space-y-1.5 text-xs">
                  <p className="font-medium text-foreground">📊 분석 근거</p>
                  <div className="space-y-0.5 text-muted-foreground">
                    <p>• 상승 종목 비율 {Number(sentiment.bullishPercent ?? 0).toFixed(1)}% / 하락 {Number(sentiment.bearishPercent ?? 0).toFixed(1)}%</p>
                    {sentiment.fearGreedIndex !== undefined && (
                      <p>• 공포탐욕 지수 {sentiment.fearGreedIndex}점 → {
                        sentiment.fearGreedIndex <= 20 ? '극단적 공포 구간으로, 과매도 반등 가능성 존재' :
                        sentiment.fearGreedIndex <= 40 ? '공포 구간으로, 신중한 분할매수 검토 시점' :
                        sentiment.fearGreedIndex <= 60 ? '중립 구간으로, 시장 방향 관망 적절' :
                        sentiment.fearGreedIndex <= 80 ? '탐욕 구간으로, 추격매수 자제하고 리밸런싱 검토' :
                        '극단적 탐욕 구간으로, 차익실현 및 리스크 관리 강화 필요'
                      }</p>
                    )}
                    {sentiment.vix !== undefined && (
                      <p>• VIX {Number(sentiment.vix).toFixed(1)} → {
                        sentiment.vix > 30 ? '변동성 매우 높음, 포지션 축소 권장' :
                        sentiment.vix > 20 ? '변동성 경계 수준, 손절라인 타이트하게 관리' :
                        '변동성 안정, 정상적 매매 환경'
                      }</p>
                    )}
                  </div>
                  <p className="font-medium text-foreground pt-1">💡 투자 가이드</p>
                  <p className="text-muted-foreground">{
                    sentiment.overall === 'bullish'
                      ? '시장 강세 국면입니다. 추세 추종 전략을 유지하되, 과열 신호에 주의하세요.'
                      : sentiment.overall === 'bearish'
                      ? '시장 약세 국면입니다. 현금 비중을 높이고, 방어적 포지션을 고려하세요.'
                      : '시장이 방향성을 찾는 중입니다. 명확한 신호가 나올 때까지 관망이 유리합니다.'
                  }</p>
                </div>
              </>
            )}
          </div>
        </div>
        </div>

        {/* Quick Actions */}
        <div className="md:col-span-1">
          <QuickActions />
        </div>
      </div>

      {/* Warning Banners — per spec: below QuickActions, above DashboardWidgetGrid */}
      {/* Managed / Warning Stock Alerts */}
      {managedOverlap.length > 0 && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/5 p-3 sm:p-4">
          <div className="flex items-center gap-2 mb-1">
            <Shield className="h-4 w-4 text-red-500" />
            <span className="text-sm font-semibold text-red-600">관리종목 보유 경고</span>
          </div>
          <p className="text-xs text-red-500/80">
            {managedOverlap.map(s => s.hname || s.shcode || s.code).join(', ')} — 관리종목 지정으로 매매에 주의하세요.
          </p>
        </div>
      )}
      {warningOverlap.length > 0 && (
        <div className="rounded-lg border border-yellow-500/30 bg-yellow-500/5 p-3 sm:p-4">
          <div className="flex items-center gap-2 mb-1">
            <AlertCircle className="h-4 w-4 text-yellow-500" />
            <span className="text-sm font-semibold text-yellow-600">투자경고 종목 보유</span>
          </div>
          <p className="text-xs text-yellow-500/80">
            {warningOverlap.map(s => s.hname || s.shcode || s.code).join(', ')} — 투자경고 지정 종목입니다.
          </p>
        </div>
      )}

      {/* Activity Row: Sortable Widget Grid */}
      <div data-testid="activity-row">
      <DashboardWidgetGrid
        gridClassName="grid gap-4 sm:gap-6 grid-cols-1 sm:grid-cols-2 lg:grid-cols-3"
        widgets={[
          {
            id: 'recent-trades',
            label: '최근 거래',
            element: (
              <div className="rounded-lg border bg-card" data-testid="recent-trades">
          <div className="p-4 border-b flex items-center justify-between">
            <h3 className="font-semibold flex items-center gap-2">
              <Clock className="h-4 w-4 text-muted-foreground" />
              최근 거래
            </h3>
            <Link href="/terminal" className="text-xs text-primary hover:underline">모두 보기</Link>
          </div>
          <ul className="divide-y list-none" aria-label="최근 거래 목록">
            {recentOrdersLoading ? (
              <div className="p-6 flex justify-center">
                <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
              </div>
            ) : recentOrdersError ? (
              <div className="p-6 text-center text-sm text-destructive">
                <AlertCircle className="h-5 w-5 mx-auto mb-2 opacity-60" />
                <p>거래 데이터를 불러올 수 없습니다</p>
              </div>
            ) : !recentOrders || recentOrders.length === 0 ? (
              kisCcnl && Array.isArray(kisCcnl) && kisCcnl.length > 0 ? (
                kisCcnl.slice(0, 5).map((item: Record<string, string>, i: number) => (
                  <li key={i} className="p-3 flex items-center justify-between hover:bg-muted/50 transition-colors">
                    <div className="flex items-center gap-2">
                      {item.sll_buy_dvsn_cd === '02' ? (
                        <ArrowUpRight className="h-4 w-4 text-green-500 dark:text-green-400" />
                      ) : (
                        <ArrowDownRight className="h-4 w-4 text-red-500 dark:text-red-400" />
                      )}
                      <div className="min-w-0">
                        <p className="text-sm font-medium truncate max-w-[140px] sm:max-w-none">{item.prdt_name || item.pdno || '-'}</p>
                        <p className="text-xs text-muted-foreground">
                          {item.sll_buy_dvsn_cd === '02' ? '매수' : '매도'} · {Number(item.tot_ccld_qty || 0)}주
                        </p>
                      </div>
                    </div>
                    <div className="text-right">
                      <p className="text-sm font-mono">
                        ₩{Math.round(Number(item.avg_prvs || item.ccld_pric || 0)).toLocaleString()}
                      </p>
                      <Badge variant="outline" className="text-xs">체결</Badge>
                    </div>
                  </li>
                ))
              ) : (
              <div className="p-6 text-center text-sm text-muted-foreground">
                <p className="mb-2">최근 주문이 없습니다</p>
                <Link href="/terminal" className="text-primary hover:underline text-xs font-medium">
                  거래하러 가기 {'->'}
                </Link>
              </div>
              )
            ) : (
              recentOrders.slice(0, 5).map((order, i) => (
                <li key={order.id || i} className="p-3 flex items-center justify-between hover:bg-muted/50 transition-colors">
                  <div className="flex items-center gap-2">
                    {order.side?.toUpperCase() === 'BUY' ? (
                      <ArrowUpRight className="h-4 w-4 text-green-500 dark:text-green-400" />
                    ) : (
                      <ArrowDownRight className="h-4 w-4 text-red-500 dark:text-red-400" />
                    )}
                    <div className="min-w-0">
                      <p className="text-sm font-medium truncate max-w-[140px] sm:max-w-none">{formatStockLabel(order.stock_name, order.symbol)}</p>
                      <p className="text-xs text-muted-foreground">
                        {order.side === 'BUY' ? '매수' : order.side === 'SELL' ? '매도' : order.side?.toUpperCase()} · {order.quantity}주
                      </p>
                    </div>
                  </div>
                  <div className="text-right">
                    <p className="text-sm font-mono">
                      ₩{Math.round(Number(order.average_fill_price ?? order.price ?? 0)).toLocaleString()}
                    </p>
                    <Badge variant="outline" className="text-xs">
                      {{
                        PENDING: '대기',
                        SUBMITTED: '접수',
                        PARTIALLY_FILLED: '부분체결',
                        FILLED: '체결',
                        CANCELLED: '취소',
                        REJECTED: '거부',
                        EXPIRED: '만료',
                      }[order.status] || order.status}
                    </Badge>
                  </div>
                </li>
              ))
            )}
          </ul>
        </div>
            ),
          },
          {
            id: 'latest-news',
            label: '최신 뉴스',
            element: (
        <div className="rounded-lg border bg-card" data-testid="latest-news">
          <div className="p-4 border-b flex items-center justify-between">
            <h3 className="font-semibold flex items-center gap-2">
              <Newspaper className="h-4 w-4 text-muted-foreground" />
              최신 뉴스
            </h3>
            <Link href="/intelligence?tab=news" className="text-xs text-primary hover:underline">모두 보기</Link>
          </div>
          <div className="divide-y">
            {latestNewsLoading ? (
              <div className="p-6 flex justify-center">
                <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
              </div>
            ) : latestNewsError ? (
              <div className="p-6 text-center text-sm text-destructive">
                <AlertCircle className="h-5 w-5 mx-auto mb-2 opacity-60" />
                <p>뉴스를 불러올 수 없습니다</p>
              </div>
            ) : !latestNews?.articles || latestNews.articles.length === 0 ? (
              <div className="p-6 text-center text-sm text-muted-foreground">
                <p className="mb-2">최근 뉴스가 없습니다</p>
                <Link href="/intelligence?tab=news" className="text-primary hover:underline text-xs font-medium">
                  뉴스 보기 {'->'}
                </Link>
              </div>
            ) : (
              latestNews.articles.slice(0, 5).map((article) => (
                <a
                  key={article.id}
                  href={article.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="block p-3 hover:bg-muted/50 transition-colors"
                >
                  <p className="text-sm font-medium line-clamp-2">{article.title}</p>
                  {article.summary && (
                    <p className="text-xs text-muted-foreground mt-1 line-clamp-2">{article.summary}</p>
                  )}
                  <div className="flex items-center gap-2 mt-1">
                    <span className="text-xs text-muted-foreground">{article.source}</span>
                    {article.published_at && (
                      <span className="text-xs text-muted-foreground">
                        {new Date(article.published_at).toLocaleDateString('ko-KR', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                      </span>
                    )}
                    {article.sentiment && (
                    <Badge variant={
                      ['positive', 'BULLISH', 'bullish'].includes(article.sentiment) ? 'default' :
                      ['negative', 'BEARISH', 'bearish'].includes(article.sentiment) ? 'destructive' : 'secondary'
                    } className="text-xs h-4 px-1">
                      {['positive', 'BULLISH', 'bullish'].includes(article.sentiment) ? '긍정' :
                       ['negative', 'BEARISH', 'bearish'].includes(article.sentiment) ? '부정' : '중립'}
                    </Badge>
                    )}
                    {article.symbols.length > 0 && (
                      <span className="text-xs text-blue-500 dark:text-blue-400">
                        {article.symbols.slice(0, 2).map((s: string) => formatStockLabel(newsStockNames?.[s], s)).join(', ')}
                      </span>
                    )}
                  </div>
                </a>
              ))
            )}
          </div>
        </div>
            ),
          },
          {
            id: 'bot-status',
            label: '봇 상태',
            element: (
        <div className="rounded-lg border bg-card" data-testid="bot-status">
          <div className="p-4 border-b flex items-center justify-between">
            <h3 className="font-semibold flex items-center gap-2">
              <Shield className="h-4 w-4 text-muted-foreground" />
              봇 상태
            </h3>
            <Link href="/strategy" className="text-xs text-primary hover:underline">모두 보기</Link>
          </div>
          <div className="p-4 space-y-4">
            {botStatusLoading ? (
              <div className="flex justify-center py-4">
                <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
              </div>
            ) : botStatusError ? (
              <div className="text-center text-sm text-destructive py-4">
                <AlertCircle className="h-5 w-5 mx-auto mb-2 opacity-60" />
                <p>봇 상태를 불러올 수 없습니다</p>
              </div>
            ) : !botStatus ? (
              <div className="text-center text-sm text-muted-foreground py-4">
                <Bot className="h-5 w-5 mx-auto mb-2 opacity-40" />
                <p className="mb-2">봇 상태 데이터 없음</p>
                <Link href="/strategy" className="text-primary hover:underline text-xs font-medium">전략 설정하러 가기</Link>
              </div>
            ) : (
            <>
            <div className="flex items-center gap-3">
              <div className={cn(
                'h-3 w-3 rounded-full',
                botStatus?.status === 'running' ? 'bg-green-500 animate-pulse' :
                botStatus?.status === 'error' ? 'bg-red-500 animate-pulse' : 'bg-gray-400'
              )} />
              <span className="font-medium capitalize">
                {{
                  running: '실행 중',
                  stopped: '정지',
                  error: '오류',
                  idle: '대기',
                  initializing: '초기화 중',
                }[botStatus?.status ?? ''] || botStatus?.status || '알 수 없음'}
              </span>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="p-2 rounded bg-muted/50 text-center">
                <p className="text-xs text-muted-foreground">모드</p>
                <p className={cn(
                  'text-sm font-bold',
                  botStatus?.mode === 'live' ? 'text-red-500 dark:text-red-400' : 'text-blue-500 dark:text-blue-400'
                )}>
                  {{
                    live: 'KIS 실전투자',
                    paper: 'KIS 모의투자',
                    local: '로컬 시뮬레이션',
                  }[botStatus?.mode ?? ''] || botStatus?.mode || 'KIS 모의투자'}
                </p>
              </div>
              <div className="p-2 rounded bg-muted/50 text-center">
                <p className="text-xs text-muted-foreground">전략</p>
                <p className="text-sm font-bold">{botStatus?.active_strategies ?? 0}</p>
              </div>
            </div>
            </>
            )}
          </div>
        </div>
            ),
          },
          {
            id: 'kis-market',
            label: '계좌 현황',
            element: (
        <div className="rounded-lg border bg-card" data-testid="kis-market">
          <div className="p-4 border-b flex items-center justify-between">
            <h3 className="font-semibold flex items-center gap-2">
              <Activity className="h-4 w-4 text-muted-foreground" />
              계좌 현황
            </h3>
          </div>
          <div className="p-4 space-y-3">
            {/* 계좌 총 평가 */}
            {kisAccountFull && typeof kisAccountFull === 'object' && (
              <div className="space-y-1">
                {(() => {
                  const summary = kisAccountFull.summary
                  if (!summary || Object.keys(summary).length === 0) return null
                  const totalEvlu = Number(summary.tot_evlu_amt || summary.scts_evlu_amt || 0)
                  const totalPnl = Number(summary.evlu_pfls_smtl_amt || 0)
                  const totalPurchase = Number(summary.pchs_amt_smtl_amt || 0)
                  const pnlRate = Number(summary.evlu_pfls_rt || 0) || (totalPurchase > 0 ? (totalPnl / totalPurchase) * 100 : 0)
                  return (
                    <div className="space-y-0.5">
                      <div className="flex justify-between text-xs">
                        <span className="text-muted-foreground">총 평가금액</span>
                        <span className="font-medium">{Math.round(totalEvlu).toLocaleString()}원</span>
                      </div>
                      <div className="flex justify-between text-xs">
                        <span className="text-muted-foreground">총 손익</span>
                        <span className={cn('font-medium', totalPnl > 0 ? 'text-red-500' : totalPnl < 0 ? 'text-blue-500' : '')}>
                          {totalPnl > 0 ? '+' : ''}{Math.round(totalPnl).toLocaleString()}원 ({pnlRate > 0 ? '+' : ''}{Number(pnlRate).toFixed(2)}%)
                        </span>
                      </div>
                    </div>
                  )
                })()}
              </div>
            )}
            {/* 보유종목 */}
            {kisBalance && Array.isArray(kisBalance) && kisBalance.length > 0 && (
              <div className="space-y-1 pt-2 border-t">
                <p className="text-xs text-muted-foreground font-medium">보유종목</p>
                {kisBalance.slice(0, 5).map((item: Record<string, string>, i: number) => {
                  const pnlRate = Number(item.evlu_pfls_rt || 0)
                  return (
                    <div key={i} className="flex items-center justify-between text-xs">
                      <span className="truncate max-w-[120px]">{item.prdt_name || item.pdno || '-'}</span>
                      <span className={cn('tabular-nums font-medium', pnlRate > 0 ? 'text-red-500' : pnlRate < 0 ? 'text-blue-500' : '')}>
                        {pnlRate > 0 ? '+' : ''}{Number(pnlRate).toFixed(2)}%
                      </span>
                    </div>
                  )
                })}
              </div>
            )}
            {/* 당일 체결 */}
            {kisCcnl && Array.isArray(kisCcnl) && kisCcnl.length > 0 && (
              <div className="space-y-1 pt-2 border-t">
                <p className="text-xs text-muted-foreground font-medium">당일 체결</p>
                {kisCcnl.slice(0, 3).map((item: Record<string, string>, i: number) => (
                  <div key={i} className="flex items-center justify-between text-xs">
                    <span className="truncate max-w-[100px]">{item.prdt_name || item.pdno || '-'}</span>
                    <span className={cn('font-medium', item.sll_buy_dvsn_cd === '02' ? 'text-red-500' : 'text-blue-500')}>
                      {item.sll_buy_dvsn_cd === '02' ? '매수' : '매도'} {Number(item.tot_ccld_qty || 0)}주
                    </span>
                  </div>
                ))}
              </div>
            )}
            {(!kisAccountFull || (!kisAccountFull.summary || Object.keys(kisAccountFull.summary).length === 0)) && (!kisBalance || kisBalance.length === 0) && (
              <p className="text-center text-xs text-muted-foreground py-4">계좌 데이터가 없습니다</p>
            )}
          </div>
        </div>
            ),
          },
        ]}
      />
      </div>

      {/* Position Alerts — big movers that need attention */}
      {alertPositions.length > 0 && (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 sm:p-4" data-testid="position-alerts">
          <div className="flex items-center gap-2 mb-2">
            <AlertCircle className="h-4 w-4 text-amber-500" />
            <span className="text-sm font-semibold">주의 필요 포지션</span>
            <Badge variant="outline" className="text-xs">{alertPositions.length}건</Badge>
          </div>
          <div className="flex flex-wrap gap-2">
            {alertPositions.map((pos) => {
              const pnlPct = Number(pos.profitLossPercent) || 0
              const isUp = pnlPct >= 0
              return (
                <Link
                  key={pos.symbol}
                  href="/terminal"
                  onClick={() => setSelectedSymbol(pos.symbol)}
                  className={cn(
                    'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium transition-colors',
                    isUp
                      ? 'bg-green-500/10 text-green-700 dark:text-green-400 hover:bg-green-500/20'
                      : 'bg-red-500/10 text-red-700 dark:text-red-400 hover:bg-red-500/20'
                  )}
                >
                  {isUp ? <ArrowUpRight className="h-3.5 w-3.5" /> : <ArrowDownRight className="h-3.5 w-3.5" />}
                  <span className="font-semibold">{formatStockLabel(pos.symbolName, pos.symbol)}</span>
                  <span>{isUp ? '+' : ''}{Number(pnlPct).toFixed(1)}%</span>
                </Link>
              )
            })}
          </div>
        </div>
      )}

      {/* Crawler Status */}
      <CrawlerStatus />

    </div>
  )
}

export default function DashboardPage() {
  const searchParams = useSearchParams()

  // Show forbidden toast when redirected from restricted route
  useEffect(() => {
    if (searchParams.get('error') === 'forbidden') {
      toast.error('접근 권한이 없습니다. 관리자에게 문의하세요.', {
        icon: '🔒',
        duration: 4000,
      })
      // Clean URL
      window.history.replaceState(null, '', '/dashboard')
    }
  }, [searchParams])

  return (
    <ErrorBoundary name="DashboardPage">
      <Suspense fallback={<DashboardSkeleton />}>
        <DashboardContent />
      </Suspense>
    </ErrorBoundary>
  )
}
