/**
 * Investment PnL Calendar View
 *
 * 투자 손익 캘린더 종합 뷰 — 4개 섹션으로 구성:
 * 1. 거래별 상세 손익 테이블
 * 2. 일자별 손익 캘린더 (색상 구분, 누적 손익/수익률)
 * 3. 월별 요약 테이블
 * 4. 포트폴리오 요약 카드
 *
 * FE-06: 종목코드 직접 표시 금지 — formatStockLabel 사용
 */
'use client';

import React, { useState, useMemo } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip';
import {
  ChevronLeft,
  ChevronRight,
  Calendar as CalendarIcon,
  TrendingUp,
  TrendingDown,
  BarChart3,
  Briefcase,
  RefreshCw,
  Loader2,
  AlertCircle,
  ArrowUpDown,
} from 'lucide-react';
import { cn, formatStockLabel } from '@/lib/utils';
import { useInvestmentPnLCalendar } from '@/lib/hooks/use-queries';
import { format, subMonths, subYears } from 'date-fns';
import type {
  InvestmentPnLCalendar,
  TradeDetailItem,
  DailyPnLCalendarItem,
  MonthlySummaryItem,
  PortfolioPnLSummary,
} from '@/types/api-types';

// ── Utility: 숫자 포맷 (천 단위 콤마, +/− 표시) ──

function fmtKRW(value: number, showSign = true): string {
  const prefix = showSign ? (value >= 0 ? '+' : '') : '';
  return `${prefix}₩${Math.abs(value).toLocaleString('ko-KR')}`;
}

function fmtPct(value: number): string {
  const sign = value >= 0 ? '+' : '';
  return `${sign}${Math.round(value)}%`;
}

function pnlClass(value: number): string {
  if (value > 0) return 'text-green-600 dark:text-green-400';
  if (value < 0) return 'text-red-600 dark:text-red-400';
  return 'text-muted-foreground';
}

// ── 날짜 범위 프리셋 ──

const DATE_PRESETS = [
  { label: '1개월', getValue: () => ({ start: format(subMonths(new Date(), 1), 'yyyy-MM-dd'), end: format(new Date(), 'yyyy-MM-dd') }) },
  { label: '3개월', getValue: () => ({ start: format(subMonths(new Date(), 3), 'yyyy-MM-dd'), end: format(new Date(), 'yyyy-MM-dd') }) },
  { label: '6개월', getValue: () => ({ start: format(subMonths(new Date(), 6), 'yyyy-MM-dd'), end: format(new Date(), 'yyyy-MM-dd') }) },
  { label: '1년', getValue: () => ({ start: format(subYears(new Date(), 1), 'yyyy-MM-dd'), end: format(new Date(), 'yyyy-MM-dd') }) },
  { label: '전체', getValue: () => ({ start: undefined, end: undefined }) },
] as const;

// ═══════════════════════════════════════════════════════════════════════
// Main Component
// ═══════════════════════════════════════════════════════════════════════

interface InvestmentPnLCalendarViewProps {
  className?: string;
}

export function InvestmentPnLCalendarView({ className }: InvestmentPnLCalendarViewProps) {
  const [dateRange, setDateRange] = useState<{ start?: string; end?: string }>({});
  const [activePreset, setActivePreset] = useState(4); // '전체' default

  const { data, isLoading, isError, refetch } = useInvestmentPnLCalendar({
    start_date: dateRange.start,
    end_date: dateRange.end,
  });

  const handlePreset = (idx: number) => {
    setActivePreset(idx);
    const range = DATE_PRESETS[idx].getValue();
    setDateRange({ start: range.start, end: range.end });
  };

  if (isLoading) {
    return (
      <div className={cn("flex items-center justify-center py-16", className)}>
        <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
        <span className="ml-3 text-muted-foreground">투자 손익 데이터 분석 중...</span>
      </div>
    );
  }

  if (isError) {
    return (
      <div className={cn("flex flex-col items-center justify-center py-16", className)}>
        <AlertCircle className="w-10 h-10 text-destructive/60 mb-3" />
        <p className="font-medium text-destructive mb-2">데이터를 불러오지 못했습니다</p>
        <Button variant="outline" onClick={() => refetch()}>
          <RefreshCw className="w-4 h-4 mr-2" /> 다시 시도
        </Button>
      </div>
    );
  }

  const cal = data ?? {
    trade_details: [],
    daily_calendar: [],
    monthly_summary: [],
    portfolio_summary: {
      total_investment: 0, total_evaluation: 0,
      total_realized_pnl: 0, total_unrealized_pnl: 0,
      total_pnl: 0, total_return_pct: 0,
      total_commission: 0, total_tax: 0,
      position_count: 0, holdings: [],
    },
  };

  return (
    <div className={cn("space-y-6", className)}>
      {/* 날짜 범위 선택 */}
      <div className="flex flex-wrap items-center gap-2">
        {DATE_PRESETS.map((preset, idx) => (
          <Button
            key={preset.label}
            variant={activePreset === idx ? 'default' : 'outline'}
            size="sm"
            onClick={() => handlePreset(idx)}
          >
            {preset.label}
          </Button>
        ))}
        <Button variant="ghost" size="icon" onClick={() => refetch()} aria-label="새로고침">
          <RefreshCw className="h-4 w-4" />
        </Button>
      </div>

      {/* 포트폴리오 요약 (최상단) */}
      <PortfolioSummarySection summary={cal.portfolio_summary} />

      {/* 4-탭 레이아웃 */}
      <Tabs defaultValue="calendar" className="space-y-4">
        <TabsList className="w-full justify-start overflow-x-auto">
          <TabsTrigger value="calendar" className="flex items-center gap-1.5">
            <CalendarIcon className="h-4 w-4" /> 손익 캘린더
          </TabsTrigger>
          <TabsTrigger value="trades" className="flex items-center gap-1.5">
            <ArrowUpDown className="h-4 w-4" /> 거래별 상세
          </TabsTrigger>
          <TabsTrigger value="monthly" className="flex items-center gap-1.5">
            <BarChart3 className="h-4 w-4" /> 월별 요약
          </TabsTrigger>
          <TabsTrigger value="holdings" className="flex items-center gap-1.5">
            <Briefcase className="h-4 w-4" /> 보유 종목
          </TabsTrigger>
        </TabsList>

        <TabsContent value="calendar">
          <DailyCalendarSection items={cal.daily_calendar} />
        </TabsContent>
        <TabsContent value="trades">
          <TradeDetailSection trades={cal.trade_details} />
        </TabsContent>
        <TabsContent value="monthly">
          <MonthlySummarySection items={cal.monthly_summary} />
        </TabsContent>
        <TabsContent value="holdings">
          <HoldingsSection holdings={cal.portfolio_summary.holdings} />
        </TabsContent>
      </Tabs>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════
// Section 1: Portfolio Summary
// ═══════════════════════════════════════════════════════════════════════

function PortfolioSummarySection({ summary }: { summary: PortfolioPnLSummary }) {
  const cards = [
    { label: '총 투자금', value: fmtKRW(summary.total_investment, false), color: '' },
    { label: '총 평가금액', value: fmtKRW(summary.total_evaluation, false), color: '' },
    { label: '총 실현손익', value: fmtKRW(summary.total_realized_pnl), color: pnlClass(summary.total_realized_pnl) },
    { label: '총 미실현손익', value: fmtKRW(summary.total_unrealized_pnl), color: pnlClass(summary.total_unrealized_pnl) },
    { label: '총 손익', value: fmtKRW(summary.total_pnl), color: pnlClass(summary.total_pnl) },
    { label: '총 수익률', value: fmtPct(summary.total_return_pct), color: pnlClass(summary.total_return_pct) },
    { label: '총 수수료', value: fmtKRW(summary.total_commission, false), color: 'text-amber-600 dark:text-amber-400' },
    { label: '총 세금', value: fmtKRW(summary.total_tax, false), color: 'text-amber-600 dark:text-amber-400' },
  ];

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-lg flex items-center gap-2">
          <Briefcase className="h-5 w-5 text-blue-600" />
          포트폴리오 요약
          <span className="text-sm font-normal text-muted-foreground ml-2">
            보유 {summary.position_count}종목
          </span>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-4">
          {cards.map((card) => (
            <div key={card.label} className="text-center space-y-1">
              <div className="text-xs text-muted-foreground">{card.label}</div>
              <div className={cn("text-sm sm:text-base font-bold", card.color)}>
                {card.value}
              </div>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

// ═══════════════════════════════════════════════════════════════════════
// Section 2: Daily Calendar
// ═══════════════════════════════════════════════════════════════════════

function DailyCalendarSection({ items }: { items: DailyPnLCalendarItem[] }) {
  const [currentDate, setCurrentDate] = useState(new Date());

  const pnlMap = useMemo(() => {
    const map = new Map<string, DailyPnLCalendarItem>();
    items.forEach((item) => map.set(item.date, item));
    return map;
  }, [items]);

  const getDaysInMonth = (date: Date) => {
    const year = date.getFullYear();
    const month = date.getMonth();
    const firstDay = new Date(year, month, 1);
    const lastDay = new Date(year, month + 1, 0);
    const days: Date[] = [];

    const firstDayOfWeek = firstDay.getDay();
    for (let i = firstDayOfWeek - 1; i >= 0; i--) {
      days.push(new Date(year, month, -i));
    }
    for (let day = 1; day <= lastDay.getDate(); day++) {
      days.push(new Date(year, month, day));
    }
    const lastDayOfWeek = lastDay.getDay();
    for (let i = 1; i < 7 - lastDayOfWeek; i++) {
      days.push(new Date(year, month + 1, i));
    }
    return days;
  };

  const getPnLColor = (pnl: number) => {
    if (pnl > 100000) return 'bg-green-700 text-white';
    if (pnl > 50000) return 'bg-green-600 text-white';
    if (pnl > 10000) return 'bg-green-500 text-white';
    if (pnl > 0) return 'bg-green-400 text-white';
    if (pnl > -10000) return 'bg-red-400 text-white';
    if (pnl > -50000) return 'bg-red-500 text-white';
    if (pnl > -100000) return 'bg-red-600 text-white';
    return 'bg-red-700 text-white';
  };

  const navigateMonth = (direction: 'prev' | 'next') => {
    const newDate = new Date(currentDate);
    newDate.setMonth(newDate.getMonth() + (direction === 'prev' ? -1 : 1));
    setCurrentDate(newDate);
  };

  // Monthly aggregate stats
  const monthlyStats = useMemo(() => {
    const year = currentDate.getFullYear();
    const month = currentDate.getMonth();
    let realized = 0, unrealized = 0, trades = 0, wins = 0, losses = 0;

    items.forEach((item) => {
      const d = new Date(item.date);
      if (d.getFullYear() === year && d.getMonth() === month) {
        realized += item.realized_pnl;
        unrealized += item.unrealized_pnl;
        trades += item.trade_count;
        wins += item.win_trades;
        losses += item.loss_trades;
      }
    });

    return { realized, unrealized, total: realized + unrealized, trades, wins, losses };
  }, [currentDate, items]);

  const days = getDaysInMonth(currentDate);
  const currentMonth = currentDate.toLocaleString('ko-KR', { month: 'long', year: 'numeric' });

  return (
    <Card>
      <CardContent className="pt-6 space-y-4">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <CalendarIcon className="w-5 h-5 text-blue-600" />
            <h3 className="text-lg font-semibold">일자별 손익 캘린더</h3>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" onClick={() => navigateMonth('prev')}>
              <ChevronLeft className="w-4 h-4" />
            </Button>
            <div className="font-semibold min-w-[150px] text-center">{currentMonth}</div>
            <Button variant="outline" size="sm" onClick={() => navigateMonth('next')}>
              <ChevronRight className="w-4 h-4" />
            </Button>
          </div>
        </div>

        {/* Monthly Stats */}
        <div className="grid grid-cols-3 sm:grid-cols-6 gap-3 p-4 bg-muted/50 rounded-lg">
          <StatBox label="실현손익" value={fmtKRW(monthlyStats.realized)} color={pnlClass(monthlyStats.realized)} />
          <StatBox label="미실현손익" value={fmtKRW(monthlyStats.unrealized)} color={pnlClass(monthlyStats.unrealized)} />
          <StatBox label="총 손익" value={fmtKRW(monthlyStats.total)} color={pnlClass(monthlyStats.total)} />
          <StatBox label="거래 수" value={String(monthlyStats.trades)} />
          <StatBox label="수익 거래" value={String(monthlyStats.wins)} color="text-green-600 dark:text-green-400" />
          <StatBox label="손실 거래" value={String(monthlyStats.losses)} color="text-red-600 dark:text-red-400" />
        </div>

        {/* Calendar Grid */}
        <div>
          <div className="grid grid-cols-7 gap-1.5 mb-1.5">
            {['일', '월', '화', '수', '목', '금', '토'].map((day) => (
              <div key={day} className="text-center text-xs font-semibold text-muted-foreground py-1.5">
                {day}
              </div>
            ))}
          </div>

          <TooltipProvider>
            <div className="grid grid-cols-7 gap-1.5">
              {days.map((day, index) => {
                const dateKey = `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, '0')}-${String(day.getDate()).padStart(2, '0')}`;
                const dayData = pnlMap.get(dateKey);
                const isCurrentMonth = day.getMonth() === currentDate.getMonth();
                const isToday = day.toDateString() === new Date().toDateString();

                return (
                  <Tooltip key={index}>
                    <TooltipTrigger asChild>
                      <div className={cn(
                        "aspect-square rounded-lg flex flex-col items-center justify-center text-xs sm:text-sm transition-all cursor-pointer hover:scale-105",
                        !isCurrentMonth && 'opacity-30',
                        isToday && 'ring-2 ring-blue-500',
                        dayData ? getPnLColor(dayData.net_pnl) : 'bg-muted/50 text-muted-foreground',
                      )}>
                        <div className="font-semibold">{day.getDate()}</div>
                        {dayData && (
                          <div className="text-[9px] font-bold leading-tight">
                            {dayData.net_pnl >= 0 ? '+' : ''}{(dayData.net_pnl / 10000).toFixed(dayData.net_pnl > 100000 || dayData.net_pnl < -100000 ? 0 : 1)}만
                          </div>
                        )}
                      </div>
                    </TooltipTrigger>
                    {dayData && (
                      <TooltipContent className="max-w-xs">
                        <div className="space-y-1.5">
                          <div className="font-semibold">{day.toLocaleDateString('ko-KR')}</div>
                          <div className={cn("text-base font-bold", pnlClass(dayData.net_pnl))}>
                            순손익: {fmtKRW(dayData.net_pnl)}
                          </div>
                          <div className="text-xs space-y-0.5 pt-1 border-t">
                            <div>실현손익: {fmtKRW(dayData.realized_pnl)}</div>
                            <div>미실현손익: {fmtKRW(dayData.unrealized_pnl)}</div>
                            <div>누적손익: {fmtKRW(dayData.cumulative_pnl)}</div>
                            <div>누적수익률: {fmtPct(dayData.cumulative_return_pct)}</div>
                            <div>거래: {dayData.trade_count}건 (수익 {dayData.win_trades} / 손실 {dayData.loss_trades})</div>
                          </div>
                        </div>
                      </TooltipContent>
                    )}
                  </Tooltip>
                );
              })}
            </div>
          </TooltipProvider>
        </div>

        {/* Legend */}
        <div className="flex items-center justify-center gap-3 text-xs">
          <div className="flex items-center gap-1.5"><div className="w-3 h-3 bg-green-700 rounded" /> <span className="text-muted-foreground">높은 수익</span></div>
          <div className="flex items-center gap-1.5"><div className="w-3 h-3 bg-green-400 rounded" /> <span className="text-muted-foreground">소액 수익</span></div>
          <div className="flex items-center gap-1.5"><div className="w-3 h-3 bg-red-400 rounded" /> <span className="text-muted-foreground">소액 손실</span></div>
          <div className="flex items-center gap-1.5"><div className="w-3 h-3 bg-red-700 rounded" /> <span className="text-muted-foreground">높은 손실</span></div>
        </div>
      </CardContent>
    </Card>
  );
}

// ═══════════════════════════════════════════════════════════════════════
// Section 3: Trade Detail Table
// ═══════════════════════════════════════════════════════════════════════

function TradeDetailSection({ trades }: { trades: TradeDetailItem[] }) {
  const [sortKey, setSortKey] = useState<string>('sell_date');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');

  const handleSort = (key: string) => {
    if (sortKey === key) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    else { setSortKey(key); setSortDir('desc'); }
  };

  const sorted = useMemo(() => {
    return [...trades].sort((a, b) => {
      let va: number | string = 0, vb: number | string = 0;
      switch (sortKey) {
        case 'symbol': va = a.symbol_name || a.symbol; vb = b.symbol_name || b.symbol; break;
        case 'buy_date': va = a.buy_date; vb = b.buy_date; break;
        case 'sell_date': va = a.sell_date ?? ''; vb = b.sell_date ?? ''; break;
        case 'realized_pnl': va = a.realized_pnl; vb = b.realized_pnl; break;
        case 'return_pct': va = a.return_pct; vb = b.return_pct; break;
        case 'quantity': va = a.quantity; vb = b.quantity; break;
        default: return 0;
      }
      if (typeof va === 'string') return sortDir === 'asc' ? va.localeCompare(String(vb)) : String(vb).localeCompare(va);
      return sortDir === 'asc' ? (va as number) - (vb as number) : (vb as number) - (va as number);
    });
  }, [trades, sortKey, sortDir]);

  if (trades.length === 0) {
    return (
      <Card>
        <CardContent className="py-12 text-center text-muted-foreground">
          거래 내역이 없습니다
        </CardContent>
      </Card>
    );
  }

  const SortHeader = ({ label, field }: { label: string; field: string }) => (
    <th
      className="px-3 py-2 text-left text-xs font-semibold text-muted-foreground cursor-pointer hover:text-foreground whitespace-nowrap"
      onClick={() => handleSort(field)}
    >
      <span className="inline-flex items-center gap-1">
        {label}
        {sortKey === field && <ArrowUpDown className="h-3 w-3" />}
      </span>
    </th>
  );

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-base">거래별 상세 손익 ({trades.length}건)</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b">
                <SortHeader label="종목명" field="symbol" />
                <SortHeader label="매수일" field="buy_date" />
                <SortHeader label="매도일" field="sell_date" />
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground whitespace-nowrap">평균매수가</th>
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground whitespace-nowrap">매도가</th>
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground whitespace-nowrap">현재가</th>
                <SortHeader label="수량" field="quantity" />
                <SortHeader label="실현손익" field="realized_pnl" />
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground whitespace-nowrap">수수료</th>
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground whitespace-nowrap">세금</th>
                <SortHeader label="수익률" field="return_pct" />
              </tr>
            </thead>
            <tbody>
              {sorted.map((t, idx) => (
                <tr key={idx} className="border-b last:border-0 hover:bg-muted/30">
                  <td className="px-3 py-2 font-medium whitespace-nowrap">
                    {formatStockLabel(t.symbol_name, t.symbol)}
                  </td>
                  <td className="px-3 py-2 text-xs text-muted-foreground">{t.buy_date}</td>
                  <td className="px-3 py-2 text-xs text-muted-foreground">{t.sell_date ?? '보유중'}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{t.avg_buy_price.toLocaleString('ko-KR')}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{t.sell_price?.toLocaleString('ko-KR') ?? '-'}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{t.current_price.toLocaleString('ko-KR')}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{t.quantity.toLocaleString('ko-KR')}</td>
                  <td className={cn("px-3 py-2 text-right font-semibold tabular-nums", pnlClass(t.realized_pnl))}>
                    {fmtKRW(t.realized_pnl)}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums text-muted-foreground">
                    {t.commission.toLocaleString('ko-KR')}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums text-muted-foreground">
                    {t.tax.toLocaleString('ko-KR')}
                  </td>
                  <td className={cn("px-3 py-2 text-right font-semibold tabular-nums", pnlClass(t.return_pct))}>
                    {fmtPct(t.return_pct)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}

// ═══════════════════════════════════════════════════════════════════════
// Section 4: Monthly Summary
// ═══════════════════════════════════════════════════════════════════════

function MonthlySummarySection({ items }: { items: MonthlySummaryItem[] }) {
  if (items.length === 0) {
    return (
      <Card>
        <CardContent className="py-12 text-center text-muted-foreground">
          월별 요약 데이터가 없습니다
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-base flex items-center gap-2">
          <BarChart3 className="h-5 w-5 text-blue-600" />
          월별 요약
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b">
                <th className="px-3 py-2 text-left text-xs font-semibold text-muted-foreground">월</th>
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground">실현손익</th>
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground">미실현손익</th>
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground">총 손익</th>
                <th className="px-3 py-2 text-center text-xs font-semibold text-muted-foreground">거래</th>
                <th className="px-3 py-2 text-center text-xs font-semibold text-muted-foreground">수익/손실</th>
                <th className="px-3 py-2 text-left text-xs font-semibold text-muted-foreground">최대 수익 종목</th>
                <th className="px-3 py-2 text-left text-xs font-semibold text-muted-foreground">최대 손실 종목</th>
              </tr>
            </thead>
            <tbody>
              {items.map((m) => (
                <tr key={m.month} className="border-b last:border-0 hover:bg-muted/30">
                  <td className="px-3 py-2 font-medium">{m.month}</td>
                  <td className={cn("px-3 py-2 text-right font-semibold tabular-nums", pnlClass(m.realized_pnl))}>
                    {fmtKRW(m.realized_pnl)}
                  </td>
                  <td className={cn("px-3 py-2 text-right tabular-nums", pnlClass(m.unrealized_pnl))}>
                    {fmtKRW(m.unrealized_pnl)}
                  </td>
                  <td className={cn("px-3 py-2 text-right font-bold tabular-nums", pnlClass(m.total_pnl))}>
                    {fmtKRW(m.total_pnl)}
                  </td>
                  <td className="px-3 py-2 text-center tabular-nums">{m.trade_count}</td>
                  <td className="px-3 py-2 text-center">
                    <span className="text-green-600 dark:text-green-400">{m.win_trades}</span>
                    <span className="text-muted-foreground mx-1">/</span>
                    <span className="text-red-600 dark:text-red-400">{m.loss_trades}</span>
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap">
                    {m.best_stock ? (
                      <span className="text-green-600 dark:text-green-400">
                        {formatStockLabel(m.best_stock_name, m.best_stock)}
                        <span className="ml-1 text-xs">({fmtKRW(m.best_stock_pnl)})</span>
                      </span>
                    ) : '-'}
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap">
                    {m.worst_stock ? (
                      <span className="text-red-600 dark:text-red-400">
                        {formatStockLabel(m.worst_stock_name, m.worst_stock)}
                        <span className="ml-1 text-xs">({fmtKRW(m.worst_stock_pnl)})</span>
                      </span>
                    ) : '-'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Monthly Bar Chart (simple CSS-based) */}
        {items.length > 1 && (
          <div className="mt-6 space-y-2">
            <h4 className="text-sm font-semibold text-muted-foreground">월별 손익 차트</h4>
            <div className="flex items-end gap-1 h-32">
              {items.map((m) => {
                const maxAbs = Math.max(...items.map((i) => Math.abs(i.total_pnl)), 1);
                const height = Math.max(Math.abs(m.total_pnl) / maxAbs * 100, 4);
                const isPositive = m.total_pnl >= 0;
                return (
                  <TooltipProvider key={m.month}>
                    <Tooltip>
                      <TooltipTrigger asChild>
                        <div className="flex-1 flex flex-col items-center justify-end h-full">
                          <div
                            className={cn(
                              "w-full rounded-t transition-all",
                              isPositive ? 'bg-green-500' : 'bg-red-500',
                            )}
                            style={{ height: `${height}%` }}
                          />
                          <div className="text-[9px] text-muted-foreground mt-1 whitespace-nowrap">
                            {m.month.slice(5)}월
                          </div>
                        </div>
                      </TooltipTrigger>
                      <TooltipContent>
                        <div className="text-xs">
                          <div className="font-semibold">{m.month}</div>
                          <div className={pnlClass(m.total_pnl)}>{fmtKRW(m.total_pnl)}</div>
                        </div>
                      </TooltipContent>
                    </Tooltip>
                  </TooltipProvider>
                );
              })}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

// ═══════════════════════════════════════════════════════════════════════
// Section 5: Holdings (Current Positions with Unrealized P&L)
// ═══════════════════════════════════════════════════════════════════════

function HoldingsSection({ holdings }: { holdings: TradeDetailItem[] }) {
  if (holdings.length === 0) {
    return (
      <Card>
        <CardContent className="py-12 text-center text-muted-foreground">
          현재 보유 종목이 없습니다
        </CardContent>
      </Card>
    );
  }

  // 종목별 합산
  const grouped = useMemo(() => {
    const map = new Map<string, {
      symbol: string; name: string; totalQty: number;
      totalCost: number; totalEval: number; unrealized: number;
      commission: number; tax: number; currentPrice: number;
    }>();

    holdings.forEach((h) => {
      const existing = map.get(h.symbol);
      const cost = h.avg_buy_price * h.quantity;
      const eval_ = h.current_price * h.quantity;
      if (existing) {
        existing.totalQty += h.quantity;
        existing.totalCost += cost;
        existing.totalEval += eval_;
        existing.unrealized += h.unrealized_pnl;
        existing.commission += h.commission;
        existing.tax += h.tax;
        existing.currentPrice = h.current_price;
      } else {
        map.set(h.symbol, {
          symbol: h.symbol, name: h.symbol_name, totalQty: h.quantity,
          totalCost: cost, totalEval: eval_, unrealized: h.unrealized_pnl,
          commission: h.commission, tax: h.tax, currentPrice: h.current_price,
        });
      }
    });

    return Array.from(map.values()).sort((a, b) => Math.abs(b.unrealized) - Math.abs(a.unrealized));
  }, [holdings]);

  const totalEval = grouped.reduce((s, g) => s + g.totalEval, 0);

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-base flex items-center gap-2">
          <Briefcase className="h-5 w-5 text-blue-600" />
          보유 종목 ({grouped.length}종목)
          <span className="text-sm font-normal text-muted-foreground ml-2">
            지금 매도 시 예상 순손익 포함
          </span>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b">
                <th className="px-3 py-2 text-left text-xs font-semibold text-muted-foreground">종목명</th>
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground">보유수량</th>
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground">평균매수가</th>
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground">현재가</th>
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground">평가금액</th>
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground">미실현손익</th>
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground">수익률</th>
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground">보유 비중</th>
                <th className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground">예상 수수료+세금</th>
              </tr>
            </thead>
            <tbody>
              {grouped.map((g) => {
                const avgPrice = g.totalQty > 0 ? g.totalCost / g.totalQty : 0;
                const returnPct = g.totalCost > 0 ? (g.unrealized / g.totalCost) * 100 : 0;
                const weight = totalEval > 0 ? (g.totalEval / totalEval) * 100 : 0;

                return (
                  <tr key={g.symbol} className="border-b last:border-0 hover:bg-muted/30">
                    <td className="px-3 py-2 font-medium whitespace-nowrap">
                      {formatStockLabel(g.name, g.symbol)}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">{g.totalQty.toLocaleString('ko-KR')}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{Math.round(avgPrice).toLocaleString('ko-KR')}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{g.currentPrice.toLocaleString('ko-KR')}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{Math.round(g.totalEval).toLocaleString('ko-KR')}</td>
                    <td className={cn("px-3 py-2 text-right font-semibold tabular-nums", pnlClass(g.unrealized))}>
                      {fmtKRW(g.unrealized)}
                    </td>
                    <td className={cn("px-3 py-2 text-right font-semibold tabular-nums", pnlClass(returnPct))}>
                      {fmtPct(returnPct)}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-muted-foreground">
                      {Math.round(weight)}%
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-amber-600 dark:text-amber-400">
                      {Math.round(g.commission + g.tax).toLocaleString('ko-KR')}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}

// ── Shared StatBox ──

function StatBox({ label, value, color = '' }: { label: string; value: string; color?: string }) {
  return (
    <div className="text-center space-y-0.5">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className={cn("text-sm font-bold", color)}>{value}</div>
    </div>
  );
}
