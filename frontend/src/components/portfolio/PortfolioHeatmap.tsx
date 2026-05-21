'use client';

import { useMemo } from 'react';
import Link from 'next/link';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Treemap, ResponsiveContainer, Tooltip } from 'recharts';
import { useUnifiedPositions } from '@/lib/hooks/use-queries';
import { Loader2, TrendingUp, TrendingDown, AlertTriangle } from 'lucide-react';
import { cn, formatStockLabel } from '@/lib/utils';

interface PositionNode {
  name: string;
  symbol: string;
  size: number;
  value: number;
  pnl: number;
  pnlPercent: number;
  avgPrice: number;
  currentPrice: number;
}

interface CustomizedContentProps {
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  name?: string;
  symbol?: string;
  pnlPercent?: number;
  value?: number;
}

// Custom TreeMap Cell Component
const CustomizedContent: React.FC<CustomizedContentProps> = ({
  x = 0,
  y = 0,
  width = 0,
  height = 0,
  name,
  symbol,
  pnlPercent = 0,
  value = 0,
}) => {
  // Don't render if too small
  if (width < 50 || height < 40) return null;

  // Color based on P&L
  const getColor = (pnl: number) => {
    if (pnl > 5) return 'hsl(142, 76%, 36%)'; // Strong green
    if (pnl > 2) return 'hsl(142, 71%, 45%)'; // Green
    if (pnl > 0) return 'hsl(142, 60%, 55%)'; // Light green
    if (pnl > -2) return 'hsl(25, 95%, 53%)'; // Light red
    if (pnl > -5) return 'hsl(0, 72%, 51%)'; // Red
    return 'hsl(0, 84%, 40%)'; // Strong red
  };

  const color = getColor(pnlPercent);
  const textColor = Math.abs(pnlPercent) > 1.5 ? '#ffffff' : '#000000';

  return (
    <g>
      <rect
        x={x}
        y={y}
        width={width}
        height={height}
        style={{
          fill: color,
          stroke: '#fff',
          strokeWidth: 2,
          strokeOpacity: 1,
        }}
      />
      {width > 60 && height > 50 && (
        <>
          <text
            x={x + width / 2}
            y={y + height / 2 - 10}
            textAnchor="middle"
            fill={textColor}
            fontSize={14}
            fontWeight="bold"
          >
            {formatStockLabel(name, symbol)}
          </text>
          <text
            x={x + width / 2}
            y={y + height / 2 + 8}
            textAnchor="middle"
            fill={textColor}
            fontSize={12}
          >
            {pnlPercent > 0 ? '+' : ''}
            {Number(pnlPercent).toFixed(2)}%
          </text>
          {width > 100 && height > 70 && (
            <text
              x={x + width / 2}
              y={y + height / 2 + 24}
              textAnchor="middle"
              fill={textColor}
              fontSize={10}
              opacity={0.8}
            >
              ₩{value.toLocaleString()}
            </text>
          )}
        </>
      )}
    </g>
  );
};

// Custom Tooltip
interface HeatmapTooltipData {
  symbol: string;
  name: string;
  value: number;
  size: number;
  avgPrice: number;
  currentPrice: number;
  pnl: number;
  pnlPercent: number;
}

interface CustomTooltipProps {
  active?: boolean;
  payload?: Array<{ payload: HeatmapTooltipData }>;
}

const CustomTooltip: React.FC<CustomTooltipProps> = ({ active, payload }) => {
  if (!active || !payload || !payload.length) return null;

  const data = payload[0].payload;

  return (
    <div className="bg-card border border-border p-3 rounded-lg shadow-lg">
      <p className="font-bold text-sm mb-2">{formatStockLabel(data.name, data.symbol)}</p>
      <div className="space-y-1 text-xs">
        <div className="flex justify-between gap-4">
          <span className="text-muted-foreground">가치:</span>
          <span className="font-medium">₩{data.value.toLocaleString()}</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-muted-foreground">수량:</span>
          <span className="font-medium">{data.size.toLocaleString()}</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-muted-foreground">평균 가격:</span>
          <span className="font-medium">₩{Number(data.avgPrice).toFixed(2)}</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-muted-foreground">현재가:</span>
          <span className="font-medium">₩{Number(data.currentPrice).toFixed(2)}</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-muted-foreground">손익:</span>
          <span
            className={cn(
              'font-bold',
              data.pnl > 0 ? 'text-green-600 dark:text-green-400' : data.pnl < 0 ? 'text-red-600 dark:text-red-400' : 'text-gray-600 dark:text-gray-400'
            )}
          >
            W{data.pnl.toLocaleString()} ({data.pnlPercent > 0 ? '+' : ''}
            {Number(data.pnlPercent).toFixed(2)}%)
          </span>
        </div>
      </div>
    </div>
  );
};

export function PortfolioHeatmap() {
  // Use unified positions (KIS-priority, DB fallback)
  const { summary: unified, isLoading } = useUnifiedPositions();
  const error = null;

  // Transform positions to treemap format
  const treemapData = useMemo(() => {
    if (unified.positions.length === 0) return [];

    return unified.positions
      .filter((position) => position.quantity > 0)
      .map((position) => ({
        name: formatStockLabel(position.symbolName, position.symbol),
        symbol: position.symbol,
        size: Math.abs(position.quantity),
        value: Math.abs(position.currentPrice * position.quantity),
        pnl: position.profitLoss,
        pnlPercent: position.profitLossPercent,
        avgPrice: position.avgPrice,
        currentPrice: position.currentPrice,
      }))
      .sort((a, b) => b.value - a.value);
  }, [unified.positions]);

  // Calculate summary stats
  const stats = useMemo(() => {
    if (unified.positions.length === 0)
      return {
        totalValue: 0,
        totalPnl: 0,
        winningPositions: 0,
        losingPositions: 0,
        largestPosition: null as PositionNode | null,
        riskiestPosition: null as PositionNode | null,
      };

    const totalValue = treemapData.reduce((sum, pos) => sum + pos.value, 0);
    const totalPnl = treemapData.reduce((sum, pos) => sum + pos.pnl, 0);
    const winningPositions = treemapData.filter((pos) => pos.pnl > 0).length;
    const losingPositions = treemapData.filter((pos) => pos.pnl < 0).length;
    const largestPosition = treemapData[0] || null;
    const riskiestPosition = [...treemapData].sort(
      (a, b) => Math.abs(b.pnlPercent) - Math.abs(a.pnlPercent)
    )[0] || null;

    return {
      totalValue,
      totalPnl,
      winningPositions,
      losingPositions,
      largestPosition,
      riskiestPosition,
    };
  }, [treemapData, unified.positions]);

  if (isLoading) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>포트폴리오 히트맵</CardTitle>
          <CardDescription>손익률 색상 코딩이 포함된 포지션별 자산 배분</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex items-center justify-center h-[400px]">
            <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
          </div>
        </CardContent>
      </Card>
    );
  }

  if (error) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>포트폴리오 히트맵</CardTitle>
          <CardDescription>손익률 색상 코딩이 포함된 포지션별 자산 배분</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex items-center justify-center h-[400px] text-destructive">
            <AlertTriangle className="h-6 w-6 mr-2" />
            <span>포트폴리오 데이터를 불러오지 못했습니다</span>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (!treemapData || treemapData.length === 0) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>포트폴리오 히트맵</CardTitle>
          <CardDescription>손익률 색상 코딩이 포함된 포지션별 자산 배분</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex flex-col items-center justify-center h-[400px] text-muted-foreground gap-3">
            <p>표시할 보유 포지션이 없습니다</p>
            <Link href="/terminal">
              <Button variant="outline" size="sm">거래 시작</Button>
            </Link>
          </div>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>포트폴리오 히트맵</CardTitle>
          <CardDescription>
            손익률 색상 코딩이 포함된 포지션별 자산 배분. 큰 상자 = 큰 포지션.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="space-y-4">
            {/* Summary Stats */}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2 sm:gap-4">
              <div className="flex flex-col space-y-1">
                <span className="text-xs text-muted-foreground">총 자산</span>
                <span className="text-lg font-bold">
                  W{stats.totalValue.toLocaleString()}
                </span>
              </div>
              <div className="flex flex-col space-y-1">
                <span className="text-xs text-muted-foreground">총 손익</span>
                <span
                  className={cn(
                    'text-lg font-bold',
                    stats.totalPnl > 0
                      ? 'text-green-600 dark:text-green-400'
                      : stats.totalPnl < 0
                      ? 'text-red-600 dark:text-red-400'
                      : ''
                  )}
                >
                  {stats.totalPnl > 0 ? '+' : ''}W{stats.totalPnl.toLocaleString()}
                </span>
              </div>
              <div className="flex flex-col space-y-1">
                <span className="text-xs text-muted-foreground">수익 / 손실</span>
                <span className="text-lg font-bold">
                  <span className="text-green-600 dark:text-green-400">{stats.winningPositions}</span> /{' '}
                  <span className="text-red-600 dark:text-red-400">{stats.losingPositions}</span>
                </span>
              </div>
              <div className="flex flex-col space-y-1">
                <span className="text-xs text-muted-foreground">포지션 수</span>
                <span className="text-lg font-bold">{treemapData.length}</span>
              </div>
            </div>

            {/* Treemap */}
            <div className="h-[300px] sm:h-[500px]">
            <ResponsiveContainer width="100%" height="100%">
              <Treemap
                data={treemapData}
                dataKey="value"
                aspectRatio={4 / 3}
                stroke="#fff"
                fill="#8884d8"
                content={<CustomizedContent />}
              >
                <Tooltip content={<CustomTooltip />} />
              </Treemap>
            </ResponsiveContainer>
            </div>

            {/* Legend */}
            <div className="flex items-center justify-center gap-3 sm:gap-6 text-xs flex-wrap">
              <div className="flex items-center gap-2">
                <div className="w-4 h-4 bg-green-600 rounded"></div>
                <span>수익 &gt; 5%</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-4 h-4 bg-green-500 rounded"></div>
                <span>수익 2-5%</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-4 h-4 bg-green-400 rounded"></div>
                <span>수익 0-2%</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-4 h-4 bg-orange-500 rounded"></div>
                <span>손실 0-2%</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-4 h-4 bg-red-500 rounded"></div>
                <span>손실 2-5%</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-4 h-4 bg-red-600 rounded"></div>
                <span>손실 &gt; 5%</span>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Key Insights */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {stats.largestPosition && (
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-sm font-medium flex items-center gap-2">
                <TrendingUp className="h-4 w-4" />
                최대 포지션
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-1">
                <p className="text-2xl font-bold">{formatStockLabel(stats.largestPosition.name, stats.largestPosition.symbol)}</p>
                <p className="text-sm text-muted-foreground">
                  W{stats.largestPosition.value.toLocaleString()} (
                  {Number((stats.largestPosition.value / stats.totalValue) * 100).toFixed(1)}% 포트폴리오
                  비중)
                </p>
                <p
                  className={cn(
                    'text-sm font-medium',
                    stats.largestPosition.pnl > 0 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
                  )}
                >
                  {stats.largestPosition.pnl > 0 ? '+' : ''}₩
                  {stats.largestPosition.pnl.toLocaleString()} ({stats.largestPosition.pnlPercent > 0 ? '+' : ''}
                  {Number(stats.largestPosition.pnlPercent).toFixed(2)}%)
                </p>
              </div>
            </CardContent>
          </Card>
        )}

        {stats.riskiestPosition && (
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-sm font-medium flex items-center gap-2">
                <TrendingDown className="h-4 w-4" />
                가장 변동성 높은 포지션
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-1">
                <p className="text-2xl font-bold">{formatStockLabel(stats.riskiestPosition.name, stats.riskiestPosition.symbol)}</p>
                <p className="text-sm text-muted-foreground">
                  ₩{stats.riskiestPosition.value.toLocaleString()}
                </p>
                <p
                  className={cn(
                    'text-sm font-medium',
                    stats.riskiestPosition.pnl > 0 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
                  )}
                >
                  {stats.riskiestPosition.pnl > 0 ? '+' : ''}₩
                  {stats.riskiestPosition.pnl.toLocaleString()} ({stats.riskiestPosition.pnlPercent > 0 ? '+' : ''}
                  {Number(stats.riskiestPosition.pnlPercent).toFixed(2)}%)
                </p>
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
