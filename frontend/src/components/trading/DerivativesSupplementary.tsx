'use client'

import { useState } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Badge } from '@/components/ui/badge'
import { Loader2, Search } from 'lucide-react'
import {
  useLsFuturesTimeTrade,
  useLsFuturesSpread,
  useLsOptionVolumeRank,
  useLsOptionCallput,
  useLsOptionMaster,
  useLsFuturesMinute,
  useLsFuturesCodes,
  useLsFuturesDailyChart,
  useLsFuturesTickChart,
  useLsFuturesMinuteChart,
  useLsOptionSensitivityChart,
} from '@/lib/hooks/use-ls-queries'
import {
  useKisFuturesAsking,
  useKisFuturesExpPrice,
  useKisFuturesNgtBalance,
  useKisFuturesCcnl,
  useKisFuturesDisplayBoardFutures,
  useKisFuturesDisplayBoardOptions,
} from '@/lib/hooks/use-kis-queries'

function FuturesAskingPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: askData, isLoading: askLoading } = useKisFuturesAsking(symbol)
  const { data: expData, isLoading: expLoading } = useKisFuturesExpPrice(symbol)
  const { data: ccnlData, isLoading: ccnlLoading } = useKisFuturesCcnl()
  const askInfo = (askData ?? {}) as Record<string, string>
  const expInfo = (expData ?? {}) as Record<string, string>
  const ccnlItems = (ccnlData ?? []) as Record<string, string>[]
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="선물종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {symbol && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">선물 호가</h4>
            {askLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(askInfo).length > 0 ? (
              <div className="grid grid-cols-2 gap-1 text-xs">{Object.entries(askInfo).slice(0, 10).map(([k, v]) => (
                <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span>{v}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">예상 체결가</h4>
            {expLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(expInfo).length > 0 ? (
              <div className="grid grid-cols-2 gap-1 text-xs">{Object.entries(expInfo).slice(0, 8).map(([k, v]) => (
                <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span>{v}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">체결 내역</h4>
            {ccnlLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : ccnlItems.length > 0 ? (
              <div className="max-h-32 overflow-y-auto space-y-0.5">{ccnlItems.slice(0, 8).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.time ?? '-'}</span><span>{r.price ?? '-'}</span><span>{r.qty ?? '-'}</span></div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
        </div>
      )}
    </div>
  )
}

function SpreadCallputPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: spreadData, isLoading: spreadLoading } = useLsFuturesSpread(symbol)
  const { data: callputData, isLoading: callputLoading } = useLsOptionCallput()
  const { data: timeData, isLoading: timeLoading } = useLsFuturesTimeTrade(symbol)
  const spreadItems = (spreadData ?? []) as Record<string, string>[]
  const callputInfo = (callputData ?? {}) as Record<string, string>
  const timeItems = (timeData ?? []) as Record<string, string>[]
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="선물종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <Card><CardContent className="p-3">
          <h4 className="text-xs font-semibold mb-1">스프레드</h4>
          {spreadLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : spreadItems.length > 0 ? (
            <div className="max-h-32 overflow-y-auto space-y-0.5">{spreadItems.slice(0, 8).map((r, i) => (
              <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.name ?? '-'}</span><span>{r.spread ?? '-'}</span></div>
            ))}</div>
          ) : <p className="text-xs text-muted-foreground">없음</p>}
        </CardContent></Card>
        <Card><CardContent className="p-3">
          <h4 className="text-xs font-semibold mb-1">콜/풋 비율</h4>
          {callputLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(callputInfo).length > 0 ? (
            <div className="grid grid-cols-2 gap-1 text-xs">{Object.entries(callputInfo).slice(0, 8).map(([k, v]) => (
              <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span>{String(v)}</span></div>
            ))}</div>
          ) : <p className="text-xs text-muted-foreground">없음</p>}
        </CardContent></Card>
        <Card><CardContent className="p-3">
          <h4 className="text-xs font-semibold mb-1">시간별 체결</h4>
          {timeLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : timeItems.length > 0 ? (
            <div className="max-h-32 overflow-y-auto space-y-0.5">{timeItems.slice(0, 8).map((r, i) => (
              <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.time ?? '-'}</span><span>{r.price ?? '-'}</span><span>{r.qty ?? '-'}</span></div>
            ))}</div>
          ) : <p className="text-xs text-muted-foreground">없음</p>}
        </CardContent></Card>
      </div>
    </div>
  )
}

function OptionAnalysisPanel() {
  const { data: volData, isLoading: volLoading } = useLsOptionVolumeRank()
  const { data: masterData, isLoading: masterLoading } = useLsOptionMaster()
  const { data: sensData, isLoading: sensLoading } = useLsOptionSensitivityChart()
  const volItems = (volData ?? []) as Record<string, string>[]
  const masterItems = (masterData ?? []) as Record<string, string>[]
  const sensItems = (sensData ?? []) as Record<string, string>[]
  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
      <Card><CardContent className="p-3">
        <h4 className="text-xs font-semibold mb-1">옵션 거래량 순위</h4>
        {volLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : volItems.length > 0 ? (
          <div className="max-h-40 overflow-y-auto space-y-0.5">{volItems.slice(0, 10).map((r, i) => (
            <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
              <span>{r.code ?? '-'}</span><Badge variant="outline" className="text-[10px]">{r.type ?? '-'}</Badge><span>{r.volume ?? '-'}</span>
            </div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">없음</p>}
      </CardContent></Card>
      <Card><CardContent className="p-3">
        <h4 className="text-xs font-semibold mb-1">옵션 마스터</h4>
        {masterLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : masterItems.length > 0 ? (
          <div className="max-h-40 overflow-y-auto space-y-0.5">{masterItems.slice(0, 10).map((r, i) => (
            <div key={i} className="text-xs border-b last:border-0 py-0.5"><span className="font-medium">{r.name ?? r.code ?? '-'}</span> <span className="text-muted-foreground">{r.expire ?? '-'}</span></div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">없음</p>}
      </CardContent></Card>
      <Card><CardContent className="p-3">
        <h4 className="text-xs font-semibold mb-1">민감도 차트</h4>
        {sensLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : sensItems.length > 0 ? (
          <div className="max-h-40 overflow-y-auto space-y-0.5">{sensItems.slice(0, 10).map((r, i) => (
            <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.strike ?? '-'}</span><span>{r.delta ?? '-'}</span><span>{r.gamma ?? '-'}</span></div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">없음</p>}
      </CardContent></Card>
    </div>
  )
}

function NightFuturesPanel() {
  const { data: ngtData, isLoading: ngtLoading } = useKisFuturesNgtBalance()
  const { data: boardFData, isLoading: boardFLoading } = useKisFuturesDisplayBoardFutures()
  const { data: boardOData, isLoading: boardOLoading } = useKisFuturesDisplayBoardOptions()
  const { data: codesData, isLoading: codesLoading } = useLsFuturesCodes()
  const ngtItems = (ngtData ?? []) as Record<string, string>[]
  const boardFItems = (boardFData ?? []) as Record<string, string>[]
  const boardOItems = (boardOData ?? []) as Record<string, string>[]
  const codesItems = (codesData ?? []) as Record<string, string>[]
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
      <Card><CardContent className="p-3">
        <h4 className="text-xs font-semibold mb-1">야간선물 잔고</h4>
        {ngtLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : ngtItems.length > 0 ? (
          <div className="max-h-36 overflow-y-auto space-y-0.5">{ngtItems.slice(0, 8).map((r, i) => (
            <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.pdno ?? '-'}</span><span>{r.qty ?? '-'}</span><span>{r.pnl ?? '-'}</span></div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">없음</p>}
      </CardContent></Card>
      <Card><CardContent className="p-3">
        <h4 className="text-xs font-semibold mb-1">선물 종목코드</h4>
        {codesLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : codesItems.length > 0 ? (
          <div className="max-h-36 overflow-y-auto space-y-0.5">{codesItems.slice(0, 10).map((r, i) => (
            <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.code ?? r.shcode ?? '-'}</span><span>{r.name ?? r.hname ?? '-'}</span></div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">없음</p>}
      </CardContent></Card>
      <Card><CardContent className="p-3">
        <h4 className="text-xs font-semibold mb-1">선물 전광판</h4>
        {boardFLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : boardFItems.length > 0 ? (
          <div className="max-h-36 overflow-y-auto space-y-0.5">{boardFItems.slice(0, 8).map((r, i) => (
            <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.name ?? '-'}</span><span>{r.price ?? '-'}</span><span className={Number(r.change ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}>{r.change ?? '-'}</span></div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">없음</p>}
      </CardContent></Card>
      <Card><CardContent className="p-3">
        <h4 className="text-xs font-semibold mb-1">옵션 전광판</h4>
        {boardOLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : boardOItems.length > 0 ? (
          <div className="max-h-36 overflow-y-auto space-y-0.5">{boardOItems.slice(0, 8).map((r, i) => (
            <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.name ?? '-'}</span><span>{r.price ?? '-'}</span><span>{r.volume ?? '-'}</span></div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">없음</p>}
      </CardContent></Card>
    </div>
  )
}

export default function DerivativesSupplementary() {
  const [tab, setTab] = useState('asking')
  return (
    <Tabs value={tab} onValueChange={setTab}>
      <TabsList>
        <TabsTrigger value="asking">호가/체결</TabsTrigger>
        <TabsTrigger value="spread">스프레드</TabsTrigger>
        <TabsTrigger value="option">옵션분석</TabsTrigger>
        <TabsTrigger value="night">야간/전광판</TabsTrigger>
      </TabsList>
      <TabsContent value="asking" className="mt-3"><FuturesAskingPanel /></TabsContent>
      <TabsContent value="spread" className="mt-3"><SpreadCallputPanel /></TabsContent>
      <TabsContent value="option" className="mt-3"><OptionAnalysisPanel /></TabsContent>
      <TabsContent value="night" className="mt-3"><NightFuturesPanel /></TabsContent>
    </Tabs>
  )
}
