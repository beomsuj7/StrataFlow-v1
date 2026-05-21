/**
 * Portfolio Page
 * 
 * Overview of all portfolio positions with real-time P&L tracking.
 * Uses portfolioApi.getPortfolio() for data.
 * 
 * Route: /portfolio
 */
'use client';

import React, { useState, useMemo, useCallback, useEffect } from 'react';
import { useSearchParams, useRouter } from 'next/navigation';
import { useQueryClient } from '@tanstack/react-query';
import { usePositionWebSocket, useAccountWebSocket } from '@/lib/hooks/useWebSocket';
import { useEquityCurve, usePnLReport, useUnifiedPositions, usePositions, useAccountSync, usePnLCalendar } from '@/lib/hooks/use-queries';
import { useUserSettingsStore } from '@/stores/user-settings-store';
import { PortfolioHeatmap } from '@/components/portfolio/PortfolioHeatmap';
import { toast } from 'react-hot-toast';
import { useSocket } from '@/lib/socket';
import { useRealtimeStore } from '@/stores/realtime-store';
import { useServiceStatus, useKisMode } from '@/stores/connection-store';
import { Card, CardContent } from '@/components/ui/card';
import { Briefcase, Loader2, AlertCircle, RefreshCw, ChevronLeft, ChevronRight } from 'lucide-react';
import { HotStocksPanel } from '@/components/trading/HotStocksPanel';
import { Button } from '@/components/ui/button';
import { PortfolioHoldingsContent } from '@/components/portfolio/PortfolioHoldingsContent';
import { format, subDays } from 'date-fns';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { useKisCcnl, useKisDailyCcld } from '@/lib/hooks/use-kis-queries';
import { PIE_COLORS, formatStockLabel, cn } from '@/lib/utils';
import dynamic from 'next/dynamic';
import type { PortfolioPosition, PositionResponse } from '@/types/api-types';

// Lazy-load absorbed sub-pages
const RebalancePage = dynamic(() => import('@/components/views/RebalancePage'), { loading: () => <div className="p-6 text-sm text-muted-foreground">리밸런싱 로딩 중...</div> });
const RiskDashboard = dynamic(() => import('@/components/portfolio/RiskDashboard').then(m => ({ default: m.RiskDashboard })), { loading: () => <div className="p-6 text-sm text-muted-foreground">리스크 로딩 중...</div> });
const LazyCorrelationMatrixPanel = dynamic(() => import('@/components/portfolio/CorrelationMatrixPanel').then(m => ({ default: m.CorrelationMatrixPanel })), { loading: () => <div className="p-6 text-sm text-muted-foreground">상관관계 로딩 중...</div> });
const DividendTab = dynamic(() => import('@/components/portfolio/DividendTab'), { loading: () => <div className="p-6 text-sm text-muted-foreground">배당 로딩 중...</div> });
const PortfolioRiskEnhanced = dynamic(() => import('@/components/portfolio/PortfolioRiskEnhanced'), { loading: () => <div className="p-6 text-sm text-muted-foreground">심화 리스크 로딩 중...</div> });
const LazyPnLCalendar = dynamic(() => import('@/components/reporting/PnLCalendar').then(m => ({ default: m.PnLCalendar })), { loading: () => <div className="p-6 text-sm text-muted-foreground">손익 캘린더 로딩 중...</div> });
const LazyExportCenter = dynamic(() => import('@/components/reporting/ExportCenter').then(m => ({ default: m.ExportCenter })), { loading: () => <div className="p-6 text-sm text-muted-foreground">내보내기 센터 로딩 중...</div> });
const LazyFeeAnalysis = dynamic(() => import('@/components/reporting/FeeAnalysis').then(m => ({ default: m.FeeAnalysis })), { loading: () => <div className="p-6 text-sm text-muted-foreground">수수료 분석 로딩 중...</div> });
const LazyInvestmentPnLCalendar = dynamic(() => import('@/components/reporting/InvestmentPnLCalendarView').then(m => ({ default: m.InvestmentPnLCalendarView })), { loading: () => <div className="p-6 text-sm text-muted-foreground">투자 손익 캘린더 로딩 중...</div> });
// ── Two-tier tab grouping — 4 mega-tabs ──────────────
const PORTFOLIO_TAB_GROUPS = [
    { key: 'total-holdings', label: '종합잔고', subs: ['holdings'] },
    { key: 'pnl-performance', label: '손익·성과', subs: ['risk', 'enhanced-risk', 'correlation'] },
    { key: 'reports-analysis', label: '보고서·분석', subs: ['investment-calendar', 'calendar', 'export', 'fees'] },
    { key: 'rights-dividend', label: '권리·배당', subs: ['dividend', 'rebalance'] },
] as const

const PORTFOLIO_SUB_META: Record<string, string> = {
    holdings: '종합잔고',
    risk: '리스크', 'enhanced-risk': '심화분석', correlation: '상관',
    'investment-calendar': '투자 손익 캘린더', calendar: '손익 캘린더', export: '내보내기 센터', fees: '수수료 분석',
    dividend: '배당', rebalance: '리밸런싱',
}

export default function PortfolioPage() {
    const searchParams = useSearchParams();
    const router = useRouter();
    const [activeTab, setActiveTab] = useState<string>(searchParams.get('tab') || 'holdings');
    const queryClient = useQueryClient();
    const { subscribe, unsubscribe } = useSocket();
    const accountNumber = useUserSettingsStore((state) => state.accountNumber);
    const [equityPeriod, setEquityPeriod] = useState<number>(90);
    const [equitySource, setEquitySource] = useState<'pnl' | 'balance'>('pnl');
    const [sortColumn, setSortColumn] = useState<string | null>(null);
    const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('desc');
    const [positionFilter, setPositionFilter] = useState('');
    const [calendarYear, setCalendarYear] = useState(() => new Date().getFullYear());
    const [explainerState, setExplainerState] = useState<{
        isOpen: boolean
        orderId: string
        tradeDetails: { symbol: string; side: 'BUY' | 'SELL'; price: number; quantity: number; timestamp: string; strategy?: string }
    }>({ isOpen: false, orderId: '', tradeDetails: { symbol: '', side: 'BUY', price: 0, quantity: 0, timestamp: '' } });

    // Tab URL sync
    const handleTabChange = useCallback((tab: string) => {
        setActiveTab(tab);
        const url = tab === 'holdings' ? '/portfolio' : `/portfolio?tab=${tab}`;
        router.replace(url, { scroll: false });
    }, [router]);

    // Connection status from centralized store (same source as sidebar)
    const wsStatus = useServiceStatus('websocket');
    const kisStatus = useServiceStatus('kisApi');
    const wsConnected = wsStatus.status === 'connected';
    const kisConnected = kisStatus.status === 'connected';
    const kisMode = useKisMode();

    // Simple KST market-hours check (Mon-Fri 09:00-15:30)
    const marketOpen = useMemo(() => {
        const now = new Date();
        const kstOffset = 9 * 60;
        const localOffset = now.getTimezoneOffset();
        const kstTime = new Date(now.getTime() + (kstOffset + localOffset) * 60000);
        const day = kstTime.getDay();
        if (day === 0 || day === 6) return false;
        const mins = kstTime.getHours() * 60 + kstTime.getMinutes();
        return mins >= 540 && mins < 930;
    }, []);

    // Real-time position updates via WebSocket — invalidate ALL related keys
    const handlePositionEvent = useCallback(() => {
        queryClient.invalidateQueries({ queryKey: ['portfolio'] });
        queryClient.invalidateQueries({ queryKey: ['trading', 'positions'] });
        queryClient.invalidateQueries({ queryKey: ['trading', 'balance'] });
        queryClient.invalidateQueries({ queryKey: ['kis', 'account'] });
    }, [queryClient]);
    usePositionWebSocket({
        onPositionEvent: handlePositionEvent,
    });

    // Real-time account balance updates via WebSocket
    const handleAccountEvent = useCallback(() => {
        queryClient.invalidateQueries({ queryKey: ['portfolio'] });
        queryClient.invalidateQueries({ queryKey: ['trading', 'balance'] });
        queryClient.invalidateQueries({ queryKey: ['kis', 'account'] });
    }, [queryClient]);
    useAccountWebSocket({
        onAccountEvent: handleAccountEvent,
    });

    // Unified positions: KIS priority, DB fallback
    const {
        summary: unifiedSummary,
        accountSummary,
        source: positionSource,
        isLoading,
        isError: error,
        refetch,
    } = useUnifiedPositions();
    const isFetching = isLoading;

    // DB positions for closed position history
    const { data: dbPositions } = usePositions({ refetchInterval: 10000 });
    const closedPositions = useMemo(
        () => ((dbPositions || []) as (PositionResponse & { close_price?: number })[]).filter((p) => p.status === 'CLOSED'),
        [dbPositions],
    );

    // Account sync mutation
    const syncMutation = useAccountSync({
        onSuccess: () => toast.success('계좌 동기화 완료'),
        onError: () => toast.error('계좌 동기화 실패'),
    });

    // PnL calendar data
    const { data: pnlCalendarRaw, isLoading: pnlCalLoading, isError: pnlCalError, refetch: refetchPnlCal } = usePnLCalendar(calendarYear);
    const pnlCalendarMap = useMemo(() => {
        if (!pnlCalendarRaw) return undefined;
        const map = new Map<string, { date: string; pnl: number; trades: number; realized_pnl?: number; unrealized_pnl?: number }>();
        pnlCalendarRaw.forEach((item) => {
            map.set(item.date, { date: item.date, pnl: item.total_pnl, trades: item.trade_count, realized_pnl: item.realized_pnl, unrealized_pnl: item.unrealized_pnl });
        });
        return map;
    }, [pnlCalendarRaw]);

    // Subscribe to WS price updates for all held positions
    const positionSymbols = useMemo(
        () => unifiedSummary.positions.map((p) => p.symbol).filter(Boolean),
        [unifiedSummary.positions],
    );
    useEffect(() => {
        if (positionSymbols.length === 0) return;
        positionSymbols.forEach(subscribe);
        return () => { positionSymbols.forEach(unsubscribe); };
    }, [positionSymbols, subscribe, unsubscribe]);

    // Equity curve: compute dates fresh (no stale useMemo with empty deps)
    const pnlEndDate = format(new Date(), 'yyyy-MM-dd');
    const pnlStartDate = useMemo(() => format(subDays(new Date(), equityPeriod), 'yyyy-MM-dd'), [equityPeriod]);

    // Remove waterfall: let PnL query run regardless of portfolio loading
    const { data: rawPnl, isLoading: equityLoading, isError: equityError } = usePnLReport(
        { start_date: pnlStartDate, end_date: pnlEndDate },
        { enabled: equitySource === 'pnl' },
    );
    const equityData = useMemo(() => {
        if (!rawPnl) return undefined;
        const totalPnl = rawPnl.reduce((sum: number, d: { total_pnl: number }) => sum + d.total_pnl, 0);
        const baseValue = unifiedSummary.totalValue - totalPnl;
        let cumulative = baseValue;
        return rawPnl.map((d: { date: string; total_pnl: number }) => {
            cumulative += d.total_pnl;
            return { date: d.date, value: cumulative, pnl: d.total_pnl };
        });
    }, [rawPnl, unifiedSummary.totalValue]);

    // Balance history equity curve (actual data from DB)
    const { data: balanceEquityData, isLoading: balanceEquityLoading, isError: balanceEquityError } = useEquityCurve(
        equityPeriod,
        { enabled: equitySource === 'balance' },
    );

    // Unified equity data: pick based on source
    const activeEquityData = useMemo(() => {
        if (equitySource === 'balance') {
            return (balanceEquityData ?? []).map((d) => ({
                date: d.date,
                value: d.equity ?? d.new_balance,
                pnl: 0,
            }));
        }
        return equityData ?? [];
    }, [equitySource, equityData, balanceEquityData]);

    const activeEquityLoading = equitySource === 'pnl' ? equityLoading : balanceEquityLoading;
    const activeEquityError = equitySource === 'pnl' ? equityError : balanceEquityError;

    // Granular realtime price selector: only re-render when held symbols change price
    const realtimePrices = useRealtimeStore(
        useCallback((s) => {
            const result: Record<string, { price: number } | undefined> = {};
            for (const sym of positionSymbols) {
                result[sym] = s.prices[sym];
            }
            return result;
        }, [positionSymbols]),
    );

    // Use unified positions (KIS-priority) with realtime price overlay
    const positions = useMemo(() => {
        return unifiedSummary.positions.map((pos: PortfolioPosition) => {
            const rt = realtimePrices[pos.symbol];
            if (!rt || !rt.price) return pos;
            const currentPrice = rt.price;
            const profitLoss = (currentPrice - pos.avgPrice) * pos.quantity;
            const profitLossPercent = pos.avgPrice > 0 ? ((currentPrice - pos.avgPrice) / pos.avgPrice) * 100 : 0;
            return { ...pos, currentPrice, profitLoss, profitLossPercent };
        });
    }, [unifiedSummary.positions, realtimePrices]);

    // Use unified summary values (KIS-priority)
    const totalValue = unifiedSummary.totalValue;
    const totalCost = unifiedSummary.totalCost;
    const totalPL = unifiedSummary.totalPL;
    const totalPLPercent = unifiedSummary.totalPLPercent;
    const dayPL = accountSummary.dayPL;
    const dayPLPercent = accountSummary.dayPLPercent;

    const handleSort = useCallback((column: string) => {
        if (sortColumn === column) {
            setSortDirection(prev => prev === 'asc' ? 'desc' : 'asc');
        } else {
            setSortColumn(column);
            setSortDirection('desc');
        }
    }, [sortColumn]);

    // Filter + sort positions
    const filteredPositions = useMemo(() => {
        if (!positionFilter) return positions;
        const q = positionFilter.toLowerCase();
        return positions.filter((p) =>
            p.symbol.toLowerCase().includes(q) || (p.symbolName || '').toLowerCase().includes(q),
        );
    }, [positions, positionFilter]);

    const sortedPositions = useMemo(() => {
        if (!sortColumn) return filteredPositions;
        return [...filteredPositions].sort((a, b) => {
            let valA: number | string = 0;
            let valB: number | string = 0;
            switch (sortColumn) {
                case 'symbol': valA = a.symbol; valB = b.symbol; break;
                case 'weight': valA = a.currentPrice * a.quantity; valB = b.currentPrice * b.quantity; break;
                case 'quantity': valA = a.quantity; valB = b.quantity; break;
                case 'avgPrice': valA = a.avgPrice; valB = b.avgPrice; break;
                case 'currentPrice': valA = a.currentPrice; valB = b.currentPrice; break;
                case 'profitLoss': valA = a.profitLoss; valB = b.profitLoss; break;
                case 'profitLossPercent': valA = a.profitLossPercent; valB = b.profitLossPercent; break;
                default: return 0;
            }
            if (typeof valA === 'string' && typeof valB === 'string') {
                return sortDirection === 'asc' ? valA.localeCompare(valB) : valB.localeCompare(valA);
            }
            return sortDirection === 'asc' ? (valA as number) - (valB as number) : (valB as number) - (valA as number);
        });
    }, [filteredPositions, sortColumn, sortDirection]);

    // Split analytics: equity-based metrics (don't depend on positions)
    const equityMetrics = useMemo(() => {
        const equitySeries = activeEquityData ?? [];
        const dailyReturns = equitySeries.length > 1
            ? equitySeries.slice(1).map((d, i) => {
                const prev = equitySeries[i].value;
                return prev !== 0 ? (d.value - prev) / prev : 0;
            })
            : [];

        const avgReturn = dailyReturns.length > 0
            ? dailyReturns.reduce((s, r) => s + r, 0) / dailyReturns.length
            : 0;
        const stdDev = dailyReturns.length > 1
            ? Math.sqrt(dailyReturns.reduce((s, r) => s + (r - avgReturn) ** 2, 0) / (dailyReturns.length - 1))
            : 0;
        const sharpeRatio = stdDev > 0 ? (avgReturn / stdDev) * Math.sqrt(252) : 0;

        const downsideDeviation = dailyReturns.length > 1
            ? Math.sqrt(dailyReturns.filter(r => r < 0).reduce((s, r) => s + r ** 2, 0) /
                Math.max(dailyReturns.filter(r => r < 0).length, 1))
            : 0;
        const sortinoRatio = downsideDeviation > 0 ? (avgReturn / downsideDeviation) * Math.sqrt(252) : 0;

        let maxDD = 0;
        let peak = 0;
        const drawdownSeries = equitySeries.map((d) => {
            if (d.value > peak) peak = d.value;
            const dd = peak > 0 ? ((d.value - peak) / peak) * 100 : 0;
            if (dd < maxDD) maxDD = dd;
            return { date: d.date, drawdown: dd };
        });

        const winDays = dailyReturns.filter(r => r > 0).length;
        const lossDays = dailyReturns.filter(r => r < 0).length;
        const winRate = dailyReturns.length > 0 ? (winDays / dailyReturns.length) * 100 : 0;

        const monthlyMap: Record<string, number> = {};
        equitySeries.forEach((d, i) => {
            if (i === 0) return;
            const month = d.date.slice(0, 7);
            monthlyMap[month] = (monthlyMap[month] || 0) + (d.pnl || 0);
        });
        const monthlyData = Object.entries(monthlyMap)
            .map(([month, pnl]) => ({ month, pnl }))
            .slice(-12);

        return { sharpeRatio, sortinoRatio, maxDD, winRate, winDays, lossDays, drawdownSeries, monthlyData };
    }, [activeEquityData]);

    // Position-based analytics (sector data)
    const sectorData = useMemo(() => {
        const sectorMap: Record<string, number> = {};
        positions.forEach((p) => {
            const sector = formatStockLabel(p.symbolName, p.symbol);
            sectorMap[sector] = (sectorMap[sector] || 0) + (p.currentPrice * p.quantity);
        });
        return Object.entries(sectorMap)
            .map(([name, value]) => ({ name, value }))
            .sort((a, b) => b.value - a.value)
            .slice(0, 8);
    }, [positions]);

    const analytics = useMemo(() => ({
        ...equityMetrics,
        sectorData,
    }), [equityMetrics, sectorData]);

    if (isLoading) {
        return (
            <div className="flex items-center justify-center min-h-[50vh]" data-testid="portfolio-page">
                <div className="text-center space-y-3">
                    <Loader2 className="h-8 w-8 sm:h-10 sm:w-10 animate-spin mx-auto text-muted-foreground" />
                    <p className="text-muted-foreground">포트폴리오 데이터 불러오는 중...</p>
                </div>
            </div>
        );
    }

    if (error) {
        return (
            <div className="flex items-center justify-center min-h-[50vh]" data-testid="portfolio-page">
                <Card className="max-w-md w-full">
                    <CardContent className="p-4 sm:p-6 text-center space-y-4">
                        <AlertCircle className="h-10 w-10 text-red-500 mx-auto" />
                        <h2 className="text-xl font-semibold">포트폴리오를 불러오지 못했습니다</h2>
                        <p className="text-sm text-muted-foreground">
                            포트폴리오 서비스에 연결할 수 없습니다.
                        </p>
                        <Button onClick={() => refetch()} variant="outline">
                            <RefreshCw className="h-4 w-4 mr-2" />
                            다시 시도
                        </Button>
                    </CardContent>
                </Card>
            </div>
        );
    }

    return (
        <div className="flex gap-4">
        <div className="flex-1 min-w-0 space-y-4 sm:space-y-6 animate-in fade-in duration-500" data-testid="portfolio-page">
            {/* Header */}
            <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
                <div>
                    <h1 className="text-xl sm:text-2xl font-bold tracking-tight flex items-center gap-2">
                        <Briefcase className="h-5 w-5 sm:h-6 sm:w-6" />
                        포트폴리오
                    </h1>
                    <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">보유 자산 현황 및 리스크 관리</p>
                </div>
                <Button
                    onClick={() => syncMutation.mutate({ account_number: accountNumber })}
                    disabled={syncMutation.isPending || !accountNumber}
                    variant="outline"
                    size="sm"
                >
                    <RefreshCw className={cn("h-4 w-4 mr-1.5", syncMutation.isPending && "animate-spin")} />
                    {syncMutation.isPending ? '동기화 중...' : '계좌 동기화'}
                </Button>
            </div>

            {/* KIS API 미연결 경고 */}
            {!kisConnected && (kisMode === 'real' || kisMode === 'paper') && (
                <div className="flex items-center gap-2 p-3 rounded-lg border border-amber-300 bg-amber-50 dark:border-amber-700 dark:bg-amber-950/30 text-amber-800 dark:text-amber-300 text-sm">
                    <AlertCircle className="h-4 w-4 shrink-0" />
                    <span>KIS API 일시적 연결 불안정 — 네트워크 상태에 따라 포트폴리오 데이터가 최신이 아닐 수 있습니다. 자동으로 재연결을 시도합니다.</span>
                </div>
            )}
            {!kisConnected && kisMode !== 'real' && kisMode !== 'paper' && (
                <div className="flex items-center gap-2 p-3 rounded-lg border border-amber-300 bg-amber-50 dark:border-amber-700 dark:bg-amber-950/30 text-amber-800 dark:text-amber-300 text-sm">
                    <AlertCircle className="h-4 w-4 shrink-0" />
                    <span>KIS 증권 API가 설정되지 않았습니다 — 설정에서 API를 연결하면 실시간 포트폴리오 데이터를 조회할 수 있습니다.</span>
                </div>
            )}


            {/* Tab Navigation */}
            <Tabs value={activeTab} onValueChange={handleTabChange} className="space-y-4 sm:space-y-6">
                {/* Mega-tab selector */}
                <div className="space-y-2">
                    <div className="flex gap-1.5 overflow-x-auto scrollbar-thin pb-1">
                        {PORTFOLIO_TAB_GROUPS.map(group => {
                            const isActive = (group.subs as readonly string[]).includes(activeTab)
                            return (
                                <Button key={group.key} variant={isActive ? 'default' : 'outline'} size="sm" className="shrink-0 text-xs sm:text-sm h-8 sm:h-9" onClick={() => handleTabChange(group.subs[0])}>
                                    {group.label}
                                </Button>
                            )
                        })}
                    </div>
                    {/* Sub-tab selector */}
                    {(() => {
                        const group = PORTFOLIO_TAB_GROUPS.find(g => (g.subs as readonly string[]).includes(activeTab))
                        if (!group || group.subs.length <= 1) return null
                        return (
                            <TabsList className="w-full justify-start overflow-x-auto overflow-y-hidden scrollbar-thin">
                                {group.subs.map(sub => (
                                    <TabsTrigger key={sub} value={sub} className="flex items-center gap-1 shrink-0 text-xs sm:text-sm px-2 sm:px-3">
                                        <span>{PORTFOLIO_SUB_META[sub] ?? sub}</span>
                                    </TabsTrigger>
                                ))}
                            </TabsList>
                        )
                    })()}
                </div>

                <TabsContent value="holdings" className="mt-0 space-y-6">
                    <PortfolioHoldingsContent
                        portfolio={unifiedSummary}
                        positions={positions}
                        sortedPositions={sortedPositions}
                        sortColumn={sortColumn}
                        sortDirection={sortDirection}
                        handleSort={handleSort}
                        activeEquityData={activeEquityData}
                        activeEquityLoading={activeEquityLoading}
                        activeEquityError={activeEquityError}
                        equityPeriod={equityPeriod}
                        setEquityPeriod={setEquityPeriod}
                        equitySource={equitySource}
                        setEquitySource={setEquitySource}
                        totalValue={totalValue}
                        totalPL={totalPL}
                        totalPLPercent={totalPLPercent}
                        dayPL={dayPL}
                        dayPLPercent={dayPLPercent}
                        totalCost={totalCost}
                        wsConnected={wsConnected}
                        kisConnected={kisConnected}
                        kisMode={kisMode}
                        marketOpen={marketOpen}
                        refetch={refetch}
                        isFetching={isFetching}
                        analytics={analytics}
                        PIE_COLORS={PIE_COLORS}
                        positionFilter={positionFilter}
                        setPositionFilter={setPositionFilter}
                        explainerState={explainerState}
                        setExplainerState={setExplainerState}
                    />

                    {/* KIS 체결내역 */}
                    <KisBalanceTab />

                    {/* 청산 포지션 & 히트맵 */}
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                        <ClosedPositionsSection positions={closedPositions} />
                        <Card>
                            <CardContent className="pt-4">
                                <PortfolioHeatmap />
                            </CardContent>
                        </Card>
                    </div>
                </TabsContent>

                <TabsContent value="risk" className="mt-0">
                    <RiskDashboard />
                </TabsContent>

                <TabsContent value="investment-calendar" className="mt-0">
                    <LazyInvestmentPnLCalendar />
                </TabsContent>

                <TabsContent value="calendar" className="mt-0 space-y-4">
                    <div className="flex items-center justify-center gap-4">
                        <Button variant="outline" size="icon" onClick={() => setCalendarYear(y => y - 1)} disabled={calendarYear <= 2020}>
                            <ChevronLeft className="h-4 w-4" />
                        </Button>
                        <span className="text-lg font-semibold min-w-[5ch] text-center">{calendarYear}</span>
                        <Button variant="outline" size="icon" onClick={() => setCalendarYear(y => y + 1)} disabled={calendarYear >= new Date().getFullYear()}>
                            <ChevronRight className="h-4 w-4" />
                        </Button>
                        <Button variant="ghost" size="icon" onClick={() => refetchPnlCal()} aria-label="손익 데이터 새로고침">
                            <RefreshCw className="h-4 w-4" />
                        </Button>
                    </div>
                    {pnlCalLoading ? (
                        <div className="flex items-center justify-center py-12">
                            <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
                            <span className="ml-3 text-muted-foreground">손익 데이터 불러오는 중...</span>
                        </div>
                    ) : pnlCalError ? (
                        <div className="flex flex-col items-center justify-center py-12">
                            <AlertCircle className="w-10 h-10 text-destructive/60 mb-3" />
                            <p className="font-medium text-destructive mb-2">손익 데이터를 불러오지 못했습니다</p>
                            <Button variant="outline" onClick={() => refetchPnlCal()}>
                                <RefreshCw className="w-4 h-4 mr-2" />
                                다시 시도
                            </Button>
                        </div>
                    ) : (
                        <LazyPnLCalendar data={pnlCalendarMap} />
                    )}
                </TabsContent>

                <TabsContent value="export" className="mt-0">
                    <LazyExportCenter />
                </TabsContent>

                <TabsContent value="fees" className="mt-0">
                    <LazyFeeAnalysis />
                </TabsContent>

                <TabsContent value="correlation" className="mt-0">
                    <LazyCorrelationMatrixPanel symbols={positionSymbols} />
                </TabsContent>

                <TabsContent value="rebalance" className="mt-0">
                    <RebalancePage />
                </TabsContent>

                <TabsContent value="dividend" className="mt-0">
                    <DividendTab />
                </TabsContent>

                <TabsContent value="enhanced-risk" className="mt-0">
                    <PortfolioRiskEnhanced />
                </TabsContent>
            </Tabs>
        </div>
        {/* Hot Stocks Sidebar (desktop only) */}
        <aside className="hidden lg:block w-64 shrink-0 sticky top-4 self-start">
          <HotStocksPanel filter="positions" compact />
        </aside>
        </div>
    );
}

/* =========== KIS Balance Tab =========== */

function KisBalanceTab() {
    const { data: kisCcnl, isLoading: ccnlLoading } = useKisCcnl() as { data: Record<string, string>[] | undefined; isLoading: boolean };
    const { data: kisCcld, isLoading: ccldLoading } = useKisDailyCcld() as { data: Record<string, string>[] | undefined; isLoading: boolean };
    const [sub, setSub] = React.useState<'ccnl' | 'ccld'>('ccnl');

    return (
        <Card>
            <CardContent className="pt-4 space-y-3">
                <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold">KIS 체결 내역</h3>
                    <div className="flex items-center gap-1">
                        {(['ccnl', 'ccld'] as const).map((key) => (
                            <Button
                                key={key}
                                variant={sub === key ? 'default' : 'ghost'}
                                size="sm"
                                className="text-xs h-7"
                                onClick={() => setSub(key)}
                            >
                                {key === 'ccnl' ? '체결내역' : '일별체결'}
                            </Button>
                        ))}
                    </div>
                </div>

                {sub === 'ccnl' && (
                    ccnlLoading ? <div className="space-y-2">{Array.from({ length: 5 }).map((_, i) => <div key={i} className="h-8 bg-muted animate-pulse rounded" />)}</div>
                    : kisCcnl?.length ? (
                        <div className="overflow-x-auto">
                            <table className="w-full text-xs">
                                <thead>
                                    <tr className="border-b text-muted-foreground">
                                        <th className="py-2 text-left font-medium">종목</th>
                                        <th className="py-2 text-left font-medium">구분</th>
                                        <th className="py-2 text-right font-medium">수량</th>
                                        <th className="py-2 text-right font-medium">체결가</th>
                                        <th className="py-2 text-right font-medium">체결시간</th>
                                    </tr>
                                </thead>
                                <tbody className="divide-y">
                                    {kisCcnl.map((row: Record<string, string>, i: number) => (
                                        <tr key={i} className="hover:bg-muted/40">
                                            <td className="py-1.5">{row.prdt_name || row.hts_kor_isnm || '-'}</td>
                                            <td className={`py-1.5 ${row.sll_buy_dvsn_cd === '01' || row.sll_buy_dvsn_cd_name?.includes('매도') || row.sll_buy_dvsn_nm?.includes('매도') ? 'text-blue-500' : 'text-red-500'}`}>
                                                {row.sll_buy_dvsn_cd_name || row.sll_buy_dvsn_nm || (row.sll_buy_dvsn_cd === '01' ? '매도' : '매수')}
                                            </td>
                                            <td className="py-1.5 text-right tabular-nums">{Number(row.tot_ccld_qty || row.ord_qty || row.ccld_qty || 0).toLocaleString()}</td>
                                            <td className="py-1.5 text-right tabular-nums">{Math.round(Number(row.avg_prvs || row.ccld_pric || 0)).toLocaleString()}</td>
                                            <td className="py-1.5 text-right">{row.ord_tmd || row.ccld_tmd || '-'}</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    ) : <div className="text-center py-8"><p className="text-sm text-muted-foreground mb-2">체결 내역이 없습니다</p><p className="text-xs text-muted-foreground">당일 체결된 주문이 없거나 KIS API 연동이 필요합니다.</p></div>
                )}

                {sub === 'ccld' && (
                    ccldLoading ? <div className="space-y-2">{Array.from({ length: 5 }).map((_, i) => <div key={i} className="h-8 bg-muted animate-pulse rounded" />)}</div>
                    : kisCcld?.length ? (
                        <div className="overflow-x-auto">
                            <table className="w-full text-xs">
                                <thead>
                                    <tr className="border-b text-muted-foreground">
                                        <th className="py-2 text-left font-medium">종목</th>
                                        <th className="py-2 text-left font-medium">구분</th>
                                        <th className="py-2 text-right font-medium">체결수량</th>
                                        <th className="py-2 text-right font-medium">체결단가</th>
                                        <th className="py-2 text-right font-medium">체결금액</th>
                                    </tr>
                                </thead>
                                <tbody className="divide-y">
                                    {kisCcld.map((row: Record<string, string>, i: number) => (
                                        <tr key={i} className="hover:bg-muted/40">
                                            <td className="py-1.5">{row.prdt_name || row.hts_kor_isnm || '-'}</td>
                                            <td className={`py-1.5 ${row.sll_buy_dvsn_cd === '01' ? 'text-blue-500' : 'text-red-500'}`}>
                                                {row.sll_buy_dvsn_cd_name || row.sll_buy_dvsn_nm || (row.sll_buy_dvsn_cd === '01' ? '매도' : '매수')}
                                            </td>
                                            <td className="py-1.5 text-right tabular-nums">{Number(row.tot_ccld_qty || row.ccld_qty || 0).toLocaleString()}</td>
                                            <td className="py-1.5 text-right tabular-nums">{Math.round(Number(row.avg_prvs || row.ccld_pric || 0)).toLocaleString()}</td>
                                            <td className="py-1.5 text-right tabular-nums">{Math.round(Number(row.tot_ccld_amt || row.ccld_amt || 0)).toLocaleString()}</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    ) : <div className="text-center py-8"><p className="text-sm text-muted-foreground mb-2">일별 체결 내역이 없습니다</p><p className="text-xs text-muted-foreground">최근 체결된 거래가 없거나 KIS API 연동이 필요합니다.</p></div>
                )}
            </CardContent>
        </Card>
    );
}

/* =========== Closed Positions Section =========== */

function ClosedPositionsSection({ positions }: { positions: (PositionResponse & { close_price?: number })[] }) {
    if (positions.length === 0) {
        return (
            <Card>
                <CardContent className="pt-4">
                    <h3 className="text-sm font-semibold mb-3">청산 포지션</h3>
                    <p className="text-sm text-muted-foreground text-center py-6">오늘 청산된 포지션이 없습니다</p>
                </CardContent>
            </Card>
        );
    }

    return (
        <Card>
            <CardContent className="pt-4 space-y-3">
                <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold">청산 포지션</h3>
                    <span className="text-xs text-muted-foreground">{positions.length}건</span>
                </div>
                <div className="space-y-2 max-h-[300px] overflow-y-auto">
                    {positions.map((pos) => {
                        const pnl = Number(pos.realized_pnl ?? 0);
                        const days = pos.created_at && pos.updated_at
                            ? Math.max(1, Math.round((new Date(pos.updated_at).getTime() - new Date(pos.created_at).getTime()) / 86_400_000))
                            : null;
                        return (
                            <div key={pos.id} className="flex items-center justify-between p-2.5 rounded-lg bg-muted/40 hover:bg-muted/70 transition-colors">
                                <div>
                                    <p className="text-sm font-medium">{formatStockLabel(pos.name, pos.symbol)}</p>
                                    <p className="text-xs text-muted-foreground">
                                        {pos.quantity}주 @ {Number(pos.average_price ?? 0).toLocaleString('ko-KR')}원
                                        {days && <span className="ml-1.5 opacity-60">· {days}일</span>}
                                    </p>
                                </div>
                                <div className="text-right">
                                    <p className={cn("text-sm font-semibold tabular-nums", pnl >= 0 ? 'text-green-500' : 'text-red-500')}>
                                        {pnl >= 0 ? '+' : ''}{Math.abs(pnl).toLocaleString('ko-KR')}원
                                    </p>
                                    {pos.close_price != null && (
                                        <p className="text-xs text-muted-foreground">청산 {Number(pos.close_price).toLocaleString('ko-KR')}</p>
                                    )}
                                </div>
                            </div>
                        );
                    })}
                </div>
            </CardContent>
        </Card>
    );
}
