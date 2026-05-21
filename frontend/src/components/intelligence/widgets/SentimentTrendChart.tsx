'use client'

import { useMemo } from 'react'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { CardSkeleton } from '@/components/ui/skeletons'
import { TrendingUp, TrendingDown, Minus } from 'lucide-react'
import { useSentimentHistory } from '@/lib/hooks/use-queries'
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
} from 'recharts'

interface DataPoint {
  timestamp: string
  score: number
  sentiment?: string
  source?: string
}

export default function SentimentTrendChart() {
  const { data: history, isLoading } = useSentimentHistory({ hours: 72 }, {
    staleTime: 300_000,
    refetchInterval: 300_000,
    refetchIntervalInBackground: false,
  })

  const chartData = useMemo(() => {
    if (!history?.data?.length) return null
    const points: DataPoint[] = history.data
      .map((d: DataPoint) => ({
        timestamp: d.timestamp,
        score: Number(d.score ?? 0.5),
        sentiment: d.sentiment,
        source: d.source,
      }))
      .sort((a: DataPoint, b: DataPoint) => a.timestamp.localeCompare(b.timestamp))

    // Group by hour for smoother visualization
    const hourly = new Map<string, { sum: number; count: number }>()
    for (const pt of points) {
      const hourKey = pt.timestamp.slice(0, 13) // "2026-03-30T14"
      const entry = hourly.get(hourKey)
      if (entry) {
        entry.sum += pt.score
        entry.count += 1
      } else {
        hourly.set(hourKey, { sum: pt.score, count: 1 })
      }
    }

    return Array.from(hourly.entries()).map(([hour, { sum, count }]) => ({
      hour,
      label: hour.slice(5, 16).replace('T', ' ') + 'h',
      avgScore: Math.round((sum / count) * 1000) / 10, // percentage with 1 decimal
    }))
  }, [history])

  const trend = useMemo(() => {
    if (!chartData || chartData.length < 4) return null
    const half = Math.floor(chartData.length / 2)
    const firstHalf = chartData.slice(0, half)
    const secondHalf = chartData.slice(half)
    const avgFirst = firstHalf.reduce((s, d) => s + d.avgScore, 0) / firstHalf.length
    const avgSecond = secondHalf.reduce((s, d) => s + d.avgScore, 0) / secondHalf.length
    const delta = avgSecond - avgFirst
    return { direction: delta > 3 ? 'up' : delta < -3 ? 'down' : 'flat', delta }
  }, [chartData])

  if (isLoading) return <CardSkeleton className="h-40 mx-3 mb-3" />
  if (!chartData || chartData.length === 0) return null

  return (
    <Card className="mx-3 mb-3">
      <CardHeader className="py-3 px-4">
        <div className="flex items-center justify-between">
          <div>
            <CardTitle className="text-sm flex items-center gap-1.5">
              시장 감성 트렌드
              {trend && (
                <>
                  {trend.direction === 'up' && <TrendingUp className="h-4 w-4 text-green-500" />}
                  {trend.direction === 'down' && <TrendingDown className="h-4 w-4 text-red-500" />}
                  {trend.direction === 'flat' && <Minus className="h-4 w-4 text-gray-500" />}
                </>
              )}
            </CardTitle>
            <CardDescription className="text-xs">최근 72시간 시간대별 감성 스코어 추이 ({chartData.length}개 구간)</CardDescription>
          </div>
          {trend && (
            <Badge variant={trend.direction === 'up' ? 'default' : trend.direction === 'down' ? 'destructive' : 'secondary'} className="text-[10px]">
              {trend.direction === 'up' ? '📈 감성 개선' : trend.direction === 'down' ? '📉 감성 악화' : '➡️ 보합'}
              {' '}{Number(trend.delta).toFixed(1)}pt
            </Badge>
          )}
        </div>
      </CardHeader>
      <CardContent className="px-2 pb-3">
        <ResponsiveContainer width="100%" height={140}>
          <AreaChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: -16 }}>
            <defs>
              <linearGradient id="sentimentFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="hsl(var(--primary))" stopOpacity={0.35} />
                <stop offset="95%" stopColor="hsl(var(--primary))" stopOpacity={0.05} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.08} />
            <XAxis
              dataKey="label"
              tick={{ fontSize: 9 }}
              interval="preserveStartEnd"
              tickLine={false}
              axisLine={false}
            />
            <YAxis
              domain={['dataMin - 2', 'dataMax + 2']}
              tick={{ fontSize: 9 }}
              tickFormatter={(v: number) => `${v}%`}
              tickLine={false}
              axisLine={false}
            />
            <Tooltip
              contentStyle={{ fontSize: 11, borderRadius: 8, padding: '6px 10px' }}
              formatter={(value: number) => [`${Number(value).toFixed(1)}%`, '감성 지수']}
              labelFormatter={(label: string) => `🕐 ${label}`}
            />
            <ReferenceLine y={50} stroke="#888" strokeDasharray="4 4" strokeOpacity={0.3} label={{ value: '중립', fontSize: 9, fill: '#888' }} />
            <Area
              type="monotone"
              dataKey="avgScore"
              stroke="hsl(var(--primary))"
              strokeWidth={2}
              fill="url(#sentimentFill)"
              dot={false}
              activeDot={{ r: 4, strokeWidth: 2 }}
            />
          </AreaChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  )
}
