'use client'

import { useState } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Loader2, RefreshCw, Search } from 'lucide-react'
import { kisPrice, kisRate } from '@/lib/utils'
import {
  useLsAllStockChart,
  useLsMultiTime,
  useLsStockMaster,
  useLsStockSearch,
} from '@/lib/hooks/use-ls-queries'
import {
  useKisVolatilityTrendDaily,
  useKisSensitivityTrendDaily,
  useKisMultiPrice,
} from '@/lib/hooks/use-kis-queries'

function AllStockChartPanel() {
  const { data, isLoading, refetch } = useLsAllStockChart()
  const items = (data ?? []) as Record<string, string>[]
  return (
    <Card><CardContent className="p-4">
      <div className="flex items-center justify-between mb-2">
        <h3 className="text-sm font-semibold">전종목 차트 (LS)</h3>
        <Button variant="ghost" size="icon" onClick={() => refetch()}><RefreshCw className="h-3.5 w-3.5" /></Button>
      </div>
      {isLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : items.length > 0 ? (
        <div className="max-h-48 overflow-y-auto space-y-0.5">
          {items.slice(0, 20).map((r, i) => (
            <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
              <span className="font-medium">{r.name ?? r.code ?? '-'}</span>
              <span>{r.price ?? r.close ?? '-'}</span>
              <span className={Number(r.change ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}>{r.change ?? '-'}%</span>
            </div>
          ))}
        </div>
      ) : <p className="text-xs text-muted-foreground">데이터 없음</p>}
    </CardContent></Card>
  )
}

function MultiMonitorPanel() {
  const [symbols, setSymbols] = useState('')
  const [input, setInput] = useState('')
  const { data: multiData, isLoading: multiLoading } = useLsMultiTime(symbols)
  const { data: multiPriceData, isLoading: multiPriceLoading } = useKisMultiPrice(symbols)
  const multiItems = (multiData ?? []) as Record<string, string>[]
  const multiPriceItems = (multiPriceData ?? []) as Record<string, string>[]
  return (
    <Card><CardContent className="p-4">
      <h3 className="text-sm font-semibold mb-2">복수종목 모니터링</h3>
      <div className="flex gap-2 mb-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbols(input.trim())} placeholder="종목코드 (콤마 구분)" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbols(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {symbols && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div>
            <h4 className="text-xs font-medium mb-1">LS 복수시세</h4>
            {multiLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : multiItems.length > 0 ? (
              <div className="max-h-40 overflow-y-auto space-y-0.5">{multiItems.map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                  <span>{r.code ?? '-'}</span><span>{r.price ?? '-'}</span><span className={Number(r.change ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}>{r.change ?? '-'}</span>
                </div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </div>
          <div>
            <h4 className="text-xs font-medium mb-1">KIS 복수종목</h4>
            {multiPriceLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : multiPriceItems.length > 0 ? (
              <div className="max-h-40 overflow-y-auto space-y-0.5">{multiPriceItems.map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                  <span>{r.hts_kor_isnm ?? '-'}</span><span>{kisPrice(r.stck_prpr)}</span><span className={Number(r.prdy_ctrt ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}>{kisRate(r.prdy_ctrt)}</span>
                </div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </div>
        </div>
      )}
    </CardContent></Card>
  )
}

function VolatilitySensitivityPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: volData, isLoading: volLoading } = useKisVolatilityTrendDaily(symbol)
  const { data: senData, isLoading: senLoading } = useKisSensitivityTrendDaily(symbol)
  const volItems = (volData ?? []) as Record<string, string>[]
  const senItems = (senData ?? []) as Record<string, string>[]
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {symbol && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">변동성 추이 (일)</h4>
            {volLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : volItems.length > 0 ? (
              <div className="max-h-40 overflow-y-auto space-y-0.5">{volItems.slice(0, 10).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                  <span className="text-muted-foreground">{r.stck_bsop_date ?? '-'}</span>
                  <span>{r.hv ?? r.volatility ?? '-'}</span>
                </div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">민감도 추이 (일)</h4>
            {senLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : senItems.length > 0 ? (
              <div className="max-h-40 overflow-y-auto space-y-0.5">{senItems.slice(0, 10).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                  <span className="text-muted-foreground">{r.stck_bsop_date ?? '-'}</span>
                  <span>{r.beta ?? r.sensitivity ?? '-'}</span>
                </div>
              ))}</div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
        </div>
      )}
    </div>
  )
}

function StockSearchPanel() {
  const [keyword, setKeyword] = useState('')
  const [input, setInput] = useState('')
  const { data: searchData, isLoading: searchLoading } = useLsStockSearch(keyword)
  const searchItems = (searchData ?? []) as Record<string, string>[]
  const [symbol, setSymbol] = useState('')
  const { data: masterData, isLoading: masterLoading } = useLsStockMaster()
  const masterInfo = (masterData ?? {}) as Record<string, string>
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
      <Card><CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-2">종목 검색 (LS)</h3>
        <div className="flex gap-2 mb-2">
          <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setKeyword(input.trim())} placeholder="종목명/코드" className="text-xs h-8" />
          <Button size="sm" onClick={() => setKeyword(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
        </div>
        {searchLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : searchItems.length > 0 ? (
          <div className="max-h-48 overflow-y-auto space-y-0.5">{searchItems.slice(0, 15).map((r, i) => (
            <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5 cursor-pointer hover:bg-muted/50" onClick={() => setSymbol(r.code ?? r.shcode ?? '')}>
              <span>{r.name ?? r.hname ?? '-'}</span><span className="text-muted-foreground">{r.code ?? r.shcode ?? '-'}</span>
            </div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">{keyword ? '결과 없음' : '검색어 입력'}</p>}
      </CardContent></Card>
      <Card><CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-2">종목 마스터</h3>
        {masterLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : symbol && Object.keys(masterInfo).length > 0 ? (
          <div className="grid grid-cols-2 gap-1 text-xs">
            {Object.entries(masterInfo).slice(0, 16).map(([k, v]) => (
              <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span className="font-medium">{String(v)}</span></div>
            ))}
          </div>
        ) : <p className="text-xs text-muted-foreground">{symbol ? '데이터 없음' : '좌측에서 종목 선택'}</p>}
      </CardContent></Card>
    </div>
  )
}

export default function StrategySupplementary() {
  const [tab, setTab] = useState('all-chart')
  return (
    <Tabs value={tab} onValueChange={setTab}>
      <TabsList>
        <TabsTrigger value="all-chart">전종목차트</TabsTrigger>
        <TabsTrigger value="multi">복수종목</TabsTrigger>
        <TabsTrigger value="volatility">변동성/민감도</TabsTrigger>
        <TabsTrigger value="search">종목검색</TabsTrigger>
      </TabsList>
      <TabsContent value="all-chart" className="mt-3"><AllStockChartPanel /></TabsContent>
      <TabsContent value="multi" className="mt-3"><MultiMonitorPanel /></TabsContent>
      <TabsContent value="volatility" className="mt-3"><VolatilitySensitivityPanel /></TabsContent>
      <TabsContent value="search" className="mt-3"><StockSearchPanel /></TabsContent>
    </Tabs>
  )
}
