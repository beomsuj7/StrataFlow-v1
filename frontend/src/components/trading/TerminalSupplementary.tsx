'use client'

import { useState } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Loader2, Search } from 'lucide-react'
import { formatStockLabel, kisPrice } from '@/lib/utils'
import {
  useLsMinutePrice,
  useLsDailyTick,
  useLsPeriodPrice,
  useLsPriceTimeseries,
  useLsAfterHoursSingle,
  useLsLimitPrices,
  useLsNearLimit,
  useLsPriceBand,
} from '@/lib/hooks/use-ls-queries'
import {
  useKisDailyTradeVolume,
  useKisPbarTratio,
  useKisCaptureUplow,
} from '@/lib/hooks/use-kis-queries'

function LimitPricesPanel() {
  const { data: limitData, isLoading: limitLoading } = useLsLimitPrices()
  const { data: nearData, isLoading: nearLoading } = useLsNearLimit()
  const { data: uplowData, isLoading: uplowLoading } = useKisCaptureUplow()
  const limitItems = (limitData ?? []) as Record<string, string>[]
  const nearItems = (nearData ?? []) as Record<string, string>[]
  const uplowItems = (uplowData ?? []) as Record<string, string>[]

  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="p-4">
          <h3 className="text-sm font-semibold mb-2">상하한가 종목</h3>
          {limitLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : limitItems.length > 0 ? (
            <div className="max-h-40 overflow-y-auto space-y-1">
              {limitItems.slice(0, 15).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                  <span>{r.name ? formatStockLabel(r.name, r.symbol) : (r.symbol ?? '-')}</span>
                  <span className={Number(r.rate ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}>{r.price ?? '-'} ({r.rate ?? '-'}%)</span>
                </div>
              ))}
            </div>
          ) : <p className="text-xs text-muted-foreground">데이터 없음</p>}
        </CardContent>
      </Card>
      <Card>
        <CardContent className="p-4">
          <h3 className="text-sm font-semibold mb-2">상하한 근접 종목</h3>
          {nearLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : nearItems.length > 0 ? (
            <div className="max-h-40 overflow-y-auto space-y-1">
              {nearItems.slice(0, 15).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                  <span>{r.name ? formatStockLabel(r.name, r.symbol) : (r.symbol ?? '-')}</span>
                  <span>{r.price ?? '-'} ({r.rate ?? '-'}%)</span>
                </div>
              ))}
            </div>
          ) : <p className="text-xs text-muted-foreground">데이터 없음</p>}
        </CardContent>
      </Card>
      <Card>
        <CardContent className="p-4">
          <h3 className="text-sm font-semibold mb-2">KIS 상하한가 포착</h3>
          {uplowLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : uplowItems.length > 0 ? (
            <div className="max-h-40 overflow-y-auto space-y-1">
              {uplowItems.slice(0, 15).map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                  <span>{r.hts_kor_isnm ?? r.stck_shrn_iscd ?? '-'}</span>
                  <span>{kisPrice(r.stck_prpr)}</span>
                </div>
              ))}
            </div>
          ) : <p className="text-xs text-muted-foreground">데이터 없음</p>}
        </CardContent>
      </Card>
    </div>
  )
}

function PriceDetailPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: minuteData, isLoading: minLoading } = useLsMinutePrice(symbol)
  const { data: tickData, isLoading: tickLoading } = useLsDailyTick(symbol)
  const { data: periodData, isLoading: periodLoading } = useLsPeriodPrice(symbol)
  const { data: tsData, isLoading: tsLoading } = useLsPriceTimeseries(symbol)
  const { data: bandData, isLoading: bandLoading } = useLsPriceBand(symbol)
  const { data: volData, isLoading: volLoading } = useKisDailyTradeVolume(symbol)
  const { data: pbarData, isLoading: pbarLoading } = useKisPbarTratio()

  const renderList = (items: unknown, loading: boolean) => {
    if (loading) return <Loader2 className="h-4 w-4 animate-spin" />
    const arr = (items ?? []) as Record<string, string>[]
    return arr.length > 0 ? (
      <div className="max-h-32 overflow-y-auto space-y-0.5">
        {arr.slice(0, 10).map((r, i) => (
          <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
            <span className="text-muted-foreground">{r.time ?? r.date ?? r.price_band ?? '-'}</span>
            <span className="font-mono">{r.price ?? r.close ?? r.value ?? '-'}</span>
            <span className="text-muted-foreground">{r.volume ?? r.vol ?? r.ratio ?? '-'}</span>
          </div>
        ))}
      </div>
    ) : <p className="text-xs text-muted-foreground">데이터 없음</p>
  }

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">상세 시세 분석</h3>
        <div className="flex gap-2 mb-3">
          <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="종목코드" className="text-xs h-8" />
          <Button size="sm" onClick={() => setSymbol(input.trim())} disabled={!input.trim()}><Search className="h-3.5 w-3.5" /></Button>
        </div>
        {symbol && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div><h4 className="text-xs font-medium mb-1">분별 체결가</h4>{renderList(minuteData, minLoading)}</div>
            <div><h4 className="text-xs font-medium mb-1">일별 틱</h4>{renderList(tickData, tickLoading)}</div>
            <div><h4 className="text-xs font-medium mb-1">기간별 시세</h4>{renderList(periodData, periodLoading)}</div>
            <div><h4 className="text-xs font-medium mb-1">시계열</h4>{renderList(tsData, tsLoading)}</div>
            <div><h4 className="text-xs font-medium mb-1">가격대별 비중</h4>{renderList(bandData, bandLoading)}</div>
            <div><h4 className="text-xs font-medium mb-1">거래량 상세</h4>{renderList(volData, volLoading)}</div>
          </div>
        )}
        <div className="mt-3">
          <h4 className="text-xs font-medium mb-1">가격대별 거래비중 (전체)</h4>
          {renderList(pbarData, pbarLoading)}
        </div>
      </CardContent>
    </Card>
  )
}

function AfterHoursPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data, isLoading } = useLsAfterHoursSingle(symbol)
  const price = data as Record<string, string> | undefined

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">시간외 단일가</h3>
        <div className="flex gap-2 mb-3">
          <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="종목코드" className="text-xs h-8" />
          <Button size="sm" onClick={() => setSymbol(input.trim())} disabled={!input.trim()}><Search className="h-3.5 w-3.5" /></Button>
        </div>
        {isLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : price ? (
          <div className="grid grid-cols-2 gap-2 text-xs">
            {Object.entries(price).slice(0, 8).map(([k, v]) => (
              <div key={k} className="flex justify-between"><span className="text-muted-foreground">{k}</span><span>{String(v)}</span></div>
            ))}
          </div>
        ) : symbol ? <p className="text-xs text-muted-foreground">데이터 없음</p> : null}
      </CardContent>
    </Card>
  )
}

export default function TerminalSupplementary() {
  const [tab, setTab] = useState('limits')
  return (
    <Tabs value={tab} onValueChange={setTab}>
      <TabsList>
        <TabsTrigger value="limits">상하한가</TabsTrigger>
        <TabsTrigger value="detail">상세시세</TabsTrigger>
        <TabsTrigger value="afterhours">시간외단일가</TabsTrigger>
      </TabsList>
      <TabsContent value="limits" className="mt-3"><LimitPricesPanel /></TabsContent>
      <TabsContent value="detail" className="mt-3"><PriceDetailPanel /></TabsContent>
      <TabsContent value="afterhours" className="mt-3"><AfterHoursPanel /></TabsContent>
    </Tabs>
  )
}
