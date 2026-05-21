/**
 * Reports Page
 * Tax reporting, P&L calendar, export center
 */
'use client';

import React from 'react';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { PnLCalendar } from '@/components/reporting/PnLCalendar';
import { ExportCenter } from '@/components/reporting/ExportCenter';
import { FeeAnalysis } from '@/components/reporting/FeeAnalysis';
import { Calendar, Download, Coins, Loader2, AlertCircle, RefreshCw, ChevronLeft, ChevronRight } from 'lucide-react';
import { usePnLCalendar } from '@/lib/hooks/use-queries';
import { Button } from '@/components/ui/button';

export default function ReportsPage() {
  // Year selector state
  const [selectedYear, setSelectedYear] = React.useState(() => new Date().getFullYear());

  const { data: pnlRawData, isLoading: pnlLoading, isError: pnlError, refetch: refetchPnl } = usePnLCalendar(selectedYear);

  // Transform API response to Map<string, DailyPnL> for PnLCalendar
  const pnlDataMap = React.useMemo(() => {
    if (!pnlRawData) return undefined;
    const map = new Map<
      string,
      {
        date: string;
        pnl: number;
        trades: number;
        realized_pnl?: number;
        unrealized_pnl?: number;
      }
    >();
    pnlRawData.forEach((item) => {
      map.set(item.date, {
        date: item.date,
        pnl: item.total_pnl,
        trades: item.trade_count,
        realized_pnl: item.realized_pnl,
        unrealized_pnl: item.unrealized_pnl,
      });
    });
    return map;
  }, [pnlRawData]);

  return (
    <div className="space-y-4 sm:space-y-6 animate-in fade-in duration-500" data-testid="account-reports-page">
      {/* Header */}
      <div data-testid="account-reports-header">
        <h1 className="text-xl sm:text-2xl font-bold tracking-tight flex items-center gap-2">
          <Calendar className="h-5 w-5 sm:h-6 sm:w-6" />
          보고서 & 분석
        </h1>
        <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">
          재무 보고서, 세금 서류 및 데이터 내보내기
        </p>
      </div>

      {/* Tabs */}
      <Tabs defaultValue="calendar" className="space-y-4 sm:space-y-6" data-testid="reports-tabs">
        <TabsList className="w-full justify-start overflow-x-auto overflow-y-hidden scrollbar-thin">
          <TabsTrigger value="calendar" className="flex items-center gap-1 shrink-0 text-xs sm:text-sm px-2 sm:px-3">
            <Calendar className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
            <span>손익 캘린더</span>
          </TabsTrigger>
          <TabsTrigger value="export" className="flex items-center gap-1 shrink-0 text-xs sm:text-sm px-2 sm:px-3">
            <Download className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
            <span>내보내기 센터</span>
          </TabsTrigger>
          <TabsTrigger value="fees" className="flex items-center gap-1 shrink-0 text-xs sm:text-sm px-2 sm:px-3">
            <Coins className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
            <span>수수료 분석</span>
          </TabsTrigger>
        </TabsList>

        <TabsContent value="calendar" className="mt-0">
          {/* Year navigation */}
          <div className="flex items-center justify-center gap-4 mb-6">
            <Button
              variant="outline"
              size="icon"
              data-testid="year-prev"
              onClick={() => setSelectedYear((y) => y - 1)}
              disabled={selectedYear <= 2020}
            >
              <ChevronLeft className="h-4 w-4" />
            </Button>
            <span className="text-lg font-semibold min-w-[5ch] text-center" data-testid="year-display">
              {selectedYear}
            </span>
            <Button
              variant="outline"
              size="icon"
              data-testid="year-next"
              onClick={() => setSelectedYear((y) => y + 1)}
              disabled={selectedYear >= new Date().getFullYear()}
            >
              <ChevronRight className="h-4 w-4" />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              data-testid="calendar-refresh"
              onClick={() => refetchPnl()}
              aria-label="손익 데이터 새로고침"
            >
              <RefreshCw className="h-4 w-4" />
            </Button>
          </div>

          {pnlLoading ? (
            <div className="flex items-center justify-center py-12">
              <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
              <span className="ml-3 text-muted-foreground">손익 데이터 불러오는 중...</span>
            </div>
          ) : pnlError ? (
            <div className="flex flex-col items-center justify-center py-12">
              <AlertCircle className="w-10 h-10 text-destructive/60 mb-3" />
              <p className="font-medium text-destructive mb-2">손익 데이터를 불러오지 못했습니다</p>
              <p className="text-sm text-muted-foreground mb-4">연결 상태를 확인하고 다시 시도해 주세요.</p>
              <Button variant="outline" onClick={() => refetchPnl()}>
                <RefreshCw className="w-4 h-4 mr-2" />
                다시 시도
              </Button>
            </div>
          ) : (
            <PnLCalendar data={pnlDataMap} />
          )}
        </TabsContent>

        <TabsContent value="export" className="mt-6">
          <ExportCenter />
        </TabsContent>

        <TabsContent value="fees" className="mt-6">
          <FeeAnalysis />
        </TabsContent>
      </Tabs>
    </div>
  );
}
