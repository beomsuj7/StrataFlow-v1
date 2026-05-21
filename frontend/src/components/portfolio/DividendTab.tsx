'use client'

import { useState, useMemo } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { cn, formatStockLabel } from '@/lib/utils'
import {
  useKisKsdDividend,
  useKisDividendRate,
  useKisBalance,
} from '@/lib/hooks/use-kis-queries'
import { useStockNames } from '@/lib/hooks/use-queries'

export default function DividendTab() {
  const { data: balance } = useKisBalance()
  const symbols = useMemo(() => {
    if (!balance) return []
    const output = Array.isArray(balance) ? balance : (balance as Record<string, unknown>)?.output1 ? (balance as Record<string, unknown[]>).output1 : []
    return (output as Record<string, string>[])
      .map(h => h.pdno || h.stck_shrn_iscd || '')
      .filter(Boolean)
      .slice(0, 20)
  }, [balance])

  return (
    <div className="space-y-4">
      <div className="text-sm text-muted-foreground">
        보유종목의 배당 일정과 배당률 정보를 표시합니다.
      </div>

      {symbols.length === 0 && (
        <div className="text-center py-12 text-muted-foreground">
          보유종목이 없습니다.
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        {symbols.map(symbol => (
          <DividendCard key={symbol} symbol={symbol} />
        ))}
      </div>
    </div>
  )
}

function DividendCard({ symbol }: { symbol: string }) {
  const { data: ksdDiv, isLoading: loadingKsd } = useKisKsdDividend(symbol)
  const { data: divRate, isLoading: loadingRate } = useKisDividendRate(symbol)
  const { data: stockNames } = useStockNames(symbol ? [symbol] : [])

  const ksdRows = Array.isArray(ksdDiv) ? ksdDiv : (ksdDiv as Record<string, unknown>)?.output ? [(ksdDiv as Record<string, unknown>).output] : ksdDiv ? [ksdDiv] : []

  // divRate is an array of records from KIS API; find matching symbol row
  const rateRows = Array.isArray(divRate) ? divRate as Record<string, unknown>[] : []
  const rateMatch = rateRows.find(
    (r) => (r.sht_cd === symbol || r.stck_shrn_iscd === symbol || r.pdno === symbol)
  ) ?? (rateRows.length === 1 ? rateRows[0] : null)

  // Human-readable labels for dividend rate fields
  const rateLabelMap: Record<string, string> = {
    sht_cd: '종목코드', stck_shrn_iscd: '종목코드', isin_name: '종목명',
    per_sto_divi_amt: '주당배당금', divi_rate: '배당률(%)',
    stck_bsop_date: '영업일자', divi_kind: '배당종류',
    record_date: '기준일', pay_date: '지급일',
  }

  return (
    <Card className="overflow-hidden">
      <CardHeader className="pb-2 bg-accent/10">
        <CardTitle className="text-sm flex items-center justify-between">
          <span className="font-mono">{formatStockLabel(stockNames?.[symbol], symbol)}</span>
          {(loadingKsd || loadingRate) && <Badge variant="outline" className="text-[10px]">로딩중</Badge>}
        </CardTitle>
      </CardHeader>
      <CardContent className="pt-3 space-y-2">
        {/* Dividend rate info */}
        {rateMatch && (
          <div className="space-y-1">
            {Object.entries(rateMatch)
              .filter(([, val]) => val !== null && val !== undefined && val !== '' && typeof val !== 'object')
              .slice(0, 6)
              .map(([key, val]) => (
              <div key={key} className="flex justify-between text-[11px]">
                <span className="text-muted-foreground">{rateLabelMap[key] ?? key}</span>
                <span className="tabular-nums font-medium">{typeof val === 'number' ? val.toLocaleString() : String(val || '-')}</span>
              </div>
            ))}
          </div>
        )}

        {/* KSD dividend schedule */}
        {(ksdRows as Record<string, string>[]).length > 0 && (
          <div className="border-t pt-2 space-y-1">
            <div className="text-[10px] font-medium text-muted-foreground">배당 일정</div>
            {(ksdRows as Record<string, string>[]).slice(0, 3).map((row, i) => (
              <div key={`ksd-${i}`} className="bg-accent/20 rounded p-1.5 text-[11px] space-y-0.5">
                {row.record_date && <div className="flex justify-between"><span className="text-muted-foreground">기준일</span><span>{row.record_date}</span></div>}
                {row.pay_date && <div className="flex justify-between"><span className="text-muted-foreground">지급일</span><span>{row.pay_date}</span></div>}
                {(row.per_sto_divi_amt || row.dividend) && (
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">주당 배당금</span>
                    <span className="font-medium text-green-600">{Number(row.per_sto_divi_amt || row.dividend || 0).toLocaleString()}원</span>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {!rateMatch && (ksdRows as Record<string, string>[]).length === 0 && !loadingKsd && !loadingRate && (
          <div className="text-center py-4 text-xs text-muted-foreground">배당 정보 없음</div>
        )}
      </CardContent>
    </Card>
  )
}
