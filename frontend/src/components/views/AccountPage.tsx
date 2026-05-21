'use client'

import Link from 'next/link'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Badge } from '@/components/ui/badge'
import {
  Wallet,
  RefreshCw,
  TrendingUp,
  TrendingDown,
  Coins,
  Briefcase,
  Activity,
  ArrowUpRight,
  ArrowDownRight,
  AlertCircle,
  PieChart,
  ExternalLink,
  Clock,
} from 'lucide-react'
import { toast } from 'react-hot-toast'
import { cn, pnlColor, formatStockLabel } from '@/lib/utils'
import { useUserSettingsStore } from '@/stores/user-settings-store'
import { PortfolioHeatmap } from '@/components/portfolio/PortfolioHeatmap'
import { InlineExportButton } from '@/components/reporting/InlineExportButton'
import { usePositions, queryKeys, useAccountSync, useUnifiedPositions, useExportPositions } from '@/lib/hooks/use-queries'
import { ErrorBoundary } from '@/components/errors/ErrorBoundary'
import type { PositionResponse } from '@/types/api-types'

/** KIS API returns extra fields beyond the base PositionResponse */
type AccountPosition = PositionResponse & {
  side?: string
  close_price?: number
}

/**
 * 계정 관리 및 포트폴리오 시각화 페이지
 * API: 
 * - GET /api/v1/account/{account_number}/balance
 * - GET /api/v1/account/{account_number}/positions
 * - POST /api/v1/account/sync
 */
export default function AccountPage() {
  return (
    <ErrorBoundary name="AccountPage">
      <AccountContent />
    </ErrorBoundary>
  )
}

function AccountContent() {
  const accountNumber = useUserSettingsStore((state) => state.accountNumber)

  // 포지션 목록 조회 -- 테이블에 사용 (DB, close 작업에 position.id 필요)
  const { data: positions, isLoading: positionsLoading, error: positionsError } = usePositions({
    refetchInterval: 10000,
  })

  // 통합 포지션 + 계좌 요약 (KIS 우선, DB 폴백) — 카드/요약에 사용
  const { summary: unifiedSummary, accountSummary, isLoading: unifiedLoading } = useUnifiedPositions()

  // Export positions mutation (download as file)
  const exportPositionsMutation = useExportPositions()

  // 계좌 동기화 -- invalidates both canonical trading keys
  const syncMutation = useAccountSync({
    onSuccess: () => {
      toast.success('계좌 동기화 완료', { icon: '[OK]' })
    },
    onError: (error) => {
      toast.error('계좌 동기화 실패', { icon: '[FAIL]' })
      if (process.env.NODE_ENV !== 'production') console.error('Sync error:', error)
    },
  })

  const handleSync = () => {
    syncMutation.mutate({ account_number: accountNumber })
  }

  // 오픈 포지션: 통합 데이터(KIS 우선) — 실제 보유 현황 표시
  const openPositions = unifiedSummary.positions.map((p) => ({
    id: '',
    account_number: accountNumber,
    symbol: p.symbol,
    name: p.symbolName || p.symbol,
    quantity: p.quantity,
    average_price: p.avgPrice,
    current_price: p.currentPrice,
    unrealized_pnl: p.profitLoss,
    unrealized_pnl_pct: p.profitLossPercent,
    realized_pnl: p.realizedPL ?? 0,
    total_pnl: p.profitLoss,
    total_pnl_pct: p.profitLossPercent,
    market_value: p.currentPrice * p.quantity,
    cost_basis: p.avgPrice * p.quantity,
    status: 'OPEN' as const,
    strategy_name: '',
    created_at: '',
    updated_at: '',
  })) as AccountPosition[]
  // 청산 포지션: DB에서만 가져옴 (KIS에는 청산 기록이 없음)
  const allPositions = (positions || []) as AccountPosition[]
  const closedPositions = allPositions.filter((p) => p.status === 'CLOSED')

  // No account number configured
  if (!accountNumber) {
    return (
      <div className="flex items-center justify-center min-h-[40vh]" data-testid="account-page">
        <Card className="max-w-md w-full">
          <CardContent className="p-6 text-center space-y-4">
            <Wallet className="h-12 w-12 mx-auto text-muted-foreground opacity-40" />
            <h2 className="text-lg font-semibold">계좌번호가 설정되지 않았습니다</h2>
            <p className="text-sm text-muted-foreground">
              설정 &gt; KIS 탭에서 계좌번호를 등록하면 잔고 및 포지션 조회가 가능합니다.
            </p>
            <Link href="/settings">
              <Button variant="outline" size="sm">설정으로 이동</Button>
            </Link>
          </CardContent>
        </Card>
      </div>
    )
  }

  return (
    <div className="space-y-4 sm:space-y-6" data-testid="account-page">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2" data-testid="account-header">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight flex items-center gap-2">
            <Briefcase className="h-5 w-5 sm:h-6 sm:w-6" />
            계좌 & 포트폴리오
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">
            계좌: {accountNumber}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <InlineExportButton
            label="포지션 내보내기"
            onExport={(format) => exportPositionsMutation.mutateAsync({ format })}
          />
          <Button
            onClick={handleSync}
            disabled={syncMutation.isPending}
            variant="outline"
            data-testid="sync-button"
            aria-label="계좌 동기화"
          >
          {syncMutation.isPending ? (
            <>
              <RefreshCw className="mr-2 h-4 w-4 animate-spin" />
              동기화 중...
            </>
          ) : (
            <>
              <RefreshCw className="mr-2 h-4 w-4" />
              계좌 동기화
            </>
          )}
          </Button>
        </div>
      </div>

      {/* Balance Overview Cards */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4" data-testid="balance-cards">
        <Card data-testid="balance-card-total">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">총 잔액</CardTitle>
            <Wallet className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
              <>
                <div className="text-2xl font-bold">
                  W{accountSummary.totalEvaluation.toLocaleString('ko-KR')}
                </div>
                <p className="text-xs text-muted-foreground mt-1">
                  가용: W{accountSummary.availableCash.toLocaleString('ko-KR')}
                </p>
              </>
          </CardContent>
        </Card>

        <Card data-testid="balance-card-investment">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">투자 가치</CardTitle>
            <Coins className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
              <>
                <div className="text-2xl font-bold">
                  W{accountSummary.securitiesValue.toLocaleString('ko-KR')}
                </div>
                <p className="text-xs text-muted-foreground mt-1">
                  현금: W{accountSummary.cashBalance.toLocaleString('ko-KR')}
                </p>
              </>
          </CardContent>
        </Card>

        <Card data-testid="balance-card-pnl">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">총 손익</CardTitle>
            <Activity className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
              <>
                <div className={cn(
                  "text-2xl font-bold flex items-center gap-1",
                  pnlColor(unifiedSummary.totalPL)
                )}>
                  {unifiedSummary.totalPL >= 0 ? (
                    <ArrowUpRight className="h-5 w-5" />
                  ) : (
                    <ArrowDownRight className="h-5 w-5" />
                  )}
                  W{Math.abs(unifiedSummary.totalPL).toLocaleString('ko-KR')}
                </div>
                <p className={cn(
                  "text-xs font-medium mt-1",
                  pnlColor(unifiedSummary.totalPLPercent)
                )}>
                  {(unifiedSummary.totalPLPercent ?? 0) >= 0 ? '+' : ''}
                  {Number(unifiedSummary.totalPLPercent ?? 0).toFixed(2)}%
                </p>
              </>
          </CardContent>
        </Card>

        <Card data-testid="balance-card-positions">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">보유 포지션</CardTitle>
            <Briefcase className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
              <>
                <div className="text-2xl font-bold">{unifiedSummary.positions.length}</div>
                <p className="text-xs text-muted-foreground mt-1">
                  오늘 {closedPositions.length}건 청산
                </p>
              </>
          </CardContent>
        </Card>
      </div>

      {/* Positions Table */}
      <Tabs defaultValue="positions" className="w-full" data-testid="account-tabs">
        <TabsList className="grid w-full max-w-md grid-cols-2">
          <TabsTrigger value="positions" className="flex items-center gap-2">
            <Briefcase className="h-4 w-4" />
            포지션
          </TabsTrigger>
          <TabsTrigger value="heatmap" className="flex items-center gap-2">
            <PieChart className="h-4 w-4" />
            히트맵
          </TabsTrigger>
        </TabsList>

        {/* Positions Tab */}
        <TabsContent value="positions" className="mt-6">
          <Card>
            <CardHeader>
              <CardTitle>포지션</CardTitle>
              <CardDescription>
                현재 보유 현황 및 거래 내역
              </CardDescription>
            </CardHeader>
            <CardContent>
          <Tabs defaultValue="open" className="w-full">
            <TabsList className="grid w-full max-w-md grid-cols-2">
              <TabsTrigger value="open" data-testid="account-positions-open-tab">
                보유 포지션 ({openPositions.length})
              </TabsTrigger>
              <TabsTrigger value="closed" data-testid="account-positions-closed-tab">
                청산 ({closedPositions.length})
              </TabsTrigger>
            </TabsList>

            <TabsContent value="open" className="mt-6">
              {positionsLoading ? (
                <div className="space-y-3">
                  {[1, 2, 3].map((i) => (
                    <div key={i} className="h-20 bg-muted animate-pulse rounded" />
                  ))}
                </div>
              ) : positionsError ? (
                <div className="flex items-center gap-2 p-4 bg-destructive/10 text-destructive rounded-lg">
                  <AlertCircle className="h-5 w-5" />
                  <p>포지션을 불러오지 못했습니다</p>
                </div>
              ) : openPositions.length === 0 ? (
                <div className="text-center py-12 text-muted-foreground">
                  <Briefcase className="h-12 w-12 mx-auto mb-4 opacity-50" />
                  <p className="mb-3">보유 포지션이 없습니다</p>
                  <Link href="/terminal">
                    <Button variant="outline" size="sm">거래 바로가기</Button>
                  </Link>
                </div>
              ) : (
                <div className="space-y-4">
                  {openPositions.map((position) => (
                    <div
                      key={position.id}
                      className="flex items-center justify-between p-4 border rounded-lg hover:bg-accent/50 transition-colors"
                    >
                      <div className="flex-1">
                        <div className="flex items-center gap-2">
                          <Link href={`/terminal?symbol=${position.symbol}`} className="font-semibold text-lg hover:underline">
                            {formatStockLabel(position.name, position.symbol)}
                          </Link>
                          <Badge variant="outline" className="text-xs">
                            {position.side || (position.quantity >= 0 ? '롱' : '숏')}
                          </Badge>
                          <Link href={`/terminal?symbol=${position.symbol}`} title="터미널에서 보기">
                            <ExternalLink className="h-3.5 w-3.5 text-muted-foreground hover:text-primary" />
                          </Link>
                        </div>
                        <p className="text-sm text-muted-foreground">
                          {position.quantity}주 @ W{Number(position.average_price ?? 0).toLocaleString('ko-KR')}
                        </p>
                      </div>
                      <div className="text-right">
                        <p className="font-semibold">
                          W{(Number(position.quantity) * Number(position.current_price ?? position.average_price ?? 0)).toLocaleString('ko-KR')}
                        </p>
                        <p className={cn(
                          "text-sm font-medium flex items-center justify-end gap-1",
                          pnlColor(Number(position.unrealized_pnl ?? 0))
                        )}>
                          {Number(position.unrealized_pnl ?? 0) >= 0 ? (
                            <TrendingUp className="h-3 w-3" />
                          ) : (
                            <TrendingDown className="h-3 w-3" />
                          )}
                          W{Math.abs(Number(position.unrealized_pnl ?? 0)).toLocaleString('ko-KR')} ({Number(position.unrealized_pnl_pct ?? 0).toFixed(2)}%)
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </TabsContent>

            <TabsContent value="closed" className="mt-6">
              {positionsLoading ? (
                <div className="space-y-4">
                  {[1, 2, 3].map((i) => (
                    <div key={i} className="animate-pulse flex items-center justify-between p-4 border rounded-lg">
                      <div className="flex-1 space-y-2">
                        <div className="h-5 w-20 bg-muted rounded" />
                        <div className="h-4 w-32 bg-muted rounded" />
                      </div>
                      <div className="text-right space-y-2">
                        <div className="h-5 w-24 bg-muted rounded ml-auto" />
                        <div className="h-4 w-16 bg-muted rounded ml-auto" />
                      </div>
                    </div>
                  ))}
                </div>
              ) : positionsError ? (
                <div className="flex items-center gap-2 p-4 bg-destructive/10 text-destructive rounded-lg">
                  <AlertCircle className="h-5 w-5" />
                  <p>청산 내역을 불러오지 못했습니다</p>
                </div>
              ) : closedPositions.length === 0 ? (
                <div className="text-center py-12 text-muted-foreground">
                  <Activity className="h-12 w-12 mx-auto mb-4 opacity-50" />
                  <p className="mb-3">오늘 청산된 포지션이 없습니다</p>
                  <Link href="/journal">
                    <Button variant="outline" size="sm">투자 일지 보기</Button>
                  </Link>
                </div>
              ) : (
                <div className="space-y-4">
                  {closedPositions.map((position) => (
                    <div
                      key={position.id}
                      className="flex items-center justify-between p-4 border rounded-lg opacity-70"
                    >
                      <div className="flex-1">
                        <div className="flex items-center gap-2">
                          <p className="font-semibold">{formatStockLabel(position.name, position.symbol)}</p>
                          <Badge variant="secondary" className="text-xs">
                            {position.side || (position.quantity >= 0 ? '롱' : '숏')}
                          </Badge>
                        </div>
                        <p className="text-sm text-muted-foreground">
                          {position.quantity}주 @ W{Number(position.average_price ?? 0).toLocaleString('ko-KR')}
                        </p>
                      </div>
                      <div className="text-right">
                        <p className={cn(
                          "font-semibold",
                          pnlColor(Number(position.realized_pnl ?? 0))
                        )}>
                          {Number(position.realized_pnl ?? 0) >= 0 ? '+' : ''}W{Math.abs(Number(position.realized_pnl ?? 0)).toLocaleString('ko-KR')}
                        </p>
                        <p className="text-sm text-muted-foreground">
                          청산가 W{Number(position.close_price ?? position.current_price ?? 0).toLocaleString('ko-KR')}
                        </p>
                        {/* #11: Holding period */}
                        {position.created_at && position.updated_at && (() => {
                          const days = Math.max(1, Math.round((new Date(position.updated_at).getTime() - new Date(position.created_at).getTime()) / 86_400_000));
                          return (
                            <p className="text-xs text-muted-foreground flex items-center gap-1 justify-end mt-0.5">
                              <Clock className="h-3 w-3" />
                              보유 {days}일
                            </p>
                          );
                        })()}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </TabsContent>
          </Tabs>
        </CardContent>
      </Card>
    </TabsContent>

    {/* Heatmap Tab */}
    <TabsContent value="heatmap" className="mt-6">
      <PortfolioHeatmap />
    </TabsContent>
  </Tabs>
    </div>
  )
}
