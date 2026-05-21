'use client'

import { useState } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Badge } from '@/components/ui/badge'
import { Loader2, RefreshCw, Search } from 'lucide-react'
import {
  useKisSellAvailable,
  useKisCreditByCompany,
  useKisDailyLoanTrans,
  useKisLendableByCompany,
  useKisProfitAssetIndex,
  useKisFuturesDeposit,
  useKisKsdListInfo,
  useKisKsdMandDeposit,
  useKisKsdPubOffer,
} from '@/lib/hooks/use-kis-queries'

function SellAvailablePanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data, isLoading } = useKisSellAvailable()
  // data may be array of records or a wrapped object — unwrap to flat record
  const info = (() => {
    if (!data) return {} as Record<string, string>
    if (Array.isArray(data) && data.length > 0) return data[0] as Record<string, string>
    const obj = data as Record<string, unknown>
    if (obj.output && typeof obj.output === 'object' && !Array.isArray(obj.output)) return obj.output as Record<string, string>
    if (Array.isArray(obj.output1) && obj.output1.length > 0) return obj.output1[0] as Record<string, string>
    return obj as Record<string, string>
  })()
  return (
    <Card><CardContent className="p-4">
      <h3 className="text-sm font-semibold mb-2">매도 가능 수량</h3>
      <div className="flex gap-2 mb-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {isLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : symbol && Object.keys(info).length > 0 ? (
        <div className="grid grid-cols-2 gap-1 text-xs">
          {Object.entries(info).filter(([, v]) => v !== null && v !== undefined && typeof v !== 'object').slice(0, 12).map(([k, v]) => (
            <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span className="font-medium">{String(v)}</span></div>
          ))}
        </div>
      ) : <p className="text-xs text-muted-foreground">{symbol ? '데이터 없음' : '종목코드 입력'}</p>}
    </CardContent></Card>
  )
}

function CreditLoanPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: creditData, isLoading: creditLoading } = useKisCreditByCompany(symbol)
  const { data: loanData, isLoading: loanLoading } = useKisDailyLoanTrans(symbol)
  const { data: lendData, isLoading: lendLoading } = useKisLendableByCompany(symbol)

  const toArray = (raw: unknown): Record<string, string>[] => {
    if (!raw) return []
    if (Array.isArray(raw)) return raw as Record<string, string>[]
    const obj = raw as Record<string, unknown>
    if (Array.isArray(obj.output1)) return obj.output1 as Record<string, string>[]
    if (Array.isArray(obj.output)) return obj.output as Record<string, string>[]
    return []
  }

  const creditItems = toArray(creditData)
  const loanItems = toArray(loanData)
  const lendItems = toArray(lendData)
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {symbol && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">신용 잔고 (증권사별)</h4>
            {creditLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : creditItems.length > 0 ? (
              <div className="max-h-40 overflow-y-auto space-y-0.5">
                {creditItems.slice(0, 10).map((r, i) => (
                  <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.name ?? '-'}</span><span>{r.balance ?? '-'}</span></div>
                ))}
              </div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">일별 대출/담보</h4>
            {loanLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : loanItems.length > 0 ? (
              <div className="max-h-40 overflow-y-auto space-y-0.5">
                {loanItems.slice(0, 10).map((r, i) => (
                  <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span className="text-muted-foreground">{r.date ?? '-'}</span><span>{r.amount ?? '-'}</span></div>
                ))}
              </div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">대차 가능 (증권사별)</h4>
            {lendLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : lendItems.length > 0 ? (
              <div className="max-h-40 overflow-y-auto space-y-0.5">
                {lendItems.slice(0, 10).map((r, i) => (
                  <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.name ?? '-'}</span><span>{r.available ?? '-'}</span></div>
                ))}
              </div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
        </div>
      )}
    </div>
  )
}

function ProfitIndexPanel() {
  const { data, isLoading, refetch } = useKisProfitAssetIndex()
  const { data: futData, isLoading: futLoading } = useKisFuturesDeposit()

  // Unwrap items: may be array directly or nested in {output1: [...]}
  const items = (() => {
    if (!data) return [] as Record<string, string>[]
    if (Array.isArray(data)) return data as Record<string, string>[]
    const obj = data as Record<string, unknown>
    if (Array.isArray(obj.output1)) return obj.output1 as Record<string, string>[]
    if (Array.isArray(obj.output)) return obj.output as Record<string, string>[]
    // Single record
    const primitives = Object.entries(obj).filter(([, v]) => typeof v !== 'object')
    if (primitives.length > 0) return [obj as Record<string, string>]
    return []
  })()

  // Unwrap futInfo: may be array, nested object, or flat record
  const futInfo = (() => {
    if (!futData) return {} as Record<string, string>
    if (Array.isArray(futData) && futData.length > 0) return futData[0] as Record<string, string>
    const obj = futData as Record<string, unknown>
    if (obj.output && typeof obj.output === 'object' && !Array.isArray(obj.output)) return obj.output as Record<string, string>
    if (Array.isArray(obj.output1) && obj.output1.length > 0) return obj.output1[0] as Record<string, string>
    if (Array.isArray(obj.output2) && obj.output2.length > 0) return obj.output2[0] as Record<string, string>
    const primitives = Object.entries(obj).filter(([, v]) => typeof v !== 'object')
    if (primitives.length > 0) return obj as Record<string, string>
    return {} as Record<string, string>
  })()
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
      <Card><CardContent className="p-4">
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-sm font-semibold">손익률/자산 지수</h3>
          <Button variant="ghost" size="icon" onClick={() => refetch()}><RefreshCw className="h-3.5 w-3.5" /></Button>
        </div>
        {isLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : items.length > 0 ? (
          <div className="space-y-1">{items.slice(0, 10).map((r, i) => (
            <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.name ?? r.label ?? '-'}</span><span className="font-medium">{r.value ?? '-'}</span></div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">데이터 없음</p>}
      </CardContent></Card>
      <Card><CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-2">선물/옵션 예수금</h3>
        {futLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : Object.keys(futInfo).length > 0 ? (
          <div className="grid grid-cols-2 gap-1 text-xs">
            {Object.entries(futInfo).filter(([, v]) => v !== null && v !== undefined && typeof v !== 'object').slice(0, 10).map(([k, v]) => (
              <div key={k} className="flex justify-between border-b py-0.5"><span className="text-muted-foreground">{k}</span><span className="font-medium">{v}</span></div>
            ))}
          </div>
        ) : <p className="text-xs text-muted-foreground">데이터 없음</p>}
      </CardContent></Card>
    </div>
  )
}

function KsdPanel() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: listData, isLoading: listLoading } = useKisKsdListInfo(symbol)
  const { data: mandData, isLoading: mandLoading } = useKisKsdMandDeposit(symbol)
  const { data: pubData, isLoading: pubLoading } = useKisKsdPubOffer(symbol)

  const toArray = (raw: unknown): Record<string, string>[] => {
    if (!raw) return []
    if (Array.isArray(raw)) return raw as Record<string, string>[]
    const obj = raw as Record<string, unknown>
    if (Array.isArray(obj.output1)) return obj.output1 as Record<string, string>[]
    if (Array.isArray(obj.output)) return obj.output as Record<string, string>[]
    return []
  }

  const listItems = toArray(listData)
  const mandItems = toArray(mandData)
  const pubItems = toArray(pubData)
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {!symbol ? <p className="text-xs text-muted-foreground text-center py-6">종목코드를 입력하세요</p> : (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
      <Card><CardContent className="p-3">
        <h4 className="text-xs font-semibold mb-1">KSD 기업정보</h4>
        {listLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : listItems.length > 0 ? (
          <div className="max-h-40 overflow-y-auto space-y-0.5">{listItems.slice(0, 10).map((r, i) => (
            <div key={i} className="text-xs border-b last:border-0 py-0.5">
              <span className="font-medium">{r.isin_name ?? r.name ?? '-'}</span>
              <Badge variant="secondary" className="ml-1 text-[10px]">{r.event_name ?? r.type ?? '-'}</Badge>
            </div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">없음</p>}
      </CardContent></Card>
      <Card><CardContent className="p-3">
        <h4 className="text-xs font-semibold mb-1">의무보유 정보</h4>
        {mandLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : mandItems.length > 0 ? (
          <div className="max-h-40 overflow-y-auto space-y-0.5">{mandItems.slice(0, 10).map((r, i) => (
            <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.name ?? '-'}</span><span>{r.lockup_date ?? '-'}</span></div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">없음</p>}
      </CardContent></Card>
      <Card><CardContent className="p-3">
        <h4 className="text-xs font-semibold mb-1">공모/사모 정보</h4>
        {pubLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : pubItems.length > 0 ? (
          <div className="max-h-40 overflow-y-auto space-y-0.5">{pubItems.slice(0, 10).map((r, i) => (
            <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5"><span>{r.name ?? '-'}</span><span>{r.offer_price ?? '-'}</span></div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">없음</p>}
      </CardContent></Card>
    </div>
      )}
    </div>
  )
}

export default function PortfolioSupplementary() {
  const [tab, setTab] = useState('sell')
  return (
    <Tabs value={tab} onValueChange={setTab}>
      <TabsList>
        <TabsTrigger value="sell">매도가능</TabsTrigger>
        <TabsTrigger value="credit">신용/대차</TabsTrigger>
        <TabsTrigger value="profit">수익률/예수금</TabsTrigger>
        <TabsTrigger value="ksd">KSD정보</TabsTrigger>
      </TabsList>
      <TabsContent value="sell" className="mt-3"><SellAvailablePanel /></TabsContent>
      <TabsContent value="credit" className="mt-3"><CreditLoanPanel /></TabsContent>
      <TabsContent value="profit" className="mt-3"><ProfitIndexPanel /></TabsContent>
      <TabsContent value="ksd" className="mt-3"><KsdPanel /></TabsContent>
    </Tabs>
  )
}
