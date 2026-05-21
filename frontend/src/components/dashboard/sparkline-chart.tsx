'use client'

import { LineChart, Line, ResponsiveContainer } from 'recharts'
import { cn } from '@/lib/utils'

interface SparklineChartProps {
  data: Array<{ value: number; timestamp?: string }>
  color?: string
  className?: string
  showTooltip?: boolean
}

export function SparklineChart({ 
  data, 
  color = 'hsl(var(--primary))', 
  className,
  showTooltip = false 
}: SparklineChartProps) {
  if (!data || data.length === 0) {
    return (
      <div data-testid="sparkline-chart" className={cn('h-12 w-full flex items-center justify-center', className)}>
        <span className="text-xs text-muted-foreground">데이터 없음</span>
      </div>
    )
  }

  // Determine trend (up or down)
  const firstValue = data[0]?.value || 0
  const lastValue = data[data.length - 1]?.value || 0
  const isUp = lastValue >= firstValue

  return (
    <div data-testid="sparkline-chart" className={cn('h-12 w-full', className)}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data}>
          <Line
            type="monotone"
            dataKey="value"
            stroke={color || (isUp ? 'hsl(142 76% 36%)' : 'hsl(0 84% 60%)')}
            strokeWidth={1.5}
            dot={false}
            isAnimationActive={true}
            animationDuration={500}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
