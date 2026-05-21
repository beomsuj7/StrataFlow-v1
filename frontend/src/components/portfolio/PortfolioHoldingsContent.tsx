'use client';

import React, { useRef, useEffect } from 'react';
import Link from 'next/link';
import { useExportPortfolio } from '@/lib/hooks/use-queries';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import {
    Briefcase,
    TrendingUp,
    TrendingDown,
    DollarSign,
    Loader2,
    AlertCircle,
    ArrowUpRight,
    ArrowDownRight,
    ArrowUpDown,
    BarChart3,
    RefreshCw,
    LineChart as LineChartIcon,
    Sparkles,
    Database,
    Wifi,
    WifiOff,
    LinkIcon,
    Unlink,
    Search,
    ShoppingCart,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { cn, formatCurrency, formatPercent, pnlColor, formatStockLabel } from '@/lib/utils';
import { InlineExportButton } from '@/components/reporting/InlineExportButton';
import { LazyAITradeExplainerModal } from '@/lib/performance';
import {
    ResponsiveContainer,
    AreaChart,
    Area,
    XAxis,
    YAxis,
    CartesianGrid,
    Tooltip,
    PieChart,
    Pie,
    Cell,
    BarChart,
    Bar,
} from 'recharts';
import { format } from 'date-fns';
import type { PortfolioPosition, PortfolioSummary } from '@/types/api-types';
import type { KisMode } from '@/stores/connection-store';

export interface PortfolioHoldingsContentProps {
    portfolio: PortfolioSummary | undefined;
    positions: PortfolioPosition[];
    sortedPositions: PortfolioPosition[];
    sortColumn: string | null;
    sortDirection: 'asc' | 'desc';
    handleSort: (column: string) => void;
    activeEquityData: { date: string; value: number; pnl: number }[];
    activeEquityLoading: boolean;
    activeEquityError: boolean;
    equityPeriod: number;
    setEquityPeriod: (value: number) => void;
    equitySource: 'pnl' | 'balance';
    setEquitySource: (value: 'pnl' | 'balance') => void;
    totalValue: number;
    totalPL: number;
    totalPLPercent: number;
    dayPL: number;
    dayPLPercent: number;
    totalCost: number;
    wsConnected: boolean;
    kisConnected: boolean;
    kisMode: KisMode;
    marketOpen: boolean;
    refetch: () => void;
    isFetching: boolean;
    analytics: {
        sharpeRatio: number;
        sortinoRatio: number;
        maxDD: number;
        winRate: number;
        winDays: number;
        lossDays: number;
        sectorData: { name: string; value: number }[];
        drawdownSeries: { date: string; drawdown: number }[];
        monthlyData: { month: string; pnl: number }[];
    };
    PIE_COLORS: readonly string[];
    positionFilter: string;
    setPositionFilter: (value: string) => void;
    explainerState: {
        isOpen: boolean;
        orderId: string;
        tradeDetails: { symbol: string; side: 'BUY' | 'SELL'; price: number; quantity: number; timestamp: string; strategy?: string };
    };
    setExplainerState: React.Dispatch<React.SetStateAction<PortfolioHoldingsContentProps['explainerState']>>;
}

export function PortfolioHoldingsContent({
    portfolio, positions, sortedPositions, sortColumn, sortDirection, handleSort,
    activeEquityData, activeEquityLoading, activeEquityError,
    equityPeriod, setEquityPeriod, equitySource, setEquitySource,
    totalValue, totalPL, totalPLPercent, dayPL, dayPLPercent, totalCost,
    wsConnected, kisConnected, kisMode, marketOpen, refetch, isFetching, analytics, PIE_COLORS,
    positionFilter, setPositionFilter,
    explainerState, setExplainerState,
}: PortfolioHoldingsContentProps) {
    // Export portfolio mutation (download as file)
    const exportPortfolioMutation = useExportPortfolio();
    // #13: Track previous prices for flash effect
    const prevPricesRef = useRef<Record<string, number>>({});
    const [flashMap, setFlashMap] = React.useState<Record<string, 'up' | 'down'>>({});

    useEffect(() => {
        const newFlash: Record<string, 'up' | 'down'> = {};
        for (const pos of positions) {
            const prev = prevPricesRef.current[pos.symbol];
            if (prev !== undefined && prev !== pos.currentPrice) {
                newFlash[pos.symbol] = pos.currentPrice > prev ? 'up' : 'down';
            }
            prevPricesRef.current[pos.symbol] = pos.currentPrice;
        }
        if (Object.keys(newFlash).length > 0) {
            setFlashMap(newFlash);
            const timer = setTimeout(() => setFlashMap({}), 700);
            return () => clearTimeout(timer);
        }
    }, [positions]);

    return (
        <div className="space-y-6">
            {/* Header */}
            <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2" data-testid="portfolio-header">
                <div>
                    <p className="text-sm text-muted-foreground mt-1 flex items-center gap-2 flex-wrap">
                        실시간 포트폴리오 추적 및 포지션 관리
                        <span className={cn(
                            "inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full",
                            wsConnected
                                ? "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400"
                                : "bg-gray-100 text-gray-500 dark:bg-gray-800 dark:text-gray-400"
                        )}>
                            {wsConnected ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
                            {wsConnected ? "WS 연결" : marketOpen ? "WS 끊김" : "WS 끊김 (폐장)"}
                        </span>
                        <span className={cn(
                            "inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full",
                            kisConnected
                                ? "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400"
                                : (kisMode === 'real' || kisMode === 'paper')
                                    ? "bg-amber-100 text-amber-600 dark:bg-amber-900/30 dark:text-amber-400"
                                    : "bg-red-100 text-red-600 dark:bg-red-900/30 dark:text-red-400"
                        )}>
                            {kisConnected ? <LinkIcon className="h-3 w-3" /> : <Unlink className="h-3 w-3" />}
                            {kisConnected ? "KIS 연결" : (kisMode === 'real' || kisMode === 'paper') ? "KIS 연결 불안정" : "KIS 미설정"}
                        </span>
                    </p>
                </div>
                <div className="flex items-center gap-2">
                    <InlineExportButton
                        label="내보내기"
                        onExport={(format) => exportPortfolioMutation.mutateAsync({ format })}
                    />
                    <Button
                        onClick={() => refetch()}
                        variant="outline"
                        size="sm"
                        disabled={isFetching}
                    >
                        <RefreshCw className={cn("h-4 w-4 mr-2", isFetching && "animate-spin")} />
                        새로고침
                    </Button>
                </div>
            </div>

            {/* KIS 미연결 안내 */}
            {!kisConnected && (kisMode === 'real' || kisMode === 'paper') && (
                <Card className="border-amber-200 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/30">
                    <CardContent className="flex items-center gap-3 py-3 px-4">
                        <AlertCircle className="h-5 w-5 text-amber-600 dark:text-amber-400 shrink-0" />
                        <div>
                            <p className="text-sm font-medium text-amber-800 dark:text-amber-300">KIS API 연결이 일시적으로 불안정합니다</p>
                            <p className="text-xs text-amber-600 dark:text-amber-400">네트워크 상태에 따라 연결이 지연될 수 있습니다. 자동으로 재연결을 시도합니다.</p>
                        </div>
                    </CardContent>
                </Card>
            )}
            {!kisConnected && kisMode !== 'real' && kisMode !== 'paper' && (
                <Card className="border-amber-200 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/30">
                    <CardContent className="flex items-center gap-3 py-3 px-4">
                        <Unlink className="h-5 w-5 text-amber-600 dark:text-amber-400 shrink-0" />
                        <div>
                            <p className="text-sm font-medium text-amber-800 dark:text-amber-300">KIS 증권 API가 연결되지 않았습니다</p>
                            <p className="text-xs text-amber-600 dark:text-amber-400">설정에서 KIS API를 연결하면 실시간 포트폴리오 데이터가 표시됩니다.</p>
                        </div>
                        <Link href="/settings" className="ml-auto shrink-0">
                            <Button size="sm" variant="outline" className="border-amber-300 text-amber-700 hover:bg-amber-100 dark:border-amber-700 dark:text-amber-300 dark:hover:bg-amber-900/50">
                                설정으로 이동
                            </Button>
                        </Link>
                    </CardContent>
                </Card>
            )}

            {/* Summary Cards */}
            <div className="grid gap-3 sm:gap-4 grid-cols-1 sm:grid-cols-2 lg:grid-cols-4">
                {/* Total Value */}
                <Card className="relative overflow-hidden">
                    <div className="absolute inset-0 bg-gradient-to-br from-blue-500/5 to-transparent pointer-events-none" />
                    <CardHeader className="pb-2">
                        <CardDescription className="flex items-center gap-1">
                            <DollarSign className="h-4 w-4 text-blue-500" />
                            총 가치
                        </CardDescription>
                    </CardHeader>
                    <CardContent>
                        <p className="text-xl sm:text-2xl font-bold">{formatCurrency(totalValue)}</p>
                        <p className="text-xs text-muted-foreground mt-1">
                            매입원가: {formatCurrency(totalCost)}
                        </p>
                    </CardContent>
                </Card>

                {/* Total P&L */}
                <Card className="relative overflow-hidden">
                    <div className={cn("absolute inset-0 pointer-events-none", totalPL >= 0 ? "bg-gradient-to-br from-green-500/5 to-transparent" : "bg-gradient-to-br from-red-500/5 to-transparent")} />
                    <CardHeader className="pb-2">
                        <CardDescription className="flex items-center gap-1">
                            <BarChart3 className="h-4 w-4" />
                            총 손익
                        </CardDescription>
                    </CardHeader>
                    <CardContent>
                        <p className={cn("text-xl sm:text-2xl font-bold", pnlColor(totalPL))}>
                            {totalPL >= 0 ? '+' : ''}{formatCurrency(totalPL)}
                        </p>
                        <p className={cn("text-sm font-medium", pnlColor(totalPLPercent))}>
                            {formatPercent(totalPLPercent)}
                        </p>
                    </CardContent>
                </Card>

                {/* Day Change */}
                <Card className="relative overflow-hidden">
                    <div className={cn("absolute inset-0 pointer-events-none", dayPL >= 0 ? "bg-gradient-to-br from-emerald-500/5 to-transparent" : "bg-gradient-to-br from-rose-500/5 to-transparent")} />
                    <CardHeader className="pb-2">
                        <CardDescription className="flex items-center gap-1">
                            {dayPL >= 0 ? (
                                <TrendingUp className="h-4 w-4 text-green-500" />
                            ) : (
                                <TrendingDown className="h-4 w-4 text-red-500" />
                            )}
                            일일 변동
                        </CardDescription>
                    </CardHeader>
                    <CardContent>
                        <p className={cn("text-xl sm:text-2xl font-bold", pnlColor(dayPL))}>
                            {dayPL >= 0 ? '+' : ''}{formatCurrency(dayPL)}
                        </p>
                        <p className={cn("text-sm font-medium", pnlColor(dayPLPercent))}>
                            {formatPercent(dayPLPercent)}
                        </p>
                    </CardContent>
                </Card>

                {/* Positions Count */}
                <Card className="relative overflow-hidden">
                    <div className="absolute inset-0 bg-gradient-to-br from-purple-500/5 to-transparent pointer-events-none" />
                    <CardHeader className="pb-2">
                        <CardDescription>활성 포지션</CardDescription>
                    </CardHeader>
                    <CardContent>
                        <p className="text-xl sm:text-2xl font-bold">{positions.length}</p>
                        <p className="text-xs text-muted-foreground mt-1">
                            {positions.filter((p) => (p.profitLoss ?? 0) >= 0).length} 이익 / {positions.filter((p) => (p.profitLoss ?? 0) < 0).length} 손실
                        </p>
                        {/* #8: Invested vs Cash estimate */}
                        {totalValue > 0 && (() => {
                            const invested = positions.reduce((s, p) => s + p.currentPrice * p.quantity, 0);
                            const cashEst = totalValue - invested;
                            const investedPct = Number(invested / totalValue * 100).toFixed(0);
                            return (
                                <div className="mt-2 w-full">
                                    <div className="flex justify-between text-[10px] text-muted-foreground mb-0.5">
                                        <span>투자 {investedPct}%</span>
                                        <span>현금 {formatCurrency(cashEst > 0 ? cashEst : 0)}</span>
                                    </div>
                                    <div className="h-1.5 rounded-full bg-muted overflow-hidden">
                                        <div className="h-full bg-primary rounded-full" style={{ width: `${Math.min(Number(investedPct), 100)}%` }} />
                                    </div>
                                </div>
                            );
                        })()}
                    </CardContent>
                </Card>
            </div>

            {/* Equity Curve */}
            <Card>
                <CardHeader className="pb-2">
                    <div className="flex items-center justify-between">
                        <div>
                            <CardTitle className="flex items-center gap-2">
                                <LineChartIcon className="h-5 w-5" />
                                에쿼티 커브
                            </CardTitle>
                            <CardDescription>
                                {equitySource === 'pnl' ? '손익 기반 포트폴리오 가치 추이' : '잔고 이력 기반 자산 추이'}
                            </CardDescription>
                        </div>
                        <div className="flex flex-col items-end gap-1.5">
                            {/* Data source toggle */}
                            <div className="flex items-center gap-1">
                                <Button
                                    variant={equitySource === 'pnl' ? 'default' : 'outline'}
                                    size="sm"
                                    className="h-8 sm:h-6 text-[10px] px-2"
                                    onClick={() => setEquitySource('pnl')}
                                >
                                    PnL 기반
                                </Button>
                                <Button
                                    variant={equitySource === 'balance' ? 'default' : 'outline'}
                                    size="sm"
                                    className="h-8 sm:h-6 text-[10px] px-2"
                                    onClick={() => setEquitySource('balance')}
                                >
                                    <Database className="h-3 w-3 mr-1" />
                                    잔고 이력
                                </Button>
                            </div>
                            {/* Period buttons */}
                            <div className="flex items-center gap-1">
                                {[7, 30, 90, 180, 365].map((d) => (
                                    <Button
                                        key={d}
                                        variant={equityPeriod === d ? 'default' : 'outline'}
                                        size="sm"
                                        className="h-9 sm:h-7 text-xs px-2"
                                        onClick={() => setEquityPeriod(d)}
                                    >
                                        {d}일
                                    </Button>
                                ))}
                            </div>
                        </div>
                    </div>
                </CardHeader>
                <CardContent>
                    {activeEquityLoading ? (
                        <div className="flex items-center justify-center h-[250px]">
                            <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
                        </div>
                    ) : activeEquityError ? (
                        <div className="flex flex-col items-center justify-center h-[250px] text-destructive">
                            <AlertCircle className="h-10 w-10 opacity-40 mb-2" />
                            <p className="text-sm">수익률 데이터를 불러올 수 없습니다</p>
                        </div>
                    ) : !activeEquityData || activeEquityData.length === 0 ? (
                        <div className="flex flex-col items-center justify-center h-[250px] text-muted-foreground">
                            <LineChartIcon className="h-10 w-10 opacity-30 mb-2" />
                            <p className="text-sm">이 기간에 대한 손익 내역이 없습니다</p>
                        </div>
                    ) : (
                        <ResponsiveContainer width="100%" height={250}>
                            <AreaChart data={activeEquityData} margin={{ top: 5, right: 10, left: 10, bottom: 0 }}>
                                <defs>
                                    <linearGradient id="equityGradient" x1="0" y1="0" x2="0" y2="1">
                                        <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.3} />
                                        <stop offset="95%" stopColor="#3b82f6" stopOpacity={0} />
                                    </linearGradient>
                                </defs>
                                <CartesianGrid strokeDasharray="3 3" className="stroke-muted" />
                                <XAxis
                                    dataKey="date"
                                    tickFormatter={(v) => {
                                        try { return format(new Date(v), 'MM/dd'); } catch { return v; }
                                    }}
                                    className="text-xs"
                                    tick={{ fontSize: 11 }}
                                />
                                <YAxis
                                    tickFormatter={(v) => `₩${Number(v / 1_000_000).toFixed(1)}M`}
                                    className="text-xs"
                                    tick={{ fontSize: 11 }}
                                    width={70}
                                />
                                <Tooltip
                                    formatter={(value: number) => [`₩${value.toLocaleString('ko-KR')}`, '포트폴리오 가치']}
                                    labelFormatter={(label) => {
                                        try { return format(new Date(label), 'yyyy-MM-dd'); } catch { return label; }
                                    }}
                                    contentStyle={{ borderRadius: '8px', border: '1px solid var(--border)', background: 'var(--card)' }}
                                />
                                <Area
                                    type="monotone"
                                    dataKey="value"
                                    stroke="#3b82f6"
                                    strokeWidth={2}
                                    fill="url(#equityGradient)"
                                />
                            </AreaChart>
                        </ResponsiveContainer>
                    )}
                </CardContent>
            </Card>

            {/* Advanced Analytics Section */}
            {/* Advanced Analytics Section */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 sm:gap-6">
                        {activeEquityLoading && (
                            <Card className="lg:col-span-2">
                                <CardContent className="flex items-center justify-center h-[200px]">
                                    <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
                                </CardContent>
                            </Card>
                        )}
                        {!activeEquityLoading && (
                        <>
                        {/* Risk Metrics */}
                        <Card>
                            <CardHeader>
                                <CardTitle className="text-base">리스크 지표</CardTitle>
                                <CardDescription>포트폴리오 위험 지표</CardDescription>
                            </CardHeader>
                            <CardContent>
                                <div className="grid grid-cols-2 gap-4">
                                    <div className="p-3 rounded-lg bg-muted/50">
                                        <p className="text-xs text-muted-foreground">샤프 비율</p>
                                        <p className={cn("text-xl font-bold",
                                            analytics.sharpeRatio >= 1 ? "text-green-600 dark:text-green-400" : analytics.sharpeRatio >= 0 ? "text-yellow-600 dark:text-yellow-400" : "text-red-600 dark:text-red-400"
                                        )}>
                                            {Number(analytics.sharpeRatio).toFixed(2)}
                                        </p>
                                        <p className="text-xs text-muted-foreground mt-0.5">
                                            {analytics.sharpeRatio >= 2 ? '우수' : analytics.sharpeRatio >= 1 ? '양호' : analytics.sharpeRatio >= 0 ? '보통' : '부진'}
                                        </p>
                                    </div>
                                    <div className="p-3 rounded-lg bg-muted/50">
                                        <p className="text-xs text-muted-foreground">소르티노 비율</p>
                                        <p className={cn("text-xl font-bold",
                                            analytics.sortinoRatio >= 1.5 ? "text-green-600 dark:text-green-400" : analytics.sortinoRatio >= 0 ? "text-yellow-600 dark:text-yellow-400" : "text-red-600 dark:text-red-400"
                                        )}>
                                            {Number(analytics.sortinoRatio).toFixed(2)}
                                        </p>
                                    </div>
                                    <div className="p-3 rounded-lg bg-muted/50">
                                        <p className="text-xs text-muted-foreground">최대 낙폭</p>
                                        <p className={cn("text-xl font-bold",
                                            analytics.maxDD > -10 ? "text-green-600 dark:text-green-400" : analytics.maxDD > -20 ? "text-yellow-600 dark:text-yellow-400" : "text-red-600 dark:text-red-400"
                                        )}>
                                            {Number(analytics.maxDD).toFixed(1)}%
                                        </p>
                                    </div>
                                    <div className="p-3 rounded-lg bg-muted/50">
                                        <p className="text-xs text-muted-foreground">승률 (일별)</p>
                                        <p className={cn("text-xl font-bold",
                                            analytics.winRate >= 55 ? "text-green-600 dark:text-green-400" : analytics.winRate >= 45 ? "text-yellow-600 dark:text-yellow-400" : "text-red-600 dark:text-red-400"
                                        )}>
                                            {Number(analytics.winRate).toFixed(1)}%
                                        </p>
                                        <p className="text-xs text-muted-foreground mt-0.5">
                                            {analytics.winDays}승 / {analytics.lossDays}패
                                        </p>
                                    </div>
                                </div>
                            </CardContent>
                        </Card>

                        {/* Allocation Pie */}
                        <Card>
                            <CardHeader>
                                <CardTitle className="text-base">포지션 배분</CardTitle>
                                <CardDescription>포지션별 포트폴리오 비중</CardDescription>
                            </CardHeader>
                            <CardContent>
                                {analytics.sectorData.length === 0 ? (
                                    <div className="flex items-center justify-center h-[200px] text-muted-foreground text-sm">
                                        표시할 포지션이 없습니다
                                    </div>
                                ) : (
                                    <ResponsiveContainer width="100%" height={200}>
                                        <PieChart>
                                            <Pie
                                                data={analytics.sectorData}
                                                dataKey="value"
                                                nameKey="name"
                                                cx="50%"
                                                cy="50%"
                                                outerRadius={80}
                                                label={({ name, percent }) =>
                                                    `${name.length > 10 ? name.slice(0, 10) + '…' : name} ${Number(percent * 100).toFixed(0)}%`
                                                }
                                                labelLine={false}
                                            >
                                                {analytics.sectorData.map((_, idx) => (
                                                    <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                                                ))}
                                            </Pie>
                                            <Tooltip formatter={(v: number) => formatCurrency(v)} />
                                        </PieChart>
                                    </ResponsiveContainer>
                                )}
                            </CardContent>
                        </Card>

                        {/* Drawdown Chart */}
                        <Card>
                            <CardHeader>
                                <CardTitle className="text-base">낙폭</CardTitle>
                                <CardDescription>고점 대비 최대 하락폭</CardDescription>
                            </CardHeader>
                            <CardContent>
                                {activeEquityError ? (
                                    <div className="flex items-center justify-center h-[180px] text-destructive text-sm">
                                        <AlertCircle className="h-4 w-4 mr-2 opacity-60" />데이터 로드 실패
                                    </div>
                                ) : analytics.drawdownSeries.length <= 1 ? (
                                    <div className="flex items-center justify-center h-[180px] text-muted-foreground text-sm">
                                        데이터 부족
                                    </div>
                                ) : (
                                    <ResponsiveContainer width="100%" height={180}>
                                        <AreaChart data={analytics.drawdownSeries} margin={{ top: 5, right: 10, left: 5, bottom: 0 }}>
                                            <defs>
                                                <linearGradient id="ddGradient" x1="0" y1="0" x2="0" y2="1">
                                                    <stop offset="5%" stopColor="#ef4444" stopOpacity={0.3} />
                                                    <stop offset="95%" stopColor="#ef4444" stopOpacity={0} />
                                                </linearGradient>
                                            </defs>
                                            <CartesianGrid strokeDasharray="3 3" className="stroke-muted" />
                                            <XAxis
                                                dataKey="date"
                                                tickFormatter={(v) => { try { return format(new Date(v), 'MM/dd'); } catch { return v; } }}
                                                tick={{ fontSize: 10 }}
                                            />
                                            <YAxis tickFormatter={(v) => `${Number(v).toFixed(0)}%`} tick={{ fontSize: 10 }} width={45} />
                                            <Tooltip
                                                formatter={(v: number) => [`${Number(v).toFixed(2)}%`, '낙폭']}
                                                labelFormatter={(l) => { try { return format(new Date(l), 'yyyy-MM-dd'); } catch { return l; } }}
                                                contentStyle={{ borderRadius: '8px', border: '1px solid var(--border)', background: 'var(--card)' }}
                                            />
                                            <Area type="monotone" dataKey="drawdown" stroke="#ef4444" fill="url(#ddGradient)" />
                                        </AreaChart>
                                    </ResponsiveContainer>
                                )}
                            </CardContent>
                        </Card>

                        {/* Monthly P&L */}
                        <Card>
                            <CardHeader>
                                <CardTitle className="text-base">월별 손익</CardTitle>
                                <CardDescription>월별 손익 현황</CardDescription>
                            </CardHeader>
                            <CardContent>
                                {activeEquityError ? (
                                    <div className="flex items-center justify-center h-[180px] text-destructive text-sm">
                                        <AlertCircle className="h-4 w-4 mr-2 opacity-60" />데이터 로드 실패
                                    </div>
                                ) : analytics.monthlyData.length === 0 ? (
                                    <div className="flex items-center justify-center h-[180px] text-muted-foreground text-sm">
                                        월별 데이터 없음
                                    </div>
                                ) : (
                                    <ResponsiveContainer width="100%" height={180}>
                                        <BarChart data={analytics.monthlyData} margin={{ top: 5, right: 10, left: 5, bottom: 0 }}>
                                            <CartesianGrid strokeDasharray="3 3" className="stroke-muted" />
                                            <XAxis dataKey="month" tick={{ fontSize: 10 }} />
                                            <YAxis tickFormatter={(v) => `₩${Number(v / 10000).toFixed(0)}만`} tick={{ fontSize: 10 }} width={55} />
                                            <Tooltip
                                                formatter={(v: number) => [formatCurrency(v), '손익']}
                                                contentStyle={{ borderRadius: '8px', border: '1px solid var(--border)', background: 'var(--card)' }}
                                            />
                                            <Bar dataKey="pnl">
                                                {analytics.monthlyData.map((entry, idx) => (
                                                    <Cell key={idx} fill={entry.pnl >= 0 ? '#10b981' : '#ef4444'} />
                                                ))}
                                            </Bar>
                                        </BarChart>
                                    </ResponsiveContainer>
                                )}
                            </CardContent>
                        </Card>
                        </>
                        )}
                    </div>

            {/* Positions Table */}
            <Card>
                <CardHeader>
                    <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
                        <div>
                            <CardTitle>포지션</CardTitle>
                            <CardDescription>실시간 손익 현황이 포함된 모든 보유 포지션</CardDescription>
                        </div>
                        <div className="relative w-full sm:w-64">
                            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
                            <Input
                                placeholder="종목 검색..."
                                value={positionFilter}
                                onChange={(e) => setPositionFilter(e.target.value)}
                                className="pl-8 h-9"
                            />
                        </div>
                    </div>
                </CardHeader>
                <CardContent>
                    {positions.length === 0 ? (
                        <div className="text-center py-12 text-muted-foreground">
                            <Briefcase className="h-12 w-12 mx-auto mb-3 opacity-30" />
                            <p className="text-lg font-medium">보유 포지션이 없습니다</p>
                            <p className="text-sm mb-4">
                                포트폴리오가 비어 있습니다. 거래를 시작하면 포지션이 여기에 표시됩니다.
                            </p>
                            <Link href="/terminal">
                                <Button size="sm">거래 시작</Button>
                            </Link>
                        </div>
                    ) : (
                        <div className="overflow-x-auto">
                            <table className="w-full text-xs sm:text-sm" aria-label="포트폴리오 포지션 목록">
                                <thead>
                                    <tr className="border-b text-muted-foreground">
                                        {[
                                            { key: 'symbol', label: '종목', align: 'text-left' },
                                            { key: 'weight', label: '비중', align: 'text-right' },
                                            { key: 'quantity', label: '수량', align: 'text-right' },
                                            { key: 'avgPrice', label: '평균가', align: 'text-right' },
                                            { key: 'currentPrice', label: '현재가', align: 'text-right' },
                                            { key: 'profitLoss', label: '손익', align: 'text-right' },
                                            { key: 'profitLossPercent', label: '손익률', align: 'text-right' },
                                        ].map(({ key, label, align }) => (
                                            <th
                                                key={key}
                                                scope="col"
                                                role="columnheader"
                                                aria-sort={sortColumn === key ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}
                                                tabIndex={0}
                                                className={cn(align, 'py-3 px-2 font-medium cursor-pointer hover:text-foreground transition-colors select-none')}
                                                onClick={() => handleSort(key)}
                                                onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); handleSort(key); } }}
                                            >
                                                <span className={cn('inline-flex items-center gap-1', align === 'text-right' && 'justify-end')}>
                                                    {label} {sortColumn === key ? (sortDirection === 'asc' ? '▲' : '▼') : <ArrowUpDown className="h-3 w-3 opacity-40" />}
                                                </span>
                                            </th>
                                        ))}
                                        <th scope="col" className="text-center py-3 px-2 font-medium">액션</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {sortedPositions.map((pos, index) => (
                                        <tr key={`${pos.symbol}-${index}`} className={cn("border-b hover:bg-muted/50 transition-colors", flashMap[pos.symbol] === 'up' && "bg-green-50 dark:bg-green-950/20", flashMap[pos.symbol] === 'down' && "bg-red-50 dark:bg-red-950/20")}>
                                            <td className="py-3 px-2">
                                                <Link href={`/terminal?symbol=${pos.symbol}`} className="hover:underline">
                                                    <p className="font-medium">{formatStockLabel(pos.symbolName, pos.symbol)}</p>
                                                </Link>
                                            </td>
                                            <td className="text-right py-3 px-2 font-mono text-muted-foreground">
                                                {totalValue > 0 ? `${Number(pos.currentPrice * pos.quantity / totalValue * 100).toFixed(1)}%` : '-'}
                                            </td>
                                            <td className="text-right py-3 px-2 font-mono">
                                                {pos.quantity.toLocaleString()}
                                            </td>
                                            <td className="text-right py-3 px-2 font-mono">
                                                {formatCurrency(pos.avgPrice)}
                                            </td>
                                            <td className="text-right py-3 px-2 font-mono">
                                                {formatCurrency(pos.currentPrice)}
                                            </td>
                                            <td className={cn(
                                                "text-right py-3 px-2 font-mono font-medium",
                                                pnlColor(pos.profitLoss)
                                            )}>
                                                <div className="flex items-center justify-end gap-1">
                                                    {pos.profitLoss >= 0 ? (
                                                        <ArrowUpRight className="h-3 w-3" />
                                                    ) : (
                                                        <ArrowDownRight className="h-3 w-3" />
                                                    )}
                                                    {pos.profitLoss >= 0 ? '+' : ''}{formatCurrency(pos.profitLoss)}
                                                </div>
                                            </td>
                                            <td className={cn(
                                                "text-right py-3 px-2 font-mono",
                                                pnlColor(pos.profitLossPercent)
                                            )}>
                                                <Badge
                                                    variant={pos.profitLossPercent >= 0 ? "default" : "destructive"}
                                                    className="font-mono text-xs"
                                                >
                                                    {formatPercent(pos.profitLossPercent)}
                                                </Badge>
                                            </td>
                                            <td className="text-center py-3 px-2">
                                                <div className="flex items-center justify-center gap-1">
                                                    <Link href={`/terminal?symbol=${pos.symbol}&side=SELL&qty=${pos.quantity}`}>
                                                        <Button
                                                            variant="ghost"
                                                            size="sm"
                                                            className="h-8 px-2 text-red-500 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-950/30"
                                                            title="터미널에서 매도"
                                                        >
                                                            <ShoppingCart className="h-3.5 w-3.5" />
                                                        </Button>
                                                    </Link>
                                                    <Button
                                                        variant="ghost"
                                                        size="sm"
                                                        className="h-8 w-8 p-0"
                                                        title="AI 매매 설명"
                                                        onClick={() => setExplainerState({
                                                            isOpen: true,
                                                            orderId: `position-${pos.symbol}`,
                                                            tradeDetails: {
                                                                symbol: pos.symbol,
                                                                side: 'BUY',
                                                                price: pos.avgPrice,
                                                                quantity: pos.quantity,
                                                                timestamp: pos.symbol,
                                                            },
                                                        })}
                                                    >
                                                        <Sparkles className="h-3.5 w-3.5 text-purple-500" />
                                                    </Button>
                                                </div>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </CardContent>
            </Card>

            {/* Last Update */}
            {portfolio?.timestamp && (
                <div className="text-center text-xs sm:text-sm text-muted-foreground py-2">
                    마지막 업데이트: {new Date(portfolio.timestamp * 1000).toLocaleString('ko-KR', {
                        year: 'numeric', month: '2-digit', day: '2-digit',
                        hour: '2-digit', minute: '2-digit', second: '2-digit',
                    })}
                </div>
            )}

            {/* AI Trade Explainer Modal */}
            <LazyAITradeExplainerModal
                isOpen={explainerState.isOpen}
                onClose={() => setExplainerState((prev) => ({ ...prev, isOpen: false }))}
                orderId={explainerState.orderId}
                tradeDetails={explainerState.tradeDetails}
            />
        </div>
    );
}
