'use client'

/**
 * ES Sentiment Trend Widget
 * Shows sentiment trend over time from Elasticsearch aggregation.
 * Uses the /api/v1/search/news/sentiment-trend endpoint.
 */

import { useState } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { CardSkeleton } from '@/components/ui/skeletons'
import { TrendingUp, TrendingDown, BarChart3 } from 'lucide-react'
import { useESSentimentTrend } from '@/lib/hooks/use-intelligence-queries'
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts'

interface ESSentimentTrendWidgetProps {
  symbol?: string
  days?: number
}

export default function ESSentimentTrendWidget({ symbol, days = 14 }: ESSentimentTrendWidgetProps) {
  const [interval, setInterval] = useState<'hour' | 'day' | 'week'>('day')

  const { data, isLoading } = useESSentimentTrend(
    { symbol, days, interval },
    { staleTime: 300_000 },
  )

  if (isLoading) return <CardSkeleton className="h-64" />
  if (!data || data.buckets.length === 0) {
    return (
      <Card>
        <CardHeader className="py-3 px-4">
          <CardTitle className="text-sm flex items-center gap-1.5">
            <BarChart3 className="h-4 w-4" />
            감성 트렌드 (ES)
          </CardTitle>
        </CardHeader>
        <CardContent className="px-4 pb-3">
          <p className="text-xs text-muted-foreground">데이터 없음</p>
        </CardContent>
      </Card>
    )
  }

  const chartData = data.buckets.map((b) => ({
    date: b.date.slice(0, 10),
    긍정: Math.round(b.avg_positive * 100),
    부정: Math.round(b.avg_negative * 100),
    중립: Math.round(b.avg_neutral * 100),
    기사수: b.article_count,
  }))

  // Calculate overall trend
  const firstHalf = chartData.slice(0, Math.floor(chartData.length / 2))
  const secondHalf = chartData.slice(Math.floor(chartData.length / 2))
  const avgFirst = firstHalf.length > 0 ? firstHalf.reduce((s, d) => s + d.긍정, 0) / firstHalf.length : 50
  const avgSecond = secondHalf.length > 0 ? secondHalf.reduce((s, d) => s + d.긍정, 0) / secondHalf.length : 50
  const trendUp = avgSecond > avgFirst + 3

  return (
    <Card>
      <CardHeader className="py-3 px-4">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm flex items-center gap-1.5">
            <BarChart3 className="h-4 w-4" />
            감성 트렌드 (ES)
            {symbol && <Badge variant="secondary" className="text-[10px]">{symbol}</Badge>}
          </CardTitle>
          <div className="flex items-center gap-1">
            {trendUp ? (
              <Badge variant="default" className="bg-green-500/10 text-green-600 text-[10px]">
                <TrendingUp className="h-3 w-3 mr-0.5" /> 긍정↑
              </Badge>
            ) : (
              <Badge variant="default" className="bg-red-500/10 text-red-600 text-[10px]">
                <TrendingDown className="h-3 w-3 mr-0.5" /> 부정↑
              </Badge>
            )}
            <select
              value={interval}
              onChange={(e) => setInterval(e.target.value as 'hour' | 'day' | 'week')}
              className="text-[10px] border rounded px-1 py-0.5 bg-background"
            >
              <option value="hour">시간별</option>
              <option value="day">일별</option>
              <option value="week">주별</option>
            </select>
          </div>
        </div>
        <p className="text-xs text-muted-foreground">
          총 {data.total_articles.toLocaleString()}건 분석 · {data.took_ms}ms
        </p>
      </CardHeader>
      <CardContent className="px-2 pb-3">
        <ResponsiveContainer width="100%" height={180}>
          <AreaChart data={chartData} margin={{ top: 5, right: 10, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
            <XAxis dataKey="date" tick={{ fontSize: 10 }} />
            <YAxis tick={{ fontSize: 10 }} domain={[0, 100]} unit="%" />
            <Tooltip
              contentStyle={{ fontSize: 11 }}
              formatter={(value: number, name: string) => [`${value}%`, name]}
            />
            <Legend wrapperStyle={{ fontSize: 10 }} />
            <Area type="monotone" dataKey="긍정" stroke="#22c55e" fill="#22c55e" fillOpacity={0.2} stackId="1" />
            <Area type="monotone" dataKey="중립" stroke="#94a3b8" fill="#94a3b8" fillOpacity={0.1} stackId="1" />
            <Area type="monotone" dataKey="부정" stroke="#ef4444" fill="#ef4444" fillOpacity={0.2} stackId="1" />
          </AreaChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  )
}
