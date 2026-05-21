'use client'

/**
 * AI Intelligence Dashboard — "오늘의 시장 요약" widget
 * 
 * Shows at-a-glance summary: indices, sentiment trend, top recommendation,
 * key news, and quick links to deeper analysis tabs.
 */

import { useMemo } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeletons'
import { cn, formatStockLabel } from '@/lib/utils'
import {
  TrendingUp, TrendingDown, Brain, Newspaper, Target,
  BarChart3, AlertTriangle, ArrowRight,
} from 'lucide-react'
import {
  useAIBriefing,
  useCrawlerRecommendations,
  useSentimentHistory,
  useAILatestNews,
} from '@/lib/hooks/use-queries'
import { useMarketOverview, useMarketSentiment } from '@/lib/hooks/use-queries'

interface IntelligenceDashboardProps {
  onNavigateTab: (tab: string) => void
  onSelectSymbol: (symbol: string) => void
}

export default function IntelligenceDashboard({ onNavigateTab, onSelectSymbol }: IntelligenceDashboardProps) {
  const { data: overview, isLoading: overviewLoading } = useMarketOverview({ staleTime: 30_000 })
  const { data: sentiment } = useMarketSentiment({ staleTime: 60_000 })
  const { data: briefing, isLoading: briefingLoading } = useAIBriefing(undefined, { staleTime: 300_000 })
  const { data: topRecs, isLoading: recsLoading } = useCrawlerRecommendations(3, { staleTime: 300_000 })
  const { data: sentimentHistory } = useSentimentHistory({ hours: 48 }, { staleTime: 300_000 })
  const { data: latestNews, isLoading: newsLoading } = useAILatestNews({ limit: 3, hours: 72 }, { staleTime: 60_000 })

  // Parse briefing summary (first 2 sentences)
  const briefingSummary = useMemo(() => {
    const text = briefing?.briefing || briefing?.market_summary || ''
    if (!text) return null
    // Strip markdown headers and get first 150 chars
    const cleaned = text.replace(/^#+\s+.+$/gm, '').replace(/\*\*/g, '').trim()
    return cleaned.length > 150 ? cleaned.slice(0, 150) + '…' : cleaned
  }, [briefing])

  // Sentiment trend mini sparkline data
  const sentimentTrend = useMemo(() => {
    if (!sentimentHistory?.data?.length) return null
    return sentimentHistory.data.slice(-12).map(d => ({
      score: Number(d.score ?? 0),
      label: d.timestamp?.split('T')[1]?.slice(0, 5) ?? '',
    }))
  }, [sentimentHistory])

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 p-2">
      {/* 1. Market Indices Card */}
      <Card className="col-span-1">
        <CardContent className="p-3">
          <div className="flex items-center gap-1.5 mb-2">
            <BarChart3 className="h-4 w-4 text-primary" />
            <span className="text-xs font-semibold">시장 지수</span>
          </div>
          {overviewLoading ? (
            <div className="space-y-2">
              <Skeleton className="h-6 w-full" />
              <Skeleton className="h-6 w-full" />
            </div>
          ) : overview?.indices?.slice(0, 4).map((idx) => (
            <div key={idx.code} className="flex items-center justify-between py-1 border-b last:border-0">
              <span className="text-xs text-muted-foreground">{idx.name}</span>
              <div className="flex items-center gap-1">
                <span className="text-xs font-medium tabular-nums">
                  {idx.value?.toLocaleString(undefined, { maximumFractionDigits: 1 })}
                </span>
                <span className={cn('text-[10px] tabular-nums', (idx.changePercent ?? 0) >= 0 ? 'text-green-500' : 'text-red-500')}>
                  {(idx.changePercent ?? 0) >= 0 ? '+' : ''}{Number(idx.changePercent ?? 0).toFixed(2)}%
                </span>
              </div>
            </div>
          ))}
          {sentiment && (
            <div className="flex items-center justify-between mt-2 pt-2 border-t">
              <span className="text-[10px] text-muted-foreground">시장 감성</span>
              <Badge variant={sentiment.overall === 'bullish' ? 'default' : sentiment.overall === 'bearish' ? 'destructive' : 'secondary'} className="text-[10px]">
                {sentiment.overall === 'bullish' ? '🐂 강세' : sentiment.overall === 'bearish' ? '🐻 약세' : '⚖️ 중립'}
              </Badge>
            </div>
          )}
        </CardContent>
      </Card>

      {/* 2. AI Briefing Summary Card */}
      <Card className="col-span-1">
        <CardContent className="p-3">
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center gap-1.5">
              <Brain className="h-4 w-4 text-primary" />
              <span className="text-xs font-semibold">AI 브리핑</span>
            </div>
            <Button variant="ghost" size="sm" className="h-6 px-2 text-[10px]" onClick={() => onNavigateTab('briefing')}>
              자세히 <ArrowRight className="h-3 w-3 ml-0.5" />
            </Button>
          </div>
          {briefingLoading ? (
            <div className="space-y-1.5">
              <Skeleton className="h-3 w-full" />
              <Skeleton className="h-3 w-4/5" />
              <Skeleton className="h-3 w-3/5" />
            </div>
          ) : briefingSummary ? (
            <p className="text-[11px] text-muted-foreground leading-relaxed line-clamp-4">{briefingSummary}</p>
          ) : (
            <p className="text-[11px] text-muted-foreground">오늘의 브리핑이 아직 생성되지 않았습니다</p>
          )}
          {/* Sentiment Trend Mini Bar */}
          {sentimentTrend && (
            <div className="flex items-end gap-px h-6 mt-2 pt-2 border-t">
              {sentimentTrend.map((d, i) => (
                <div
                  key={i}
                  className={cn('flex-1 rounded-t', d.score >= 0.5 ? 'bg-green-400/70' : d.score >= 0.3 ? 'bg-yellow-400/70' : 'bg-red-400/70')}
                  style={{ height: `${Math.max(d.score * 100, 10)}%` }}
                  title={`${d.label}: ${Number(d.score).toFixed(2)}`}
                />
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* 3. Top AI Recommendations Card */}
      <Card className="col-span-1">
        <CardContent className="p-3">
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center gap-1.5">
              <Target className="h-4 w-4 text-primary" />
              <span className="text-xs font-semibold">AI 추천 TOP 3</span>
            </div>
            <Button variant="ghost" size="sm" className="h-6 px-2 text-[10px]" onClick={() => onNavigateTab('ai')}>
              전체 <ArrowRight className="h-3 w-3 ml-0.5" />
            </Button>
          </div>
          {recsLoading ? (
            <div className="space-y-2">
              {[1, 2, 3].map(i => <Skeleton key={i} className="h-8 w-full" />)}
            </div>
          ) : topRecs?.length ? (
            <div className="space-y-1.5">
              {topRecs.slice(0, 3).map((rec, i) => (
                <button
                  key={rec.symbol}
                  className="w-full flex items-center justify-between py-1.5 px-2 rounded hover:bg-muted/60 transition-colors text-left"
                  onClick={() => onSelectSymbol(rec.symbol)}
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="text-[10px] font-bold text-primary shrink-0">#{i + 1}</span>
                    <span className="text-xs font-medium truncate">{formatStockLabel(rec.name, rec.symbol)}</span>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <Badge variant="secondary" className="text-[9px] h-4 px-1">
                      {Number(rec.total_score ?? 0).toFixed(0)}점
                    </Badge>
                    <span className={cn('text-[10px] tabular-nums', Number(rec.price_change_pct ?? 0) >= 0 ? 'text-green-500' : 'text-red-500')}>
                      {Number(rec.price_change_pct ?? 0) >= 0 ? '+' : ''}{Number(rec.price_change_pct ?? 0).toFixed(1)}%
                    </span>
                  </div>
                </button>
              ))}
            </div>
          ) : (
            <p className="text-[11px] text-muted-foreground">추천 데이터가 없습니다</p>
          )}
        </CardContent>
      </Card>

      {/* 4. Key News Card */}
      <Card className="col-span-1">
        <CardContent className="p-3">
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center gap-1.5">
              <Newspaper className="h-4 w-4 text-primary" />
              <span className="text-xs font-semibold">핵심 뉴스</span>
            </div>
            <Button variant="ghost" size="sm" className="h-6 px-2 text-[10px]" onClick={() => onNavigateTab('news')}>
              전체 <ArrowRight className="h-3 w-3 ml-0.5" />
            </Button>
          </div>
          {newsLoading ? (
            <div className="space-y-2">
              {[1, 2, 3].map(i => <Skeleton key={i} className="h-6 w-full" />)}
            </div>
          ) : latestNews?.articles?.length ? (
            <div className="space-y-1.5">
              {latestNews.articles.slice(0, 3).map((article, i) => (
                <div key={article.id || i} className="flex items-start gap-1.5 py-1">
                  {article.sentiment === 'positive' ? (
                    <TrendingUp className="h-3 w-3 text-green-500 shrink-0 mt-0.5" />
                  ) : article.sentiment === 'negative' ? (
                    <TrendingDown className="h-3 w-3 text-red-500 shrink-0 mt-0.5" />
                  ) : (
                    <AlertTriangle className="h-3 w-3 text-yellow-500 shrink-0 mt-0.5" />
                  )}
                  <div className="min-w-0">
                    <p className="text-[11px] font-medium line-clamp-1">{article.title}</p>
                    <div className="flex items-center gap-1 mt-0.5">
                      <span className="text-[9px] text-muted-foreground">{article.source}</span>
                      {article.symbols?.[0] && (
                        <button
                          className="text-[9px] text-primary hover:underline"
                          onClick={() => onSelectSymbol(article.symbols[0])}
                        >
                          {article.symbols[0]}
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-[11px] text-muted-foreground">최신 뉴스가 없습니다</p>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
