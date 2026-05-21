'use client'

import { useState, useMemo } from 'react'
import type { PriceAlert, AlertCondition, CreateAlertRequest } from '@/types/api-types'
import {
  useAlertSummary,
  useAlerts,
  useCreateAlert,
  useUpdateAlert,
  useDeleteAlert,
  useStockNames,
} from '@/lib/hooks/use-queries'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeletons'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { StockSymbolCombobox } from '@/components/trading/StockSymbolCombobox'
import {
  Bell,
  BellOff,
  Plus,
  Trash2,
  TrendingUp,
  TrendingDown,
  ArrowUp,
  ArrowDown,
  Percent,
  Loader2,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  RefreshCw,
} from 'lucide-react'
import { cn, isValidStockCode, formatStockLabel } from '@/lib/utils'
import { toast } from 'react-hot-toast'
import { format } from 'date-fns'
import { ErrorBoundary } from '@/components/errors/ErrorBoundary'

// ============================================
// Constants
// ============================================

const CONDITIONS: { value: AlertCondition; label: string; icon: React.ReactNode; description: string }[] = [
  { value: 'ABOVE', label: '가격 상회', icon: <ArrowUp className="h-4 w-4" />, description: '가격이 목표 이상으로 상승 시 트리거' },
  { value: 'BELOW', label: '가격 하회', icon: <ArrowDown className="h-4 w-4" />, description: '가격이 목표 이하로 하락 시 트리거' },
  { value: 'PERCENT_UP', label: '% 상승', icon: <TrendingUp className="h-4 w-4" />, description: '비율 상승 시 트리거' },
  { value: 'PERCENT_DOWN', label: '% 하락', icon: <TrendingDown className="h-4 w-4" />, description: '비율 하락 시 트리거' },
]

const CONDITION_COLORS: Record<AlertCondition, string> = {
  ABOVE: 'bg-green-500/10 text-green-500 border-green-500/20',
  BELOW: 'bg-red-500/10 text-red-500 border-red-500/20',
  PERCENT_UP: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20',
  PERCENT_DOWN: 'bg-orange-500/10 text-orange-500 border-orange-500/20',
}

// ============================================
// Alert Card Component
// ============================================

function AlertCard({
  alert,
  onToggle,
  onDelete,
  isDeleting,
  isToggling,
  stockNames,
}: {
  alert: PriceAlert
  onToggle: (id: number, active: boolean) => void
  onDelete: (id: number) => void
  isDeleting: boolean
  isToggling?: boolean
  stockNames?: Record<string, string>
}) {
  const conditionInfo = CONDITIONS.find(c => c.value === alert.condition)

  return (
    <Card className={cn(
      'transition-all duration-200 hover:shadow-md',
      !alert.is_active && 'opacity-60',
      alert.is_triggered && 'border-yellow-500/40 bg-yellow-500/5',
    )}>
      <CardContent className="p-4">
        <div className="flex items-start justify-between gap-3">
          {/* Left: Symbol + Condition */}
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-1">
              <span className="text-lg font-bold font-mono">{formatStockLabel(stockNames?.[alert.symbol], alert.symbol)}</span>
              <Badge
                variant="outline"
                className={cn('text-xs', CONDITION_COLORS[alert.condition])}
              >
                {conditionInfo?.icon}
                <span className="ml-1">{conditionInfo?.label}</span>
              </Badge>
              {alert.is_triggered && (
                <Badge variant="secondary" className="text-xs bg-yellow-500/15 text-yellow-600 dark:text-yellow-400 border-yellow-500/30">
                  <CheckCircle2 className="h-3 w-3 mr-1" />
                  트리거됨
                </Badge>
              )}
              {!alert.is_active && !alert.is_triggered && (
                <Badge variant="secondary" className="text-xs">
                  <BellOff className="h-3 w-3 mr-1" />
                  비활성
                </Badge>
              )}
            </div>

            {/* Target price */}
            <div className="flex items-baseline gap-1.5 mb-1">
              <span className="text-sm text-muted-foreground">목표가:</span>
              <span className="text-base font-semibold">
                {alert.condition === 'PERCENT_UP' || alert.condition === 'PERCENT_DOWN'
                  ? `${alert.target_price}%`
                  : `₩${alert.target_price.toLocaleString()}`
                }
              </span>
              {alert.triggered_price && (
                <>
                  <span className="text-sm text-muted-foreground ml-2">체결가:</span>
                  <span className="text-sm font-medium text-yellow-600 dark:text-yellow-400">
                    W{alert.triggered_price.toLocaleString()}
                  </span>
                </>
              )}
            </div>

            {/* Note */}
            {alert.note && (
              <p className="text-xs text-muted-foreground mt-1 truncate">{alert.note}</p>
            )}

            {/* Timestamps */}
            <div className="flex items-center gap-3 mt-2 text-xs text-muted-foreground">
              <span>생성일 {format(new Date(alert.created_at), 'yyyy-MM-dd HH:mm')}</span>
              {alert.triggered_at && (
                <span className="text-yellow-600 dark:text-yellow-400">
                  트리거 {format(new Date(alert.triggered_at), 'yyyy-MM-dd HH:mm')}
                </span>
              )}
            </div>
          </div>

          {/* Right: Actions */}
          <div className="flex items-center gap-1.5 shrink-0">
            <Button
              variant="ghost"
              size="icon"
              className="h-8 w-8"
              onClick={() => onToggle(alert.id, !alert.is_active)}
              disabled={isToggling}
              title={alert.is_active ? '비활성화' : '활성화'}
              aria-label={alert.is_active ? `${formatStockLabel(stockNames?.[alert.symbol], alert.symbol)} 알림 비활성화` : `${formatStockLabel(stockNames?.[alert.symbol], alert.symbol)} 알림 활성화`}
            >
              {isToggling ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : alert.is_active ? (
                <Bell className="h-4 w-4 text-primary" />
              ) : (
                <BellOff className="h-4 w-4 text-muted-foreground" />
              )}
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="h-8 w-8 text-destructive hover:text-destructive"
              onClick={() => onDelete(alert.id)}
              disabled={isDeleting}
              aria-label="알림 삭제"
            >
              {isDeleting ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Trash2 className="h-4 w-4" />
              )}
            </Button>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}

// ============================================
// Create Alert Form Component
// ============================================

function CreateAlertForm({ onClose }: { onClose: () => void }) {
  const [symbol, setSymbol] = useState('')
  const [condition, setCondition] = useState<AlertCondition>('ABOVE')
  const [targetPrice, setTargetPrice] = useState('')
  const [note, setNote] = useState('')

  const createMutation = useCreateAlert({
    onSuccess: () => {
      toast.success('알림이 생성되었습니다')
      onClose()
    },
    onError: (err: Error) => {
      toast.error(err.message || '알림 생성 실패')
    },
  })

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    const trimmedSymbol = symbol.trim().toUpperCase()
    if (!trimmedSymbol) {
      toast.error('종목 코드를 입력해주세요')
      return
    }
    if (!isValidStockCode(trimmedSymbol)) {
      toast.error('종목 코드 형식이 올바르지 않습니다 (6자리 숫자, 예: 005930)')
      return
    }
    if (!targetPrice || parseFloat(targetPrice) <= 0) {
      toast.error('유효한 목표가를 입력해주세요')
      return
    }
    createMutation.mutate({
      symbol: trimmedSymbol,
      condition,
      target_price: parseFloat(targetPrice),
      note: note.trim() || undefined,
    })
  }

  return (
    <Card className="border-primary/20 bg-primary/5">
      <CardHeader className="pb-3">
        <CardTitle className="text-base flex items-center gap-2">
          <Plus className="h-4 w-4" />
          새 가격 알림
        </CardTitle>
        <CardDescription>
          종목이 목표 가격에 도달하면 알림을 받는 조건을 설정하세요
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} className="space-y-4">
          {/* Symbol + Price row */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-sm font-medium mb-1.5 block">종목</label>
              <StockSymbolCombobox
                data-testid="alerts-symbol-input"
                value={symbol}
                onChange={setSymbol}
                placeholder="예: 005930"
                className="font-mono"
              />
              {symbol.trim().length > 0 && !isValidStockCode(symbol.trim().toUpperCase()) && (
                <p data-testid="alerts-symbol-hint" className="text-xs text-destructive mt-1">종목 코드는 6자리 숫자여야 합니다 (예: 005930)</p>
              )}
            </div>
            <div>
              <label className="text-sm font-medium mb-1.5 block">목표 가격</label>
              <Input
                data-testid="alerts-price-input"
                type="number"
                step="any"
                min="0"
                placeholder={condition.includes('PERCENT') ? '예: 5.0' : '예: 75000'}
                value={targetPrice}
                onChange={(e) => setTargetPrice(e.target.value)}
              />
              {targetPrice && parseFloat(targetPrice) <= 0 && (
                <p data-testid="alerts-price-hint" className="text-xs text-destructive mt-1">목표 가격은 0보다 커야 합니다</p>
              )}
            </div>
          </div>

          {/* Condition selector */}
          <div>
            <label className="text-sm font-medium mb-1.5 block">조건</label>
            <div className="grid grid-cols-2 gap-2">
              {CONDITIONS.map((c) => (
                <button
                  key={c.value}
                  type="button"
                  onClick={() => setCondition(c.value)}
                  className={cn(
                    'flex items-center gap-2 p-2.5 rounded-lg border text-left text-sm transition-all',
                    condition === c.value
                      ? 'border-primary bg-primary/10 ring-1 ring-primary/30'
                      : 'border-border hover:border-primary/40 hover:bg-muted/50'
                  )}
                >
                  {c.icon}
                  <div>
                    <div className="font-medium">{c.label}</div>
                    <div className="text-xs text-muted-foreground">{c.description}</div>
                  </div>
                </button>
              ))}
            </div>
          </div>

          {/* Note */}
          <div>
            <label className="text-sm font-medium mb-1.5 block">메모 (선택사항)</label>
            <Input
              placeholder="메모 또는 설명..."
              value={note}
              onChange={(e) => setNote(e.target.value)}
              maxLength={200}
            />
          </div>

          {/* Actions */}
          <div className="flex justify-end gap-2 pt-1">
            <Button type="button" variant="ghost" onClick={onClose}>
              취소
            </Button>
            <Button type="submit" disabled={createMutation.isPending}>
              {createMutation.isPending && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
              알림 생성
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  )
}

// ============================================
// Main Alerts Page
// ============================================

export default function AlertsPage() {
  return (
    <ErrorBoundary name="AlertsPage">
      <AlertsContent />
    </ErrorBoundary>
  )
}

function AlertsContent() {
  const [showCreate, setShowCreate] = useState(false)
  const [activeTab, setActiveTab] = useState('active')
  const [deletingId, setDeletingId] = useState<number | null>(null)

  // -- Queries (shared hooks -- consistent cache keys across pages) --
  const { data: summaryData, isLoading: summaryLoading, isError: summaryError } = useAlertSummary()

  const { data: alertsData, isLoading, isError, refetch } = useAlerts(
    activeTab as 'active' | 'triggered' | 'inactive' | 'all',
  )

  // -- Mutations (shared hooks -- invalidation covers /alerts + /notifications) --
  const updateMutation = useUpdateAlert({
    onSuccess: () => {
      toast.success('알림이 수정되었습니다')
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const deleteMutation = useDeleteAlert({
    onSuccess: () => {
      toast.success('알림이 삭제되었습니다')
      setDeletingId(null)
    },
    onError: (err: Error) => {
      toast.error(err.message)
      setDeletingId(null)
    },
  })

  const handleToggle = (id: number, active: boolean) => {
    updateMutation.mutate({ id, data: { is_active: active } })
  }

  const handleDelete = (id: number) => {
    setDeletingId(id)
    deleteMutation.mutate(id)
  }

  const alerts = alertsData?.alerts ?? []
  const summary = summaryData ?? { total: 0, active: 0, triggered: 0, inactive: 0 }

  const alertSymbols = useMemo(() => {
    const syms = new Set<string>()
    alerts.forEach((a) => a.symbol && syms.add(a.symbol))
    return Array.from(syms)
  }, [alerts])
  const { data: alertStockNames } = useStockNames(alertSymbols)

  return (
    <div className="space-y-4 sm:space-y-6" data-testid="alerts-page">
      {/* -- Header -- */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2" data-testid="alerts-header">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight flex items-center gap-2">
            <Bell className="h-5 w-5 sm:h-6 sm:w-6 text-primary" />
            가격 알림
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">
            종목이 목표 조건에 도달하면 알림을 받으세요
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="icon" onClick={() => refetch()} data-testid="alerts-refresh" aria-label="알림 새로고침">
            <RefreshCw className="h-4 w-4" />
          </Button>
          <Button onClick={() => setShowCreate(!showCreate)} data-testid="alerts-create-btn">
            <Plus className="h-4 w-4 mr-2" />
            새 알림
          </Button>
        </div>
      </div>

      {/* -- Summary Cards -- */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {summaryLoading ? (
          [...Array(4)].map((_, i) => (
            <Card key={i}><CardContent className="p-4"><Skeleton className="h-10 w-full" /></CardContent></Card>
          ))
        ) : summaryError ? (
          [...Array(4)].map((_, i) => (
            <Card key={i}><CardContent className="p-4 text-center"><div className="text-lg font-bold text-destructive">--</div><div className="text-xs text-destructive/70">로드 실패</div></CardContent></Card>
          ))
        ) : (
        <>
        <Card>
          <CardContent className="p-4 text-center">
            <div className="text-2xl font-bold">{summary.total}</div>
            <div className="text-xs text-muted-foreground">전체</div>
          </CardContent>
        </Card>
        <Card className="border-green-500/20">
          <CardContent className="p-4 text-center">
            <div className="text-2xl font-bold text-green-500">{summary.active}</div>
            <div className="text-xs text-muted-foreground">활성</div>
          </CardContent>
        </Card>
        <Card className="border-yellow-500/20">
          <CardContent className="p-4 text-center">
            <div className="text-2xl font-bold text-yellow-500">{summary.triggered}</div>
            <div className="text-xs text-muted-foreground">트리거됨</div>
          </CardContent>
        </Card>
        <Card className="border-muted">
          <CardContent className="p-4 text-center">
            <div className="text-2xl font-bold text-muted-foreground">{summary.inactive}</div>
            <div className="text-xs text-muted-foreground">비활성</div>
          </CardContent>
        </Card>
        </>
        )}
      </div>

      {/* -- Create Form -- */}
      {showCreate && (
        <CreateAlertForm onClose={() => setShowCreate(false)} />
      )}

      {/* -- Tabs + Alert List -- */}
      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList>
          <TabsTrigger value="active" data-testid="alerts-tab-active">
            활성
            {summary.active > 0 && (
              <Badge variant="secondary" className="ml-1.5 text-xs px-1.5">{summary.active}</Badge>
            )}
          </TabsTrigger>
          <TabsTrigger value="triggered" data-testid="alerts-tab-triggered">
            트리거됨
            {summary.triggered > 0 && (
              <Badge variant="secondary" className="ml-1.5 text-xs px-1.5 bg-yellow-500/15 text-yellow-600 dark:text-yellow-400">{summary.triggered}</Badge>
            )}
          </TabsTrigger>
          <TabsTrigger value="inactive" data-testid="alerts-tab-inactive">비활성</TabsTrigger>
          <TabsTrigger value="all" data-testid="alerts-tab-all">전체</TabsTrigger>
        </TabsList>

        <TabsContent value={activeTab} className="mt-4">
          {isLoading ? (
            <div className="space-y-3">
              {[1, 2, 3].map((i) => (
                <Card key={i} className="animate-pulse">
                  <CardContent className="p-4">
                    <div className="flex items-center gap-3">
                      <div className="h-6 w-20 bg-muted rounded" />
                      <div className="h-5 w-24 bg-muted rounded" />
                    </div>
                    <div className="h-4 w-32 bg-muted rounded mt-2" />
                    <div className="h-3 w-48 bg-muted rounded mt-2" />
                  </CardContent>
                </Card>
              ))}
            </div>
          ) : isError ? (
            <Card>
              <CardContent className="p-8 text-center">
                <XCircle className="h-10 w-10 text-destructive mx-auto mb-3" />
                <p className="text-sm text-muted-foreground">알림을 불러오지 못했습니다</p>
                <Button variant="outline" size="sm" className="mt-3" onClick={() => refetch()}>
                  다시 시도
                </Button>
              </CardContent>
            </Card>
          ) : alerts.length === 0 ? (
            <Card>
              <CardContent className="p-12 text-center">
                <Bell className="h-12 w-12 text-muted-foreground/30 mx-auto mb-4" />
                <h3 className="text-lg font-medium mb-1">
                  {activeTab === 'active' && '활성 알림이 없습니다'}
                  {activeTab === 'triggered' && '트리거된 알림이 없습니다'}
                  {activeTab === 'inactive' && '비활성 알림이 없습니다'}
                  {activeTab === 'all' && '아직 알림이 없습니다'}
                </h3>
                <p className="text-sm text-muted-foreground mb-4">
                  {activeTab === 'active'
                    ? '가격 변동 알림을 받으려면 첫 알림을 만드세요'
                    : '이 필터에 해당하는 알림이 여기에 표시됩니다'}
                </p>
                {activeTab === 'active' && (
                  <Button onClick={() => setShowCreate(true)}>
                    <Plus className="h-4 w-4 mr-2" />
                    알림 생성
                  </Button>
                )}
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-3">
              {alerts.map((alert) => (
                <AlertCard
                  key={alert.id}
                  alert={alert}
                  onToggle={handleToggle}
                  onDelete={handleDelete}
                  isDeleting={deletingId === alert.id}
                  isToggling={updateMutation.isPending}
                  stockNames={alertStockNames}
                />
              ))}
            </div>
          )}
        </TabsContent>
      </Tabs>

      {/* -- Usage Tip -- */}
      <Card className="bg-muted/30 border-dashed">
        <CardContent className="p-4 flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-muted-foreground shrink-0 mt-0.5" />
          <div className="text-xs text-muted-foreground space-y-1">
            <p className="font-medium">가격 알림 작동 방식</p>
            <p>
              &quot;005930 이상 W75,000&quot; 또는 &quot;000660 하락률 5%&quot; 같은 조건을 설정하세요.
              시장 가격이 조건에 맞으면 알림이 트리거됩니다.
              최대 50개의 활성 알림을 설정할 수 있습니다.
            </p>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
