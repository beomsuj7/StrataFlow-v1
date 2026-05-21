'use client'

import { useState } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Loader2, RefreshCw, Search } from 'lucide-react'
import { kisPrice } from '@/lib/utils'
import {
  useLsOverseasMaster,
  useLsOverseasTickChart,
  useLsOverseasMinuteChart,
  useLsOverseasAdjustedChart,
} from '@/lib/hooks/use-ls-queries'
import {
  useKisOverseasPriceDetail,
  useKisOverseasAsking,
  useKisOverseasCcnl,
  useKisOverseasOpenOrders,
  useKisOverseasNews,
  useKisOverseasMarketCap,
} from '@/lib/hooks/use-kis-queries'

function OverseasDetailPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const [exchange, setExchange] = useState('NAS')
  const { data: detailData, isLoading: detailLoading } = useKisOverseasPriceDetail(exchange, symbol)
  const { data: askData, isLoading: askLoading } = useKisOverseasAsking(exchange, symbol)
  const detailInfo = (detailData ?? {}) as Record<string, string>
  const askInfo = (askData ?? {}) as Record<string, string>
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <select value={exchange} onChange={e => setExchange(e.target.value)} className="text-xs h-8 border rounded px-2">
          <option value="NAS">NASDAQ</option><option value="NYS">NYSE</option><option value="AMS">AMEX</option><option value="TSE">도쿄</option><option value="HKS">홍콩</option><option value="SHS">상해</option>
        </select>
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="종목코드 (ex: AAPL)" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {symbol && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">종목 상세</h4>
            {detailLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(detailInfo).length > 0 ? (
              <div className="grid grid-cols-2 gap-1 text-xs">{Object.entries(detailInfo).slice(0, 12).map(([k, v]) => (
                <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span className="font-medium">{v}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">호가</h4>
            {askLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(askInfo).length > 0 ? (
              <div className="grid grid-cols-2 gap-1 text-xs">{Object.entries(askInfo).slice(0, 12).map(([k, v]) => (
                <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span className="font-medium">{v}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
        </div>
      )}
    </div>
  )
}

function OverseasTradePanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const [exchange, setExchange] = useState('NAS')
  const { data: ccnlData, isLoading: ccnlLoading } = useKisOverseasCcnl(exchange, symbol)
  const { data: openData, isLoading: openLoading } = useKisOverseasOpenOrders()
  const ccnlItems = (ccnlData ?? []) as Record<string, string>[]
  const openItems = (openData ?? []) as Record<string, string>[]
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <select value={exchange} onChange={e => setExchange(e.target.value)} className="text-xs h-8 border rounded px-2">
          <option value="NAS">NASDAQ</option><option value="NYS">NYSE</option><option value="AMS">AMEX</option>
        </select>
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <Card><CardContent className="p-3">
          <h4 className="text-xs font-semibold mb-1">체결 내역</h4>
          {ccnlLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : ccnlItems.length > 0 ? (
            <div className="max-h-40 overflow-y-auto space-y-0.5">{ccnlItems.slice(0, 10).map((r, i) => (
              <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                <span className="text-muted-foreground">{r.time ?? r.ccnl_hour ?? '-'}</span>
                <span>{kisPrice(r.price ?? r.stck_prpr)}</span>
                <span>{r.qty ?? r.cntg_vol ?? '-'}</span>
              </div>
            ))}</div>
          ) : <p className="text-xs text-muted-foreground">{symbol ? '없음' : '종목 입력'}</p>}
        </CardContent></Card>
        <Card><CardContent className="p-3">
          <h4 className="text-xs font-semibold mb-1">미체결 내역</h4>
          {openLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : openItems.length > 0 ? (
            <div className="max-h-40 overflow-y-auto space-y-0.5">{openItems.slice(0, 10).map((r, i) => (
              <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                <span className="font-medium">{r.prdt_name ?? r.name ?? r.pdno ?? r.symbol ?? '-'}</span>
                <span>{r.ft_ord_qty ?? '-'}</span>
                <span className="text-muted-foreground">{r.ft_ord_unpr3 ?? '-'}</span>
              </div>
            ))}</div>
          ) : <p className="text-xs text-muted-foreground">없음</p>}
        </CardContent></Card>
      </div>
    </div>
  )
}

function OverseasNewsCapPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const [exchange, setExchange] = useState('NAS')
  const { data: newsData, isLoading: newsLoading } = useKisOverseasNews(exchange, symbol)
  const { data: capData, isLoading: capLoading } = useKisOverseasMarketCap(exchange, symbol)
  const newsItems = (newsData ?? []) as Record<string, string>[]
  const capItems = (capData ?? []) as Record<string, string>[]
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <select value={exchange} onChange={e => setExchange(e.target.value)} className="text-xs h-8 border rounded px-2">
          <option value="NAS">NASDAQ</option><option value="NYS">NYSE</option><option value="AMS">AMEX</option>
        </select>
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <Card><CardContent className="p-3">
          <h4 className="text-xs font-semibold mb-1">해외 뉴스</h4>
          {newsLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : newsItems.length > 0 ? (
            <div className="max-h-48 overflow-y-auto space-y-1">{newsItems.slice(0, 10).map((r, i) => (
              <div key={i} className="text-xs border-b last:border-0 py-0.5"><span className="font-medium">{r.title ?? r.news_titl ?? '-'}</span><span className="text-muted-foreground ml-2">{r.date ?? '-'}</span></div>
            ))}</div>
          ) : <p className="text-xs text-muted-foreground">{symbol ? '없음' : '종목 입력'}</p>}
        </CardContent></Card>
        <Card><CardContent className="p-3">
          <h4 className="text-xs font-semibold mb-1">시가총액 순위</h4>
          {capLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : capItems.length > 0 ? (
            <div className="max-h-48 overflow-y-auto space-y-0.5">{capItems.slice(0, 15).map((r, i) => (
              <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                <span>{i+1}. {r.symb_name ?? r.name ?? '-'}</span>
                <span>{r.mktcap ?? r.market_cap ?? '-'}</span>
              </div>
            ))}</div>
          ) : <p className="text-xs text-muted-foreground">없음</p>}
        </CardContent></Card>
      </div>
    </div>
  )
}

function OverseasChartPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: masterData, isLoading: masterLoading } = useLsOverseasMaster(symbol)
  const { data: tickData, isLoading: tickLoading } = useLsOverseasTickChart(symbol)
  const { data: minData, isLoading: minLoading } = useLsOverseasMinuteChart(symbol)
  const { data: adjData, isLoading: adjLoading } = useLsOverseasAdjustedChart(symbol)
  const masterInfo = (masterData ?? {}) as Record<string, string>
  const tickItems = (tickData ?? []) as Record<string, string>[]
  const minItems = (minData ?? []) as Record<string, string>[]
  const adjItems = (adjData ?? []) as Record<string, string>[]
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="해외종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {symbol && (
        <>
          {masterLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(masterInfo).length > 0 && (
            <Card><CardContent className="p-3">
              <h4 className="text-xs font-semibold mb-1">LS 해외종목 마스터</h4>
              <div className="grid grid-cols-3 gap-1 text-xs">{Object.entries(masterInfo).slice(0, 9).map(([k, v]) => (
                <div key={k} className="border-b py-0.5"><span className="text-muted-foreground">{k}: </span><span className="font-medium">{String(v)}</span></div>
              ))}</div>
            </CardContent></Card>
          )}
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
              <h4 className="text-xs font-semibold mb-1">수정주가 차트</h4>
              {adjLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : adjItems.length > 0 ? (
                <div className="max-h-32 overflow-y-auto space-y-0.5">{adjItems.slice(0, 8).map((r, i) => (
                  <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.date ?? '-'}</span><span>{r.close ?? '-'}</span></div>
                ))}</div>
              ) : <p className="text-xs text-muted-foreground">없음</p>}
            </CardContent></Card>
          </div>
        </>
      )}
    </div>
  )
}

export default function OverseasSupplementary() {
  const [tab, setTab] = useState('detail')
  return (
    <Tabs value={tab} onValueChange={setTab}>
      <TabsList>
        <TabsTrigger value="detail">상세/호가</TabsTrigger>
        <TabsTrigger value="trade">체결/미체결</TabsTrigger>
        <TabsTrigger value="news">뉴스/시총</TabsTrigger>
        <TabsTrigger value="chart">LS차트</TabsTrigger>
      </TabsList>
      <TabsContent value="detail" className="mt-3"><OverseasDetailPanel /></TabsContent>
      <TabsContent value="trade" className="mt-3"><OverseasTradePanel /></TabsContent>
      <TabsContent value="news" className="mt-3"><OverseasNewsCapPanel /></TabsContent>
      <TabsContent value="chart" className="mt-3"><OverseasChartPanel /></TabsContent>
    </Tabs>
  )
}
