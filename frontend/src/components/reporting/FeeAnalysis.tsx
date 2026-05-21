'use client'

import { useFeeReport, useOrderHistory, useStockNames } from '@/lib/hooks/use-queries'
import type { OrderResponse } from '@/types/api-types'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { DollarSign, TrendingDown, ArrowUpDown, Download, Loader2, AlertCircle } from 'lucide-react'
import { useState, useMemo } from 'react'
import { cn, formatStockLabel } from '@/lib/utils'

/**
 * Fee Analysis Component
 * 
 * Features:
 * - Total fees paid across all orders
 * - Fee breakdown by order type
 * - Top 10 most expensive trades
 * - Monthly fee trends
 * - Export functionality
 * 
 * API Integration:
 * - GET /api/v1/reports/fees (reportingApi.getFeeData) -- server-aggregated monthly fees
 * - GET /api/v1/trading/orders (tradingApi.getOrders) -- per-order detail
 */

/**
 * Get fee for an order -- use backend fee field when available,
 * fall back to estimation for orders without broker-reported fees.
 */
function getOrderFee(order: OrderResponse): number {
  if (order.fee != null && Number(order.fee) > 0) return Number(order.fee);
  const price = Number(order.average_fill_price ?? order.price ?? 0);
  const qty = Number(order.filled_quantity || order.quantity || 0);
  const tradeValue = price * qty;
  const commission = tradeValue * 0.00015;
  const tax = order.side === 'SELL' ? tradeValue * 0.0023 : 0;
  return commission + tax;
}

export function FeeAnalysis() {
  const [sortField, setSortField] = useState<'fee' | 'total_value' | 'created_at'>('fee')
  const [sortOrder, setSortOrder] = useState<'asc' | 'desc'>('desc')

  // Fetch server-aggregated monthly fee data
  const { data: feeData, isLoading: feeLoading } = useFeeReport()

  // Fetch all orders for per-order detail table (non-blocking on error)
  const { data: ordersData, isLoading: ordersLoading, error: ordersError } = useOrderHistory()

  const isLoading = feeLoading && ordersLoading
  const orders = useMemo(() => ordersData || [], [ordersData])
  const orderSymbols = useMemo(() => Array.from(new Set(orders.map(o => o.symbol).filter(Boolean))), [orders])
  const { data: feeStockNames } = useStockNames(orderSymbols)

  // Calculate fee statistics -- prefer server data for monthly aggregates
  const feeStats = useMemo(() => {
    // Server-aggregated monthly fees (commission + tax)
    const serverMonthlyFees: Record<string, number> = {}
    let serverTotalFees = 0
    if (feeData && feeData.length > 0) {
      for (const item of feeData) {
        const monthTotal = (item.commission || 0) + (item.tax || 0)
        serverMonthlyFees[item.month] = monthTotal
        serverTotalFees += monthTotal
      }
    }

    // Per-order stats (for type breakdown and total trades)
    const totalTrades = orders.length
    const orderLevelTotal = orders.reduce((sum: number, order: OrderResponse) => sum + getOrderFee(order), 0)
    const totalFees = serverTotalFees > 0 ? serverTotalFees : orderLevelTotal
    const avgFeePerTrade = totalTrades > 0 ? totalFees / totalTrades : 0

    const feeByType = orders.reduce((acc: Record<string, number>, order: OrderResponse) => {
      const type = order.order_type || 'UNKNOWN'
      acc[type] = (acc[type] || 0) + getOrderFee(order)
      return acc
    }, {})

    // Use server monthly data if available, otherwise client-computed
    const monthlyFees = Object.keys(serverMonthlyFees).length > 0
      ? serverMonthlyFees
      : orders.reduce((acc: Record<string, number>, order: OrderResponse) => {
          const date = new Date(order.created_at)
          const monthKey = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`
          acc[monthKey] = (acc[monthKey] || 0) + getOrderFee(order)
          return acc
        }, {})

    return {
      totalFees,
      totalTrades,
      avgFeePerTrade,
      feeByType,
      monthlyFees,
    }
  }, [orders, feeData])

  // Sort orders for "Top Expensive Trades"
  const sortedOrders = useMemo(() => {
    const getNumericValue = (order: OrderResponse, field: typeof sortField): number => {
      if (field === 'created_at') return new Date(order.created_at).getTime()
      if (field === 'fee') return getOrderFee(order)
      if (field === 'total_value') return Number(order.quantity) * Number(order.price ?? 0)
      return 0
    }

    const sorted = [...orders].sort((a: OrderResponse, b: OrderResponse) => {
      const aNum = getNumericValue(a, sortField)
      const bNum = getNumericValue(b, sortField)
      return sortOrder === 'asc' ? aNum - bNum : bNum - aNum
    })

    return sorted.slice(0, 10)
  }, [orders, sortField, sortOrder])

  const handleSort = (field: typeof sortField) => {
    if (sortField === field) {
      setSortOrder(sortOrder === 'asc' ? 'desc' : 'asc')
    } else {
      setSortField(field)
      setSortOrder('desc')
    }
  }

  const handleExport = () => {
    // Create CSV content
    const headers = ['날짜', '종목', '매매', '수량', '가격', '총 금액', '수수료', '주문유형']
    const rows = orders.map((order: OrderResponse) => [
      new Date(order.created_at).toLocaleDateString(),
      order.symbol,
      order.side,
      order.quantity,
      Number(order.price ?? 0).toFixed(2),
      Number(Number(order.quantity) * Number(order.price ?? 0)).toFixed(2),
      Number(getOrderFee(order)).toFixed(2),
      order.order_type,
    ])

    const csvContent = [
      headers.join(','),
      ...rows.map(row => row.join(',')),
    ].join('\n')

    // Download CSV
    const blob = new Blob([csvContent], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `fee-analysis-${new Date().toISOString().split('T')[0]}.csv`
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
  }

  if (isLoading) {
    return (
      <Card>
        <CardContent className="flex items-center justify-center h-64">
          <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
        </CardContent>
      </Card>
    )
  }

  if (ordersError && !feeData) {
    return (
      <Card>
        <CardContent className="flex items-center justify-center h-64">
          <div className="flex items-center gap-2 text-destructive">
            <AlertCircle className="h-5 w-5" />
            <p>수수료 데이터를 불러오지 못했습니다</p>
          </div>
        </CardContent>
      </Card>
    )
  }

  return (
    <div className="space-y-6" data-testid="reports-fee-chart">
      {/* Fee Summary Cards */}
      <div className="grid gap-4 md:grid-cols-3">
        <Card data-testid="reports-fee-card">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">총 수수료</CardTitle>
            <DollarSign className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              ₩{Number(feeStats.totalFees).toFixed(2)}
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              총 {feeStats.totalTrades}건 거래
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">거래당 평균 수수료</CardTitle>
            <TrendingDown className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              ₩{Number(feeStats.avgFeePerTrade).toFixed(2)}
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              거래당
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">데이터 내보내기</CardTitle>
            <Download className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <Button onClick={handleExport} variant="outline" className="w-full mt-2">
              <Download className="h-4 w-4 mr-2" />
              CSV 다운로드
            </Button>
          </CardContent>
        </Card>
      </div>

      {/* Fee Breakdown by Order Type */}
      <Card>
        <CardHeader>
          <CardTitle>주문 유형별 수수료 내역</CardTitle>
          <CardDescription>
            주문 유형별 총 수수료
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {Object.entries(feeStats.feeByType).map(([type, fee]) => (
              <div key={type} className="flex items-center justify-between p-3 border rounded-lg">
                <div className="flex items-center gap-3">
                  <Badge variant="outline">{type}</Badge>
                  <span className="text-sm text-muted-foreground">
                    {orders.filter((o: OrderResponse) => o.order_type === type).length}건 거래
                  </span>
                </div>
                <div className="font-semibold">
                  ₩{Number(fee ?? 0).toFixed(2)}
                </div>
              </div>
            ))}
            {Object.keys(feeStats.feeByType).length === 0 && (
              <p className="text-center text-muted-foreground py-4">수수료 데이터가 없습니다</p>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Top 10 Most Expensive Trades */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <div>
              <CardTitle>수수료 상위 10 거래</CardTitle>
              <CardDescription>
                수수료가 가장 높은 주문
              </CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <div className="rounded-md border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>일자</TableHead>
                  <TableHead>종목</TableHead>
                  <TableHead>매매</TableHead>
                  <TableHead className="text-right">수량</TableHead>
                  <TableHead className="text-right">가격</TableHead>
                  <TableHead className="text-right">
                    <button
                      onClick={() => handleSort('total_value')}
                      className="flex items-center gap-1 ml-auto hover:text-primary"
                      aria-label="총 금액 정렬"
                    >
                      총 금액
                      <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </TableHead>
                  <TableHead className="text-right">
                    <button
                      onClick={() => handleSort('fee')}
                      className="flex items-center gap-1 ml-auto hover:text-primary"
                      aria-label="수수료 정렬"
                    >
                      수수료
                      <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {sortedOrders.length > 0 ? (
                  sortedOrders.map((order: OrderResponse) => (
                    <TableRow key={order.id}>
                      <TableCell className="text-sm">
                        {new Date(order.created_at).toLocaleDateString()}
                      </TableCell>
                      <TableCell className="font-medium">{formatStockLabel(feeStockNames?.[order.symbol], order.symbol)}</TableCell>
                      <TableCell>
                        <Badge variant={order.side === 'BUY' ? 'default' : 'secondary'}>
                          {order.side === 'BUY' ? '매수' : '매도'}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-right">{order.quantity}</TableCell>
                      <TableCell className="text-right">
                        ₩{Number(order.price ?? 0).toFixed(2)}
                      </TableCell>
                      <TableCell className="text-right">
                        ₩{Number(Number(order.quantity) * Number(order.price ?? 0)).toFixed(2)}
                      </TableCell>
                      <TableCell className="text-right font-semibold text-destructive">
                        ₩{Number(getOrderFee(order)).toFixed(2)}
                      </TableCell>
                    </TableRow>
                  ))
                ) : (
                  <TableRow>
                    <TableCell colSpan={7} className="text-center text-muted-foreground py-8">
                      거래 데이터가 없습니다
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>

      {/* Monthly Fee Trends */}
      <Card>
        <CardHeader>
          <CardTitle>월별 수수료 추이</CardTitle>
          <CardDescription>
            월별 총 수수료 (최근 12개월)
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="space-y-2">
            {Object.entries(feeStats.monthlyFees)
              .sort((a, b) => b[0].localeCompare(a[0]))
              .slice(0, 12)
              .map(([month, fee]) => (
                <div key={month} className="flex items-center justify-between p-3 border rounded-lg">
                  <span className="font-medium">{month}</span>
                  <span className="text-lg font-semibold">₩{Number(fee ?? 0).toFixed(2)}</span>
                </div>
              ))}
            {Object.keys(feeStats.monthlyFees).length === 0 && (
              <p className="text-center text-muted-foreground py-4">월별 데이터가 없습니다</p>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
