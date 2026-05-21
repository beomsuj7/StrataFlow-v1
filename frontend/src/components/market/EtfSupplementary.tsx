'use client'

import { useState } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Loader2, Search } from 'lucide-react'
import { kisPrice, kisVol } from '@/lib/utils'
import { useLsEtfTimeTrade } from '@/lib/hooks/use-ls-queries'
import { useKisEtfDailyChart, useKisEtfTimeChart } from '@/lib/hooks/use-kis-queries'

function EtfTimeTradePanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: tradeData, isLoading: tradeLoading } = useLsEtfTimeTrade(symbol)
  const tradeItems = (tradeData ?? []) as Record<string, string>[]
  return (
    <Card><CardContent className="p-4">
      <h3 className="text-sm font-semibold mb-2">ETF 시간별 체결 (LS)</h3>
      <div className="flex gap-2 mb-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="ETF 종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {tradeLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : tradeItems.length > 0 ? (
        <div className="max-h-48 overflow-y-auto space-y-0.5">{tradeItems.slice(0, 15).map((r, i) => (
          <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
            <span className="text-muted-foreground">{r.time ?? '-'}</span>
            <span>{r.price ?? r.close ?? '-'}</span>
            <span>{r.volume ?? r.qty ?? '-'}</span>
            <span className={Number(r.change ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}>{r.change ?? '-'}</span>
          </div>
        ))}</div>
      ) : <p className="text-xs text-muted-foreground">{symbol ? '데이터 없음' : 'ETF 종목코드 입력'}</p>}
    </CardContent></Card>
  )
}

function EtfChartPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: dailyData, isLoading: dailyLoading } = useKisEtfDailyChart(symbol)
  const { data: timeData, isLoading: timeLoading } = useKisEtfTimeChart(symbol)
  const dailyItems = (dailyData ?? []) as Record<string, string>[]
  const timeItems = (timeData ?? []) as Record<string, string>[]
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="ETF 종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {symbol && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">일별 차트 (KIS)</h4>
            {dailyLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : dailyItems.length > 0 ? (
              <div className="max-h-40 overflow-y-auto space-y-0.5">{dailyItems.slice(0, 10).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                  <span className="text-muted-foreground">{r.stck_bsop_date ?? r.date ?? '-'}</span>
                  <span>{kisPrice(r.stck_clpr ?? r.close)}</span>
                  <span>{kisPrice(r.nav)}</span>
                  <span className="text-muted-foreground">{kisVol(r.acml_vol)}</span>
                </div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">시간별 차트 (KIS)</h4>
            {timeLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : timeItems.length > 0 ? (
              <div className="max-h-40 overflow-y-auto space-y-0.5">{timeItems.slice(0, 10).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                  <span className="text-muted-foreground">{r.stck_cntg_hour ?? r.time ?? '-'}</span>
                  <span>{kisPrice(r.stck_prpr ?? r.price)}</span>
                  <span>{kisPrice(r.nav)}</span>
                </div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
        </div>
      )}
    </div>
  )
}

export default function EtfSupplementary() {
  const [tab, setTab] = useState('time-trade')
  return (
    <Tabs value={tab} onValueChange={setTab}>
      <TabsList>
        <TabsTrigger value="time-trade">시간체결</TabsTrigger>
        <TabsTrigger value="chart">차트</TabsTrigger>
      </TabsList>
      <TabsContent value="time-trade" className="mt-3"><EtfTimeTradePanel /></TabsContent>
      <TabsContent value="chart" className="mt-3"><EtfChartPanel /></TabsContent>
    </Tabs>
  )
}
