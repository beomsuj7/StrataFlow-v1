'use client'

import { useState, useMemo, useCallback } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import {
  useCrawlerRecommendations,
  useSentimentRecent,
  useDisclosures,
  useStockHistory,
  useSentimentSummary,
  useInstitutionalFlow,
  usePlaceOrder,
  useUnifiedPositions,
  useAnalyzeStock,
  useESNewsSearch,
  useStockNames,
} from '@/lib/hooks/use-queries'
import {
  useKisQuote,
  useKisFinanceRatio,
  useKisDividendRate,
  useKisExpClosing,
  useKisKsdDividend,
} from '@/lib/hooks/use-kis-queries'
import { OrderSide, OrderType } from '@/types/api-types'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from '@/components/ui/dialog'
import { Skeleton, CardSkeleton } from '@/components/ui/skeletons'
import { cn, formatStockLabel } from '@/lib/utils'
import {
  Target, TrendingUp, FileText, Newspaper,
  Brain, Star, ArrowUpRight, ArrowDownRight, RefreshCw,
  BarChart3, Zap, ExternalLink, AlertCircle, ArrowLeft,
  SlidersHorizontal, Sparkles, ShoppingCart, Briefcase,
  Activity,
} from 'lucide-react'
import { useTradingStore } from '@/stores/trading-store'
import {
  AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer,
  BarChart, Bar, Cell,
} from 'recharts'
import dynamic from 'next/dynamic'

const RecommendationDetailPanels = dynamic(() => import('@/components/recommendations/RecommendationDetailPanels'), { loading: () => <CardSkeleton className="h-32" /> })
const RecommendationsSupplementary = dynamic(() => import('@/components/recommendations/RecommendationsSupplementary'), { loading: () => <CardSkeleton className="h-32" /> })

// ─── 추천종목 카드 ──────────────────────────────────────────
type RecType = {
  rank: number
  symbol: string
  name: string
  total_score: number
  dart_score: number
  llm_strength: number
  volume_ratio: number
  summary: string | null
  keywords: string[]
  catalyst_strength: number | null
  current_price: number | null
  price_change_pct: number | null
  positive_prob: number | null
  run_date: string
  ensemble_action?: string | null
  ensemble_confidence?: number | null
  ensemble_ml_score?: number | null
  ensemble_ts_score?: number | null
  ensemble_anomaly_score?: number | null
  ensemble_risk_flags?: string | null
}

function RecommendationCard({
  rec,
  onSelect,
  heldPosition,
}: {
  rec: RecType
  onSelect: (symbol: string) => void
  heldPosition?: { quantity: number; unrealized_pnl: number; unrealized_pnl_pct: number } | null
}) {
  const scoreColor =
    rec.total_score >= 65
      ? 'text-green-600 dark:text-green-400'
      : rec.total_score >= 40
        ? 'text-yellow-600 dark:text-yellow-400'
        : 'text-red-600 dark:text-red-400'

  const subScoreColor = (v: number) =>
    v >= 60 ? 'text-green-600 dark:text-green-400'
      : v >= 40 ? 'text-foreground'
        : 'text-red-600 dark:text-red-400'

  const probPct = rec.positive_prob != null ? Number(rec.positive_prob * 100).toFixed(1) : null

  return (
    <Card
      className="cursor-pointer hover:border-primary/50 transition-colors"
      onClick={() => onSelect(rec.symbol)}
    >
      <CardContent className="p-4">
        <div className="flex items-start justify-between mb-2">
          <div className="flex items-center gap-2">
            <span className="flex items-center justify-center w-7 h-7 rounded-full bg-primary/10 text-primary text-xs font-bold">
              {rec.rank}
            </span>
            <div>
              <div className="flex items-center gap-1">
                <h3 className="font-semibold text-sm">{formatStockLabel(rec.name, rec.symbol)}</h3>
                {heldPosition && (
                  <Badge variant="secondary" className="text-[9px] py-0">
                    <Briefcase className="h-2.5 w-2.5 mr-0.5" />보유중
                  </Badge>
                )}
              </div>
              {heldPosition && (
                <div className="text-[10px] text-muted-foreground">
                  {heldPosition.quantity}주 ·{' '}
                  <span className={heldPosition.unrealized_pnl >= 0 ? 'text-green-600' : 'text-red-600'}>
                    {heldPosition.unrealized_pnl >= 0 ? '+' : ''}{Number(heldPosition.unrealized_pnl_pct).toFixed(1)}%
                  </span>
                </div>
              )}
            </div>
          </div>
          <div className="text-right">
            <div className={cn('text-lg font-bold', scoreColor)}>
              {Number(rec.total_score).toFixed(0)}점
            </div>
            {rec.ensemble_action && (
              <Badge
                variant={rec.ensemble_action === 'buy' ? 'default' : rec.ensemble_action === 'sell' ? 'destructive' : 'secondary'}
                className="text-[9px] py-0 mt-0.5"
              >
                {rec.ensemble_action.toUpperCase()}
              </Badge>
            )}
            {!rec.ensemble_action && (
              <div className="text-[10px] text-muted-foreground">종합 스코어</div>
            )}
          </div>
        </div>

        {/* 가격 정보 */}
        {rec.current_price != null && (
          <div className="flex items-center gap-2 mb-2">
            <span className="text-sm font-medium">
              {rec.current_price.toLocaleString()}원
            </span>
            {rec.price_change_pct != null && (
              <Badge
                variant={rec.price_change_pct >= 0 ? 'default' : 'destructive'}
                className="text-[10px] py-0"
              >
                {rec.price_change_pct >= 0 ? (
                  <ArrowUpRight className="h-3 w-3 mr-0.5" />
                ) : (
                  <ArrowDownRight className="h-3 w-3 mr-0.5" />
                )}
                {rec.price_change_pct >= 0 ? '+' : ''}
                {Number(rec.price_change_pct).toFixed(2)}%
              </Badge>
            )}
          </div>
        )}

        {/* 스코어 바 (0-100, 50=중립) */}
        <div className="grid grid-cols-3 gap-2 mb-2 text-[10px]">
          <div className="text-center">
            <div className="text-muted-foreground">DART</div>
            <div className={cn('font-medium', subScoreColor(rec.dart_score))}>{Number(rec.dart_score).toFixed(0)}</div>
          </div>
          <div className="text-center">
            <div className="text-muted-foreground">LLM</div>
            <div className={cn('font-medium', subScoreColor(rec.llm_strength))}>{Number(rec.llm_strength).toFixed(0)}</div>
          </div>
          <div className="text-center">
            <div className="text-muted-foreground">거래량</div>
            <div className={cn('font-medium', subScoreColor(rec.volume_ratio))}>{Number(rec.volume_ratio).toFixed(0)}</div>
          </div>
        </div>

        {/* 촉매 강도 (1-10 scale) */}
        {rec.catalyst_strength != null && rec.catalyst_strength > 0 && (
          <div className="mb-2">
            <div className="flex justify-between text-[10px] mb-0.5">
              <span className="text-muted-foreground">촉매 강도</span>
              <span className="font-medium">{rec.catalyst_strength}/10</span>
            </div>
            <div className="w-full bg-muted rounded-full h-1.5">
              <div
                className={cn(
                  'h-1.5 rounded-full transition-all',
                  rec.catalyst_strength >= 7
                    ? 'bg-purple-500'
                    : rec.catalyst_strength >= 4
                      ? 'bg-blue-500'
                      : 'bg-gray-400'
                )}
                style={{ width: `${Math.min(100, rec.catalyst_strength * 10)}%` }}
              />
            </div>
          </div>
        )}

        {/* 긍정 확률 */}
        {probPct && (
          <div className="mb-2">
            <div className="flex justify-between text-[10px] mb-0.5">
              <span className="text-muted-foreground">FinBERT 긍정 확률</span>
              <span className="font-medium">{probPct}%</span>
            </div>
            <div className="w-full bg-muted rounded-full h-2">
              <div
                className={cn(
                  'h-2 rounded-full transition-all',
                  rec.positive_prob! > 0.7
                    ? 'bg-green-500'
                    : rec.positive_prob! > 0.5
                      ? 'bg-yellow-500'
                      : 'bg-red-500'
                )}
                style={{ width: `${Math.min(100, rec.positive_prob! * 100)}%` }}
              />
            </div>
          </div>
        )}

        {/* 요약 */}
        {rec.summary && (
          <p className="text-xs text-muted-foreground line-clamp-2 mb-2">{rec.summary}</p>
        )}

        {/* 키워드 */}
        {rec.keywords.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {rec.keywords.slice(0, 4).map((kw) => (
              <Badge key={kw} variant="outline" className="text-[10px] py-0">
                {kw}
              </Badge>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

// ─── DART 공시 섹션 ──────────────────────────────────────────
function DARTDisclosures({ symbol }: { symbol: string }) {
  const { data, isLoading, isError, refetch } = useDisclosures(symbol, 90)

  if (isLoading) return <Skeleton className="h-32" />

  if (isError) return (
    <div className="flex flex-col items-center gap-2 py-4">
      <AlertCircle className="h-6 w-6 text-destructive" />
      <p className="text-sm text-muted-foreground">공시 데이터를 불러오는데 실패했습니다</p>
      <Button size="sm" variant="outline" className="h-10 sm:h-8" onClick={() => refetch()}>
        <RefreshCw className="h-3 w-3 mr-1" /> 다시 시도
      </Button>
    </div>
  )

  const items = data?.disclosures || data || []
  if (!Array.isArray(items) || items.length === 0) {
    return <p className="text-sm text-muted-foreground py-4 text-center">공시 데이터가 없습니다</p>
  }

  return (
    <div className="space-y-1.5">
      {(items as Array<{ rcept_no?: string; title?: string; report_nm?: string; rcept_dt?: string; report_date?: string; flr_nm?: string; url?: string }>).slice(0, 15).map((d, i) => (
        <div
          key={d.rcept_no || i}
          className="flex items-start gap-2 p-2 rounded-md hover:bg-muted/50 transition-colors"
        >
          <FileText className="h-4 w-4 text-muted-foreground shrink-0 mt-0.5" />
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium truncate">{d.title || d.report_nm}</p>
            <div className="flex items-center gap-2 text-[10px] text-muted-foreground">
              <span>{d.rcept_dt || d.report_date || ''}</span>
              {d.flr_nm && <span>· {d.flr_nm}</span>}
            </div>
          </div>
          {d.url && (
            <a
              href={d.url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-primary hover:text-primary/80"
              onClick={(e) => e.stopPropagation()}
            >
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
        </div>
      ))}
    </div>
  )
}

// ─── 뉴스 섹션 ──────────────────────────────────────────
function RelatedNews({ symbol }: { symbol: string }) {
  const { data, isLoading, isError, refetch } = useSentimentRecent(symbol, 15, {
    enabled: !!symbol,
    refetchIntervalInBackground: false,
  })

  // Get stock name for ES fallback search
  const { data: nameMap } = useStockNames([symbol])
  const stockName = nameMap?.[symbol] || ''

  // ES fallback: search by stock name when sentiment records are empty
  const sentimentRecords = useMemo(() => {
    if (!data) return []
    return Array.isArray(data) ? data : (data as { records?: Array<Record<string, unknown>>; articles?: Array<Record<string, unknown>> })?.records || (data as { articles?: Array<Record<string, unknown>> })?.articles || []
  }, [data])

  const { data: esData } = useESNewsSearch(stockName, { limit: 10 }, {
    enabled: !!stockName && sentimentRecords.length === 0 && !isLoading,
    staleTime: 60_000,
  })

  const articles = useMemo(() => {
    if (sentimentRecords.length > 0) return sentimentRecords.slice(0, 10)
    // Fallback to ES search results
    if (esData?.results) {
      return esData.results.map((r) => ({
        title: r.title,
        source: r.source,
        published_at: r.published_at,
        sentiment_label: r.sentiment,
        sentiment_score: r.sentiment_score,
        id: r.article_id,
      }))
    }
    return []
  }, [sentimentRecords, esData])

  if (isLoading) return <Skeleton className="h-32" />

  if (isError) return (
    <div className="flex flex-col items-center gap-2 py-4">
      <AlertCircle className="h-6 w-6 text-destructive" />
      <p className="text-sm text-muted-foreground">뉴스를 불러오는데 실패했습니다</p>
      <Button size="sm" variant="outline" className="h-10 sm:h-8" onClick={() => refetch()}>
        <RefreshCw className="h-3 w-3 mr-1" /> 다시 시도
      </Button>
    </div>
  )

  if (articles.length === 0) {
    return <p className="text-sm text-muted-foreground py-4 text-center">관련 뉴스가 없습니다</p>
  }

  return (
    <div className="space-y-1.5">
      {articles.map((article: Record<string, unknown>, i: number) => {
        const sentimentRaw = (article.sentiment_label || article.sentiment) as string | undefined
        const sentiment = sentimentRaw?.toLowerCase()
        const title = (article.title as string) || ''
        const source = (article.source as string) || ''
        const publishedAt = article.published_at as string | undefined
        const sentimentScore = article.sentiment_score as number | undefined
        const url = (article.url as string) || ''
        const Wrapper = url ? 'a' : 'div'
        const wrapperProps = url ? { href: url, target: '_blank', rel: 'noopener noreferrer' } : {}
        return (
          <Wrapper key={(article.id as string) || i} {...wrapperProps} className="flex items-start gap-2 p-2 rounded-md hover:bg-muted/50 cursor-pointer">
            <Newspaper className="h-4 w-4 text-muted-foreground shrink-0 mt-0.5" />
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium truncate">{title}{url && <ExternalLink className="inline h-3 w-3 ml-1 text-muted-foreground" />}</p>
              <div className="flex items-center gap-2 text-[10px] text-muted-foreground">
                <span>{source}</span>
                {publishedAt && (
                  <span>· {new Date(publishedAt).toLocaleDateString('ko-KR')}</span>
                )}
                {sentiment && (
                  <Badge
                    variant={
                      sentiment === 'positive' ? 'default'
                        : sentiment === 'negative' ? 'destructive'
                        : 'secondary'
                    }
                    className="text-[9px] py-0"
                  >
                    {sentiment === 'positive' ? '긍정' : sentiment === 'negative' ? '부정' : '중립'}
                  </Badge>
                )}
                {sentimentScore != null && (
                  <span className="font-mono">{Number(sentimentScore * 100).toFixed(0)}%</span>
                )}
              </div>
            </div>
          </Wrapper>
        )
      })}
    </div>
  )
}

// ─── 감성 요약 카드 ──────────────────────────────────────────
function SentimentOverview({ symbol }: { symbol: string }) {
  const { data, isLoading } = useSentimentSummary(symbol, 7, {
    enabled: !!symbol,
    refetchIntervalInBackground: false,
  })

  if (isLoading) return <Skeleton className="h-24" />
  if (!data) return null

  const total = data.positive_count + data.negative_count + data.neutral_count
  const posPct = total > 0 ? (data.positive_count / total) * 100 : 0
  const negPct = total > 0 ? (data.negative_count / total) * 100 : 0
  const neuPct = total > 0 ? (data.neutral_count / total) * 100 : 0

  return (
    <Card>
      <CardContent className="p-3">
        <div className="flex items-center gap-2 mb-2">
          <Activity className="h-4 w-4 text-blue-500" />
          <span className="text-sm font-semibold">7일 감성 분석</span>
          <Badge variant="outline" className="ml-auto text-[10px]">{data.total_news}건 분석</Badge>
        </div>
        <div className="grid grid-cols-4 gap-2 text-center text-[11px] mb-2">
          <div>
            <div className="text-muted-foreground">평균 감성</div>
            <div className={cn('font-bold', data.avg_sentiment > 0.5 ? 'text-green-600' : data.avg_sentiment < -0.5 ? 'text-red-600' : 'text-muted-foreground')}>
              {Number(data.avg_sentiment).toFixed(2)}
            </div>
          </div>
          <div>
            <div className="text-muted-foreground">긍정</div>
            <div className="font-bold text-green-600">{data.positive_count}</div>
          </div>
          <div>
            <div className="text-muted-foreground">부정</div>
            <div className="font-bold text-red-600">{data.negative_count}</div>
          </div>
          <div>
            <div className="text-muted-foreground">변동성</div>
            <div className="font-bold">{Number(data.sentiment_volatility).toFixed(2)}</div>
          </div>
        </div>
        {/* Stacked bar */}
        <div className="flex h-3 rounded-full overflow-hidden">
          <div className="bg-green-500 transition-all" style={{ width: `${posPct}%` }} />
          <div className="bg-gray-400 transition-all" style={{ width: `${neuPct}%` }} />
          <div className="bg-red-500 transition-all" style={{ width: `${negPct}%` }} />
        </div>
        <div className="flex justify-between text-[9px] text-muted-foreground mt-1">
          <span>긍정 {Number(posPct).toFixed(0)}%</span>
          <span>중립 {Number(neuPct).toFixed(0)}%</span>
          <span>부정 {Number(negPct).toFixed(0)}%</span>
        </div>
      </CardContent>
    </Card>
  )
}

// ─── 기관/외인 수급 카드 ──────────────────────────────────────
function FlowSummaryCard({ symbol }: { symbol: string }) {
  const { data, isLoading } = useInstitutionalFlow(symbol, 30, {
    enabled: !!symbol,
    refetchIntervalInBackground: false,
  })

  if (isLoading) return <Skeleton className="h-32" />
  if (!data?.flows?.length) return null

  const recent5 = data.flows.slice(-5)
  const recent5Foreign = recent5.reduce((s, f) => s + f.foreigners, 0)
  const recent5Inst = recent5.reduce((s, f) => s + f.institutions, 0)
  const total30Foreign = data.flows.reduce((s, f) => s + f.foreigners, 0)
  const total30Inst = data.flows.reduce((s, f) => s + f.institutions, 0)

  const formatFlow = (v: number) => {
    if (Math.abs(v) >= 1e8) return `${Number(v / 1e8).toFixed(1)}억`
    if (Math.abs(v) >= 1e4) return `${Number(v / 1e4).toFixed(0)}만`
    return v.toLocaleString()
  }

  return (
    <Card>
      <CardContent className="p-3">
        <div className="flex items-center gap-2 mb-2">
          <TrendingUp className="h-4 w-4 text-indigo-500" />
          <span className="text-sm font-semibold">기관/외인 수급</span>
        </div>
        <div className="space-y-2">
          {/* Bar chart for recent flow */}
          <div className="h-24">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={recent5}>
                <XAxis dataKey="date" tick={{ fontSize: 9 }} tickFormatter={(d: string) => d.slice(5)} />
                <Tooltip
                  contentStyle={{ fontSize: 11 }}
                  formatter={(value: number) => formatFlow(value)}
                />
                <Bar dataKey="foreigners" name="외인" stackId="a">
                  {recent5.map((entry, i) => (
                    <Cell key={i} fill={entry.foreigners >= 0 ? '#22c55e' : '#ef4444'} />
                  ))}
                </Bar>
                <Bar dataKey="institutions" name="기관" stackId="b">
                  {recent5.map((entry, i) => (
                    <Cell key={i} fill={entry.institutions >= 0 ? '#3b82f6' : '#f97316'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="grid grid-cols-2 gap-2 text-[11px]">
            <div className="text-center">
              <div className="text-muted-foreground">외인 5일</div>
              <div className={cn('font-bold', recent5Foreign >= 0 ? 'text-green-600' : 'text-red-600')}>
                {formatFlow(recent5Foreign)}
              </div>
            </div>
            <div className="text-center">
              <div className="text-muted-foreground">기관 5일</div>
              <div className={cn('font-bold', recent5Inst >= 0 ? 'text-blue-600' : 'text-orange-600')}>
                {formatFlow(recent5Inst)}
              </div>
            </div>
            <div className="text-center">
              <div className="text-muted-foreground">외인 30일</div>
              <div className={cn('font-bold', total30Foreign >= 0 ? 'text-green-600' : 'text-red-600')}>
                {formatFlow(total30Foreign)}
              </div>
            </div>
            <div className="text-center">
              <div className="text-muted-foreground">기관 30일</div>
              <div className={cn('font-bold', total30Inst >= 0 ? 'text-blue-600' : 'text-orange-600')}>
                {formatFlow(total30Inst)}
              </div>
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}

// ─── 미니 차트 ──────────────────────────────────────────
function MiniPriceChart({ symbol }: { symbol: string }) {
  const { data, isLoading } = useStockHistory(symbol, 'D', {
    enabled: !!symbol,
    refetchIntervalInBackground: false,
  })

  if (isLoading) return <Skeleton className="h-32" />
  if (!data?.length) return null

  const chartData = data.slice(-30).map((c) => ({
    date: c.timestamp.slice(5, 10),
    close: c.close,
    volume: c.volume,
  }))

  const minPrice = Math.min(...chartData.map((d) => d.close))
  const maxPrice = Math.max(...chartData.map((d) => d.close))

  return (
    <Card>
      <CardContent className="p-3">
        <div className="flex items-center justify-between mb-1">
          <span className="text-sm font-semibold">30일 가격 추이</span>
          <span className="text-[10px] text-muted-foreground">
            {chartData[0]?.date} ~ {chartData.at(-1)?.date}
          </span>
        </div>
        <div className="h-28">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData}>
              <defs>
                <linearGradient id="priceGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#3b82f6" stopOpacity={0} />
                </linearGradient>
              </defs>
              <XAxis dataKey="date" tick={{ fontSize: 9 }} interval="preserveStartEnd" />
              <YAxis domain={[minPrice * 0.98, maxPrice * 1.02]} hide />
              <Tooltip
                contentStyle={{ fontSize: 11 }}
                formatter={(value: number) => [`${value.toLocaleString()}원`, '종가']}
              />
              <Area
                type="monotone"
                dataKey="close"
                stroke="#3b82f6"
                fill="url(#priceGradient)"
                strokeWidth={1.5}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </CardContent>
    </Card>
  )
}

// ─── 빠른 매수 다이얼로그 ──────────────────────────────────
function QuickBuyDialog({
  open,
  onOpenChange,
  rec,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  rec: RecType
}) {
  const [quantity, setQuantity] = useState('')
  const [orderType, setOrderType] = useState<'MARKET' | 'LIMIT'>('MARKET')
  const [limitPrice, setLimitPrice] = useState('')
  const { accountSummary } = useUnifiedPositions()
  const placeOrder = usePlaceOrder()

  const estimatedCost = useMemo(() => {
    const qty = Number.parseInt(quantity) || 0
    const price = orderType === 'LIMIT' ? Number.parseFloat(limitPrice) : (rec.current_price || 0)
    return qty * price
  }, [quantity, limitPrice, orderType, rec.current_price])

  const handleSubmit = () => {
    const qty = Number.parseInt(quantity)
    if (!qty || qty <= 0) return
    placeOrder.mutate({
      symbol: rec.symbol,
      side: OrderSide.BUY,
      quantity: qty,
      order_type: orderType === 'LIMIT' ? OrderType.LIMIT : OrderType.MARKET,
      price: orderType === 'LIMIT' ? Number.parseFloat(limitPrice) : null,
    }, {
      onSuccess: () => {
        onOpenChange(false)
        setQuantity('')
        setLimitPrice('')
      },
    })
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <ShoppingCart className="h-5 w-5 text-green-600" />
            {rec.name} 매수 주문
          </DialogTitle>
          <DialogDescription>
            {formatStockLabel(rec.name, rec.symbol)} · 현재가 {rec.current_price?.toLocaleString()}원
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3 py-2">
          {accountSummary.availableCash > 0 && (
            <div className="flex items-center justify-between text-sm bg-muted/50 rounded-md p-2">
              <span className="text-muted-foreground">주문 가능 금액</span>
              <span className="font-bold">{accountSummary.availableCash.toLocaleString()}원</span>
            </div>
          )}
          <div>
            <label htmlFor="orderType" className="text-sm font-medium">주문 유형</label>
            <Select value={orderType} onValueChange={(v) => setOrderType(v as 'MARKET' | 'LIMIT')}>
              <SelectTrigger id="orderType" className="mt-1">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="MARKET">시장가</SelectItem>
                <SelectItem value="LIMIT">지정가</SelectItem>
              </SelectContent>
            </Select>
          </div>
          {orderType === 'LIMIT' && (
            <div>
              <label htmlFor="limitPrice" className="text-sm font-medium">지정가 (원)</label>
              <Input
                id="limitPrice"
                type="number"
                placeholder={rec.current_price?.toLocaleString() ?? ''}
                value={limitPrice}
                onChange={(e) => setLimitPrice(e.target.value)}
                className="mt-1"
              />
            </div>
          )}
          <div>
            <label htmlFor="qty" className="text-sm font-medium">수량 (주)</label>
            <Input
              id="qty"
              type="number"
              min={1}
              placeholder="수량 입력"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              className="mt-1"
            />
          </div>
          {estimatedCost > 0 && (
            <div className="flex items-center justify-between text-sm">
              <span className="text-muted-foreground">예상 금액</span>
              <span className="font-bold">{estimatedCost.toLocaleString()}원</span>
            </div>
          )}
          {placeOrder.isError && (
            <p className="text-sm text-destructive">주문 실패: {placeOrder.error?.message}</p>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>취소</Button>
          <Button
            onClick={handleSubmit}
            disabled={placeOrder.isPending || !quantity || Number.parseInt(quantity) <= 0}
            className="bg-green-600 hover:bg-green-700"
          >
            {placeOrder.isPending ? '주문 중...' : '매수 주문'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

// ─── AI 심층분석 다이얼로그 ──────────────────────────────────
function AIAnalysisDialog({
  open,
  onOpenChange,
  symbol,
  name,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  symbol: string
  name: string
}) {
  const analyzeStock = useAnalyzeStock()

  const handleAnalyze = useCallback(() => {
    if (symbol) analyzeStock.mutate(symbol)
  }, [symbol, analyzeStock])

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg max-h-[80vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-yellow-500" />
            {name} AI 심층분석
          </DialogTitle>
          <DialogDescription>{formatStockLabel(name, symbol)}</DialogDescription>
        </DialogHeader>
        <div className="py-2">
          {!analyzeStock.data && !analyzeStock.isPending && (
            <div className="text-center py-8">
              <Brain className="h-12 w-12 mx-auto mb-3 text-muted-foreground opacity-50" />
              <p className="text-sm text-muted-foreground mb-3">AI가 종합적인 심층 분석을 수행합니다</p>
              <Button onClick={handleAnalyze}>
                <Sparkles className="h-4 w-4 mr-1" /> 분석 시작
              </Button>
            </div>
          )}
          {analyzeStock.isPending && (
            <div className="text-center py-8">
              <div className="animate-spin h-8 w-8 border-2 border-primary border-t-transparent rounded-full mx-auto mb-3" />
              <p className="text-sm text-muted-foreground">AI 분석 중...</p>
            </div>
          )}
          {analyzeStock.data && (
            <div className="space-y-3">
              {Object.entries(analyzeStock.data as Record<string, unknown>).map(([key, value]) => (
                <div key={key} className="rounded-lg bg-muted/30 p-3">
                  <p className="text-xs font-semibold text-muted-foreground mb-1">{key.replace(/_/g, ' ').toUpperCase()}</p>
                  {typeof value === 'string' ? (
                    <p className="text-sm whitespace-pre-wrap">{value}</p>
                  ) : typeof value === 'number' ? (
                    <p className="text-sm font-mono font-bold">{value}</p>
                  ) : Array.isArray(value) ? (
                    <ul className="text-sm space-y-0.5">
                      {(value as unknown[]).slice(0, 10).map((item, i) => (
                        <li key={i} className="text-muted-foreground">• {String(item)}</li>
                      ))}
                    </ul>
                  ) : (
                    <pre className="text-xs bg-muted/50 rounded p-2 overflow-auto max-h-32">{JSON.stringify(value, null, 2)}</pre>
                  )}
                </div>
              ))}
            </div>
          )}
          {analyzeStock.isError && (
            <div className="text-center py-4">
              <AlertCircle className="h-8 w-8 mx-auto mb-2 text-destructive" />
              <p className="text-sm text-destructive">분석 실패: {analyzeStock.error?.message}</p>
              <Button variant="outline" size="sm" onClick={handleAnalyze} className="mt-2">다시 시도</Button>
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}

// ─── 정렬 옵션 ──────────────────────────────────────────
type SortKey = 'total_score' | 'price_change_pct' | 'dart_score' | 'llm_strength' | 'volume_ratio' | 'positive_prob' | 'catalyst_strength'
const SORT_OPTIONS: { value: SortKey; label: string }[] = [
  { value: 'total_score', label: '종합 점수' },
  { value: 'price_change_pct', label: '변동률' },
  { value: 'dart_score', label: 'DART 점수' },
  { value: 'llm_strength', label: 'LLM 강도' },
  { value: 'volume_ratio', label: '거래량 비율' },
  { value: 'positive_prob', label: '긍정 확률' },
  { value: 'catalyst_strength', label: '촉매' },
]

// ─── 메인 페이지 ──────────────────────────────────────────
export default function RecommendationsPage() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const { setSelectedSymbol } = useTradingStore()
  const [selectedSymbol, setSelected] = useState<string | null>(searchParams.get('symbol'))
  const [activeTab, setActiveTab] = useState('dart')

  // Sort & filter state
  const [sortKey, setSortKey] = useState<SortKey>('total_score')
  const [sortDesc, setSortDesc] = useState(true)
  const [minScore, setMinScore] = useState(0)

  // Dialog states
  const [buyDialogOpen, setBuyDialogOpen] = useState(false)
  const [aiDialogOpen, setAiDialogOpen] = useState(false)

  const { data: recommendations, isLoading, isError, refetch, dataUpdatedAt } = useCrawlerRecommendations(30)
  const { summary: { positions: unifiedPositions } } = useUnifiedPositions()

  // KIS 실시간 데이터 (선택 종목)
  const isValidSymbol = !!selectedSymbol && /^\d{6}$/.test(selectedSymbol)
  const { data: kisQuote } = useKisQuote(selectedSymbol || '', { enabled: isValidSymbol }) as { data: Record<string, string> | undefined }
  const { data: kisFinance } = useKisFinanceRatio(selectedSymbol || '', { enabled: isValidSymbol }) as { data: Record<string, string> | undefined }
  const { data: kisDividend } = useKisDividendRate(selectedSymbol || '', { enabled: isValidSymbol }) as { data: Record<string, string> | undefined }
  const { data: kisExpClosing } = useKisExpClosing(selectedSymbol || '', { enabled: isValidSymbol }) as { data: Record<string, string> | undefined }
  const { data: kisKsdDividend } = useKisKsdDividend(selectedSymbol || '', { enabled: isValidSymbol }) as { data: Record<string, string>[] | undefined }

  // Position lookup map
  type PositionItem = (typeof unifiedPositions)[number]
  const positionMap = useMemo(() => {
    if (!unifiedPositions || unifiedPositions.length === 0) return new Map<string, PositionItem>()
    const map = new Map<string, PositionItem>()
    for (const p of unifiedPositions) map.set(p.symbol, p)
    return map
  }, [unifiedPositions])

  // Sorted + filtered recommendations
  const sortedRecs = useMemo(() => {
    if (!recommendations) return []
    return [...recommendations]
      .filter((r) => r.total_score >= minScore)
      .sort((a, b) => {
        const av = a[sortKey] ?? 0
        const bv = b[sortKey] ?? 0
        return sortDesc ? bv - av : av - bv
      })
  }, [recommendations, sortKey, sortDesc, minScore])

  // 선택된 종목의 추천 데이터
  const selectedRec = useMemo(
    () => recommendations?.find((r) => r.symbol === selectedSymbol),
    [recommendations, selectedSymbol]
  )

  const handleSelect = (symbol: string) => {
    setSelected(symbol)
    setSelectedSymbol(symbol)
    router.replace(`/recommendations?symbol=${symbol}`, { scroll: false })
  }

  const handleGoToTerminal = (symbol: string) => {
    setSelectedSymbol(symbol)
    router.push('/terminal')
  }

  const runDate = recommendations?.[0]?.run_date

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between p-4 border-b">
        <div className="flex items-center gap-3">
          <Target className="h-6 w-6 text-primary" />
          <div>
            <h1 className="text-lg font-bold">AI 추천종목</h1>
            <p className="text-xs text-muted-foreground">
              DART 공시 + 뉴스 센티먼트 + AI 분석 기반 종합 추천
              {runDate && <span className="ml-2">· 기준일: {runDate}</span>}
              {dataUpdatedAt > 0 && (
                <span className="ml-2">
                  · 갱신: {new Date(dataUpdatedAt).toLocaleTimeString('ko-KR')}
                </span>
              )}
            </p>
          </div>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => refetch()}
          className="gap-1 h-10 sm:h-8"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          새로고침
        </Button>
      </div>

      <div className="flex flex-1 overflow-hidden">
        {/* 왼쪽: 추천 리스트 — 모바일에서 종목 선택 시 숨김 */}
        <div className={cn(
          'w-full md:w-[420px] md:border-r overflow-y-auto shrink-0 flex flex-col',
          selectedSymbol && selectedRec ? 'hidden md:flex' : 'flex'
        )}>
          {/* Sort & Filter bar */}
          <div className="p-2 border-b space-y-2 bg-muted/30">
            <div className="flex items-center gap-2">
              <SlidersHorizontal className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
              <Select value={sortKey} onValueChange={(v) => setSortKey(v as SortKey)}>
                <SelectTrigger className="h-8 text-xs flex-1">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {SORT_OPTIONS.map((opt) => (
                    <SelectItem key={opt.value} value={opt.value}>{opt.label}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Button
                variant="outline"
                size="sm"
                className="h-8 px-2 text-xs"
                onClick={() => setSortDesc(!sortDesc)}
              >
                {sortDesc ? '높은순' : '낮은순'}
              </Button>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-[10px] text-muted-foreground shrink-0">최소 점수</span>
              <Select value={String(minScore)} onValueChange={(v) => setMinScore(Number(v))}>
                <SelectTrigger className="h-7 text-xs flex-1">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="0">전체</SelectItem>
                  <SelectItem value="30">30점 이상</SelectItem>
                  <SelectItem value="50">50점 이상</SelectItem>
                  <SelectItem value="60">60점 이상</SelectItem>
                  <SelectItem value="70">70점 이상</SelectItem>
                </SelectContent>
              </Select>
              {recommendations && (
                <Badge variant="outline" className="text-[10px] shrink-0">
                  {sortedRecs.length}/{recommendations.length}
                </Badge>
              )}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-3 space-y-2">
          {isLoading ? (
            Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-48" />
            ))
          ) : isError ? (
            <div className="flex flex-col items-center justify-center h-full text-center p-8">
              <AlertCircle className="h-12 w-12 text-destructive mb-3" />
              <h3 className="font-semibold mb-1">데이터를 불러오는데 실패했습니다</h3>
              <p className="text-sm text-muted-foreground mb-3">
                네트워크 상태를 확인하고 다시 시도해주세요.
              </p>
              <Button size="sm" variant="outline" onClick={() => refetch()}>
                <RefreshCw className="h-3.5 w-3.5 mr-1" /> 다시 시도
              </Button>
            </div>
          ) : !recommendations || recommendations.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full text-center p-8">
              <Target className="h-12 w-12 text-muted-foreground mb-3" />
              <h3 className="font-semibold mb-1">추천종목이 없습니다</h3>
              <p className="text-sm text-muted-foreground">
                파이프라인이 아직 실행되지 않았거나 조건에 맞는 종목이 없습니다.
                매일 16:00 KST에 자동 실행됩니다.
              </p>
            </div>
          ) : (
            sortedRecs.map((rec) => (
              <RecommendationCard
                key={rec.symbol}
                rec={rec}
                onSelect={handleSelect}
                heldPosition={positionMap.get(rec.symbol) ? {
                  quantity: positionMap.get(rec.symbol)!.quantity,
                  unrealized_pnl: positionMap.get(rec.symbol)!.profitLoss,
                  unrealized_pnl_pct: positionMap.get(rec.symbol)!.profitLossPercent,
                } : null}
              />
            ))
          )}
          </div>
        </div>

        {/* 오른쪽: 상세 정보 — 모바일에서 종목 미선택 시 숨김 */}
        <div className={cn(
          'flex-1 overflow-y-auto [-webkit-overflow-scrolling:touch]',
          selectedSymbol && selectedRec ? 'block' : 'hidden md:flex'
        )}>
          {!selectedSymbol || !selectedRec ? (
            <div className="flex flex-col items-center justify-center h-full text-muted-foreground">
              <Brain className="h-16 w-16 mb-4 opacity-30" />
              <p className="text-sm">왼쪽에서 종목을 선택하세요</p>
              <p className="text-xs mt-1">DART 공시, 관련 뉴스, AI 분석을 확인할 수 있습니다</p>
            </div>
          ) : (
            <div className="p-4 space-y-4">
              {/* 종목 헤더 */}
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Button
                    variant="ghost"
                    size="icon"
                    className="md:hidden h-11 w-11"
                    onClick={() => { setSelected(null) }}
                    aria-label="목록으로 돌아가기"
                  >
                    <ArrowLeft className="h-5 w-5" />
                  </Button>
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="text-xl font-bold">{selectedRec.name}</h2>
                      {positionMap.has(selectedRec.symbol) && (
                        <Badge variant="secondary" className="text-xs">
                          <Briefcase className="h-3 w-3 mr-1" />보유중
                        </Badge>
                      )}
                    </div>
                    <span className="text-sm text-muted-foreground font-mono">
                      {formatStockLabel(selectedRec.name, selectedRec.symbol)}
                    </span>
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setAiDialogOpen(true)}
                    className="gap-1 h-10 sm:h-8"
                  >
                    <Sparkles className="h-4 w-4 text-yellow-500" />
                    <span className="hidden sm:inline">AI 분석</span>
                  </Button>
                  <Button
                    size="sm"
                    onClick={() => setBuyDialogOpen(true)}
                    className="gap-1 h-10 sm:h-8 bg-green-600 hover:bg-green-700"
                  >
                    <ShoppingCart className="h-4 w-4" />
                    매수
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => handleGoToTerminal(selectedRec.symbol)}
                    className="gap-1 h-10 sm:h-8"
                  >
                    <TrendingUp className="h-4 w-4" />
                    <span className="hidden sm:inline">터미널</span>
                  </Button>
                </div>
              </div>

              {/* 스코어 상세 (0-100, 50=중립) */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <Card className="overflow-hidden">
                  <CardContent className="p-2 md:p-3 text-center">
                    <Star className="h-4 w-4 mx-auto mb-1 text-yellow-500" />
                    <div className="text-base md:text-lg font-bold truncate">
                      {Number(selectedRec.total_score).toFixed(0)}
                    </div>
                    <div className="text-[10px] text-muted-foreground">종합 점수</div>
                  </CardContent>
                </Card>
                <Card className="overflow-hidden">
                  <CardContent className="p-2 md:p-3 text-center">
                    <FileText className="h-4 w-4 mx-auto mb-1 text-blue-500" />
                    <div className="text-base md:text-lg font-bold truncate">
                      {Number(selectedRec.dart_score).toFixed(0)}
                    </div>
                    <div className="text-[10px] text-muted-foreground">DART 점수</div>
                  </CardContent>
                </Card>
                <Card className="overflow-hidden">
                  <CardContent className="p-2 md:p-3 text-center">
                    <Brain className="h-4 w-4 mx-auto mb-1 text-purple-500" />
                    <div className="text-base md:text-lg font-bold truncate">
                      {Number(selectedRec.llm_strength).toFixed(0)}
                    </div>
                    <div className="text-[10px] text-muted-foreground">LLM 강도</div>
                  </CardContent>
                </Card>
                <Card className="overflow-hidden">
                  <CardContent className="p-2 md:p-3 text-center">
                    <BarChart3 className="h-4 w-4 mx-auto mb-1 text-orange-500" />
                    <div className="text-base md:text-lg font-bold truncate">
                      {Number(selectedRec.volume_ratio).toFixed(0)}
                    </div>
                    <div className="text-[10px] text-muted-foreground">거래량 점수</div>
                  </CardContent>
                </Card>
              </div>

              {/* AI 요약 */}
              {selectedRec.summary && (
                <Card>
                  <CardHeader className="py-3 px-4">
                    <CardTitle className="text-sm flex items-center gap-1">
                      <Zap className="h-4 w-4 text-yellow-500" />
                      AI 분석 요약
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="px-4 pb-3">
                    <p className="text-sm whitespace-pre-wrap max-h-64 overflow-y-auto">{selectedRec.summary}</p>
                    {selectedRec.keywords.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 md:gap-1 mt-2">
                        {selectedRec.keywords.map((kw: string) => (
                          <Badge key={kw} variant="secondary" className="text-xs">
                            {kw}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </CardContent>
                </Card>
              )}

              {/* 30일 미니 차트 */}
              <MiniPriceChart symbol={selectedRec.symbol} />

              {/* KIS 재무/시세 데이터 */}
              {isValidSymbol && (kisQuote || kisFinance || kisDividend || kisExpClosing) && (
                <Card>
                  <CardHeader className="py-3 px-4">
                    <CardTitle className="text-sm flex items-center gap-1">
                      <BarChart3 className="h-4 w-4 text-green-500" />
                      KIS 재무·시세 분석
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="px-4 pb-3 space-y-3">
                    {/* 현재가 / 예상체결가 */}
                    {(kisQuote || kisExpClosing) && (
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-center">
                        {kisQuote?.stck_prpr && (
                          <div>
                            <div className="text-xs text-muted-foreground">현재가</div>
                            <div className="font-bold">{Number(kisQuote.stck_prpr).toLocaleString()}원</div>
                          </div>
                        )}
                        {kisQuote?.prdy_ctrt && (
                          <div>
                            <div className="text-xs text-muted-foreground">전일대비</div>
                            <div className={cn('font-bold', Number(kisQuote.prdy_ctrt) > 0 ? 'text-red-500' : Number(kisQuote.prdy_ctrt) < 0 ? 'text-blue-500' : '')}>
                              {Number(kisQuote.prdy_ctrt) > 0 ? '+' : ''}{Number(kisQuote.prdy_ctrt).toFixed(2)}%
                            </div>
                          </div>
                        )}
                        {kisExpClosing?.antc_cnpr && (
                          <div>
                            <div className="text-xs text-muted-foreground">예상체결가</div>
                            <div className="font-bold">{Number(kisExpClosing.antc_cnpr).toLocaleString()}원</div>
                          </div>
                        )}
                        {kisQuote?.acml_vol && (
                          <div>
                            <div className="text-xs text-muted-foreground">거래량</div>
                            <div className="font-bold">{Number(kisQuote.acml_vol).toLocaleString()}</div>
                          </div>
                        )}
                      </div>
                    )}
                    {/* 재무비율 */}
                    {kisFinance && (
                      <div>
                        <div className="text-xs font-medium text-muted-foreground mb-1">재무비율</div>
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-center text-sm">
                          {kisFinance.per && <div><span className="text-muted-foreground">PER</span> <span className="font-semibold">{kisFinance.per}</span></div>}
                          {kisFinance.pbr && <div><span className="text-muted-foreground">PBR</span> <span className="font-semibold">{kisFinance.pbr}</span></div>}
                          {kisFinance.roe && <div><span className="text-muted-foreground">ROE</span> <span className="font-semibold">{kisFinance.roe}%</span></div>}
                          {kisFinance.eps && <div><span className="text-muted-foreground">EPS</span> <span className="font-semibold">{Number(kisFinance.eps).toLocaleString()}</span></div>}
                          {kisFinance.bps && <div><span className="text-muted-foreground">BPS</span> <span className="font-semibold">{Number(kisFinance.bps).toLocaleString()}</span></div>}
                          {kisFinance.roa && <div><span className="text-muted-foreground">ROA</span> <span className="font-semibold">{kisFinance.roa}%</span></div>}
                          {kisFinance.lblt_rate && <div><span className="text-muted-foreground">부채비율</span> <span className="font-semibold">{kisFinance.lblt_rate}%</span></div>}
                          {kisFinance.sale_totl_prfi_rate && <div><span className="text-muted-foreground">영업이익률</span> <span className="font-semibold">{kisFinance.sale_totl_prfi_rate}%</span></div>}
                        </div>
                      </div>
                    )}
                    {/* 배당 정보 */}
                    {kisDividend && (
                      <div>
                        <div className="text-xs font-medium text-muted-foreground mb-1">배당 정보</div>
                        <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-center text-sm">
                          {kisDividend.divi_rate && <div><span className="text-muted-foreground">배당률</span> <span className="font-semibold">{kisDividend.divi_rate}%</span></div>}
                          {kisDividend.divi_amt && <div><span className="text-muted-foreground">배당금</span> <span className="font-semibold">{Number(kisDividend.divi_amt).toLocaleString()}원</span></div>}
                          {kisDividend.divi_pay_dt && <div><span className="text-muted-foreground">배당일</span> <span className="font-semibold">{kisDividend.divi_pay_dt}</span></div>}
                        </div>
                      </div>
                    )}
                    {/* KSD 배당 상세 */}
                    {kisKsdDividend && Array.isArray(kisKsdDividend) && kisKsdDividend.length > 0 && (
                      <div>
                        <div className="text-xs font-medium text-muted-foreground mb-1">KSD 배당 이력</div>
                        <div className="space-y-0.5 text-xs max-h-24 overflow-y-auto">
                          {kisKsdDividend.slice(0, 5).map((d: Record<string, string>, i: number) => (
                            <div key={i} className="flex items-center justify-between">
                              <span className="text-muted-foreground">{d.record_date || d.bass_dt || '-'}</span>
                              <span className="font-mono">{d.per_sto_divi_amt ? `${Number(d.per_sto_divi_amt).toLocaleString()}원` : '-'}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </CardContent>
                </Card>
              )}

              {/* LS 기업정보 / 공매도 / 신용잔고 */}
              {isValidSymbol && <RecommendationDetailPanels symbol={selectedRec.symbol} />}

              {/* 감성 요약 + 수급 */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <SentimentOverview symbol={selectedRec.symbol} />
                <FlowSummaryCard symbol={selectedRec.symbol} />
              </div>

              {/* 탭: 공시 / 뉴스 / 수급 */}
              <Tabs value={activeTab} onValueChange={setActiveTab}>
                <TabsList className="w-full">
                  <TabsTrigger value="dart" className="flex-1 gap-1 overflow-hidden">
                    <FileText className="h-3.5 w-3.5 shrink-0" />
                    <span className="truncate">DART 공시</span>
                  </TabsTrigger>
                  <TabsTrigger value="news" className="flex-1 gap-1 overflow-hidden">
                    <Newspaper className="h-3.5 w-3.5 shrink-0" />
                    <span className="truncate">관련 뉴스</span>
                  </TabsTrigger>
                  <TabsTrigger value="supplement" className="flex-1 gap-1 overflow-hidden">
                    <BarChart3 className="h-3.5 w-3.5 shrink-0" />
                    <span className="truncate">보조분석</span>
                  </TabsTrigger>
                </TabsList>
                <TabsContent value="dart" className="mt-2">
                  <Card>
                    <CardContent className="p-3">
                      <DARTDisclosures symbol={selectedRec.symbol} />
                    </CardContent>
                  </Card>
                </TabsContent>
                <TabsContent value="news" className="mt-2">
                  <Card>
                    <CardContent className="p-3">
                      <RelatedNews symbol={selectedRec.symbol} />
                    </CardContent>
                  </Card>
                </TabsContent>
                <TabsContent value="supplement" className="mt-2">
                  <RecommendationsSupplementary symbol={selectedRec.symbol} />
                </TabsContent>
              </Tabs>

              {/* Dialogs */}
              <QuickBuyDialog
                open={buyDialogOpen}
                onOpenChange={setBuyDialogOpen}
                rec={selectedRec}
              />
              <AIAnalysisDialog
                open={aiDialogOpen}
                onOpenChange={setAiDialogOpen}
                symbol={selectedRec.symbol}
                name={selectedRec.name}
              />
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
