/**
 * PnL Calendar View
 * Calendar-based daily P&L visualization
 * Features: Monthly view, color-coded days, tooltip with details
 */
'use client';

import React, { useState, useMemo } from 'react';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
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
} from 'lucide-react';
import { cn } from '@/lib/utils';

interface DailyPnL {
  date: string; // YYYY-MM-DD
  pnl: number;
  trades: number;
  realized_pnl?: number;
  unrealized_pnl?: number;
  win_rate?: number;
  best_trade?: number;
  worst_trade?: number;
}

interface PnLCalendarProps {
  className?: string;
  data?: Map<string, DailyPnL>; // PnL data from API
}

const EMPTY_PNL_MAP = new Map<string, DailyPnL>();

export const PnLCalendar: React.FC<PnLCalendarProps> = ({ className, data }) => {
  const [currentDate, setCurrentDate] = useState(new Date());
  const pnlData = data || EMPTY_PNL_MAP;
  
  /**
   * Get days in month
   */
  const getDaysInMonth = (date: Date) => {
    const year = date.getFullYear();
    const month = date.getMonth();
    const firstDay = new Date(year, month, 1);
    const lastDay = new Date(year, month + 1, 0);
    
    const days: Date[] = [];
    
    // Add padding for first week
    const firstDayOfWeek = firstDay.getDay();
    for (let i = firstDayOfWeek - 1; i >= 0; i--) {
      const prevDate = new Date(year, month, -i);
      days.push(prevDate);
    }
    
    // Add all days in month
    for (let day = 1; day <= lastDay.getDate(); day++) {
      days.push(new Date(year, month, day));
    }
    
    // Add padding for last week
    const lastDayOfWeek = lastDay.getDay();
    for (let i = 1; i < 7 - lastDayOfWeek; i++) {
      const nextDate = new Date(year, month + 1, i);
      days.push(nextDate);
    }
    
    return days;
  };
  
  /**
   * Get color for PnL
   */
  const getPnLColor = (pnl: number) => {
    if (pnl > 5000) return 'bg-green-600 text-white';
    if (pnl > 1000) return 'bg-green-500 text-white';
    if (pnl > 0) return 'bg-green-400 text-white';
    if (pnl > -1000) return 'bg-red-400 text-white';
    if (pnl > -5000) return 'bg-red-500 text-white';
    return 'bg-red-600 text-white';
  };
  
  /**
   * Navigate month
   */
  const navigateMonth = (direction: 'prev' | 'next') => {
    const newDate = new Date(currentDate);
    if (direction === 'prev') {
      newDate.setMonth(newDate.getMonth() - 1);
    } else {
      newDate.setMonth(newDate.getMonth() + 1);
    }
    setCurrentDate(newDate);
  };
  
  /**
   * Calculate monthly stats
   */
  const monthlyStats = useMemo(() => {
    const year = currentDate.getFullYear();
    const month = currentDate.getMonth();
    
    let total = 0;
    let winDays = 0;
    let tradingDays = 0;
    let totalDays = 0;
    let totalTrades = 0;
    
    Array.from(pnlData.values()).forEach((day) => {
      const dayDate = new Date(day.date);
      if (dayDate.getFullYear() === year && dayDate.getMonth() === month) {
        total += day.pnl;
        totalDays++;
        totalTrades += day.trades;
        // 승률은 실제 거래일 기준으로만 계산
        if (day.trades > 0) {
          tradingDays++;
          if (day.pnl > 0) winDays++;
        }
      }
    });
    
    return {
      total,
      winDays,
      totalDays: tradingDays,
      winRate: tradingDays > 0 ? (winDays / tradingDays) * 100 : 0,
      avgPerDay: totalDays > 0 ? total / totalDays : 0,
      totalTrades,
    };
  }, [currentDate, pnlData]);
  
  const days = getDaysInMonth(currentDate);
  const currentMonth = currentDate.toLocaleString('ko-KR', {
    month: 'long',
    year: 'numeric',
  });
  
  return (
    <Card className={cn("p-6", className)} data-testid="pnl-calendar">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <CalendarIcon className="w-6 h-6 text-blue-600" />
          <div>
            <h3 className="text-lg font-semibold">손익 캘린더</h3>
            <p className="text-xs text-gray-600 dark:text-gray-400">
              일별 성과 개요
            </p>
          </div>
        </div>
        
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => navigateMonth('prev')}
            aria-label="이전 달"
          >
            <ChevronLeft className="w-4 h-4" />
          </Button>
          
          <div className="font-semibold min-w-[150px] text-center">
            {currentMonth}
          </div>
          
          <Button
            variant="outline"
            size="sm"
            onClick={() => navigateMonth('next')}
            aria-label="다음 달"
          >
            <ChevronRight className="w-4 h-4" />
          </Button>
        </div>
      </div>
      
      {/* Monthly Stats */}
      <div className="grid grid-cols-5 gap-4 mb-6 p-4 bg-gray-50 dark:bg-gray-800 rounded-lg">
        <div className="text-center">
          <div className="text-xs text-gray-600 dark:text-gray-400 mb-1">
            총 손익
          </div>
          <div
            className={cn(
              "text-xl font-bold",
              monthlyStats.total >= 0 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
            )}
          >
            ₩{monthlyStats.total.toLocaleString()}
          </div>
        </div>
        
        <div className="text-center">
          <div className="text-xs text-gray-600 dark:text-gray-400 mb-1">
            일평균
          </div>
          <div
            className={cn(
              "text-xl font-bold",
              monthlyStats.avgPerDay >= 0 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
            )}
          >
            ₩{Number(monthlyStats.avgPerDay).toFixed(0)}
          </div>
        </div>
        
        <div className="text-center">
          <div className="text-xs text-gray-600 dark:text-gray-400 mb-1">
            승일
          </div>
          <div className="text-xl font-bold">
            {monthlyStats.winDays} / {monthlyStats.totalDays}
          </div>
        </div>
        
        <div className="text-center">
          <div className="text-xs text-gray-600 dark:text-gray-400 mb-1">
            승률
          </div>
          <div
            className={cn(
              "text-xl font-bold",
              monthlyStats.winRate >= 50 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
            )}
          >
            {Number(monthlyStats.winRate).toFixed(1)}%
          </div>
        </div>
        
        <div className="text-center">
          <div className="text-xs text-gray-600 dark:text-gray-400 mb-1">
            총 거래
          </div>
          <div className="text-xl font-bold">{monthlyStats.totalTrades}</div>
        </div>
      </div>
      
      {/* Calendar Grid */}
      <div>
        {/* Weekday Headers */}
        <div className="grid grid-cols-7 gap-2 mb-2">
          {['일', '월', '화', '수', '목', '금', '토'].map((day) => (
            <div
              key={day}
              className="text-center text-xs font-semibold text-gray-600 dark:text-gray-400 py-2"
            >
              {day}
            </div>
          ))}
        </div>
        
        {/* Days Grid */}
        <TooltipProvider>
          <div className="grid grid-cols-7 gap-2">
            {days.map((day, index) => {
              // Use local date parts to avoid UTC timezone shift
              // toISOString() converts to UTC which can shift the date backwards
              const dateKey = `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, '0')}-${String(day.getDate()).padStart(2, '0')}`;
              const dayPnL = pnlData.get(dateKey);
              const isCurrentMonth = day.getMonth() === currentDate.getMonth();
              const isToday =
                day.toDateString() === new Date().toDateString();
              
              return (
                <Tooltip key={index}>
                  <TooltipTrigger asChild>
                    <div
                      className={cn(
                        "aspect-square rounded-lg flex flex-col items-center justify-center text-sm transition-all cursor-pointer hover:scale-105",
                        !isCurrentMonth && 'opacity-30',
                        isToday && 'ring-2 ring-blue-500',
                        dayPnL
                          ? getPnLColor(dayPnL.pnl)
                          : 'bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-400'
                      )}
                    >
                      <div className="font-semibold">{day.getDate()}</div>
                      {dayPnL && (
                        <div className="text-[10px] font-bold">
                          {dayPnL.pnl >= 0 ? '+' : ''}
                          {Number(dayPnL.pnl / 1000).toFixed(1)}k
                        </div>
                      )}
                    </div>
                  </TooltipTrigger>
                  
                  {dayPnL && (
                    <TooltipContent>
                      <div className="space-y-1">
                        <div className="font-semibold">
                          {day.toLocaleDateString()}
                        </div>
                        <div
                          className={cn(
                            "text-lg font-bold",
                            dayPnL.pnl >= 0 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
                          )}
                        >
                          {dayPnL.pnl >= 0 ? '+' : ''}₩
                          {dayPnL.pnl.toLocaleString()}
                        </div>
                        <div className="text-xs space-y-0.5 pt-1 border-t">
                          <div>거래: {dayPnL.trades}</div>
                          {dayPnL.realized_pnl != null && (
                            <div>
                              실현 손익: {dayPnL.realized_pnl >= 0 ? '+' : ''}₩{dayPnL.realized_pnl.toLocaleString()}
                            </div>
                          )}
                          {dayPnL.unrealized_pnl != null && dayPnL.unrealized_pnl !== 0 && (
                            <div>
                              미실현 손익: {dayPnL.unrealized_pnl >= 0 ? '+' : ''}₩{dayPnL.unrealized_pnl.toLocaleString()}
                            </div>
                          )}
                          {dayPnL.win_rate != null && dayPnL.win_rate > 0 && (
                            <div>승률: {Number(dayPnL.win_rate).toFixed(1)}%</div>
                          )}
                          {dayPnL.best_trade != null && dayPnL.best_trade > 0 && (
                            <div>
                              최대 수익: +₩{dayPnL.best_trade.toLocaleString()}
                            </div>
                          )}
                          {dayPnL.worst_trade != null && dayPnL.worst_trade < 0 && (
                            <div>
                              최대 손실: ₩{dayPnL.worst_trade.toLocaleString()}
                            </div>
                          )}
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
      <div className="mt-6 flex items-center justify-center gap-4 text-xs">
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 bg-green-600 rounded" />
          <span className="text-gray-600 dark:text-gray-400">높은 수익</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 bg-green-400 rounded" />
          <span className="text-gray-600 dark:text-gray-400">
            소액 수익
          </span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 bg-red-400 rounded" />
          <span className="text-gray-600 dark:text-gray-400">소액 손실</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 bg-red-600 rounded" />
          <span className="text-gray-600 dark:text-gray-400">높은 손실</span>
        </div>
      </div>
    </Card>
  );
};
