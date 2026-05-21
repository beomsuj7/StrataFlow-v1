'use client'

import { useState } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Badge } from '@/components/ui/badge'
import { Loader2, Search } from 'lucide-react'
import {
  useLsElwOrderbook,
  useLsElwTimeTrade,
  useLsElwInvestInfo,
  useLsElwLpOrderbook,
  useLsElwCompare,
  useLsElwPortfolioLp,
  useLsElwMaster,
} from '@/lib/hooks/use-ls-queries'
import {
  useKisElwSensitivityRank,
  useKisElwVolatilityTrendDaily,
  useKisElwLpTradeTrend,
  useKisElwUdrlAssetPrice,
} from '@/lib/hooks/use-kis-queries'

function ElwOrderbookPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: obData, isLoading: obLoading } = useLsElwOrderbook(symbol)
  const { data: tradeData, isLoading: tradeLoading } = useLsElwTimeTrade(symbol)
  const { data: masterData, isLoading: masterLoading } = useLsElwMaster()
  const obInfo = (obData ?? {}) as Record<string, string>
  const tradeItems = (tradeData ?? []) as Record<string, string>[]
  const masterInfo = (masterData ?? {}) as Record<string, string>
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="ELW 종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {symbol && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">호가</h4>
            {obLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(obInfo).length > 0 ? (
              <div className="grid grid-cols-2 gap-1 text-xs">{Object.entries(obInfo).slice(0, 10).map(([k, v]) => (
                <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span>{v}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">시간별 체결</h4>
            {tradeLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : tradeItems.length > 0 ? (
              <div className="max-h-32 overflow-y-auto space-y-0.5">{tradeItems.slice(0, 8).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.time ?? '-'}</span><span>{r.price ?? '-'}</span><span>{r.qty ?? '-'}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">마스터</h4>
            {masterLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(masterInfo).length > 0 ? (
              <div className="grid grid-cols-2 gap-1 text-xs">{Object.entries(masterInfo).slice(0, 10).map(([k, v]) => (
                <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span>{String(v)}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
        </div>
      )}
    </div>
  )
}

function ElwLpPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: lpObData, isLoading: lpObLoading } = useLsElwLpOrderbook(symbol)
  const { data: lpPortData, isLoading: lpPortLoading } = useLsElwPortfolioLp(symbol)
  const { data: lpTrendData, isLoading: lpTrendLoading } = useKisElwLpTradeTrend(symbol)
  const lpObInfo = (lpObData ?? {}) as Record<string, string>
  const lpPortItems = (lpPortData ?? []) as Record<string, string>[]
  const lpTrendItems = (lpTrendData ?? []) as Record<string, string>[]
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="ELW 종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {symbol && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">LP 호가</h4>
            {lpObLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(lpObInfo).length > 0 ? (
              <div className="grid grid-cols-2 gap-1 text-xs">{Object.entries(lpObInfo).slice(0, 10).map(([k, v]) => (
                <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span>{v}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">LP 포트폴리오</h4>
            {lpPortLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : lpPortItems.length > 0 ? (
              <div className="max-h-32 overflow-y-auto space-y-0.5">{lpPortItems.slice(0, 8).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.code ?? '-'}</span><span>{r.name ?? '-'}</span><span>{r.qty ?? '-'}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">LP 매매 동향</h4>
            {lpTrendLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : lpTrendItems.length > 0 ? (
              <div className="max-h-32 overflow-y-auto space-y-0.5">{lpTrendItems.slice(0, 8).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                  <span className="text-muted-foreground">{r.date ?? '-'}</span>
                  <span className="text-red-500">{r.buy ?? '-'}</span>
                  <span className="text-blue-500">{r.sell ?? '-'}</span>
                </div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
        </div>
      )}
    </div>
  )
}

function ElwSensitivityPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: rankData, isLoading: rankLoading } = useKisElwSensitivityRank()
  const { data: invData, isLoading: invLoading } = useLsElwInvestInfo(symbol)
  const { data: cmpData, isLoading: cmpLoading } = useLsElwCompare(symbol)
  const { data: volData, isLoading: volLoading } = useKisElwVolatilityTrendDaily(symbol)
  const { data: udrlData, isLoading: udrlLoading } = useKisElwUdrlAssetPrice(symbol)
  const rankItems = (rankData ?? []) as Record<string, string>[]
  const invInfo = (invData ?? {}) as Record<string, string>
  const cmpItems = (cmpData ?? []) as Record<string, string>[]
  const volItems = (volData ?? []) as Record<string, string>[]
  const udrlInfo = (udrlData ?? {}) as Record<string, string>
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="ELW 종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      <Card><CardContent className="p-3">
        <h4 className="text-xs font-semibold mb-1">민감도 순위</h4>
        {rankLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : rankItems.length > 0 ? (
          <div className="max-h-36 overflow-y-auto space-y-0.5">{rankItems.slice(0, 10).map((r, i) => (
            <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
              <span>{r.hts_kor_isnm ?? '-'}</span>
              <Badge variant="outline" className="text-[10px]">{r.elw_pblc_type ?? '-'}</Badge>
              <span>{r.delta ?? '-'}</span>
            </div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">없음</p>}
      </CardContent></Card>
      {symbol && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">투자 정보</h4>
            {invLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(invInfo).length > 0 ? (
              <div className="space-y-0.5">{Object.entries(invInfo).slice(0, 6).map(([k, v]) => (
                <div key={k} className="flex justify-between text-xs border-b py-0.5"><span className="text-muted-foreground">{k}</span><span>{String(v)}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">ELW 비교</h4>
            {cmpLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : cmpItems.length > 0 ? (
              <div className="max-h-24 overflow-y-auto space-y-0.5">{cmpItems.slice(0, 5).map((r, i) => (
                <div key={i} className="text-xs border-b last:border-0 py-0.5"><span>{r.name ?? '-'}</span> <span>{r.price ?? '-'}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">변동성 추이</h4>
            {volLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : volItems.length > 0 ? (
              <div className="max-h-24 overflow-y-auto space-y-0.5">{volItems.slice(0, 5).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.date ?? '-'}</span><span>{r.iv ?? '-'}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">기초자산가</h4>
            {udrlLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(udrlInfo).length > 0 ? (
              <div className="space-y-0.5">{Object.entries(udrlInfo).slice(0, 6).map(([k, v]) => (
                <div key={k} className="flex justify-between text-xs border-b py-0.5"><span className="text-muted-foreground">{k}</span><span>{v}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
        </div>
      )}
    </div>
  )
}

export default function ElwSupplementary() {
  const [tab, setTab] = useState('orderbook')
  return (
    <Tabs value={tab} onValueChange={setTab}>
      <TabsList>
        <TabsTrigger value="orderbook">호가/체결</TabsTrigger>
        <TabsTrigger value="lp">LP분석</TabsTrigger>
        <TabsTrigger value="sensitivity">민감도/비교</TabsTrigger>
      </TabsList>
      <TabsContent value="orderbook" className="mt-3"><ElwOrderbookPanel /></TabsContent>
      <TabsContent value="lp" className="mt-3"><ElwLpPanel /></TabsContent>
      <TabsContent value="sensitivity" className="mt-3"><ElwSensitivityPanel /></TabsContent>
    </Tabs>
  )
}
