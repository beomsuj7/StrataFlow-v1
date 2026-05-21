'use client'

import { useState } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Badge } from '@/components/ui/badge'
import { cn, formatStockLabel } from '@/lib/utils'
import { useLsShortSell, useLsCredit } from '@/lib/hooks/use-ls-queries'
import { useKisDailyCreditBalance } from '@/lib/hooks/use-kis-queries'
import { useStockNames } from '@/lib/hooks/use-queries'

export default function ShortSellCreditPanel() {
  const [symbol, setSymbol] = useState('')
  const [view, setView] = useState<'short' | 'credit'>('short')

  const { data: shortData, isLoading: loadingShort } = useLsShortSell(symbol, { enabled: view === 'short' && !!symbol })
  const { data: lsCredit, isLoading: loadingLsCredit } = useLsCredit(symbol, { enabled: view === 'credit' && !!symbol })
  const { data: kisCredit, isLoading: loadingKisCredit } = useKisDailyCreditBalance(symbol, { enabled: view === 'credit' && !!symbol })

  const symbolArr = symbol ? [symbol] : []
  const { data: stockNames } = useStockNames(symbolArr)
  const stockLabel = formatStockLabel(stockNames?.[symbol], symbol)

  const shortRows = Array.isArray(shortData) ? shortData : (shortData as Record<string, unknown>)?.output1 ? (shortData as Record<string, unknown[]>).output1 : []
  const lsCreditRows = Array.isArray(lsCredit) ? lsCredit : (lsCredit as Record<string, unknown>)?.output1 ? (lsCredit as Record<string, unknown[]>).output1 : []
  const kisCreditRows = Array.isArray(kisCredit) ? kisCredit : kisCredit ? [kisCredit] : []

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2 flex-wrap">
        <Input
          placeholder="종목코드 입력 (예: 005930)"
          value={symbol}
          onChange={(e) => setSymbol(e.target.value.replace(/[^0-9]/g, '').slice(0, 6))}
          className="w-40 h-8 text-xs"
        />
        <Button variant={view === 'short' ? 'default' : 'outline'} size="sm" className="text-xs" onClick={() => setView('short')}>공매도</Button>
        <Button variant={view === 'credit' ? 'default' : 'outline'} size="sm" className="text-xs" onClick={() => setView('credit')}>신용잔고</Button>
      </div>

      {!symbol && (
        <div className="text-center py-12 text-muted-foreground text-sm">종목코드를 입력하면 공매도/신용 데이터를 조회합니다.</div>
      )}

      {symbol && view === 'short' && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm flex items-center gap-2">
              공매도 잔고 추이 ({stockLabel})
              {loadingShort && <Badge variant="outline" className="text-[10px]">로딩중</Badge>}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="overflow-auto max-h-[55vh]">
              <table className="w-full text-[11px]">
                <thead className="sticky top-0 bg-background border-b">
                  <tr className="text-muted-foreground">
                    <th className="text-left py-1 px-1">날짜</th>
                    <th className="text-right py-1 px-1">공매도량</th>
                    <th className="text-right py-1 px-1">잔고수량</th>
                    <th className="text-right py-1 px-1">잔고금액</th>
                    <th className="text-right py-1 px-1">비율</th>
                  </tr>
                </thead>
                <tbody>
                  {(shortRows as Record<string, string>[]).slice(0, 30).map((row, i) => (
                    <tr key={`short-${i}`} className="border-b border-border/30 hover:bg-accent/30">
                      <td className="py-0.5 px-1 text-muted-foreground">{row.date || row.dt || '-'}</td>
                      <td className="py-0.5 px-1 text-right tabular-nums">{Number(row.volume || row.vol || 0).toLocaleString()}</td>
                      <td className="py-0.5 px-1 text-right tabular-nums">{Number(row.balance_qty || row.qty || 0).toLocaleString()}</td>
                      <td className="py-0.5 px-1 text-right tabular-nums">{Number(row.balance_amt || row.amt || 0).toLocaleString()}</td>
                      <td className="py-0.5 px-1 text-right tabular-nums text-red-500">{row.ratio || row.rate || '-'}%</td>
                    </tr>
                  ))}
                  {shortRows.length === 0 && !loadingShort && (
                    <tr><td colSpan={5} className="text-center py-6 text-muted-foreground">데이터 없음</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {symbol && view === 'credit' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
          {/* LS Credit */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                LS 신용잔고 ({stockLabel})
                {loadingLsCredit && <Badge variant="outline" className="text-[10px]">로딩중</Badge>}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="overflow-auto max-h-[50vh]">
                <table className="w-full text-[11px]">
                  <thead className="sticky top-0 bg-background border-b">
                    <tr className="text-muted-foreground">
                      <th className="text-left py-1 px-1">날짜</th>
                      <th className="text-right py-1 px-1">융자잔고</th>
                      <th className="text-right py-1 px-1">대주잔고</th>
                      <th className="text-right py-1 px-1">비율</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(lsCreditRows as Record<string, string>[]).slice(0, 20).map((row, i) => (
                      <tr key={`lscr-${i}`} className="border-b border-border/30">
                        <td className="py-0.5 px-1 text-muted-foreground">{row.date || row.dt || '-'}</td>
                        <td className="py-0.5 px-1 text-right tabular-nums">{Number(row.loan_balance || row.yungja || 0).toLocaleString()}</td>
                        <td className="py-0.5 px-1 text-right tabular-nums">{Number(row.stock_loan || row.daejoo || 0).toLocaleString()}</td>
                        <td className="py-0.5 px-1 text-right tabular-nums">{row.ratio || row.rate || '-'}%</td>
                      </tr>
                    ))}
                    {lsCreditRows.length === 0 && !loadingLsCredit && (
                      <tr><td colSpan={4} className="text-center py-4 text-muted-foreground">데이터 없음</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          {/* KIS Credit */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                KIS 신용잔고 ({stockLabel})
                {loadingKisCredit && <Badge variant="outline" className="text-[10px]">로딩중</Badge>}
              </CardTitle>
            </CardHeader>
            <CardContent>
              {(kisCreditRows as Record<string, unknown>[]).length > 0 ? (
                <div className="space-y-1">
                  {Object.entries(kisCreditRows[0]).slice(0, 12).map(([key, val]) => (
                    <div key={key} className="flex justify-between text-[11px] px-1 py-0.5 bg-accent/20 rounded">
                      <span className="text-muted-foreground">{key}</span>
                      <span className="tabular-nums">{typeof val === 'number' ? val.toLocaleString() : String(val || '-')}</span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-center py-4 text-xs text-muted-foreground">데이터 없음</div>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  )
}
