/**
 * Strategy Comparison Dashboard
 * Side-by-side comparison of multiple strategies with metrics overlay
 * Features: Multi-strategy performance metrics, risk-adjusted ranking
 * Data: Real API -- strategyApi.getStrategies() + getPerformance()
 */
'use client';

import React, { useState, useMemo } from 'react';
import { useStrategies, useStrategiesPerformance } from '@/lib/hooks/use-queries';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import {
  Trophy,
  TrendingUp,
  BarChart3,
  Loader2,
  AlertCircle,
  Play,
  Settings,
  Square,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';

interface StrategyMetrics {
  id: string;
  name: string;
  status: string;
  total_return: number;
  sharpe_ratio: number;
  max_drawdown: number;
  win_rate: number;
  profit_factor: number;
  total_trades: number;
  avg_win: number;
  avg_loss: number;
  color: string;
}

export interface StrategyComparisonProps {
  className?: string;
  onBacktest?: (strategyId: string) => void;
  onToggle?: (strategyId: string) => void;
  onConfigure?: (strategyId: string) => void;
}

const STRATEGY_COLORS = [
  '#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#ec4899',
];

const SORT_OPTIONS = [
  { value: 'sharpe_ratio', label: '샤프 비율' },
  { value: 'total_return', label: '총 수익률' },
  { value: 'win_rate', label: '승률' },
  { value: 'max_drawdown', label: '최대 납입' },
  { value: 'profit_factor', label: '수익 팩터' },
  { value: 'total_trades', label: '총 거래 수' },
];

function sharpeColor(v: number) {
  if (v >= 1.5) return 'text-green-600 dark:text-green-400';
  if (v >= 1) return 'text-yellow-600 dark:text-yellow-400';
  return 'text-red-600 dark:text-red-400';
}

function drawdownColor(v: number) {
  if (v > -10) return 'text-green-600 dark:text-green-400';
  if (v > -20) return 'text-yellow-600 dark:text-yellow-400';
  return 'text-red-600 dark:text-red-400';
}

function winRateColor(v: number) {
  if (v >= 55) return 'text-green-600 dark:text-green-400';
  if (v >= 45) return 'text-yellow-600 dark:text-yellow-400';
  return 'text-red-600 dark:text-red-400';
}

export const StrategyComparison: React.FC<StrategyComparisonProps> = ({ className, onBacktest, onToggle, onConfigure }) => {
  const [sortBy, setSortBy] = useState<string>('sharpe_ratio');

  // Fetch all strategies
  const { data: strategies, isLoading: strategiesLoading } = useStrategies({
    staleTime: 60_000,
  });

  // Fetch performance for each strategy
  const strategyIds = useMemo(() => (strategies ?? []).map(s => String(s.id)), [strategies]);
  const { data: performanceMap, isLoading: perfLoading } = useStrategiesPerformance(strategyIds);

  // Combine strategies with their performance metrics
  const metricsData: StrategyMetrics[] = useMemo(() => {
    if (!strategies) return [];
    return strategies.map((s, i) => {
      const perf = performanceMap?.[String(s.id)];
      return {
        id: String(s.id),
        name: s.name,
        status: s.status,
        total_return: perf?.profitLossPercent ?? 0,
        sharpe_ratio: perf?.sharpeRatio ?? 0,
        max_drawdown: perf?.maxDrawdown ?? 0,
        win_rate: perf?.winRate ?? 0,
        profit_factor: 0, // not provided by backend
        total_trades: perf?.totalTrades ?? 0,
        avg_win: perf?.avgWin ?? 0,
        avg_loss: perf?.avgLoss ?? 0,
        color: STRATEGY_COLORS[i % STRATEGY_COLORS.length],
      };
    });
  }, [strategies, performanceMap]);

  // Sort
  const sortedMetrics = useMemo(() => {
    return [...metricsData].sort((a, b) => {
      const aVal = a[sortBy as keyof StrategyMetrics] as number ?? 0;
      const bVal = b[sortBy as keyof StrategyMetrics] as number ?? 0;
      if (sortBy === 'max_drawdown') return aVal - bVal; // Less negative is better
      return bVal - aVal; // Higher is better
    });
  }, [metricsData, sortBy]);

  // Best in each category
  const bestSharpe = sortedMetrics.length > 0
    ? sortedMetrics.reduce((best, s) => s.sharpe_ratio > best.sharpe_ratio ? s : best, sortedMetrics[0])
    : null;
  const bestReturn = sortedMetrics.length > 0
    ? sortedMetrics.reduce((best, s) => s.total_return > best.total_return ? s : best, sortedMetrics[0])
    : null;

  const isLoading = strategiesLoading || perfLoading;

  return (
    <div className={cn('space-y-6', className)} data-testid="strategy-comparison">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold flex items-center gap-2">
            <BarChart3 className="h-5 w-5" />
            전략 비교
          </h2>
          <p className="text-sm text-muted-foreground">
            {sortedMetrics.length}개 전략 . 성과 지표 기준 순위
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-sm text-muted-foreground">정렬:</span>
          <Select value={sortBy} onValueChange={setSortBy}>
            <SelectTrigger className="w-40 h-9">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {SORT_OPTIONS.map((opt) => (
                <SelectItem key={opt.value} value={opt.value}>{opt.label}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      {/* Top Performers */}
      {bestSharpe && bestReturn && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <Card className="p-4 border-l-4 border-l-blue-500">
            <div className="flex items-center gap-2 mb-1">
              <Trophy className="h-4 w-4 text-yellow-500" />
              <span className="text-sm font-medium">최고 위험조정 수익</span>
            </div>
            <p className="font-bold">{bestSharpe.name}</p>
            <p className="text-sm text-muted-foreground">
              샤프: {Number(bestSharpe.sharpe_ratio).toFixed(2)} . 수익률: {Number(bestSharpe.total_return).toFixed(1)}%
            </p>
          </Card>
          <Card className="p-4 border-l-4 border-l-green-500">
            <div className="flex items-center gap-2 mb-1">
              <TrendingUp className="h-4 w-4 text-green-500" />
              <span className="text-sm font-medium">최고 수익률</span>
            </div>
            <p className="font-bold">{bestReturn.name}</p>
            <p className="text-sm text-muted-foreground">
              수익률: {Number(bestReturn.total_return).toFixed(1)}% . 거래: {bestReturn.total_trades}
            </p>
          </Card>
        </div>
      )}

      {/* Metrics Table */}
      {isLoading && (
        <div className="flex items-center justify-center py-12">
          <Loader2 className="h-6 w-6 animate-spin text-muted-foreground mr-2" />
          <span className="text-muted-foreground">전략 지표 불러오는 중…</span>
        </div>
      )}
      {!isLoading && sortedMetrics.length === 0 && (
        <Card className="p-12 text-center">
          <AlertCircle className="h-10 w-10 mx-auto text-muted-foreground mb-3" />
          <p className="text-lg font-medium">전략을 찾을 수 없습니다</p>
          <p className="text-sm text-muted-foreground">전략을 생성하여 성과를 비교해 보세요.</p>
        </Card>
      )}
      {!isLoading && sortedMetrics.length > 0 && (
        <Card>
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-8">#</TableHead>
                  <TableHead>전략</TableHead>
                  <TableHead className="text-right">수익률</TableHead>
                  <TableHead className="text-right">샤프</TableHead>
                  <TableHead className="text-right">최대 DD</TableHead>
                  <TableHead className="text-right">승률</TableHead>
                  <TableHead className="text-right">PF</TableHead>
                  <TableHead className="text-right">거래 수</TableHead>
                  <TableHead className="text-right">평균 손익</TableHead>
                  {(onBacktest || onToggle || onConfigure) && (
                    <TableHead className="text-right">액션</TableHead>
                  )}
                </TableRow>
              </TableHeader>
              <TableBody>
                {sortedMetrics.map((s, i) => (
                  <TableRow key={s.id}>
                    <TableCell>
                      {i === 0 ? (
                        <Trophy className="h-4 w-4 text-yellow-500" />
                      ) : (
                        <span className="text-muted-foreground">{i + 1}</span>
                      )}
                    </TableCell>
                    <TableCell>
                      <div className="flex items-center gap-2">
                        <div className="w-2 h-2 rounded-full" style={{ backgroundColor: s.color }} />
                        <div>
                          <p className="font-medium text-sm">{s.name}</p>
                          <Badge variant={s.status === 'ACTIVE' ? 'default' : 'secondary'} className="text-xs">
                            {s.status}
                          </Badge>
                        </div>
                      </div>
                    </TableCell>
                    <TableCell className={cn(
                      "text-right font-mono text-sm",
                      s.total_return >= 0 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
                    )}>
                      {s.total_return >= 0 ? '+' : ''}{Number(s.total_return).toFixed(1)}%
                    </TableCell>
                    <TableCell className={cn(
                      "text-right font-mono text-sm",
                      sharpeColor(s.sharpe_ratio)
                    )}>
                      {Number(s.sharpe_ratio).toFixed(2)}
                    </TableCell>
                    <TableCell className={cn(
                      "text-right font-mono text-sm",
                      drawdownColor(s.max_drawdown)
                    )}>
                      {Number(s.max_drawdown).toFixed(1)}%
                    </TableCell>
                    <TableCell className={cn(
                      "text-right font-mono text-sm",
                      winRateColor(s.win_rate)
                    )}>
                      {Number(s.win_rate).toFixed(1)}%
                    </TableCell>
                    <TableCell className="text-right font-mono text-sm">
                      {Number(s.profit_factor).toFixed(2)}
                    </TableCell>
                    <TableCell className="text-right font-mono text-sm">
                      {s.total_trades}
                    </TableCell>
                    <TableCell className="text-right">
                      <div className="text-xs font-mono">
                        <span className="text-green-600 dark:text-green-400">+{Number(s.avg_win).toFixed(0)}</span>
                        {' / '}
                        <span className="text-red-600 dark:text-red-400">-{Number(Math.abs(s.avg_loss)).toFixed(0)}</span>
                      </div>
                    </TableCell>
                    {(onBacktest || onToggle || onConfigure) && (
                      <TableCell className="text-right">
                        <div className="flex items-center justify-end gap-1">
                          {onBacktest && (
                            <Button variant="ghost" size="sm" className="h-7 px-1.5" onClick={() => onBacktest(s.id)} title="백테스트">
                              <BarChart3 className="h-3.5 w-3.5" />
                            </Button>
                          )}
                          {onToggle && (
                            <Button
                              variant="ghost"
                              size="sm"
                              className="h-7 px-1.5"
                              onClick={() => onToggle(s.id)}
                              title={s.status === 'ACTIVE' ? '중지' : '시작'}
                            >
                              {s.status === 'ACTIVE' ? <Square className="h-3.5 w-3.5 text-red-500" /> : <Play className="h-3.5 w-3.5 text-green-500" />}
                            </Button>
                          )}
                          {onConfigure && (
                            <Button variant="ghost" size="sm" className="h-7 px-1.5" onClick={() => onConfigure(s.id)} title="설정">
                              <Settings className="h-3.5 w-3.5" />
                            </Button>
                          )}
                        </div>
                      </TableCell>
                    )}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </Card>
      )}
    </div>
  );
};
