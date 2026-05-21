/**
 * Strategy Optimization Heatmap Component
 * 2D visualization of parameter optimization results
 * Features: Interactive heatmap, best point marker, tooltip with metrics
 */
'use client';

import React, { useCallback, useMemo, useState } from 'react';
import { ResponsiveContainer, ScatterChart, Scatter, XAxis, YAxis, ZAxis, Tooltip, Cell, CartesianGrid } from 'recharts';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Star, TrendingUp } from 'lucide-react';
import { cn } from '@/lib/utils';

export interface OptimizationResult {
  parameters: Record<string, number>;
  metrics: {
    sharpe_ratio: number;
    total_return: number;
    max_drawdown: number;
    win_rate: number;
    profit_factor?: number;
    total_trades?: number;
  };
}

export interface OptimizationHeatmapProps {
  results: OptimizationResult[];
  paramX: string; // Parameter name for X axis
  paramY: string; // Parameter name for Y axis
  metric: 'sharpe_ratio' | 'total_return' | 'win_rate';
  onResultClick?: (result: OptimizationResult) => void;
  onApplyBest?: (result: OptimizationResult) => void;
  className?: string;
}

export const OptimizationHeatmap: React.FC<OptimizationHeatmapProps> = ({
  results,
  paramX,
  paramY,
  metric,
  onResultClick,
  onApplyBest,
  className,
}) => {
  const [hoveredPoint, setHoveredPoint] = useState<OptimizationResult | null>(null);
  
  /**
   * Prepare data for scatter chart
   */
  const chartData = useMemo(() => {
    return results.map((result) => ({
      x: result.parameters[paramX],
      y: result.parameters[paramY],
      z: result.metrics[metric],
      result,
    }));
  }, [results, paramX, paramY, metric]);
  
  /**
   * Find best result
   */
  const bestResult = useMemo(() => {
    if (results.length === 0) return null;
    
    return results.reduce((best, current) => {
      return current.metrics[metric] > best.metrics[metric] ? current : best;
    });
  }, [results, metric]);
  
  /**
   * Precompute min/max for color scale (O(N) once instead of O(N) per cell)
   */
  const { zMin, zMax, zRange } = useMemo(() => {
    if (chartData.length === 0) return { zMin: 0, zMax: 0, zRange: 0 };
    const zValues = chartData.map((d) => d.z);
    const min = Math.min(...zValues);
    const max = Math.max(...zValues);
    return { zMin: min, zMax: max, zRange: max - min };
  }, [chartData]);

  const getColor = useCallback((value: number) => {
    // Guard against division by zero when all values are identical
    const normalized = zRange !== 0 ? (value - zMin) / zRange : 0.5;
    
    // Color gradient: red (bad) -> yellow (ok) -> green (good)
    if (normalized < 0.5) {
      // Red to Yellow
      const r = 255;
      const g = Math.round(255 * (normalized * 2));
      return `rgb(${r}, ${g}, 0)`;
    } else {
      // Yellow to Green
      const r = Math.round(255 * (1 - (normalized - 0.5) * 2));
      const g = 255;
      return `rgb(${r}, ${g}, 0)`;
    }
  }, [zMin, zRange]);
  
  /**
   * Format metric label
   */
  const getMetricLabel = () => {
    switch (metric) {
      case 'sharpe_ratio':
        return '샤프 비율';
      case 'total_return':
        return '총 수익률 (%)';
      case 'win_rate':
        return '승률 (%)';
      default:
        return metric;
    }
  };
  
  /**
   * Custom tooltip
   */
  const CustomTooltip = ({ active, payload }: { active?: boolean; payload?: Array<{ payload: Record<string, unknown> }> }) => {
    if (!active || !payload || payload.length === 0) return null;
    
    const data = payload[0].payload;
    const result = data.result as OptimizationResult;
    
    return (
      <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg shadow-xl p-3 min-w-[200px]">
        <div className="space-y-2">
          <div>
            <div className="text-xs text-gray-600 dark:text-gray-400">파라미터</div>
            <div className="text-sm font-medium">
              {paramX}: {String(data.x)}
            </div>
            <div className="text-sm font-medium">
              {paramY}: {String(data.y)}
            </div>
          </div>
          
          <div className="pt-2 border-t border-gray-200 dark:border-gray-700">
            <div className="text-xs text-gray-600 dark:text-gray-400 mb-1">지표</div>
            <div className="space-y-1 text-xs">
              <div className="flex justify-between">
                <span>샤프 비율:</span>
                <span className="font-medium">{Number(result.metrics.sharpe_ratio).toFixed(2)}</span>
              </div>
              <div className="flex justify-between">
                <span>총 수익률:</span>
                <span className={cn(
                  "font-medium",
                  result.metrics.total_return >= 0 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
                )}>
                  {result.metrics.total_return >= 0 ? '+' : ''}
                  {Number(result.metrics.total_return).toFixed(2)}%
                </span>
              </div>
              <div className="flex justify-between">
                <span>최대 납입:</span>
                <span className="font-medium text-red-600 dark:text-red-400">
                  {Number(result.metrics.max_drawdown).toFixed(2)}%
                </span>
              </div>
              <div className="flex justify-between">
                <span>승률:</span>
                <span className="font-medium">{Number(result.metrics.win_rate).toFixed(1)}%</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  };
  
  if (results.length === 0) {
    return (
      <Card className={cn("p-6", className)}>
        <div className="text-center text-gray-500 dark:text-gray-400">
          표시할 최적화 결과가 없습니다
        </div>
      </Card>
    );
  }
  
  return (
    <Card className={cn("p-6", className)}>
      {/* Header */}
      <div className="flex items-center justify-between mb-4">
        <div>
          <h3 className="text-lg font-semibold">최적화 히트맵</h3>
          <p className="text-sm text-gray-600 dark:text-gray-400">
            {results.length}개 파라미터 조합 테스트됨
          </p>
        </div>
        
        {bestResult && onApplyBest && (
          <Button
            onClick={() => onApplyBest(bestResult)}
            className="bg-green-600 hover:bg-green-700 dark:bg-green-700 dark:hover:bg-green-600"
          >
            <Star className="w-4 h-4 mr-2" />
            최적 적용
          </Button>
        )}
      </div>
      
      {/* Best Result Banner */}
      {bestResult && (
        <div className="mb-4 p-3 bg-green-50 dark:bg-green-950/20 border border-green-200 dark:border-green-800 rounded-lg">
          <div className="flex items-center gap-2 mb-2">
            <Star className="w-4 h-4 text-yellow-500 fill-yellow-500" />
            <span className="text-sm font-medium text-green-900 dark:text-green-100">
              최적 구성
            </span>
            <Badge variant="outline" className="text-xs">
              {getMetricLabel()}: {bestResult.metrics[metric].toFixed(2)}
            </Badge>
          </div>
          
          <div className="text-xs text-gray-700 dark:text-gray-300 space-x-3">
            <span>{paramX}: <span className="font-medium">{bestResult.parameters[paramX]}</span></span>
            <span>{paramY}: <span className="font-medium">{bestResult.parameters[paramY]}</span></span>
          </div>
        </div>
      )}
      
      {/* Heatmap Chart */}
      <div className="w-full" style={{ height: 500 }}>
        <ResponsiveContainer>
          <ScatterChart
            margin={{ top: 20, right: 20, bottom: 60, left: 60 }}
          >
            <CartesianGrid strokeDasharray="3 3" />
            
            <XAxis
              type="number"
              dataKey="x"
              name={paramX}
              label={{ value: paramX, position: 'bottom', offset: 40 }}
            />
            
            <YAxis
              type="number"
              dataKey="y"
              name={paramY}
              label={{ value: paramY, angle: -90, position: 'left', offset: 40 }}
            />
            
            <ZAxis
              type="number"
              dataKey="z"
              range={[100, 1000]}
              name={getMetricLabel()}
            />
            
            <Tooltip content={<CustomTooltip />} />
            
            <Scatter
              data={chartData}
              shape="circle"
              onClick={(data) => {
                if (data && onResultClick) {
                  onResultClick(data.result);
                }
              }}
              style={{ cursor: 'pointer' }}
            >
              {chartData.map((entry, index) => {
                const isBest = bestResult && 
                  entry.result.parameters[paramX] === bestResult.parameters[paramX] &&
                  entry.result.parameters[paramY] === bestResult.parameters[paramY];
                
                return (
                  <Cell
                    key={`cell-${index}`}
                    fill={getColor(entry.z)}
                    stroke={isBest ? '#fbbf24' : 'none'}
                    strokeWidth={isBest ? 3 : 0}
                  />
                );
              })}
            </Scatter>
          </ScatterChart>
        </ResponsiveContainer>
      </div>
      
      {/* Legend */}
      <div className="mt-4 flex items-center justify-center gap-4 text-xs text-gray-600 dark:text-gray-400">
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 rounded-full bg-red-500" />
          <span>낮은 {getMetricLabel()}</span>
        </div>
        
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 rounded-full bg-yellow-500" />
          <span>보통</span>
        </div>
        
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 rounded-full bg-green-500" />
          <span>높은 {getMetricLabel()}</span>
        </div>
        
        {bestResult && (
          <>
            <div className="border-l border-gray-300 dark:border-gray-600 h-4 mx-2" />
            <div className="flex items-center gap-2">
              <Star className="w-4 h-4 text-yellow-500 fill-yellow-500" />
              <span>최적 결과</span>
            </div>
          </>
        )}
      </div>
    </Card>
  );
};
