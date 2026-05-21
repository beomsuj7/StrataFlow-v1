'use client'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { useLsCompany, useLsShortSell } from '@/lib/hooks/use-ls-queries'
import { useKisDailyCreditBalance } from '@/lib/hooks/use-kis-queries'
import { Building, TrendingDown, CreditCard } from 'lucide-react'

interface RecommendationDetailPanelsProps {
  symbol: string
}

export default function RecommendationDetailPanels({ symbol }: RecommendationDetailPanelsProps) {
  const { data: company } = useLsCompany(symbol, { enabled: !!symbol })
  const { data: shortSell } = useLsShortSell(symbol, { enabled: !!symbol })
  const { data: credit } = useKisDailyCreditBalance(symbol, { enabled: !!symbol })

  const companyInfo = company && typeof company === 'object' ? (company as Record<string, string>) : null
  const shortRows = Array.isArray(shortSell) ? shortSell : (shortSell as Record<string, unknown>)?.output1 ? (shortSell as Record<string, unknown[]>).output1 : []
  const creditRows = Array.isArray(credit) ? credit : (credit as Record<string, unknown>)?.output1 ? (credit as Record<string, unknown[]>).output1 : []

  return (
    <div className="space-y-3">
      {/* LS 기업 개요 */}
      {companyInfo && (
        <Card>
          <CardHeader className="py-3 px-4">
            <CardTitle className="text-sm flex items-center gap-1">
              <Building className="h-4 w-4 text-indigo-500" />
              LS 기업 개요
            </CardTitle>
          </CardHeader>
          <CardContent className="px-4 pb-3">
            <div className="grid grid-cols-2 gap-2 text-xs">
              {companyInfo.corp_name && <div><span className="text-muted-foreground">법인명</span> <span className="font-medium ml-1">{companyInfo.corp_name}</span></div>}
              {companyInfo.setacc_mtname && <div><span className="text-muted-foreground">결산월</span> <span className="font-medium ml-1">{companyInfo.setacc_mtname}</span></div>}
              {companyInfo.sector && <div><span className="text-muted-foreground">업종</span> <span className="font-medium ml-1">{companyInfo.sector}</span></div>}
              {companyInfo.lst_stk_cnt && <div><span className="text-muted-foreground">상장주식수</span> <span className="font-medium ml-1">{Number(companyInfo.lst_stk_cnt).toLocaleString()}</span></div>}
              {companyInfo.capital && <div><span className="text-muted-foreground">자본금</span> <span className="font-medium ml-1">{Number(Number(companyInfo.capital) / 100_000_000).toFixed(0)}억</span></div>}
              {companyInfo.mkt_cap && <div><span className="text-muted-foreground">시가총액</span> <span className="font-medium ml-1">{Number(Number(companyInfo.mkt_cap) / 100_000_000).toFixed(0)}억</span></div>}
            </div>
            {companyInfo.biz_overview && (
              <p className="text-[11px] text-muted-foreground mt-2 line-clamp-3">{companyInfo.biz_overview}</p>
            )}
          </CardContent>
        </Card>
      )}

      {/* 공매도 현황 */}
      {(shortRows as Record<string, string>[]).length > 0 && (
        <Card>
          <CardHeader className="py-3 px-4">
            <CardTitle className="text-sm flex items-center gap-1">
              <TrendingDown className="h-4 w-4 text-red-500" />
              공매도 현황
            </CardTitle>
          </CardHeader>
          <CardContent className="px-4 pb-3">
            <div className="space-y-1 text-xs max-h-32 overflow-auto">
              <div className="grid grid-cols-4 gap-2 font-medium text-muted-foreground border-b pb-1">
                <span>일자</span><span className="text-right">공매도량</span><span className="text-right">잔고</span><span className="text-right">비율</span>
              </div>
              {(shortRows as Record<string, string>[]).slice(0, 7).map((row, i) => (
                <div key={i} className="grid grid-cols-4 gap-2">
                  <span>{row.date || row.bass_dt || '-'}</span>
                  <span className="text-right font-mono">{row.bal_qty ? Number(row.bal_qty).toLocaleString() : row.short_qty ? Number(row.short_qty).toLocaleString() : '-'}</span>
                  <span className="text-right font-mono">{row.balance ? Number(row.balance).toLocaleString() : row.bal_amt ? Number(row.bal_amt).toLocaleString() : '-'}</span>
                  <span className="text-right font-mono">{row.ratio || row.bal_rate || '-'}%</span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* 신용잔고 현황 */}
      {(creditRows as Record<string, string>[]).length > 0 && (
        <Card>
          <CardHeader className="py-3 px-4">
            <CardTitle className="text-sm flex items-center gap-1">
              <CreditCard className="h-4 w-4 text-amber-500" />
              신용잔고 현황
            </CardTitle>
          </CardHeader>
          <CardContent className="px-4 pb-3">
            <div className="space-y-1 text-xs max-h-32 overflow-auto">
              <div className="grid grid-cols-4 gap-2 font-medium text-muted-foreground border-b pb-1">
                <span>일자</span><span className="text-right">신용잔고</span><span className="text-right">신규</span><span className="text-right">상환</span>
              </div>
              {(creditRows as Record<string, string>[]).slice(0, 7).map((row, i) => (
                <div key={i} className="grid grid-cols-4 gap-2">
                  <span>{row.stck_bsop_date || row.date || '-'}</span>
                  <span className="text-right font-mono">{row.crdt_ldg_bal || row.balance ? Number(row.crdt_ldg_bal || row.balance).toLocaleString() : '-'}</span>
                  <span className="text-right font-mono">{row.crdt_new_qty ? Number(row.crdt_new_qty).toLocaleString() : '-'}</span>
                  <span className="text-right font-mono">{row.crdt_repy_qty ? Number(row.crdt_repy_qty).toLocaleString() : '-'}</span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  )
}
