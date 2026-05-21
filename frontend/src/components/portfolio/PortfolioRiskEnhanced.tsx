'use client'

import { useMemo } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { unwrapKisData, extractKisSymbols } from '@/lib/utils/kis-unwrapper'
import {
  useKisBalance,
  useKisPreferDisparity,
  useKisBalanceRlzPl,
  useKisCreditPsamount,
  useKisAfterHourBalance,
  useKisPeriodTradeProfit,
  useKisMarketValue,
} from '@/lib/hooks/use-kis-queries'
import {
  useLsManagedStocks,
  useLsWarningStocks,
} from '@/lib/hooks/use-ls-queries'

/** 배열 형태 KIS 응답에서 다건 추출 */
function unwrapKisArray(raw: unknown): Record<string, unknown>[] {
  if (!raw) return []
  if (Array.isArray(raw)) return raw as Record<string, unknown>[]
  const obj = raw as Record<string, unknown>
  if (Array.isArray(obj.output1)) return obj.output1 as Record<string, unknown>[]
  return []
}

/**
 * KIS 직접 조회 리스크 대시보드
 *
 * 통합 RiskDashboard와 달리 KIS/LS API를 직접 호출하여
 * 실현 손익, 신용, 시간외 잔고, 관리/경고 종목 등을 표시합니다.
 */
export default function PortfolioRiskEnhanced() {
  const { data: balance } = useKisBalance()
  const { data: rlzPl } = useKisBalanceRlzPl()
  const { data: creditPsAmt } = useKisCreditPsamount()
  const { data: afterHourBal } = useKisAfterHourBalance()
  const { data: periodProfit } = useKisPeriodTradeProfit()
  const { data: marketValue } = useKisMarketValue('0000')
  const { data: disparity } = useKisPreferDisparity()
  const { data: managedStocks } = useLsManagedStocks()
  const { data: warningStocks } = useLsWarningStocks()

  const heldSymbols = useMemo(() => extractKisSymbols(balance), [balance])

  // Check for managed/warning overlap
  const managedList = Array.isArray(managedStocks) ? managedStocks : (managedStocks as Record<string, unknown>)?.output1 ? (managedStocks as Record<string, unknown[]>).output1 : []
  const warningList = Array.isArray(warningStocks) ? warningStocks : (warningStocks as Record<string, unknown>)?.output1 ? (warningStocks as Record<string, unknown[]>).output1 : []

  const managedOverlap = (managedList as Record<string, string>[]).filter(s => heldSymbols.has(s.shcode || s.code || ''))
  const warningOverlap = (warningList as Record<string, string>[]).filter(s => heldSymbols.has(s.shcode || s.code || ''))

  const rlzPlData = unwrapKisData(rlzPl, 'balance-rlz-pl')
  const creditData = unwrapKisData(creditPsAmt, 'credit-psamount')
  const afterHourRows = unwrapKisArray(afterHourBal)
  const periodData = unwrapKisData(periodProfit, 'period-trade-profit')
  const marketValueRows = unwrapKisArray(marketValue)

  return (
    <div className="space-y-4">
      {/* Warning Banners */}
      {managedOverlap.length > 0 && (
        <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-3">
          <div className="flex items-center gap-2 text-sm font-medium text-red-600">
            ⚠️ 관리종목 보유
          </div>
          <div className="mt-1 text-xs text-red-500/80">
            {managedOverlap.map(s => s.hname || s.shcode || s.code).join(', ')}
          </div>
        </div>
      )}
      {warningOverlap.length > 0 && (
        <div className="bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-3">
          <div className="flex items-center gap-2 text-sm font-medium text-yellow-600">
            ⚡ 투자경고 종목 보유
          </div>
          <div className="mt-1 text-xs text-yellow-500/80">
            {warningOverlap.map(s => s.hname || s.shcode || s.code).join(', ')}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        {/* Realized P&L */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">실현 손익</CardTitle>
          </CardHeader>
          <CardContent>
            {rlzPlData ? (
              <div className="space-y-1">
                {Object.entries(rlzPlData).filter(([, val]) => val !== null && val !== undefined && typeof val !== 'object').slice(0, 8).map(([key, val]) => (
                  <div key={key} className="flex justify-between text-[11px]">
                    <span className="text-muted-foreground">{key}</span>
                    <span className="tabular-nums font-medium">{typeof val === 'number' ? val.toLocaleString() : String(val || '-')}</span>
                  </div>
                ))}
              </div>
            ) : <div className="text-xs text-muted-foreground py-4 text-center">거래 내역 없음</div>}
          </CardContent>
        </Card>

        {/* Credit Amount */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">신용 가능금액</CardTitle>
          </CardHeader>
          <CardContent>
            {creditData ? (
              <div className="space-y-1">
                {Object.entries(creditData).filter(([, val]) => val !== null && val !== undefined && typeof val !== 'object').slice(0, 8).map(([key, val]) => (
                  <div key={key} className="flex justify-between text-[11px]">
                    <span className="text-muted-foreground">{key}</span>
                    <span className="tabular-nums font-medium">{typeof val === 'number' ? val.toLocaleString() : String(val || '-')}</span>
                  </div>
                ))}
              </div>
            ) : <div className="text-xs text-muted-foreground py-4 text-center">모의투자 계좌 미지원</div>}
          </CardContent>
        </Card>

        {/* After-hour Balance — 다건 표시 */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">시간외 거래 현황</CardTitle>
          </CardHeader>
          <CardContent>
            {afterHourRows.length > 0 ? (
              <div className="overflow-auto max-h-[30vh] space-y-0.5">
                {afterHourRows.slice(0, 10).map((row, i) => (
                  <div key={`ah-${i}`} className="flex items-center justify-between text-[11px] py-0.5 border-b border-border/30">
                    <span className="truncate max-w-[45%]">{String(row.hts_kor_isnm || row.stck_shrn_iscd || '-')}</span>
                    <span className="tabular-nums font-medium">{Number(row.stck_prpr || 0).toLocaleString()}원</span>
                    <Badge variant={Number(row.prdy_vrss || 0) >= 0 ? 'destructive' : 'default'} className="text-[9px] ml-1">
                      {Number(row.prdy_ctrt || 0) >= 0 ? '+' : ''}{String(row.prdy_ctrt || '0')}%
                    </Badge>
                  </div>
                ))}
              </div>
            ) : <div className="text-xs text-muted-foreground py-4 text-center">시간외 거래 데이터 없음</div>}
          </CardContent>
        </Card>

        {/* Period Trade Profit */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">기간별 매매 수익</CardTitle>
          </CardHeader>
          <CardContent>
            {periodData ? (
              <div className="space-y-1">
                {Object.entries(periodData).filter(([, val]) => val !== null && val !== undefined && typeof val !== 'object').slice(0, 8).map(([key, val]) => (
                  <div key={key} className="flex justify-between text-[11px]">
                    <span className="text-muted-foreground">{key}</span>
                    <span className="tabular-nums font-medium">{typeof val === 'number' ? val.toLocaleString() : String(val || '-')}</span>
                  </div>
                ))}
              </div>
            ) : <div className="text-xs text-muted-foreground py-4 text-center">거래 내역 없음</div>}
          </CardContent>
        </Card>

        {/* Market Value — 다건 테이블 */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">시장가치 평가</CardTitle>
          </CardHeader>
          <CardContent>
            {marketValueRows.length > 0 ? (
              <div className="overflow-auto max-h-[30vh] space-y-0.5">
                {marketValueRows.slice(0, 10).map((row, i) => (
                  <div key={`mv-${i}`} className="flex items-center justify-between text-[11px] py-0.5 border-b border-border/30">
                    <span className="truncate max-w-[40%]">{String(row.hts_kor_isnm || row.mksc_shrn_iscd || '-')}</span>
                    <span className="tabular-nums">{Number(row.stck_prpr || 0).toLocaleString()}</span>
                    <span className="tabular-nums text-muted-foreground">PER {String(row.per || '-')}</span>
                  </div>
                ))}
              </div>
            ) : <div className="text-xs text-muted-foreground py-4 text-center">데이터 없음</div>}
          </CardContent>
        </Card>

        {/* Disparity — dprt 필드 수정 */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">이격도 과열/침체</CardTitle>
          </CardHeader>
          <CardContent>
            {disparity ? (
              <div className="overflow-auto max-h-[30vh]">
                {(Array.isArray(disparity) ? disparity : []).slice(0, 10).map((row: Record<string, string>, i: number) => {
                  const dprtVal = Number(row.dprt || row.disparity || 0)
                  return (
                    <div key={`disp-${i}`} className="flex justify-between text-[11px] py-0.5 border-b border-border/30">
                      <span>{row.hts_kor_isnm || row.name || '-'}</span>
                      <div className="flex items-center gap-1">
                        <span className="tabular-nums text-muted-foreground">{Number(row.prdy_ctrt || 0) >= 0 ? '+' : ''}{String(row.prdy_ctrt || '0')}%</span>
                        <Badge variant={dprtVal > 110 ? 'destructive' : dprtVal < 90 ? 'default' : 'secondary'} className="text-[10px]">
                          {dprtVal > 0 ? Number(dprtVal).toFixed(1) : '-'}
                        </Badge>
                      </div>
                    </div>
                  )
                })}
              </div>
            ) : <div className="text-xs text-muted-foreground py-4 text-center">데이터 없음</div>}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
