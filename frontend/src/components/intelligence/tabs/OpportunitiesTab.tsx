'use client'

import { useState } from 'react'
import { useAIOpportunities, useCrawlerRecommendations, useSentimentSummary, useInstitutionalFlow } from '@/lib/hooks/use-queries'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { CardSkeleton, Skeleton } from '@/components/ui/skeletons'
import { cn, formatStockLabel } from '@/lib/utils'
import { Target, AlertCircle, RefreshCw, ChevronDown, Sparkles } from 'lucide-react'

/** Inline detail panel that loads on-demand when a card is expanded */
function ExpandedDetail({ symbol, onAnalyze }: Readonly<{ symbol: string; onAnalyze: () => void }>) {
  const { data: sentimentData, isLoading: sentLoading } = useSentimentSummary(symbol, 7, { enabled: !!symbol })
  const { data: flowData, isLoading: flowLoading } = useInstitutionalFlow(symbol, 7, {
    enabled: !!symbol,
    refetchIntervalInBackground: false,
  })

  return (
    <div className="mt-2 pt-2 border-t space-y-2">
      {/* Sentiment Summary */}
      <div>
        <span className="text-[10px] text-muted-foreground">7일 감성 분석</span>
        {sentLoading ? <Skeleton className="h-5 w-full mt-1" /> : sentimentData ? (
          <div className="flex items-center gap-2 mt-0.5">
            <div className="flex-1 bg-muted rounded-full h-2 overflow-hidden">
              <div className="h-full flex">
                <div className="bg-green-500 h-full" style={{ width: `${(sentimentData.positive_count / Math.max(sentimentData.total_news, 1)) * 100}%` }} />
                <div className="bg-gray-400 h-full" style={{ width: `${(sentimentData.neutral_count / Math.max(sentimentData.total_news, 1)) * 100}%` }} />
                <div className="bg-red-500 h-full" style={{ width: `${(sentimentData.negative_count / Math.max(sentimentData.total_news, 1)) * 100}%` }} />
              </div>
            </div>
            <span className={cn('text-[10px] tabular-nums font-medium', sentimentData.avg_sentiment >= 0 ? 'text-green-500' : 'text-red-500')}>
              {sentimentData.avg_sentiment >= 0 ? '+' : ''}{Number(sentimentData.avg_sentiment).toFixed(2)}
            </span>
            <span className="text-[10px] text-muted-foreground">({sentimentData.total_news}건)</span>
          </div>
        ) : <span className="text-[10px] text-muted-foreground">데이터 없음</span>}
      </div>

      {/* Flow Summary */}
      <div>
        <span className="text-[10px] text-muted-foreground">7일 수급</span>
        {flowLoading ? <Skeleton className="h-5 w-full mt-1" /> : flowData?.net_flow != null ? (
          <div className="flex items-center gap-2 mt-0.5">
            <Badge variant={flowData.net_flow >= 0 ? 'default' : 'destructive'} className="text-[10px]">
              순매수 {flowData.net_flow >= 0 ? '+' : ''}{flowData.net_flow.toLocaleString()}
            </Badge>
          </div>
        ) : <span className="text-[10px] text-muted-foreground">데이터 없음</span>}
      </div>

      {/* Action */}
      <Button size="sm" className="h-7 text-xs w-full gap-1" onClick={(e) => { e.stopPropagation(); onAnalyze() }}>
        <Sparkles className="h-3 w-3" /> AI 심층 분석
      </Button>
    </div>
  )
}

export default function OpportunitiesTab({ onSelectSymbol }: { onSelectSymbol?: (symbol: string) => void }) {
  const [expandedSymbol, setExpandedSymbol] = useState<string | null>(null)
  const { data: opportunities, isLoading, isError, refetch } = useAIOpportunities({
    staleTime: 600_000,
  })

  const { data: crawlerRecs, isLoading: crawlerLoading, isError: crawlerError, refetch: crawlerRefetch } = useCrawlerRecommendations(30, {
    staleTime: 600_000,
  })

  if (isLoading || crawlerLoading) return <CardSkeleton className="h-64" />

  if (isError && crawlerError) return (
    <div className="flex flex-col items-center justify-center gap-3 py-12">
      <AlertCircle className="h-8 w-8 text-destructive" />
      <p className="text-sm text-muted-foreground">기회 분석 데이터를 불러오는데 실패했습니다</p>
      <Button size="sm" variant="outline" onClick={() => { refetch(); crawlerRefetch() }}>
        <RefreshCw className="h-3 w-3 mr-1" /> 다시 시도
      </Button>
    </div>
  )

  const items = opportunities || []
  const recs = crawlerRecs || []

  return (
    <div className="space-y-6 p-3">
      {/* Crawler Pipeline Recommendations (DB-backed) */}
      {recs.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold mb-2">📊 크롤러 파이프라인 추천 ({recs[0]?.run_date})</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {recs.map((r) => (
              <Card key={`${r.symbol}-${r.rank}`} className="hover:border-primary/50 transition-colors cursor-pointer" onClick={() => setExpandedSymbol(prev => prev === r.symbol ? null : r.symbol)}>
                <CardContent className="p-3">
                  <div className="flex items-center justify-between mb-1">
                    <h4 className="text-sm font-bold">#{r.rank} {r.name}</h4>
                    <div className="flex items-center gap-1">
                      <Badge variant={r.total_score >= 7 ? 'default' : 'secondary'}>
                        {Number(r.total_score).toFixed(1)}점
                      </Badge>
                      <ChevronDown className={cn('h-3.5 w-3.5 text-muted-foreground transition-transform', expandedSymbol === r.symbol && 'rotate-180')} />
                    </div>
                  </div>
                  <p className="text-[11px] text-muted-foreground">{formatStockLabel(r.name, r.symbol)}</p>
                  {r.summary && <p className="text-xs text-muted-foreground mt-1 line-clamp-2">{r.summary}</p>}
                  <div className="flex gap-1 mt-2 flex-wrap">
                    {(r.keywords ?? []).map((kw) => (
                      <Badge key={kw} variant="outline" className="text-[10px]">{kw}</Badge>
                    ))}
                    {r.price_change_pct != null && (
                      <Badge variant="outline" className="text-[10px]">
                        {r.price_change_pct >= 0 ? '+' : ''}{Number(r.price_change_pct).toFixed(2)}%
                      </Badge>
                    )}
                  </div>
                  {expandedSymbol === r.symbol && (
                    <ExpandedDetail symbol={r.symbol} onAnalyze={() => onSelectSymbol?.(r.symbol)} />
                  )}
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      )}

      {/* AI LLM Opportunities */}
      <div>
        <h3 className="text-sm font-semibold mb-2">🤖 AI 기회 분석</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {items.length === 0 ? (
            <div className="md:col-span-2 flex flex-col items-center justify-center h-32 text-sm text-muted-foreground gap-2">
              <Target className="h-6 w-6 text-muted-foreground/50" />
              AI 기회 분석 데이터가 없습니다
            </div>
          ) : (
            items.map((opp: { symbol?: string; title?: string; score?: number; reason?: string; description?: string; type?: string; risk?: string }, i: number) => (
              <Card key={opp.symbol || opp.title || i} className="hover:border-primary/50 transition-colors cursor-pointer" onClick={() => opp.symbol && setExpandedSymbol(prev => prev === opp.symbol ? null : (opp.symbol ?? null))}>
                <CardContent className="p-3">
                  <div className="flex items-center justify-between mb-2">
                    <h3 className="text-sm font-bold">{formatStockLabel(opp.title, opp.symbol) || opp.title}</h3>
                    <div className="flex items-center gap-1">
                      <Badge variant={(opp.score ?? 0) > 0.7 ? 'default' : 'secondary'}>
                        스코어 {Number((opp.score || 0) * 100).toFixed(0)}
                      </Badge>
                      {opp.symbol && <ChevronDown className={cn('h-3.5 w-3.5 text-muted-foreground transition-transform', expandedSymbol === opp.symbol && 'rotate-180')} />}
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground line-clamp-3">{opp.reason || opp.description}</p>
                  <div className="flex gap-1 mt-2">
                    {opp.type && <Badge variant="outline" className="text-[10px]">{opp.type}</Badge>}
                    {opp.risk && <Badge variant="outline" className="text-[10px]">리스크: {opp.risk}</Badge>}
                  </div>
                  {opp.symbol && expandedSymbol === opp.symbol && (
                    <ExpandedDetail symbol={opp.symbol} onAnalyze={() => onSelectSymbol?.(opp.symbol!)} />
                  )}
                </CardContent>
              </Card>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
