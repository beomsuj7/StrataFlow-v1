'use client'

import { useState } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Loader2, RefreshCw, Search } from 'lucide-react'
import { formatStockLabel, kisPrice, kisRate } from '@/lib/utils'
import {
  useLsChangeRatioRank,
  useLsExpectedVolumeRank,
  useLsLowLiquidity,
  useLsIndustryTime,
  useLsIndustryTickChart,
  useLsIndustryChartInvest,
  useLsIndustryList,
} from '@/lib/hooks/use-ls-queries'
import {
  useKisExpIndexTrend,
  useKisExpTotalIndex,
  useKisExpTransUpdown,
  useKisTradeTurnover,
  useKisTradeByAmount,
  useKisCompProgramDaily,
  useKisInvestorProgramToday,
} from '@/lib/hooks/use-kis-queries'

function RankingListCard({ title, items, loading, refetch }: { title: string; items: Record<string, string>[]; loading: boolean; refetch?: () => void }) {
  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-sm font-semibold">{title}</h3>
          {refetch && <Button variant="ghost" size="icon" onClick={refetch}><RefreshCw className="h-3.5 w-3.5" /></Button>}
        </div>
        {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : items.length > 0 ? (
          <div className="max-h-48 overflow-y-auto space-y-1">
            {items.slice(0, 15).map((r, i) => (
              <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                <span className="flex items-center gap-1"><Badge variant="outline" className="text-[9px] w-5 h-4 justify-center">{i + 1}</Badge>{r.hts_kor_isnm ?? r.name ? formatStockLabel(r.hts_kor_isnm ?? r.name, r.symbol) : (r.symbol ?? '-')}</span>
                <span className={Number(r.prdy_ctrt ?? r.rate ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}>{kisPrice(r.stck_prpr ?? r.price)} ({kisRate(r.prdy_ctrt ?? r.rate)})</span>
              </div>
            ))}
          </div>
        ) : <p className="text-xs text-muted-foreground">데이터 없음</p>}
      </CardContent>
    </Card>
  )
}

function MarketRankingsPanel() {
  const { data: changeData, isLoading: changeLoading, refetch: r1 } = useLsChangeRatioRank()
  const { data: expVolData, isLoading: expVolLoading, refetch: r2 } = useLsExpectedVolumeRank()
  const { data: lowLiqData, isLoading: lowLiqLoading, refetch: r3 } = useLsLowLiquidity()
  const { data: turnoverData, isLoading: turnoverLoading, refetch: r4 } = useKisTradeTurnover()
  const { data: amountData, isLoading: amountLoading, refetch: r5 } = useKisTradeByAmount()
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
      <RankingListCard title="전일비 등락률" items={(changeData ?? []) as Record<string, string>[]} loading={changeLoading} refetch={r1} />
      <RankingListCard title="예상 거래량" items={(expVolData ?? []) as Record<string, string>[]} loading={expVolLoading} refetch={r2} />
      <RankingListCard title="저유동성" items={(lowLiqData ?? []) as Record<string, string>[]} loading={lowLiqLoading} refetch={r3} />
      <RankingListCard title="회전율 상위" items={(turnoverData ?? []) as Record<string, string>[]} loading={turnoverLoading} refetch={r4} />
      <RankingListCard title="거래대금별" items={(amountData ?? []) as Record<string, string>[]} loading={amountLoading} refetch={r5} />
    </div>
  )
}

function ExpectedPanel() {
  const { data: idxData, isLoading: idxLoading } = useKisExpIndexTrend()
  const { data: totData, isLoading: totLoading } = useKisExpTotalIndex()
  const { data: transData, isLoading: transLoading } = useKisExpTransUpdown()
  const renderItems = (data: unknown, loading: boolean) => {
    if (loading) return <Loader2 className="h-4 w-4 animate-spin" />
    const items = (data ?? []) as Record<string, string>[]
    return items.length > 0 ? (
      <div className="max-h-40 overflow-y-auto space-y-0.5">
        {items.slice(0, 10).map((r, i) => (
          <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
            <span>{r.hts_kor_isnm ?? r.bstp_nmix_prpr ?? r.name ?? '-'}</span>
            <span className="font-mono">{kisPrice(r.stck_prpr ?? r.value)}</span>
          </div>
        ))}
      </div>
    ) : <p className="text-xs text-muted-foreground">데이터 없음</p>
  }
  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
      <Card><CardContent className="p-4"><h3 className="text-sm font-semibold mb-2">예상 지수 추이</h3>{renderItems(idxData, idxLoading)}</CardContent></Card>
      <Card><CardContent className="p-4"><h3 className="text-sm font-semibold mb-2">예상 종합지수</h3>{renderItems(totData, totLoading)}</CardContent></Card>
      <Card><CardContent className="p-4"><h3 className="text-sm font-semibold mb-2">예상 거래 등락</h3>{renderItems(transData, transLoading)}</CardContent></Card>
    </div>
  )
}

function ProgramPanel() {
  const { data: dailyData, isLoading: dailyLoading } = useKisCompProgramDaily()
  const { data: todayData, isLoading: todayLoading } = useKisInvestorProgramToday()
  const renderItems = (data: unknown, loading: boolean) => {
    if (loading) return <Loader2 className="h-4 w-4 animate-spin" />
    const items = (data ?? []) as Record<string, string>[]
    return items.length > 0 ? (
      <div className="max-h-48 overflow-y-auto space-y-0.5">
        {items.slice(0, 15).map((r, i) => (
          <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
            <span>{r.bsop_date ?? r.hts_kor_isnm ?? r.name ?? '-'}</span>
            <span className="text-red-500">{r.buy_trd_amt ?? r.buy ?? '-'}</span>
            <span className="text-blue-500">{r.sell_trd_amt ?? r.sell ?? '-'}</span>
          </div>
        ))}
      </div>
    ) : <p className="text-xs text-muted-foreground">데이터 없음</p>
  }
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
      <Card><CardContent className="p-4"><h3 className="text-sm font-semibold mb-2">프로그램매매 일별</h3>{renderItems(dailyData, dailyLoading)}</CardContent></Card>
      <Card><CardContent className="p-4"><h3 className="text-sm font-semibold mb-2">투자자 프로그램 당일</h3>{renderItems(todayData, todayLoading)}</CardContent></Card>
    </div>
  )
}

function IndustryPanel() {
  const [upcode, setUpcode] = useState('')
  const [input, setInput] = useState('')
  const { data: listData, isLoading: listLoading } = useLsIndustryList()
  const { data: timeData, isLoading: timeLoading } = useLsIndustryTime(upcode)
  const { data: investData, isLoading: investLoading } = useLsIndustryChartInvest(upcode)
  const listItems = (listData ?? []) as Record<string, string>[]
  const timeItems = (timeData ?? []) as Record<string, string>[]
  const investItems = (investData ?? []) as Record<string, string>[]
  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">업종 분석</h3>
        <div className="flex gap-2 mb-3">
          <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setUpcode(input.trim())} placeholder="업종코드" className="text-xs h-8" />
          <Button size="sm" onClick={() => setUpcode(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
        </div>
        {listLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : listItems.length > 0 ? (
          <div className="flex flex-wrap gap-1 mb-3">
            {listItems.slice(0, 20).map((r, i) => (
              <Badge key={i} variant="outline" className="text-[10px] cursor-pointer hover:bg-muted" onClick={() => setUpcode(r.upcode ?? r.code ?? '')}>{r.hname ?? r.name ?? '-'}</Badge>
            ))}
          </div>
        ) : null}
        {upcode && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <h4 className="text-xs font-medium mb-1">시간별 추이</h4>
              {timeLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : timeItems.length > 0 ? (
                <div className="max-h-40 overflow-y-auto space-y-0.5">
                  {timeItems.slice(0, 10).map((r, i) => (
                    <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                      <span className="text-muted-foreground">{r.time ?? '-'}</span><span>{r.price ?? r.jisu ?? '-'}</span>
                    </div>
                  ))}
                </div>
              ) : <p className="text-xs text-muted-foreground">없음</p>}
            </div>
            <div>
              <h4 className="text-xs font-medium mb-1">투자자별</h4>
              {investLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : investItems.length > 0 ? (
                <div className="max-h-40 overflow-y-auto space-y-0.5">
                  {investItems.slice(0, 10).map((r, i) => (
                    <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                      <span>{r.name ?? r.investor ?? '-'}</span>
                      <span className="text-red-500">{r.buy ?? '-'}</span>
                      <span className="text-blue-500">{r.sell ?? '-'}</span>
                    </div>
                  ))}
                </div>
              ) : <p className="text-xs text-muted-foreground">없음</p>}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

export default function MarketSupplementary() {
  const [tab, setTab] = useState('rankings')
  return (
    <Tabs value={tab} onValueChange={setTab}>
      <TabsList>
        <TabsTrigger value="rankings">순위확장</TabsTrigger>
        <TabsTrigger value="expected">예상지표</TabsTrigger>
        <TabsTrigger value="program">프로그램매매</TabsTrigger>
        <TabsTrigger value="industry">업종분석</TabsTrigger>
      </TabsList>
      <TabsContent value="rankings" className="mt-3"><MarketRankingsPanel /></TabsContent>
      <TabsContent value="expected" className="mt-3"><ExpectedPanel /></TabsContent>
      <TabsContent value="program" className="mt-3"><ProgramPanel /></TabsContent>
      <TabsContent value="industry" className="mt-3"><IndustryPanel /></TabsContent>
    </Tabs>
  )
}
