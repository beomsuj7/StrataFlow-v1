'use client'

import { useState } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Badge } from '@/components/ui/badge'
import { cn, formatStockLabel } from '@/lib/utils'
import {
  useLsConsensus,
  useLsFinancial,
  useLsFinancialRatio,
} from '@/lib/hooks/use-ls-queries'
import {
  useKisFinanceRatio,
  useKisDividendRate,
} from '@/lib/hooks/use-kis-queries'
import { useStockNames } from '@/lib/hooks/use-queries'

interface ConsensusTabProps {
  initialSymbol?: string
}

export default function ConsensusTab({ initialSymbol }: ConsensusTabProps) {
  const [symbol, setSymbol] = useState(initialSymbol || '')
  const validSymbol = /^\d{6}$/.test(symbol)
  const { data: nameMap } = useStockNames(validSymbol ? [symbol] : [])

  const { data: consensus, isLoading: loadingConsensus } = useLsConsensus(symbol)
  const { data: financial, isLoading: loadingFinancial } = useLsFinancial(symbol)
  const { data: financialRatio } = useLsFinancialRatio(symbol)
  const { data: kisRatio } = useKisFinanceRatio(symbol)
  const { data: kisDividend } = useKisDividendRate(symbol)

  const consensusRows: Record<string, string>[] = Array.isArray(consensus) ? (consensus as Record<string, string>[]) : (consensus as Record<string, unknown>)?.output1 ? ((consensus as Record<string, unknown>).output1 as Record<string, string>[]) : []
  const financialRows: Record<string, string>[] = Array.isArray(financial) ? (financial as Record<string, string>[]) : (financial as Record<string, unknown>)?.output1 ? ((financial as Record<string, unknown>).output1 as Record<string, string>[]) : []

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <Input
          placeholder="종목코드 입력 (예: 005930)"
          value={symbol}
          onChange={(e) => setSymbol(e.target.value.replace(/[^0-9]/g, '').slice(0, 6))}
          className="max-w-xs"
        />
        {validSymbol && (
          <span className="text-sm font-medium">{formatStockLabel(nameMap?.[symbol], symbol)}</span>
        )}
      </div>

      {!symbol && (
        <div className="text-center py-12 text-muted-foreground">
          종목코드를 입력하면 투자의견/컨센서스 데이터를 조회합니다.
        </div>
      )}

      {symbol && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* Consensus */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                증권사 컨센서스
                {loadingConsensus && <Badge variant="outline" className="text-[10px]">로딩중</Badge>}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="overflow-auto max-h-[50vh]">
                <table className="w-full text-[11px]">
                  <thead className="sticky top-0 bg-background border-b">
                    <tr className="text-muted-foreground">
                      <th className="text-left py-1 px-1">증권사</th>
                      <th className="text-left py-1 px-1">의견</th>
                      <th className="text-right py-1 px-1">목표가</th>
                      <th className="text-right py-1 px-1">날짜</th>
                    </tr>
                  </thead>
                  <tbody>
                    {consensusRows.slice(0, 20).map((row, i) => (
                      <tr key={`cons-${i}`} className="border-b border-border/30 hover:bg-accent/30">
                        <td className="py-1 px-1 font-medium">{row.brname || row.broker || '-'}</td>
                        <td className="py-1 px-1">
                          <Badge variant={row.opinion === '매수' || row.opinion === 'Buy' ? 'default' : 'outline'} className="text-[10px]">
                            {row.opinion || row.invest_opinion || '-'}
                          </Badge>
                        </td>
                        <td className="py-1 px-1 text-right tabular-nums">{Number(row.target_price || row.target || 0).toLocaleString()}</td>
                        <td className="py-1 px-1 text-right text-muted-foreground">{row.date || row.chk_date || '-'}</td>
                      </tr>
                    ))}
                    {consensusRows.length === 0 && !loadingConsensus && (
                      <tr><td colSpan={4} className="text-center py-6 text-muted-foreground">데이터 없음</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          {/* Financial Statements */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                재무제표 (LS)
                {loadingFinancial && <Badge variant="outline" className="text-[10px]">로딩중</Badge>}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="overflow-auto max-h-[50vh]">
                <table className="w-full text-[11px]">
                  <thead className="sticky top-0 bg-background border-b">
                    <tr className="text-muted-foreground">
                      <th className="text-left py-1 px-1">항목</th>
                      <th className="text-right py-1 px-1">값</th>
                    </tr>
                  </thead>
                  <tbody>
                    {financialRows.slice(0, 20).map((row, i) => (
                      <tr key={`fin-${i}`} className="border-b border-border/30">
                        <td className="py-1 px-1">{row.title || row.item || Object.keys(row)[0] || '-'}</td>
                        <td className="py-1 px-1 text-right tabular-nums">{row.value || row.amt || Object.values(row)[1] || '-'}</td>
                      </tr>
                    ))}
                    {financialRows.length === 0 && !loadingFinancial && (
                      <tr><td colSpan={2} className="text-center py-6 text-muted-foreground">데이터 없음</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          {/* KIS Finance Ratio */}
          {!!kisRatio && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">KIS 재무비율</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-1">
                  {Object.entries(kisRatio as Record<string, unknown>).slice(0, 12).map(([key, val]) => (
                    <div key={key} className="flex justify-between px-1 py-0.5 text-[11px] bg-accent/20 rounded">
                      <span className="text-muted-foreground">{key}</span>
                      <span className="tabular-nums font-medium">{typeof val === 'number' ? val.toLocaleString() : String(val || '-')}</span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}

          {/* Financial Ratio (LS) */}
          {!!financialRatio && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">LS 투자지표</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-1">
                  {Object.entries(financialRatio as Record<string, unknown>).slice(0, 12).map(([key, val]) => (
                    <div key={key} className="flex justify-between px-1 py-0.5 text-[11px] bg-accent/20 rounded">
                      <span className="text-muted-foreground">{key}</span>
                      <span className="tabular-nums font-medium">{typeof val === 'number' ? val.toLocaleString() : String(val || '-')}</span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}

          {/* Dividend */}
          {!!kisDividend && (
            <Card className="lg:col-span-2">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">배당률 정보</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  {Object.entries(kisDividend as Record<string, unknown>).slice(0, 8).map(([key, val]) => (
                    <div key={key} className="bg-accent/20 rounded p-2">
                      <div className="text-[10px] text-muted-foreground">{key}</div>
                      <div className="text-sm font-medium tabular-nums">{typeof val === 'number' ? val.toLocaleString() : String(val || '-')}</div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      )}
    </div>
  )
}
