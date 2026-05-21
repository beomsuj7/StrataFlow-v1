'use client'

import { useState } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Loader2, RefreshCw, Search } from 'lucide-react'
import {
  useLsOverseasFuturesMaster,
  useLsOverseasFuturesOrderbook,
  useLsOverseasFuturesTrade,
  useLsOverseasFuturesOi,
  useLsOverseasFuturesInvestor,
  useLsOverseasFuturesDaily,
  useLsOverseasFuturesTickChart,
  useLsOverseasFuturesMinuteChart,
  useLsOverseasFuturesDayweekChart,
  useLsOverseasOptionPrice,
  useLsOverseasOptionDaily,
  useLsOverseasOptionMaster,
} from '@/lib/hooks/use-ls-queries'
import {
  useKisOverseasFuturesBalance,
  useKisOverseasFuturesDeposit,
} from '@/lib/hooks/use-kis-queries'

function OvFuturesMasterPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: masterData, isLoading: masterLoading } = useLsOverseasFuturesMaster(symbol)
  const { data: obData, isLoading: obLoading } = useLsOverseasFuturesOrderbook(symbol)
  const { data: tradeData, isLoading: tradeLoading } = useLsOverseasFuturesTrade(symbol)
  const masterInfo = (masterData ?? {}) as Record<string, string>
  const obInfo = (obData ?? {}) as Record<string, string>
  const tradeItems = (tradeData ?? []) as Record<string, string>[]
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="해외선물 종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {symbol && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">마스터</h4>
            {masterLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(masterInfo).length > 0 ? (
              <div className="grid grid-cols-2 gap-1 text-xs">{Object.entries(masterInfo).slice(0, 10).map(([k, v]) => (
                <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span>{String(v)}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">호가</h4>
            {obLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(obInfo).length > 0 ? (
              <div className="grid grid-cols-2 gap-1 text-xs">{Object.entries(obInfo).slice(0, 10).map(([k, v]) => (
                <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span>{v}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">체결</h4>
            {tradeLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : tradeItems.length > 0 ? (
              <div className="max-h-32 overflow-y-auto space-y-0.5">{tradeItems.slice(0, 8).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.time ?? '-'}</span><span>{r.price ?? '-'}</span><span>{r.qty ?? '-'}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
        </div>
      )}
    </div>
  )
}

function OvFuturesOiInvestorPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: oiData, isLoading: oiLoading } = useLsOverseasFuturesOi(symbol)
  const { data: invData, isLoading: invLoading } = useLsOverseasFuturesInvestor()
  const { data: dailyData, isLoading: dailyLoading } = useLsOverseasFuturesDaily(symbol)
  const oiItems = (oiData ?? []) as Record<string, string>[]
  const invItems = (invData ?? []) as Record<string, string>[]
  const dailyItems = (dailyData ?? []) as Record<string, string>[]
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="해외선물 종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {symbol && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">미결제 약정</h4>
            {oiLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : oiItems.length > 0 ? (
              <div className="max-h-32 overflow-y-auto space-y-0.5">{oiItems.slice(0, 8).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.date ?? '-'}</span><span>{r.oi ?? '-'}</span><span>{r.change ?? '-'}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">투자자별</h4>
            {invLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : invItems.length > 0 ? (
              <div className="max-h-32 overflow-y-auto space-y-0.5">{invItems.slice(0, 8).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                  <span>{r.investor ?? '-'}</span><span className="text-red-500">{r.buy ?? '-'}</span><span className="text-blue-500">{r.sell ?? '-'}</span>
                </div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">일별시세</h4>
            {dailyLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : dailyItems.length > 0 ? (
              <div className="max-h-32 overflow-y-auto space-y-0.5">{dailyItems.slice(0, 8).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.date ?? '-'}</span><span>{r.close ?? '-'}</span><span>{r.volume ?? '-'}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
        </div>
      )}
    </div>
  )
}

function OvFuturesChartPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: tickData, isLoading: tickLoading } = useLsOverseasFuturesTickChart(symbol)
  const { data: minData, isLoading: minLoading } = useLsOverseasFuturesMinuteChart(symbol)
  const { data: dayData, isLoading: dayLoading } = useLsOverseasFuturesDayweekChart(symbol)
  const tickItems = (tickData ?? []) as Record<string, string>[]
  const minItems = (minData ?? []) as Record<string, string>[]
  const dayItems = (dayData ?? []) as Record<string, string>[]
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="해외선물 종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {symbol && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">틱 차트</h4>
            {tickLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : tickItems.length > 0 ? (
              <div className="max-h-32 overflow-y-auto space-y-0.5">{tickItems.slice(0, 8).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.time ?? '-'}</span><span>{r.close ?? '-'}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">분 차트</h4>
            {minLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : minItems.length > 0 ? (
              <div className="max-h-32 overflow-y-auto space-y-0.5">{minItems.slice(0, 8).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.time ?? '-'}</span><span>{r.close ?? '-'}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">일/주 차트</h4>
            {dayLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : dayItems.length > 0 ? (
              <div className="max-h-32 overflow-y-auto space-y-0.5">{dayItems.slice(0, 8).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.date ?? '-'}</span><span>{r.close ?? '-'}</span><span>{r.volume ?? '-'}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
        </div>
      )}
    </div>
  )
}

function OvOptionPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: priceData, isLoading: priceLoading } = useLsOverseasOptionPrice(symbol)
  const { data: dailyData, isLoading: dailyLoading } = useLsOverseasOptionDaily(symbol)
  const { data: masterData, isLoading: masterLoading } = useLsOverseasOptionMaster(symbol)
  const priceInfo = (priceData ?? {}) as Record<string, string>
  const dailyItems = (dailyData ?? []) as Record<string, string>[]
  const masterInfo = (masterData ?? {}) as Record<string, string>
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="해외옵션 종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {symbol && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">옵션 현재가</h4>
            {priceLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(priceInfo).length > 0 ? (
              <div className="grid grid-cols-2 gap-1 text-xs">{Object.entries(priceInfo).slice(0, 8).map(([k, v]) => (
                <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span>{v}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">옵션 일별</h4>
            {dailyLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : dailyItems.length > 0 ? (
              <div className="max-h-32 overflow-y-auto space-y-0.5">{dailyItems.slice(0, 8).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.date ?? '-'}</span><span>{r.close ?? '-'}</span><span>{r.volume ?? '-'}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">옵션 마스터</h4>
            {masterLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(masterInfo).length > 0 ? (
              <div className="grid grid-cols-2 gap-1 text-xs">{Object.entries(masterInfo).slice(0, 8).map(([k, v]) => (
                <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span>{String(v)}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
        </div>
      )}
    </div>
  )
}

function KisBalanceDepositPanel() {
  const { data: balData, isLoading: balLoading, refetch } = useKisOverseasFuturesBalance()
  const { data: depData, isLoading: depLoading } = useKisOverseasFuturesDeposit()
  const balItems = (balData ?? []) as Record<string, string>[]
  const depInfo = (depData ?? {}) as Record<string, string>
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
      <Card><CardContent className="p-4">
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-sm font-semibold">해외선물 잔고 (KIS)</h3>
          <Button variant="ghost" size="icon" onClick={() => refetch()}><RefreshCw className="h-3.5 w-3.5" /></Button>
        </div>
        {balLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : balItems.length > 0 ? (
          <div className="max-h-40 overflow-y-auto space-y-0.5">{balItems.slice(0, 10).map((r, i) => (
            <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
              <span className="font-medium">{r.pdno ?? r.code ?? '-'}</span>
              <span>{r.cblc_qty ?? r.qty ?? '-'}</span>
              <span className={Number(r.evlu_pfls_amt ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}>{r.evlu_pfls_amt ?? '-'}</span>
            </div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">잔고 없음</p>}
      </CardContent></Card>
      <Card><CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-2">해외선물 예수금 (KIS)</h3>
        {depLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(depInfo).length > 0 ? (
          <div className="grid grid-cols-2 gap-1 text-xs">{Object.entries(depInfo).slice(0, 10).map(([k, v]) => (
            <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span className="font-medium">{v}</span></div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">데이터 없음</p>}
      </CardContent></Card>
    </div>
  )
}

export default function OverseasFuturesSupplementary() {
  const [tab, setTab] = useState('master')
  return (
    <Tabs value={tab} onValueChange={setTab}>
      <TabsList className="flex flex-wrap">
        <TabsTrigger value="master">마스터/호가</TabsTrigger>
        <TabsTrigger value="oi">OI/투자자</TabsTrigger>
        <TabsTrigger value="chart">차트</TabsTrigger>
        <TabsTrigger value="option">해외옵션</TabsTrigger>
        <TabsTrigger value="balance">잔고/예수금</TabsTrigger>
      </TabsList>
      <TabsContent value="master" className="mt-3"><OvFuturesMasterPanel /></TabsContent>
      <TabsContent value="oi" className="mt-3"><OvFuturesOiInvestorPanel /></TabsContent>
      <TabsContent value="chart" className="mt-3"><OvFuturesChartPanel /></TabsContent>
      <TabsContent value="option" className="mt-3"><OvOptionPanel /></TabsContent>
      <TabsContent value="balance" className="mt-3"><KisBalanceDepositPanel /></TabsContent>
    </Tabs>
  )
}
