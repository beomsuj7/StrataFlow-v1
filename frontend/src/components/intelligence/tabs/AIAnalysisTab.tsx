'use client'

import { useState, useMemo, useCallback, useEffect } from 'react'
import {
  useStockNames,
  useAIInsights,
  useSentimentSummary,
  useSentimentRecent,
  useSentimentHistory,
  useAIRecommendations,
  useAnalyzeStock,
  useAITrendingTopics,
  useAILatestNews,
  useExtractEntities,
} from '@/lib/hooks/use-queries'
import {
  useKisQuote,
  useKisVolumePower,
  useKisInvestor,
  useKisFinanceRatio,
  useKisDividendRate,
} from '@/lib/hooks/use-kis-queries'
import { cn, formatStockLabel } from '@/lib/utils'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import { Button } from '@/components/ui/button'
import { CardSkeleton } from '@/components/ui/skeletons'
import { BarChart3, Star, Brain, Loader2, Newspaper, Tag, Clock, X } from 'lucide-react'

const ANALYSIS_HISTORY_KEY = 'intelligence-analysis-history'
const MAX_HISTORY = 15

function getAnalysisHistory(): string[] {
  if (typeof window === 'undefined') return []
  try {
    return JSON.parse(localStorage.getItem(ANALYSIS_HISTORY_KEY) || '[]')
  } catch { return [] }
}

function addToAnalysisHistory(symbol: string): void {
  if (typeof window === 'undefined' || !symbol) return
  const history = getAnalysisHistory().filter(s => s !== symbol)
  history.unshift(symbol)
  localStorage.setItem(ANALYSIS_HISTORY_KEY, JSON.stringify(history.slice(0, MAX_HISTORY)))
}

function heatmapBg(score: number): string {
  if (score > 0.65) return 'bg-green-500'
  if (score > 0.55) return 'bg-green-400/70'
  if (score > 0.45) return 'bg-gray-400/50'
  if (score > 0.35) return 'bg-red-400/70'
  return 'bg-red-500'
}

function scoreVariant(score: number, high = 0.6, low = 0.4): 'default' | 'destructive' | 'secondary' {
  if (score > high) return 'default'
  if (score < low) return 'destructive'
  return 'secondary'
}

function sentimentVariant(s: string): 'default' | 'destructive' | 'secondary' {
  if (s === 'positive') return 'default'
  if (s === 'negative') return 'destructive'
  return 'secondary'
}

function sentimentLabel(s: string): string {
  if (s === 'positive') return '긍정'
  if (s === 'negative') return '부정'
  return '중립'
}

function AIInsightsContent() {
  const { data: insights, isLoading } = useAIInsights({ topic: 'market_overview' }, {
    staleTime: 600_000,
  })

  if (isLoading) return (
    <div className="flex items-center gap-2 text-sm text-muted-foreground py-4 justify-center">
      <Loader2 className="h-4 w-4 animate-spin" /> AI가 시장 인사이트를 생성하고 있습니다...
    </div>
  )
  if (!insights) return <p className="text-sm text-muted-foreground">인사이트를 불러올 수 없습니다</p>

  return (
    <div className="prose prose-sm dark:prose-invert max-w-none">
      <p className="text-sm whitespace-pre-wrap">{insights.market_summary || insights.short_term_strategy || JSON.stringify(insights)}</p>
    </div>
  )
}

export default function AIAnalysisTab({ initialSymbol }: { initialSymbol?: string } = {}) {
  const [symbol, setSymbol] = useState(initialSymbol?.match(/^\d{6}$/) ? initialSymbol : '005930')
  const [entityText, setEntityText] = useState('')
  const [analysisHistory, setAnalysisHistory] = useState<string[]>(() => getAnalysisHistory())

  // Track symbol changes in history
  useEffect(() => {
    if (symbol && /^\d{6}$/.test(symbol)) {
      addToAnalysisHistory(symbol)
      setAnalysisHistory(getAnalysisHistory())
    }
  }, [symbol])

  const removeFromHistory = useCallback((s: string) => {
    const updated = analysisHistory.filter(h => h !== s)
    localStorage.setItem(ANALYSIS_HISTORY_KEY, JSON.stringify(updated))
    setAnalysisHistory(updated)
  }, [analysisHistory])

  const { data: sentimentData } = useSentimentSummary(symbol)
  const { data: sentimentRecent } = useSentimentRecent(symbol, 10)
  const { data: sentimentHistory } = useSentimentHistory({ hours: 48 }, {
    refetchInterval: 300_000,
    refetchIntervalInBackground: false,
  })

  // KIS real-time data for the selected symbol
  const { data: kisQuote } = useKisQuote(symbol, { enabled: !!symbol && /^\d{6}$/.test(symbol) }) as { data: Record<string, string> | undefined }
  const { data: kisVolumePower } = useKisVolumePower(symbol, { enabled: !!symbol && /^\d{6}$/.test(symbol) }) as { data: Record<string, string> | undefined }
  const { data: kisInvestor } = useKisInvestor(symbol, { enabled: !!symbol && /^\d{6}$/.test(symbol) }) as { data: Record<string, string>[] | undefined }
  const { data: kisFinanceRatio } = useKisFinanceRatio(symbol, { enabled: !!symbol && /^\d{6}$/.test(symbol) }) as { data: Record<string, string> | undefined }
  const { data: kisDividend } = useKisDividendRate(symbol, { enabled: !!symbol && /^\d{6}$/.test(symbol) }) as { data: Record<string, string> | undefined }
  const { data: recommendations, isLoading: recomLoading } = useAIRecommendations(
    { strategy: 'momentum', risk_tolerance: 'medium' },
    { staleTime: 600_000 },
  )

  // AI deep stock analysis (on-demand, not auto-fetched)
  const analyzeStock = useAnalyzeStock()

  // AI trending topics
  const { data: trendingTopics, isLoading: trendingLoading } = useAITrendingTopics({ limit: 10 })

  // AI-curated latest news (distinct from crawler)
  const { data: aiLatestNews, isLoading: newsLoading } = useAILatestNews({ limit: 10, hours: 72 })

  // Entity extraction (on-demand)
  const extractEntities = useExtractEntities()

  // Resolve news article symbols to names
  const newsSymbols = useMemo(() => {
    const syms = new Set<string>()
    aiLatestNews?.articles?.forEach((a) => a.symbols?.forEach((s: string) => syms.add(s)))
    return Array.from(syms)
  }, [aiLatestNews?.articles])
  const { data: newsStockNames } = useStockNames(newsSymbols)

  // Sentiment heatmap data from history
  const heatmapData = useMemo(() => {
    const items = (sentimentHistory?.data || []).reduce((acc: Record<string, { symbol: string; scores: number[] }>, item: { symbol?: string; keyword?: string; source?: string; score?: number }) => {
      const key = item.symbol || item.keyword || item.source || 'market'
      if (!acc[key]) acc[key] = { symbol: key, scores: [] }
      acc[key].scores.push(item.score ?? 0.5)
      return acc
    }, {} as Record<string, { symbol: string; scores: number[] }>)
    return Object.values(items).map((item) => ({
      symbol: item.symbol,
      avgScore: item.scores.reduce((a, b) => a + b, 0) / item.scores.length,
      count: item.scores.length,
    })).sort((a, b) => b.avgScore - a.avgScore).slice(0, 20)
  }, [sentimentHistory?.data])

  const heatmapSymbols = useMemo(() => heatmapData.map((d) => d.symbol).filter((s) => /^[0-9A-Z]{3,10}$/.test(s)), [heatmapData])
  const { data: heatmapStockNames } = useStockNames(heatmapSymbols)

  // Resolve history symbols to names
  const historySymbols = useMemo(() => analysisHistory.filter(s => /^\d{6}$/.test(s)), [analysisHistory])
  const { data: historyNames } = useStockNames(historySymbols)

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 p-3">
      {/* Analysis History Chips */}
      {analysisHistory.length > 0 && (
        <div className="md:col-span-2 flex items-center gap-1.5 flex-wrap">
          <span className="text-[10px] text-muted-foreground flex items-center gap-1 shrink-0">
            <Clock className="h-3 w-3" /> 최근 분석:
          </span>
          {analysisHistory.slice(0, 10).map(s => (
            <div key={s} className="inline-flex items-center gap-0.5">
              <button
                className={cn(
                  'px-2 py-0.5 rounded-full text-[10px] border transition-colors',
                  s === symbol ? 'bg-primary text-primary-foreground border-primary' : 'hover:bg-muted/60 border-border'
                )}
                onClick={() => setSymbol(s)}
              >
                {formatStockLabel(historyNames?.[s], s)}
              </button>
              <button
                className="p-0.5 rounded-full hover:bg-destructive/10 text-muted-foreground hover:text-destructive"
                onClick={() => removeFromHistory(s)}
                aria-label={`${historyNames?.[s] || s} 기록 삭제`}
              >
                <X className="h-2.5 w-2.5" />
              </button>
            </div>
          ))}
        </div>
      )}
      {/* Sentiment Heatmap */}
      <Card className="md:col-span-2">
        <CardHeader className="py-3 px-4">
          <CardTitle className="text-sm flex items-center gap-1"><BarChart3 className="h-4 w-4" /> 센티먼트 히트맵</CardTitle>
          <CardDescription className="text-xs">최근 48시간 종목/키워드별 감성 분포</CardDescription>
        </CardHeader>
        <CardContent className="px-4 pb-3">
          {heatmapData.length === 0 ? (
            <p className="text-sm text-muted-foreground text-center py-4">감성 데이터가 없습니다</p>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-8 lg:grid-cols-10 gap-1">
              {heatmapData.map((item) => {
                const score = item.avgScore
                const bg = heatmapBg(score)
                return (
                  <div
                    key={item.symbol}
                    className={cn('rounded p-1.5 text-center cursor-default transition-transform hover:scale-105', bg)}
                    title={`${formatStockLabel(heatmapStockNames?.[item.symbol], item.symbol)}: ${Number(score * 100).toFixed(1)}% (${item.count}건)`}
                  >
                    <div className="text-[11px] sm:text-[10px] font-bold text-white truncate">{formatStockLabel(heatmapStockNames?.[item.symbol], item.symbol)}</div>
                    <div className="text-[10px] sm:text-[9px] text-white/80">{Number(score * 100).toFixed(0)}%</div>
                  </div>
                )
              })}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Per-stock sentiment + AI Deep Analysis */}
      <Card>
        <CardHeader className="py-3 px-4">
          <CardTitle className="text-sm">종목 감성 분석</CardTitle>
          <CardDescription className="text-xs">KcELECTRA/FinBERT 기반 뉴스 감성 스코어</CardDescription>
        </CardHeader>
        <CardContent className="px-4 pb-3">
          <div className="flex gap-2 mb-3">
            <Input
              placeholder="종목코드 (예: 005930)"
              className="h-8 text-sm"
              value={symbol}
              onChange={(e) => setSymbol(e.target.value)}
            />
            <Button
              size="sm"
              variant="outline"
              className="h-8 shrink-0 text-xs"
              disabled={!symbol || analyzeStock.isPending}
              onClick={() => analyzeStock.mutate(symbol)}
            >
              {analyzeStock.isPending ? <Loader2 className="h-3 w-3 animate-spin" /> : <Brain className="h-3 w-3" />}
              <span className="ml-1">AI 분석</span>
            </Button>
          </div>
          {sentimentData ? (
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-sm">평균 감성 스코어</span>
                <Badge variant={scoreVariant(sentimentData.avg_sentiment)}>
                  {Number((sentimentData.avg_sentiment || 0.5) * 100).toFixed(1)}%
                </Badge>
              </div>
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>분석 뉴스 수</span>
                <span>{sentimentData.total_news || 0}건</span>
              </div>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">데이터 로딩 중...</p>
          )}
          {/* Recent Sentiment Records */}
          {sentimentRecent?.records && sentimentRecent.records.length > 0 && (
            <div className="mt-3 pt-3 border-t">
              <p className="text-xs font-medium mb-2">최근 감성 기록 ({sentimentRecent.total}건 중 최근 {sentimentRecent.records.length}건)</p>
              <div className="space-y-1.5 max-h-48 overflow-y-auto">
                {sentimentRecent.records.map((rec: { title?: string; source?: string; date?: string; score: number }, idx: number) => (
                  <div key={rec.title || rec.date || idx} className="flex items-center justify-between text-xs">
                    <span className="text-muted-foreground truncate flex-1 mr-2">{rec.title || rec.source || rec.date || `#${idx + 1}`}</span>
                    <Badge
                      variant={scoreVariant(rec.score)}
                      className="text-[10px] shrink-0"
                    >
                      {Number(rec.score * 100).toFixed(0)}%
                    </Badge>
                  </div>
                ))}
              </div>
            </div>
          )}
          {/* AI Deep Analysis Result */}
          {analyzeStock.isPending && (
            <div className="mt-3 pt-3 border-t flex items-center gap-2 text-sm text-muted-foreground py-4 justify-center">
              <Loader2 className="h-4 w-4 animate-spin text-purple-500" /> AI가 종목을 심층 분석하고 있습니다... 잠시만 기다려주세요
            </div>
          )}
          {analyzeStock.data && (
            <div className="mt-3 pt-3 border-t space-y-2">
              <div className="flex items-center gap-1 text-xs font-medium text-primary">
                <Brain className="h-3 w-3" />
                AI 종합 분석
              </div>
              <div className="text-xs whitespace-pre-wrap text-muted-foreground leading-relaxed">
                {analyzeStock.data.market_summary || analyzeStock.data.short_term_strategy || JSON.stringify(analyzeStock.data, null, 2)}
              </div>
            </div>
          )}
          {analyzeStock.isError && (
            <p className="mt-2 text-xs text-red-500">AI 분석 실패: {analyzeStock.error?.message || '알 수 없는 오류'}</p>
          )}
        </CardContent>
      </Card>

      {/* KIS Real-time Data Panel */}
      <Card>
        <CardHeader className="py-3 px-4">
          <CardTitle className="text-sm flex items-center gap-1">📊 KIS 실시간 데이터</CardTitle>
          <CardDescription className="text-xs">{formatStockLabel(heatmapStockNames?.[symbol], symbol)} 종목의 재무비율/체결강도/투자자동향</CardDescription>
        </CardHeader>
        <CardContent className="px-4 pb-3 space-y-3">
          {/* Current Price from KIS */}
          {kisQuote && (
            <div className="flex items-center justify-between text-sm border-b pb-2">
              <span className="text-muted-foreground">현재가</span>
              <span className="font-bold tabular-nums">
                {Number(kisQuote.stck_prpr || kisQuote.last_price || 0).toLocaleString()}원
              </span>
            </div>
          )}
          {/* Volume Power */}
          {kisVolumePower && (
            <div className="flex items-center justify-between text-xs">
              <span className="text-muted-foreground">체결강도</span>
              <Badge variant={Number(kisVolumePower.tday_rltv || 0) > 100 ? 'default' : 'destructive'} className="text-[10px]">
                {kisVolumePower.tday_rltv || 'N/A'}%
              </Badge>
            </div>
          )}
          {/* Financial Ratios */}
          {kisFinanceRatio && (
            <div className="space-y-1">
              <p className="text-xs font-medium">재무비율</p>
              <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
                <div className="flex justify-between"><span className="text-muted-foreground">PER</span><span className="tabular-nums">{kisFinanceRatio.per || 'N/A'}</span></div>
                <div className="flex justify-between"><span className="text-muted-foreground">PBR</span><span className="tabular-nums">{kisFinanceRatio.pbr || 'N/A'}</span></div>
                <div className="flex justify-between"><span className="text-muted-foreground">ROE</span><span className="tabular-nums">{kisFinanceRatio.roe || 'N/A'}</span></div>
                <div className="flex justify-between"><span className="text-muted-foreground">EPS</span><span className="tabular-nums">{kisFinanceRatio.eps || 'N/A'}</span></div>
                {kisFinanceRatio.bps && <div className="flex justify-between"><span className="text-muted-foreground">BPS</span><span className="tabular-nums">{Number(kisFinanceRatio.bps).toLocaleString()}</span></div>}
                {kisFinanceRatio.roa && <div className="flex justify-between"><span className="text-muted-foreground">ROA</span><span className="tabular-nums">{kisFinanceRatio.roa}%</span></div>}
                {kisFinanceRatio.lblt_rate && <div className="flex justify-between"><span className="text-muted-foreground">부채비율</span><span className="tabular-nums">{kisFinanceRatio.lblt_rate}%</span></div>}
                {kisFinanceRatio.sale_totl_prfi_rate && <div className="flex justify-between"><span className="text-muted-foreground">영업이익률</span><span className="tabular-nums">{kisFinanceRatio.sale_totl_prfi_rate}%</span></div>}
              </div>
            </div>
          )}
          {/* Dividend */}
          {kisDividend && (
            <div className="space-y-1">
              <div className="flex items-center justify-between text-xs">
                <span className="text-muted-foreground">배당수익률</span>
                <span className="font-medium tabular-nums">{kisDividend.stkn_dtrt || kisDividend.dividend_rate || 'N/A'}%</span>
              </div>
              {kisDividend.divi_amt && (
                <div className="flex items-center justify-between text-xs">
                  <span className="text-muted-foreground">배당금</span>
                  <span className="tabular-nums">{Number(kisDividend.divi_amt).toLocaleString()}원</span>
                </div>
              )}
              {kisDividend.divi_pay_dt && (
                <div className="flex items-center justify-between text-xs">
                  <span className="text-muted-foreground">배당일</span>
                  <span className="tabular-nums">{kisDividend.divi_pay_dt}</span>
                </div>
              )}
            </div>
          )}
          {/* Investor Flow */}
          {kisInvestor && Array.isArray(kisInvestor) && kisInvestor.length > 0 && (
            <div className="space-y-1">
              <p className="text-xs font-medium">투자자 매매동향</p>
              <div className="space-y-1 max-h-28 overflow-y-auto">
                {kisInvestor.slice(0, 5).map((row: Record<string, string>, idx: number) => (
                  <div key={idx} className="flex justify-between text-[11px]">
                    <span className="text-muted-foreground">{row.invr_nm || row.investor_name || `투자자${idx + 1}`}</span>
                    <span className={cn('tabular-nums font-medium', Number(row.ntby_qty || 0) > 0 ? 'text-green-500' : Number(row.ntby_qty || 0) < 0 ? 'text-red-500' : '')}>
                      {Number(row.ntby_qty || 0).toLocaleString()}주
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
          {!kisQuote && !kisFinanceRatio && !kisInvestor && (
            <p className="text-xs text-muted-foreground text-center py-2">KIS 데이터 로딩 중...</p>
          )}
        </CardContent>
      </Card>

      {/* AI Stock Recommendations */}
      <Card>
        <CardHeader className="py-3 px-4">
          <CardTitle className="text-sm flex items-center gap-1"><Star className="h-4 w-4 text-yellow-500" /> AI 종목 추천</CardTitle>
          <CardDescription className="text-xs">{recommendations?.strategy || 'momentum'} 전략 . {recommendations?.risk_tolerance || 'moderate'} 리스크</CardDescription>
        </CardHeader>
        <CardContent className="px-4 pb-3 space-y-2">
          {recomLoading && (
            <div className="flex items-center gap-2 text-sm text-muted-foreground py-4 justify-center">
              <Loader2 className="h-4 w-4 animate-spin" /> AI가 종목을 추천하고 있습니다...
            </div>
          )}
          {!recomLoading && (recommendations?.recommendations || []).length === 0 && (
            <p className="text-sm text-muted-foreground text-center py-4">추천 종목이 없습니다</p>
          )}
          {!recomLoading && (recommendations?.recommendations || []).length > 0 && (
            (recommendations?.recommendations || []).slice(0, 8).map((rec: { symbol: string; name?: string; allocation_pct?: number }, i: number) => (
              <div key={rec.symbol || i} className="flex items-center justify-between text-xs p-1.5 border-b last:border-0">
                <div className="flex items-center gap-2">
                  <span className="font-bold text-primary w-5">{i + 1}</span>
                  <div>
                    <span className="font-medium">{formatStockLabel(rec.name, rec.symbol)}</span>
                  </div>
                </div>
                <div className="text-right">
                  {rec.allocation_pct != null && (
                    <Badge variant="outline" className="text-[10px]">{rec.allocation_pct}%</Badge>
                  )}
                </div>
              </div>
            ))
          )}
          {recommendations?.summary && (
            <p className="text-[10px] text-muted-foreground mt-2 border-t pt-2">{recommendations.summary}</p>
          )}
        </CardContent>
      </Card>

      <Card className="md:col-span-2">
        <CardHeader className="py-3 px-4">
          <CardTitle className="text-sm">AI 마켓 인사이트</CardTitle>
        </CardHeader>
        <CardContent className="px-4 pb-3">
          <AIInsightsContent />
        </CardContent>
      </Card>

      {/* AI Trending Topics */}
      {trendingLoading ? (
        <Card className="md:col-span-2">
          <CardHeader className="py-3 px-4">
            <CardTitle className="text-sm">AI 트렌딩 토픽</CardTitle>
          </CardHeader>
          <CardContent className="px-4 pb-3 flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" /> AI가 트렌딩 토픽을 분석하고 있습니다...
          </CardContent>
        </Card>
      ) : trendingTopics && trendingTopics.trending_symbols.length > 0 && (
        <Card className="md:col-span-2">
          <CardHeader className="py-3 px-4">
            <CardTitle className="text-sm">AI 트렌딩 토픽</CardTitle>
            <CardDescription className="text-xs">AI가 분석한 현재 시장 주요 화제</CardDescription>
          </CardHeader>
          <CardContent className="px-4 pb-3">
            <div className="flex flex-wrap gap-2">
              {trendingTopics.trending_symbols.slice(0, 15).map((topic: string) => (
                <Badge key={topic} variant="outline" className="text-xs">
                  {topic}
                </Badge>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* AI-Curated Latest News */}
      {newsLoading ? (
        <Card className="md:col-span-2">
          <CardHeader className="py-3 px-4">
            <CardTitle className="text-sm flex items-center gap-1"><Newspaper className="h-4 w-4" /> AI 큐레이션 뉴스</CardTitle>
          </CardHeader>
          <CardContent className="px-4 pb-3 flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" /> AI가 뉴스를 분석하고 있습니다...
          </CardContent>
        </Card>
      ) : aiLatestNews && (aiLatestNews.articles?.length ?? 0) > 0 && (
        <Card className="md:col-span-2">
          <CardHeader className="py-3 px-4">
            <CardTitle className="text-sm flex items-center gap-1"><Newspaper className="h-4 w-4" /> AI 큐레이션 뉴스</CardTitle>
            <CardDescription className="text-xs">AI 감성 스코어링이 적용된 최근 {aiLatestNews.total}건</CardDescription>
          </CardHeader>
          <CardContent className="px-4 pb-3 space-y-2">
            {aiLatestNews.articles.slice(0, 8).map((a) => (
              <div key={a.id} className="flex items-start justify-between gap-2 text-xs py-1.5 border-b last:border-0">
                <div className="min-w-0 flex-1">
                  <p className="font-medium line-clamp-1">{a.title}</p>
                  <p className="text-[10px] text-muted-foreground line-clamp-1 mt-0.5">{a.summary}</p>
                  <div className="flex items-center gap-1.5 mt-1">
                    <span className="text-[10px] text-muted-foreground">{a.source}</span>
                    {a.symbols?.map((s) => (
                      <Badge key={s} variant="outline" className="text-[9px] px-1 py-0">{formatStockLabel(newsStockNames?.[s], s)}</Badge>
                    ))}
                  </div>
                </div>
                <Badge
                  variant={sentimentVariant(a.sentiment)}
                  className="text-[9px] shrink-0"
                >
                  {sentimentLabel(a.sentiment)}
                  {a.sentiment_score != null && ` ${Number(a.sentiment_score * 100).toFixed(0)}`}
                </Badge>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {/* Entity Extraction Tool */}
      <Card className="md:col-span-2">
        <CardHeader className="py-3 px-4">
          <CardTitle className="text-sm flex items-center gap-1"><Tag className="h-4 w-4" /> 텍스트 엔티티 추출</CardTitle>
          <CardDescription className="text-xs">NER로 텍스트에서 종목명/기업명 자동 식별</CardDescription>
        </CardHeader>
        <CardContent className="px-4 pb-3">
          <div className="flex gap-2 mb-2">
            <Input
              placeholder="분석할 텍스트 입력 (예: 삼성전자와 SK하이닉스가 반도체 호황 수혜...)"
              className="h-8 text-sm flex-1"
              value={entityText}
              onChange={(e) => setEntityText(e.target.value)}
            />
            <Button
              size="sm"
              variant="outline"
              className="h-8 text-xs shrink-0"
              disabled={!entityText.trim() || extractEntities.isPending}
              onClick={() => extractEntities.mutate(entityText.trim())}
            >
              {extractEntities.isPending ? <Loader2 className="h-3 w-3 animate-spin" /> : <Tag className="h-3 w-3" />}
              <span className="ml-1">추출</span>
            </Button>
          </div>
          {extractEntities.data && (
            <div className="flex flex-wrap gap-1.5 mt-2">
              {extractEntities.data.entities.map((ent) => (
                <Badge key={ent.text + (ent.symbol || '')} variant="outline" className="text-xs">
                  {formatStockLabel(ent.text, ent.symbol)}
                  <span className="ml-1 text-[9px] text-muted-foreground">{Number(ent.confidence * 100).toFixed(0)}%</span>
                </Badge>
              ))}
              {extractEntities.data.entities.length === 0 && (
                <p className="text-xs text-muted-foreground">인식된 엔티티가 없습니다</p>
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
