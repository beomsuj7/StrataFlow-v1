'use client'

import { useState, useEffect, useCallback, useMemo } from 'react'
import { useBotDirectStatus, useBotPositions, useBotJournal, useUnifiedPositions } from '@/lib/hooks/use-queries'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import {
  Activity,
  TrendingUp,
  TrendingDown,
  DollarSign,
  Wallet,
  BarChart3,
  RefreshCw,
  Loader2,
  AlertCircle,
  ArrowUpRight,
  ArrowDownRight,
  Minus,
  Clock,
  Target,
  Layers,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react'
import { cn, formatStockLabel } from '@/lib/utils'
import { useStockNames } from '@/lib/hooks/use-stock-queries'

// --- Types ------------------------------------------
interface BotPosition {
  symbol: string
  name?: string
  quantity: number
  average_price: number
  current_price: number
  unrealized_pnl: number
  unrealized_pnl_pct: number
  entry_time: string
}

interface JournalEntry {
  id: number
  timestamp: string
  action: string
  symbol: string
  quantity: number
  price: number
  reason: string
  result: string
}

// --- Component --------------------------------------
export default function PaperTradingPage() {
  const [journalPage, setJournalPage] = useState(0)
  const JOURNAL_LIMIT = 20

  // --- Queries --------------------------------------
  const statusQuery = useBotDirectStatus({ refetchInterval: 5000, retry: 1 })

  const positionsQuery = useBotPositions({ refetchInterval: 5000, retry: 1 })

  const journalQuery = useBotJournal(
    { limit: JOURNAL_LIMIT, offset: journalPage * JOURNAL_LIMIT },
    { retry: 1 },
  )

  const refetchAll = useCallback(() => {
    statusQuery.refetch()
    positionsQuery.refetch()
    journalQuery.refetch()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Derived data
  const status = statusQuery.data
  const positions = positionsQuery.data
  const journal = journalQuery.data
  const isPaperMode = status?.mode === 'paper'
  const isLocalMode = status?.mode === 'local'

  // Calculate totals
  const totalEquity = status?.equity ?? 0
  const cashBalance = status?.balance ?? 0
  const positionsValue = positions?.total_value ?? 0
  const unrealizedPnl = positions?.total_pnl ?? 0
  const { accountSummary: kisAcct } = useUnifiedPositions()
  const initialBalance = kisAcct.totalEvaluation > 0 ? kisAcct.totalEvaluation : 10_000_000
  const totalReturn = totalEquity > 0 && initialBalance > 0 ? ((totalEquity - initialBalance) / initialBalance) * 100 : 0

  // Collect all symbols for name resolution
  const allSymbols = useMemo(() => {
    const syms = new Set<string>()
    status?.symbols?.forEach((s: string) => syms.add(s))
    journal?.entries?.forEach((e: JournalEntry) => syms.add(e.symbol))
    return Array.from(syms)
  }, [status?.symbols, journal?.entries])
  const { data: stockNames } = useStockNames(allSymbols)

  // --- Error state ----------------------------------
  if (statusQuery.error && positionsQuery.error) {
    return (
      <div className="p-6 max-w-6xl mx-auto" data-testid="paper-trading-page">
        <div className="flex items-center gap-3 mb-6">
          <Activity className="h-7 w-7 text-primary" />
          <div>
            <h1 className="text-2xl font-bold">모의투자 대시보드</h1>
            <p className="text-sm text-muted-foreground">가상 포트폴리오 모의매매</p>
          </div>
        </div>
        <Card className="border-destructive/50">
          <CardContent className="p-8 text-center">
            <AlertCircle className="h-12 w-12 text-destructive mx-auto mb-4" />
            <h3 className="text-lg font-semibold mb-2">서버에 연결할 수 없습니다</h3>
            <p className="text-sm text-muted-foreground mb-4">
              백엔드 서버가 실행 중인지 확인하세요. TradingBot이 중지된 경우에도 대시보드는 표시됩니다.
            </p>
            <Button variant="outline" onClick={refetchAll}>
              <RefreshCw className="h-4 w-4 mr-2" />
              다시 시도
            </Button>
          </CardContent>
        </Card>
      </div>
    )
  }

  return (
    <div data-testid="paper-trading-page" className="space-y-4 sm:space-y-6 animate-in fade-in duration-500">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight flex items-center gap-2">
            <Activity className="h-5 w-5 sm:h-6 sm:w-6" />
            모의투자 대시보드
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">가상 포트폴리오 모의매매</p>
        </div>
        <div className="flex items-center gap-2">
          <Badge
            variant={isPaperMode || isLocalMode ? 'default' : 'secondary'}
            className={cn(
              isPaperMode && 'bg-amber-500/20 text-amber-700 dark:text-amber-400 border-amber-500/30',
              isLocalMode && 'bg-gray-500/20 text-gray-700 dark:text-gray-400 border-gray-500/30'
            )}
          >
            {isLocalMode ? '로컬 시뮬레이션' : isPaperMode ? 'KIS 모의투자' : status?.mode === 'live' ? 'KIS 실전투자' : status?.mode ?? '--'}
          </Badge>
          <Badge
            variant="outline"
            className={cn(
              status?.status === 'running' && 'border-green-500/50 text-green-600 dark:text-green-400',
              status?.status === 'stopped' && 'border-red-500/50 text-red-600 dark:text-red-400',
            )}
          >
            {status?.status ?? '로딩 중...'}
          </Badge>
          <Button variant="ghost" size="icon" onClick={refetchAll} disabled={statusQuery.isFetching}>
            <RefreshCw className={cn('h-4 w-4', statusQuery.isFetching && 'animate-spin')} />
          </Button>
        </div>
      </div>

      {/* Bot stopped banner */}
      {status?.status === 'stopped' && !statusQuery.isLoading && (
        <Card className="border-amber-500/30 bg-amber-50/50 dark:bg-amber-950/20">
          <CardContent className="py-3 px-4 flex items-center gap-3">
            <AlertCircle className="h-5 w-5 text-amber-600 dark:text-amber-400 shrink-0" />
            <p className="text-sm text-amber-700 dark:text-amber-300">
              트레이딩 봇이 중지 상태입니다. 봇을 시작하면 실시간 데이터가 표시됩니다.
            </p>
          </CardContent>
        </Card>
      )}

      {/* Account Overview Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <StatCard
          title="총 자산"
          value={totalEquity}
          icon={<Wallet className="h-5 w-5" />}
          loading={statusQuery.isLoading}
          format="currency"
        />
        <StatCard
          title="현금 잔고"
          value={cashBalance}
          icon={<DollarSign className="h-5 w-5" />}
          loading={statusQuery.isLoading}
          format="currency"
        />
        <StatCard
          title="평가 손익"
          value={unrealizedPnl}
          icon={unrealizedPnl >= 0 ? <TrendingUp className="h-5 w-5" /> : <TrendingDown className="h-5 w-5" />}
          loading={positionsQuery.isLoading}
          format="pnl"
        />
        <StatCard
          title="총 수익률"
          value={totalReturn}
          icon={<BarChart3 className="h-5 w-5" />}
          loading={statusQuery.isLoading}
          format="percent"
        />
      </div>

      {/* Balance Breakdown */}
      {status && (
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-base flex items-center gap-2">
              <Layers className="h-4 w-4" />
              자산 구성
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              {/* Progress bar */}
              <div className="flex gap-0.5 h-4 rounded-full overflow-hidden">
                {totalEquity > 0 && (
                  <>
                    <div
                      className="bg-blue-500 transition-all"
                      style={{ width: `${(cashBalance / totalEquity) * 100}%` }}
                    />
                    <div
                      className="bg-purple-500 transition-all"
                      style={{ width: `${(positionsValue / totalEquity) * 100}%` }}
                    />
                  </>
                )}
              </div>
              <div className="flex items-center gap-4 sm:gap-6 text-sm flex-wrap">
                <div className="flex items-center gap-2">
                  <div className="w-3 h-3 rounded-full bg-blue-500" />
                  <span className="text-muted-foreground">현금</span>
                  <span className="font-mono font-medium">{cashBalance.toLocaleString('ko-KR')}원</span>
                  <span className="text-xs text-muted-foreground">
                    ({totalEquity > 0 ? Math.round((cashBalance / totalEquity) * 100) : 0}%)
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <div className="w-3 h-3 rounded-full bg-purple-500" />
                  <span className="text-muted-foreground">포지션</span>
                  <span className="font-mono font-medium">{positionsValue.toLocaleString('ko-KR')}원</span>
                  <span className="text-xs text-muted-foreground">
                    ({totalEquity > 0 ? Math.round((positionsValue / totalEquity) * 100) : 0}%)
                  </span>
                </div>
              </div>
              {/* Bot info row */}
              <div className="flex items-center gap-3 sm:gap-4 pt-2 border-t text-xs text-muted-foreground flex-wrap">
                <span>전략: <strong className="text-foreground">{status.strategy || '--'}</strong></span>
                <span>종목: <strong className="text-foreground">{status.symbols?.map((s: string) => formatStockLabel(stockNames?.[s], s)).join(', ') || '--'}</strong></span>
                <span>사이클: <strong className="text-foreground">{status.cycles}</strong></span>
                <span>업타임: <strong className="text-foreground">{formatUptime(status.uptime_seconds)}</strong></span>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Positions Table */}
      <Card>
        <CardHeader className="pb-3">
          <div className="flex items-center justify-between">
            <CardTitle className="text-base flex items-center gap-2">
              <Target className="h-4 w-4" />
              보유 포지션
              {positions && (
                <Badge variant="secondary" className="text-xs">{positions.total_positions}종목</Badge>
              )}
            </CardTitle>
          </div>
        </CardHeader>
        <CardContent>
          {positionsQuery.isLoading ? (
            <div className="flex items-center justify-center py-8">
              <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
            </div>
          ) : positionsQuery.error ? (
            <div className="text-center py-8 text-muted-foreground">
              <AlertCircle className="h-10 w-10 mx-auto mb-2 text-destructive/50" />
              <p className="text-sm">포지션 데이터를 불러올 수 없습니다</p>
              <Button variant="outline" size="sm" className="mt-2" onClick={() => positionsQuery.refetch()}>
                <RefreshCw className="h-3 w-3 mr-1" /> 재시도
              </Button>
            </div>
          ) : !positions?.positions?.length ? (
            <div className="text-center py-8 text-muted-foreground">
              <Target className="h-10 w-10 mx-auto mb-2 opacity-30" />
              <p className="text-sm">보유중인 포지션이 없습니다</p>
              <p className="text-xs mt-1">봇이 실행 중이면 자동으로 포지션이 생깁니다</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b text-muted-foreground">
                    <th className="text-left py-2 font-medium">종목</th>
                    <th className="text-right py-2 font-medium">수량</th>
                    <th className="text-right py-2 font-medium">평균단가</th>
                    <th className="text-right py-2 font-medium">현재가</th>
                    <th className="text-right py-2 font-medium">평가손익</th>
                    <th className="text-right py-2 font-medium">수익률</th>
                    <th className="text-right py-2 font-medium">보유기간</th>
                  </tr>
                </thead>
                <tbody>
                  {positions.positions.map((pos: BotPosition) => (
                    <tr key={pos.symbol} className="border-b last:border-0 hover:bg-muted/50">
                      <td className="py-2.5">
                        <span className="font-medium">{formatStockLabel(pos.name, pos.symbol)}</span>
                      </td>
                      <td className="text-right py-2.5 font-mono">{pos.quantity.toLocaleString()}</td>
                      <td className="text-right py-2.5 font-mono">{pos.average_price.toLocaleString('ko-KR')}원</td>
                      <td className="text-right py-2.5 font-mono">{pos.current_price.toLocaleString('ko-KR')}원</td>
                      <td className={cn('text-right py-2.5 font-mono font-medium', pnlColor(pos.unrealized_pnl))}>
                        <span className="flex items-center justify-end gap-1">
                          <PnlIcon value={pos.unrealized_pnl} />
                          {pos.unrealized_pnl >= 0 ? '+' : ''}{pos.unrealized_pnl.toLocaleString('ko-KR')}원
                        </span>
                      </td>
                      <td className={cn('text-right py-2.5 font-mono font-medium', pnlColor(pos.unrealized_pnl_pct))}>
                        {pos.unrealized_pnl_pct >= 0 ? '+' : ''}{Number(pos.unrealized_pnl_pct).toFixed(2)}%
                      </td>
                      <td className="text-right py-2.5 text-muted-foreground text-xs">
                        {formatHoldingDuration(pos.entry_time)}
                      </td>
                    </tr>
                  ))}
                </tbody>
                {/* Totals */}
                <tfoot>
                  <tr className="border-t font-medium">
                    <td className="py-2.5">합계</td>
                    <td className="text-right py-2.5 font-mono">{positions.total_positions}종목</td>
                    <td colSpan={2} className="text-right py-2.5 font-mono">
                      {positions.total_value.toLocaleString('ko-KR')}원
                    </td>
                    <td className={cn('text-right py-2.5 font-mono', pnlColor(positions.total_pnl))}>
                      {positions.total_pnl >= 0 ? '+' : ''}{positions.total_pnl.toLocaleString('ko-KR')}원
                    </td>
                    <td colSpan={2} />
                  </tr>
                </tfoot>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Trade Journal */}
      <Card>
        <CardHeader className="pb-3">
          <div className="flex items-center justify-between">
            <CardTitle className="text-base flex items-center gap-2">
              <Clock className="h-4 w-4" />
              매매 히스토리
              {journal && (
                <Badge variant="secondary" className="text-xs">{journal.total}건</Badge>
              )}
            </CardTitle>
            {/* Pagination */}
            {journal && journal.total > JOURNAL_LIMIT && (
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="icon"
                  className="h-7 w-7"
                  disabled={journalPage === 0}
                  onClick={() => setJournalPage(p => Math.max(0, p - 1))}
                >
                  <ChevronLeft className="h-4 w-4" />
                </Button>
                <span className="text-xs text-muted-foreground">
                  {journalPage * JOURNAL_LIMIT + 1}-{Math.min((journalPage + 1) * JOURNAL_LIMIT, journal.total)} / {journal.total}
                </span>
                <Button
                  variant="outline"
                  size="icon"
                  className="h-7 w-7"
                  disabled={(journalPage + 1) * JOURNAL_LIMIT >= journal.total}
                  onClick={() => setJournalPage(p => p + 1)}
                >
                  <ChevronRight className="h-4 w-4" />
                </Button>
              </div>
            )}
          </div>
        </CardHeader>
        <CardContent>
          {journalQuery.isLoading ? (
            <div className="flex items-center justify-center py-8">
              <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
            </div>
          ) : journalQuery.error ? (
            <div className="text-center py-8 text-muted-foreground">
              <AlertCircle className="h-10 w-10 mx-auto mb-2 text-destructive/50" />
              <p className="text-sm">매매 기록을 불러올 수 없습니다</p>
              <Button variant="outline" size="sm" className="mt-2" onClick={() => journalQuery.refetch()}>
                <RefreshCw className="h-3 w-3 mr-1" /> 재시도
              </Button>
            </div>
          ) : !journal?.entries?.length ? (
            <div className="text-center py-8 text-muted-foreground">
              <Clock className="h-10 w-10 mx-auto mb-2 opacity-30" />
              <p className="text-sm">매매 기록이 없습니다</p>
              <p className="text-xs mt-1">봇이 매매를 실행하면 여기에 기록됩니다</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b text-muted-foreground">
                    <th className="text-left py-2 font-medium">시간</th>
                    <th className="text-left py-2 font-medium">종목</th>
                    <th className="text-center py-2 font-medium">매매</th>
                    <th className="text-right py-2 font-medium">수량</th>
                    <th className="text-right py-2 font-medium">가격</th>
                    <th className="text-left py-2 font-medium">사유</th>
                    <th className="text-center py-2 font-medium">결과</th>
                  </tr>
                </thead>
                <tbody>
                  {journal.entries.map((entry: JournalEntry) => (
                    <tr key={entry.id} className="border-b last:border-0 hover:bg-muted/50">
                      <td className="py-2.5 text-xs text-muted-foreground whitespace-nowrap">
                        {new Date(entry.timestamp).toLocaleString('ko-KR', {
                          month: '2-digit', day: '2-digit',
                          hour: '2-digit', minute: '2-digit'
                        })}
                      </td>
                      <td className="py-2.5 font-medium">{formatStockLabel(stockNames?.[entry.symbol], entry.symbol)}</td>
                      <td className="py-2.5 text-center">
                        <Badge
                          variant="outline"
                          className={cn(
                            'text-xs',
                            entry.action?.toUpperCase().includes('BUY')
                              ? 'border-red-500/50 text-red-600 dark:text-red-400'
                              : 'border-blue-500/50 text-blue-600 dark:text-blue-400'
                          )}
                        >
                          {entry.action?.toUpperCase().includes('BUY') ? '매수' : '매도'}
                        </Badge>
                      </td>
                      <td className="text-right py-2.5 font-mono">{entry.quantity.toLocaleString()}</td>
                      <td className="text-right py-2.5 font-mono">{entry.price.toLocaleString('ko-KR')}원</td>
                      <td className="py-2.5 text-xs text-muted-foreground max-w-[200px] truncate">
                        {entry.reason || '--'}
                      </td>
                      <td className="py-2.5 text-center">
                        <Badge
                          variant={entry.result === 'success' ? 'default' : 'destructive'}
                          className={cn(
                            'text-xs',
                            entry.result === 'success' && 'bg-green-500/20 text-green-700 dark:text-green-300 border-green-500/30'
                          )}
                        >
                          {entry.result === 'success' ? '성공' : entry.result || '--'}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

// --- Helper Components ------------------------------

function StatCard({ title, value, icon, loading, format }: {
  title: string
  value: number
  icon: React.ReactNode
  loading: boolean
  format: 'currency' | 'pnl' | 'percent'
}) {
  const formatted = (() => {
    if (format === 'percent') return `${value >= 0 ? '+' : ''}${Number(value).toFixed(2)}%`
    return `${format === 'pnl' && value >= 0 ? '+' : ''}${value.toLocaleString('ko-KR')}원`
  })()

  const color = format === 'currency'
    ? 'text-foreground'
    : value > 0 ? 'text-green-600 dark:text-green-400' : value < 0 ? 'text-red-600 dark:text-red-400' : 'text-muted-foreground'

  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center justify-between mb-2">
          <span className="text-xs text-muted-foreground">{title}</span>
          <div className={cn('p-1.5 rounded-md bg-muted', color === 'text-green-600 dark:text-green-400' && 'bg-green-500/10', color === 'text-red-600 dark:text-red-400' && 'bg-red-500/10')}>
            {icon}
          </div>
        </div>
        {loading ? (
          <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
        ) : (
          <p className={cn('text-lg font-bold font-mono', color)}>{formatted}</p>
        )}
      </CardContent>
    </Card>
  )
}

function PnlIcon({ value }: { value: number }) {
  if (value > 0) return <ArrowUpRight className="h-3 w-3" />
  if (value < 0) return <ArrowDownRight className="h-3 w-3" />
  return <Minus className="h-3 w-3" />
}

function pnlColor(val: number): string {
  if (val > 0) return 'text-green-600 dark:text-green-400'
  if (val < 0) return 'text-red-600 dark:text-red-400'
  return 'text-muted-foreground'
}

function formatUptime(seconds: number): string {
  if (!seconds || seconds <= 0) return '--'
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  if (h > 0) return `${h}시간 ${m}분`
  return `${m}분`
}

function formatHoldingDuration(entryTime: string): string {
  if (!entryTime) return '--'
  const diff = Date.now() - new Date(entryTime).getTime()
  const hours = Math.floor(diff / (1000 * 60 * 60))
  const days = Math.floor(hours / 24)
  if (days > 0) return `${days}일`
  if (hours > 0) return `${hours}시간`
  return `${Math.floor(diff / (1000 * 60))}분`
}
