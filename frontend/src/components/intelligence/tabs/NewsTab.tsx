'use client'

import { useState, useMemo } from 'react'
import { useLatestNews, useTrendingNews, useESNewsSearch, useNewsSentiment, useStockNames } from '@/lib/hooks/use-queries'
import { formatRelativeTime, formatStockLabel } from '@/lib/utils'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { CardSkeleton } from '@/components/ui/skeletons'
import { TrendingUp, ChevronLeft, ChevronRight, BarChart3, AlertCircle, RefreshCw, Loader2 } from 'lucide-react'

const PAGE_SIZE = 20

function mapSentiment(s?: string | null): string {
  if (s === 'positive') return 'bullish'
  if (s === 'negative') return 'bearish'
  return 'neutral'
}

function mapProb(s?: string | null, score?: number): number {
  if (s === 'positive') return score ?? 0.7
  if (s === 'negative') return 1 - (score ?? 0.7)
  return 0.5
}

function sentimentVariant(s: string): 'default' | 'destructive' | 'secondary' {
  if (s === 'positive' || s === 'bullish') return 'default'
  if (s === 'negative' || s === 'bearish') return 'destructive'
  return 'secondary'
}

function sentimentLabel(s: string): string {
  if (s === 'positive' || s === 'bullish') return '긍정'
  if (s === 'negative' || s === 'bearish') return '부정'
  return '중립'
}

export default function NewsTab({ query, onSelectSymbol }: Readonly<{ query: string; onSelectSymbol?: (symbol: string) => void }>) {
  const [page, setPage] = useState(1)
  const { data: latestNews, isLoading: newsLoading, isError: newsError, refetch: newsRefetch } = useLatestNews(page, 72, PAGE_SIZE)
  const { data: trendingNews } = useTrendingNews()

  // ES full-text search when query >= 2 chars
  const { data: esResults, isLoading: esLoading, isError: esError, refetch: esRefetch } = useESNewsSearch(query, { limit: 30 }, {
    enabled: query.length >= 2,
    staleTime: 30_000,
  })

  const useES = query.length >= 2
  const articles = useES
    ? (esResults?.results || []).map((r) => ({
        id: r.article_id,
        title: r.title,
        summary: r.summary,
        source: r.source,
        published_at: r.published_at,
        symbols: r.symbols,
        sentiment: mapSentiment(r.sentiment),
        positive_prob: mapProb(r.sentiment, r.sentiment_score),
        url: r.url,
        _highlight: r.highlight,
      }))
    : (latestNews?.articles || [])

  const totalItems = useES ? (esResults?.total ?? 0) : (latestNews?.total ?? 0)
  const totalPages = Math.max(1, Math.ceil(totalItems / PAGE_SIZE))
  const isLoading = useES ? esLoading : newsLoading
  const isError = useES ? esError : newsError
  const refetchNews = useES ? esRefetch : newsRefetch

  // AI-powered aggregate sentiment
  const { data: aiSentiment, isLoading: sentimentLoading } = useNewsSentiment({ hours: 72, limit: 50 })

  // Resolve all stock symbols in articles to names (FE-06)
  const allSymbols = useMemo(() => {
    const set = new Set<string>()
    for (const a of articles) { for (const s of (a.symbols ?? [])) set.add(s) }
    return Array.from(set)
  }, [articles])
  const { data: symbolNameMap } = useStockNames(allSymbols)

  if (isLoading) return <CardSkeleton className="h-64" />

  if (isError) return (
    <div className="flex flex-col items-center justify-center gap-3 py-12">
      <AlertCircle className="h-8 w-8 text-destructive" />
      <p className="text-sm text-muted-foreground">뉴스를 불러오는데 실패했습니다</p>
      <Button size="sm" variant="outline" onClick={() => refetchNews()}>
        <RefreshCw className="h-3 w-3 mr-1" /> 다시 시도
      </Button>
    </div>
  )

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-3 p-3">
      {/* Trending sidebar */}
      <div className="col-span-1">
        <Card>
          <CardHeader className="py-3 px-4">
            <CardTitle className="text-sm flex items-center gap-1"><TrendingUp className="h-4 w-4" /> 트렌딩</CardTitle>
            {useES && esResults && (
              <CardDescription className="text-[10px]">
                ES 검색: {esResults.total}건 ({esResults.took_ms}ms)
              </CardDescription>
            )}
          </CardHeader>
          <CardContent className="px-4 pb-3 space-y-2">
            {(trendingNews?.articles || []).slice(0, 10).map((item, i: number) => (
              <div key={item.id || item.title || i} className="flex items-start gap-2 text-xs p-1.5 rounded hover:bg-muted/50">
                <span className="font-bold text-primary min-w-[16px]">{i + 1}</span>
                <span className="line-clamp-2">{item.title}</span>
              </div>
            ))}
          </CardContent>
        </Card>

        {/* AI Sentiment Overview */}
        {sentimentLoading && (
          <Card>
            <CardHeader className="py-3 px-4">
              <CardTitle className="text-sm flex items-center gap-1"><BarChart3 className="h-4 w-4" /> AI 감성 분석</CardTitle>
            </CardHeader>
            <CardContent className="px-4 pb-3 flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" /> AI가 뉴스 감성을 분석하고 있습니다...
            </CardContent>
          </Card>
        )}
        {aiSentiment && (
          <Card>
            <CardHeader className="py-3 px-4">
              <CardTitle className="text-sm flex items-center gap-1"><BarChart3 className="h-4 w-4" /> AI 감성 분석</CardTitle>
              <CardDescription className="text-[10px]">{aiSentiment.article_count}건 분석</CardDescription>
            </CardHeader>
            <CardContent className="px-4 pb-3">
              <div className="flex items-center gap-2 mb-2">
                <Badge variant={sentimentVariant(aiSentiment.overall_sentiment)}>
                  {sentimentLabel(aiSentiment.overall_sentiment)}
                </Badge>
                <span className="text-xs tabular-nums font-medium">
                  {Number(aiSentiment.overall_score * 100).toFixed(0)}점
                </span>
              </div>
              <div className="space-y-1.5">
                {aiSentiment.detailed_sentiments?.slice(0, 5).map((d, i) => (
                  <div key={d.title || i} className="text-[11px] flex items-start gap-1.5">
                    <Badge
                      variant={sentimentVariant(d.sentiment)}
                      className="text-[9px] px-1 py-0 shrink-0"
                    >
                      {d.score > 0 ? '+' : ''}{Number(d.score * 100).toFixed(0)}
                    </Badge>
                    <span className="line-clamp-1">{d.title}</span>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        )}
      </div>

      {/* News feed */}
      <div className="lg:col-span-2 space-y-2">
        {articles.length === 0 ? (
          <div className="flex items-center justify-center h-32 text-sm text-muted-foreground">
            {useES ? `"${query}" 검색 결과 없음` : '뉴스가 없습니다'}
          </div>
        ) : (
          <>
            {articles.map((article, i: number) => (
              <Card key={article.id || i} className="hover:bg-muted/30 active:bg-muted/50 transition-colors">
                <CardContent className="p-3">
                  {article.url ? (
                    <a href={article.url} target="_blank" rel="noopener noreferrer" className="hover:underline">
                      <h3 className="text-sm font-medium leading-tight">{article.title}</h3>
                    </a>
                  ) : (
                    <h3 className="text-sm font-medium leading-tight">{article.title}</h3>
                  )}
                  <p className="text-xs sm:text-sm text-muted-foreground mt-1 line-clamp-2">{article.summary || ('content' in article ? (article.content as string)?.slice(0, 120) : '')}</p>
                  <div className="flex items-center gap-2 mt-2">
                    <span className="text-[10px] text-muted-foreground">{article.source}</span>
                    <span className="text-[10px] text-muted-foreground">{formatRelativeTime(article.published_at || '')}</span>
                    {article.sentiment && (
                      <Badge
                        variant={sentimentVariant(article.sentiment)}
                        className="text-[10px]"
                      >
                        {sentimentLabel(article.sentiment)}
                      </Badge>
                    )}
                    {article.symbols?.map((s: string) => (
                      <button
                        key={s}
                        className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded border text-[10px] hover:bg-primary/10 hover:border-primary/50 transition-colors"
                        onClick={(e) => { e.stopPropagation(); onSelectSymbol?.(s) }}
                        title={`${formatStockLabel(symbolNameMap?.[s], s)} AI 분석`}
                      >
                        {formatStockLabel(symbolNameMap?.[s], s)}
                        <span className="text-primary">→</span>
                      </button>
                    ))}
                  </div>
                </CardContent>
              </Card>
            ))}

            {/* Pagination */}
            {!useES && totalPages > 1 && (
              <div className="flex items-center justify-between pt-3 pb-1 px-1">
                <span className="text-xs text-muted-foreground">
                  총 {totalItems.toLocaleString()}건
                </span>
                <div className="flex items-center gap-1">
                  <button
                    onClick={() => setPage(1)}
                    disabled={page <= 1}
                    className="px-2 py-1 text-xs rounded hover:bg-muted disabled:opacity-30 disabled:cursor-not-allowed"
                    aria-label="첫 페이지"
                  >
                    «
                  </button>
                  <button
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    disabled={page <= 1}
                    className="p-2 rounded hover:bg-muted disabled:opacity-30 disabled:cursor-not-allowed"
                    aria-label="이전 페이지"
                  >
                    <ChevronLeft className="h-4 w-4" />
                  </button>
                  {Array.from({ length: Math.min(5, totalPages) }, (_, i) => {
                    let pageNum: number
                    if (totalPages <= 5) {
                      pageNum = i + 1
                    } else if (page <= 3) {
                      pageNum = i + 1
                    } else if (page >= totalPages - 2) {
                      pageNum = totalPages - 4 + i
                    } else {
                      pageNum = page - 2 + i
                    }
                    return (
                      <button
                        key={pageNum}
                        onClick={() => setPage(pageNum)}
                        className={`min-w-[36px] h-9 text-xs rounded ${
                          pageNum === page
                            ? 'bg-primary text-primary-foreground font-medium'
                            : 'hover:bg-muted text-muted-foreground'
                        }`}
                      >
                        {pageNum}
                      </button>
                    )
                  })}
                  <button
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    disabled={page >= totalPages}
                    className="p-2 rounded hover:bg-muted disabled:opacity-30 disabled:cursor-not-allowed"
                    aria-label="다음 페이지"
                  >
                    <ChevronRight className="h-4 w-4" />
                  </button>
                  <button
                    onClick={() => setPage(totalPages)}
                    disabled={page >= totalPages}
                    className="px-2 py-1 text-xs rounded hover:bg-muted disabled:opacity-30 disabled:cursor-not-allowed"
                    aria-label="마지막 페이지"
                  >
                    »
                  </button>
                </div>
                <span className="text-xs text-muted-foreground">
                  {page} / {totalPages}
                </span>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}
