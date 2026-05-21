'use client'

import { useState, useCallback, useMemo } from 'react'
import { useI18n } from '@/lib/i18n'
import { useStockNames, useRebalance, useUnifiedPositions } from '@/lib/hooks/use-queries'
import { formatStockLabel } from '@/lib/utils'
import type { RebalanceRequest, RebalanceResponse } from '@/types/api-types'
import { Scale, Plus, Trash2, Play, Eye, Loader2, AlertTriangle, CheckCircle2, Download } from 'lucide-react'
import { useUserSettingsStore } from '@/stores/user-settings-store'
import toast from 'react-hot-toast'

interface AllocationRow {
  symbol: string
  target_weight: number
}

export default function RebalancePage() {
  const { t } = useI18n()
  const storedAccountNumber = useUserSettingsStore((s) => s.accountNumber)

  // State
  const [allocations, setAllocations] = useState<AllocationRow[]>([
    { symbol: '', target_weight: 0 },
  ])
  const [accountNumber, setAccountNumber] = useState(storedAccountNumber)
  const [preview, setPreview] = useState<RebalanceResponse | null>(null)
  const [executed, setExecuted] = useState(false)

  const rebalanceMutation = useRebalance()

  // #6: Load current portfolio for auto-populate
  const { summary: currentPortfolio } = useUnifiedPositions()
  const handleLoadFromPortfolio = useCallback(() => {
    const posArr = currentPortfolio?.positions ?? []
    if (posArr.length === 0) { toast.error('보유 포지션이 없습니다'); return }
    const totalVal = posArr.reduce((s, p) => s + p.currentPrice * p.quantity, 0)
    if (totalVal <= 0) { toast.error('포트폴리오 가치를 계산할 수 없습니다'); return }
    const rows: AllocationRow[] = posArr.map(p => ({
      symbol: p.symbol,
      target_weight: Math.round(p.currentPrice * p.quantity / totalVal * 100),
    }))
    // Adjust rounding to sum to 100
    const diff = 100 - rows.reduce((s, r) => s + r.target_weight, 0)
    if (diff !== 0 && rows.length > 0) rows[0].target_weight += diff
    setAllocations(rows)
    toast.success(`${rows.length}개 종목 불러옴`)
  }, [currentPortfolio])

  // #2: Confirmation state for execute
  const [confirmExecute, setConfirmExecute] = useState(false)

  // Total weight
  const totalWeight = allocations.reduce((sum, a) => sum + (a.target_weight || 0), 0)
  const isValid = totalWeight === 100 && allocations.every(a => a.symbol.trim() !== '' && a.target_weight > 0) && accountNumber.trim() !== ''

  const rebalanceSymbols = useMemo(() => {
    const syms = new Set<string>()
    preview?.orders_to_execute?.forEach((o) => o.symbol && syms.add(o.symbol))
    return Array.from(syms)
  }, [preview])
  const { data: rebalanceStockNames } = useStockNames(rebalanceSymbols)

  // Handlers
  const addRow = useCallback(() => {
    setAllocations(prev => [...prev, { symbol: '', target_weight: 0 }])
  }, [])

  const removeRow = useCallback((index: number) => {
    setAllocations(prev => prev.filter((_, i) => i !== index))
  }, [])

  const updateRow = useCallback((index: number, field: keyof AllocationRow, value: string | number) => {
    setAllocations(prev => prev.map((row, i) =>
      i === index ? { ...row, [field]: value } : row
    ))
  }, [])

  const handlePreview = useCallback(async () => {
    if (!isValid) return
    setPreview(null)
    setExecuted(false)
    const request: RebalanceRequest = {
      target_allocations: allocations.map(a => ({
        symbol: a.symbol.trim(),
        target_weight: a.target_weight,
      })),
      account_number: accountNumber.trim(),
    }
    rebalanceMutation.mutate(request, {
      onSuccess: (result) => setPreview(result),
      onError: (err) => toast.error(err.message || '미리보기 실패'),
    })
  }, [allocations, accountNumber, isValid, rebalanceMutation])

  const handleExecute = useCallback(async () => {
    if (!preview) return
    const request: RebalanceRequest = {
      target_allocations: allocations.map(a => ({
        symbol: a.symbol.trim(),
        target_weight: a.target_weight,
      })),
      account_number: accountNumber.trim(),
    }
    rebalanceMutation.mutate(request, {
      onSuccess: () => {
        setExecuted(true)
        setConfirmExecute(false)
        toast.success('리밸런싱 주문이 실행되었습니다')
      },
      onError: (err) => {
        setConfirmExecute(false)
        toast.error(err.message || '주문 실행 실패')
      },
    })
  }, [preview, allocations, accountNumber, rebalanceMutation])

  return (
    <div className="space-y-4 sm:space-y-6" data-testid="rebalance-page">
      {/* Header */}
      <div className="flex items-center gap-2">
        <Scale className="h-5 w-5 sm:h-6 sm:w-6 text-primary" />
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight">{t('pages.rebalance' as any) || '포트폴리오 리밸런싱'}</h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">
            목표 비중을 설정하고 리밸런싱 주문을 미리 확인하세요
          </p>
        </div>
      </div>

      {/* Account Number */}
      <div className="rounded-lg border bg-card p-4">
        <label className="block text-sm font-medium mb-2">계좌 번호</label>
        <input
          type="text"
          value={accountNumber}
          onChange={e => setAccountNumber(e.target.value)}
          placeholder="00000000-00"
          className="w-full max-w-xs rounded-md border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
        />
      </div>

      {/* Target Allocations */}
      <div className="rounded-lg border bg-card p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">목표 비중 설정</h2>
          <div className="flex items-center gap-2">
            <button
              onClick={handleLoadFromPortfolio}
              className="flex items-center gap-1 text-sm text-muted-foreground hover:text-primary hover:underline"
            >
              <Download className="h-4 w-4" />
              현재 보유 불러오기
            </button>
            <button
              onClick={addRow}
              className="flex items-center gap-1 text-sm text-primary hover:underline"
            >
              <Plus className="h-4 w-4" />
              종목 추가
            </button>
          </div>
        </div>

        <div className="space-y-2">
          {allocations.map((row, i) => (
            <div key={i} className="flex items-center gap-2">
              <input
                type="text"
                value={row.symbol}
                onChange={e => updateRow(i, 'symbol', e.target.value)}
                placeholder="종목코드 (예: 005930)"
                className="flex-1 rounded-md border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              />
              <div className="relative w-24">
                <input
                  type="number"
                  value={row.target_weight || ''}
                  onChange={e => updateRow(i, 'target_weight', Number(e.target.value))}
                  placeholder="비중"
                  min={0}
                  max={100}
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm text-right focus:outline-none focus:ring-2 focus:ring-primary"
                />
                <span className="absolute right-3 top-1/2 -translate-y-1/2 text-xs text-muted-foreground">%</span>
              </div>
              {allocations.length > 1 && (
                <button
                  onClick={() => removeRow(i)}
                  className="p-2 text-destructive hover:bg-destructive/10 rounded"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              )}
            </div>
          ))}
        </div>

        {/* Total weight indicator */}
        <div className="flex items-center justify-between pt-2 border-t">
          <span className="text-sm font-medium">총 비중</span>
          <span className={`text-sm font-bold ${totalWeight === 100 ? 'text-green-600 dark:text-green-400' : 'text-destructive'}`}>
            {totalWeight}%
            {totalWeight !== 100 && (
              <span className="ml-2 text-xs font-normal">
                ({totalWeight < 100 ? `${100 - totalWeight}% 부족` : `${totalWeight - 100}% 초과`})
              </span>
            )}
          </span>
        </div>

        {/* Preview button */}
        <button
          onClick={handlePreview}
          disabled={!isValid || rebalanceMutation.isPending}
          className="flex items-center gap-2 bg-primary text-primary-foreground px-4 py-2 rounded-md text-sm font-medium disabled:opacity-50 disabled:cursor-not-allowed hover:bg-primary/90 transition-colors"
        >
          {rebalanceMutation.isPending && !preview ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <Eye className="h-4 w-4" />
          )}
          {rebalanceMutation.isPending && !preview ? '계산 중…' : '리밸런싱 미리보기'}
        </button>
      </div>

      {/* Preview Results */}
      {preview && (
        <div className="rounded-lg border bg-card p-4 space-y-4">
          <h2 className="text-lg font-semibold flex items-center gap-2">
            <Eye className="h-5 w-5" />
            리밸런싱 미리보기
          </h2>

          {preview.orders_to_execute.length === 0 ? (
            <div className="text-center py-8 text-muted-foreground">
              <CheckCircle2 className="h-12 w-12 mx-auto mb-2 text-green-500" />
              <p>포트폴리오가 이미 목표 비중에 맞습니다</p>
            </div>
          ) : (
            <>
              {/* Orders table */}
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-muted-foreground">
                      <th className="py-2 px-2">종목</th>
                      <th className="py-2 px-2">매매</th>
                      <th className="py-2 px-2 text-right">수량</th>
                      <th className="py-2 px-2 text-right">현재 비중</th>
                      <th className="py-2 px-2 text-right">목표 비중</th>
                      <th className="py-2 px-2 text-right">차이</th>
                    </tr>
                  </thead>
                  <tbody>
                    {preview.orders_to_execute.map((order, i) => (
                      <tr key={i} className="border-b last:border-0">
                        <td className="py-2 px-2">
                          <div className="font-mono font-medium">{formatStockLabel(rebalanceStockNames?.[order.symbol], order.symbol)}</div>
                        </td>
                        <td className="py-2 px-2">
                          <span className={`px-2 py-0.5 rounded text-xs font-bold ${
                            order.action === 'BUY'
                              ? 'bg-green-100 text-green-700 dark:bg-green-900 dark:text-green-300'
                              : 'bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300'
                          }`}>
                            {order.action === 'BUY' ? '매수' : '매도'}
                          </span>
                        </td>
                        <td className="py-2 px-2 text-right font-mono">{order.quantity.toLocaleString()}</td>
                        <td className="py-2 px-2 text-right">{Number(order.current_weight).toFixed(1)}%</td>
                        <td className="py-2 px-2 text-right">{Number(order.target_weight).toFixed(1)}%</td>
                        <td className={`py-2 px-2 text-right font-medium ${
                          order.target_weight - order.current_weight > 0 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
                        }`}>
                          {(order.target_weight - order.current_weight) > 0 ? '+' : ''}
                          {Number(order.target_weight - order.current_weight).toFixed(1)}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Cost summary */}
              <div className="flex items-center gap-6 pt-2 border-t text-sm">
                <div>
                  <span className="text-muted-foreground">예상 거래 금액: </span>
                  <span className="font-semibold">W{Math.round(preview.total_estimated_cost).toLocaleString()}</span>
                </div>
                <div>
                  <span className="text-muted-foreground">예상 수수료: </span>
                  <span className="font-semibold">W{Math.round(preview.total_estimated_fees).toLocaleString()}</span>
                </div>
              </div>

              {/* Warning */}
              <div className="flex items-center gap-2 p-3 rounded bg-yellow-50 dark:bg-yellow-900/20 text-yellow-800 dark:text-yellow-200 text-sm">
                <AlertTriangle className="h-4 w-4 flex-shrink-0" />
                <span>실행 시 위 주문이 순차적으로 실행됩니다. 시장 상황에 따라 체결 가격이 다를 수 있습니다.</span>
              </div>

              {/* Execute button with confirmation */}
              {!executed ? (
                !confirmExecute ? (
                  <button
                    onClick={() => setConfirmExecute(true)}
                    disabled={rebalanceMutation.isPending}
                    className="flex items-center gap-2 bg-green-600 text-white px-4 py-2 rounded-md text-sm font-medium disabled:opacity-50 disabled:cursor-not-allowed hover:bg-green-700 transition-colors"
                  >
                    <Play className="h-4 w-4" />
                    리밸런싱 실행
                  </button>
                ) : (
                  <div className="flex items-center gap-3 p-3 rounded bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800">
                    <span className="text-sm font-medium text-red-700 dark:text-red-300">실제 매매 주문이 실행됩니다. 계속하시겠습니까?</span>
                    <button
                      onClick={handleExecute}
                      disabled={rebalanceMutation.isPending}
                      className="flex items-center gap-1 bg-red-600 text-white px-3 py-1.5 rounded text-sm font-bold hover:bg-red-700 disabled:opacity-50"
                    >
                      {rebalanceMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
                      확인 실행
                    </button>
                    <button
                      onClick={() => setConfirmExecute(false)}
                      className="text-sm text-muted-foreground hover:underline"
                    >
                      취소
                    </button>
                  </div>
                )
              ) : (
                <div className="flex items-center gap-2 p-3 rounded bg-green-50 dark:bg-green-900/20 text-green-700 dark:text-green-300 text-sm">
                  <CheckCircle2 className="h-5 w-5" />
                  <span className="font-medium">리밸런싱 주문이 성공적으로 실행되었습니다</span>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}
