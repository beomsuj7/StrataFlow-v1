'use client'

import { useState, useCallback } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Search, RefreshCw, Loader2 } from 'lucide-react'
import { kisPrice, kisVol, kisNum } from '@/lib/utils'
import {
  useKisBondPrice,
  useKisBondBalance,
  useKisBondBuy,
  useKisBondSell,
  useKisBondAsking,
  useKisBondDailyChart,
  useKisBondIssueInfo,
} from '@/lib/hooks/use-kis-queries'
import { kisBondApi } from '@/lib/api/kis'
import { useQuery } from '@tanstack/react-query'

function BondPriceSection() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data, isLoading } = useKisBondPrice(symbol)
  const price = data as Record<string, string> | undefined

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">채권 시세 조회</h3>
        <div className="flex gap-2 mb-3">
          <Input
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())}
            placeholder="채권 종목코드 입력"
            className="text-xs h-8"
          />
          <Button size="sm" onClick={() => setSymbol(input.trim())} disabled={!input.trim()}>
            <Search className="h-3.5 w-3.5 mr-1" />조회
          </Button>
        </div>
        {isLoading ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : price && Object.keys(price).length > 0 ? (
          <div className="grid grid-cols-2 gap-2 text-xs">
            <div>현재가: <span className="font-semibold">{kisPrice(price.bond_prpr)}</span></div>
            <div>수익률: <span className="font-semibold">{kisNum(price.bond_yield).toFixed(2)}%</span></div>
            <div>전일대비: {kisPrice(price.prdy_vrss)}</div>
            <div>거래량: {kisVol(price.acml_vol)}</div>
            <div>시가: {kisPrice(price.bond_oprc)}</div>
            <div>고가: {kisPrice(price.bond_hgpr)}</div>
            <div>저가: {kisPrice(price.bond_lwpr)}</div>
            <div>액면가: {kisPrice(price.papr)}</div>
          </div>
        ) : symbol ? (
          <p className="text-xs text-muted-foreground">데이터 없음</p>
        ) : (
          <p className="text-xs text-muted-foreground">채권 종목코드를 입력해주세요</p>
        )}
      </CardContent>
    </Card>
  )
}

function BondSearchSection() {
  const [keyword, setKeyword] = useState('')
  const [searchTerm, setSearchTerm] = useState('')
  const { data, isLoading } = useQuery({
    queryKey: ['kis', 'bond', 'search', searchTerm],
    queryFn: () => kisBondApi.searchBond(searchTerm),
    enabled: searchTerm.length >= 2,
    staleTime: 60_000,
  })
  const results = (data ?? []) as Record<string, string>[]

  const handleSearch = useCallback(() => {
    if (keyword.trim().length >= 2) setSearchTerm(keyword.trim())
  }, [keyword])

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">채권 검색</h3>
        <div className="flex gap-2 mb-3">
          <Input
            value={keyword}
            onChange={e => setKeyword(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && handleSearch()}
            placeholder="채권명 검색..."
            className="text-xs h-8"
          />
          <Button size="sm" onClick={handleSearch} disabled={keyword.trim().length < 2}>
            <Search className="h-3.5 w-3.5" />
          </Button>
        </div>
        {isLoading && <div className="flex justify-center py-4"><Loader2 className="h-4 w-4 animate-spin" /></div>}
        {results.length > 0 && (
          <div className="max-h-80 overflow-y-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-background border-b">
                <tr>
                  <th className="text-left py-1.5 px-2">종목코드</th>
                  <th className="text-left py-1.5 px-2">종목명</th>
                  <th className="text-right py-1.5 px-2">수익률</th>
                  <th className="text-right py-1.5 px-2">만기일</th>
                </tr>
              </thead>
              <tbody>
                {results.map((r, i) => (
                  <tr key={i} className="border-b last:border-0 hover:bg-muted/50">
                    <td className="py-1.5 px-2 font-medium">{r.pdno ?? r.bond_code ?? '-'}</td>
                    <td className="py-1.5 px-2">{r.prdt_name ?? r.bond_name ?? '-'}</td>
                    <td className="py-1.5 px-2 text-right">{r.bond_yield ?? '-'}%</td>
                    <td className="py-1.5 px-2 text-right text-muted-foreground">{r.expd_dt ?? '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function BondBalanceSection() {
  const { data, isLoading, refetch } = useKisBondBalance()
  const items = (data ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold">채권 보유 잔고</h3>
          <Button variant="ghost" size="icon" onClick={() => refetch()}>
            <RefreshCw className="h-3.5 w-3.5" />
          </Button>
        </div>
        {isLoading ? (
          <div className="flex justify-center py-8"><Loader2 className="h-5 w-5 animate-spin" /></div>
        ) : items.length === 0 ? (
          <p className="text-xs text-muted-foreground text-center py-4">보유 채권 없음</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="border-b">
                <tr>
                  <th className="text-left py-1.5 px-2">종목명</th>
                  <th className="text-right py-1.5 px-2">보유수량</th>
                  <th className="text-right py-1.5 px-2">평가금액</th>
                  <th className="text-right py-1.5 px-2">평가손익</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item, i) => (
                  <tr key={i} className="border-b last:border-0">
                    <td className="py-1.5 px-2 font-medium">{item.prdt_name ?? '-'}</td>
                    <td className="py-1.5 px-2 text-right">{kisVol(item.hldg_qty, '0')}</td>
                    <td className="py-1.5 px-2 text-right">{kisPrice(item.evlu_amt, '0')}</td>
                    <td className={`py-1.5 px-2 text-right ${Number(item.evlu_pfls_amt ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}`}>
                      {kisPrice(item.evlu_pfls_amt, '0')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function BondTradingSection() {
  const [bondCode, setBondCode] = useState('')
  const [qty, setQty] = useState('')
  const [price, setPrice] = useState('')
  const bondBuy = useKisBondBuy()
  const bondSell = useKisBondSell()

  const handleOrder = (side: 'buy' | 'sell') => {
    if (!bondCode.trim() || !qty || !price) return
    const body = { PDNO: bondCode.trim(), ORD_QTY: qty, ORD_UNPR: price }
    const mutation = side === 'buy' ? bondBuy : bondSell
    mutation.mutate(body)
  }

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">채권 매매</h3>
        <div className="space-y-2">
          <Input value={bondCode} onChange={e => setBondCode(e.target.value)} placeholder="채권 종목코드" className="text-xs h-8" />
          <div className="flex gap-2">
            <Input value={qty} onChange={e => setQty(e.target.value)} placeholder="수량" type="number" className="text-xs h-8" />
            <Input value={price} onChange={e => setPrice(e.target.value)} placeholder="단가" type="number" className="text-xs h-8" />
          </div>
          <div className="flex gap-2">
            <Button size="sm" variant="destructive" className="flex-1 text-xs" onClick={() => handleOrder('buy')} disabled={bondBuy.isPending}>
              {bondBuy.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : '매수'}
            </Button>
            <Button size="sm" variant="default" className="flex-1 text-xs" onClick={() => handleOrder('sell')} disabled={bondSell.isPending}>
              {bondSell.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : '매도'}
            </Button>
          </div>
          {bondBuy.isSuccess && <p className="text-xs text-green-600">매수 주문 전송 완료</p>}
          {bondSell.isSuccess && <p className="text-xs text-green-600">매도 주문 전송 완료</p>}
          {(bondBuy.isError || bondSell.isError) && <p className="text-xs text-destructive">주문 실패</p>}
        </div>
      </CardContent>
    </Card>
  )
}

function BondAskingSection() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data, isLoading } = useKisBondAsking(symbol)
  const asking = data as Record<string, string> | undefined

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">채권 호가</h3>
        <div className="flex gap-2 mb-3">
          <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="채권 종목코드" className="text-xs h-8" />
          <Button size="sm" onClick={() => setSymbol(input.trim())} disabled={!input.trim()}><Search className="h-3.5 w-3.5" /></Button>
        </div>
        {isLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : asking && Object.keys(asking).length > 0 ? (
          <div className="space-y-2">
            <div className="grid grid-cols-2 gap-1 text-xs">
              {[1,2,3,4,5].map(n => {
                const askP = asking[`askp${n}`] || asking[`seln_unpr${n}`]
                const bidP = asking[`bidp${n}`] || asking[`buy_unpr${n}`]
                const askQ = asking[`askp_rsqn${n}`] || asking[`seln_rsqn${n}`]
                const bidQ = asking[`bidp_rsqn${n}`] || asking[`buy_rsqn${n}`]
                return (
                  <div key={n} className="contents">
                    <div className="flex justify-between bg-blue-50 dark:bg-blue-950/20 px-2 py-0.5 rounded">
                      <span className="text-blue-600">{askP || '-'}</span>
                      <span className="font-mono">{askQ || '-'}</span>
                    </div>
                    <div className="flex justify-between bg-red-50 dark:bg-red-950/20 px-2 py-0.5 rounded">
                      <span className="text-red-600">{bidP || '-'}</span>
                      <span className="font-mono">{bidQ || '-'}</span>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        ) : symbol ? <p className="text-xs text-muted-foreground">호가 데이터 없음</p> : <p className="text-xs text-muted-foreground">종목코드를 입력하세요</p>}
      </CardContent>
    </Card>
  )
}

function BondDailyChartSection() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data, isLoading } = useKisBondDailyChart(symbol)
  const rows = Array.isArray(data) ? data : (data as Record<string, unknown>)?.output1 ? (data as Record<string, unknown[]>).output1 : []

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">채권 일별 차트</h3>
        <div className="flex gap-2 mb-3">
          <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="채권 종목코드" className="text-xs h-8" />
          <Button size="sm" onClick={() => setSymbol(input.trim())} disabled={!input.trim()}><Search className="h-3.5 w-3.5" /></Button>
        </div>
        {isLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : (rows as Record<string, string>[]).length > 0 ? (
          <div className="max-h-60 overflow-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-background border-b">
                <tr><th className="py-1 px-1.5 text-left">일자</th><th className="py-1 px-1.5 text-right">종가</th><th className="py-1 px-1.5 text-right">수익률</th><th className="py-1 px-1.5 text-right">거래량</th></tr>
              </thead>
              <tbody>
                {(rows as Record<string, string>[]).slice(0, 30).map((r, i) => (
                  <tr key={i} className="border-b last:border-0"><td className="py-1 px-1.5">{r.stck_bsop_date || r.date || '-'}</td><td className="py-1 px-1.5 text-right font-mono">{kisPrice(r.bond_clpr || r.close)}</td><td className="py-1 px-1.5 text-right font-mono">{kisNum(r.bond_yield).toFixed(2)}%</td><td className="py-1 px-1.5 text-right font-mono">{kisVol(r.acml_vol || r.vol)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : symbol ? <p className="text-xs text-muted-foreground">차트 데이터 없음</p> : <p className="text-xs text-muted-foreground">종목코드를 입력하세요</p>}
      </CardContent>
    </Card>
  )
}

function BondIssueInfoSection() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data, isLoading } = useKisBondIssueInfo(symbol)
  const info = data as Record<string, string> | undefined

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">채권 발행 정보</h3>
        <div className="flex gap-2 mb-3">
          <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="채권 종목코드" className="text-xs h-8" />
          <Button size="sm" onClick={() => setSymbol(input.trim())} disabled={!input.trim()}><Search className="h-3.5 w-3.5" /></Button>
        </div>
        {isLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : info && Object.keys(info).length > 0 ? (
          <div className="grid grid-cols-2 gap-2 text-xs">
            {info.prdt_name && <div className="col-span-2"><span className="text-muted-foreground">채권명</span> <span className="font-semibold ml-1">{info.prdt_name}</span></div>}
            {info.bond_int_rate && <div><span className="text-muted-foreground">표면이율</span> <span className="font-semibold ml-1">{info.bond_int_rate}%</span></div>}
            {info.int_pay_cycle && <div><span className="text-muted-foreground">이자지급주기</span> <span className="font-semibold ml-1">{info.int_pay_cycle}</span></div>}
            {info.issu_dt && <div><span className="text-muted-foreground">발행일</span> <span className="font-semibold ml-1">{info.issu_dt}</span></div>}
            {info.expd_dt && <div><span className="text-muted-foreground">만기일</span> <span className="font-semibold ml-1">{info.expd_dt}</span></div>}
            {info.issu_amt && <div><span className="text-muted-foreground">발행금액</span> <span className="font-semibold ml-1">{Number(Number(info.issu_amt) / 100_000_000).toFixed(0)}억</span></div>}
            {info.papr && <div><span className="text-muted-foreground">액면가</span> <span className="font-semibold ml-1">{Number(info.papr).toLocaleString()}원</span></div>}
            {info.crdt_grad && <div><span className="text-muted-foreground">신용등급</span> <span className="font-semibold ml-1">{info.crdt_grad}</span></div>}
            {info.grnt_yn && <div><span className="text-muted-foreground">보증여부</span> <span className="font-semibold ml-1">{info.grnt_yn === 'Y' ? '보증' : '무보증'}</span></div>}
          </div>
        ) : symbol ? <p className="text-xs text-muted-foreground">발행 정보 없음</p> : <p className="text-xs text-muted-foreground">종목코드를 입력하세요</p>}
      </CardContent>
    </Card>
  )
}

export default function BondsTradingPanel() {
  const [activeTab, setActiveTab] = useState('quote')

  return (
    <div className="space-y-4">
      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList className="flex-wrap h-auto gap-0.5">
          <TabsTrigger value="quote" className="text-xs">시세</TabsTrigger>
          <TabsTrigger value="asking" className="text-xs">호가</TabsTrigger>
          <TabsTrigger value="search" className="text-xs">검색</TabsTrigger>
          <TabsTrigger value="chart" className="text-xs">차트</TabsTrigger>
          <TabsTrigger value="issue" className="text-xs">발행정보</TabsTrigger>
          <TabsTrigger value="balance" className="text-xs">잔고</TabsTrigger>
          <TabsTrigger value="trade" className="text-xs">매매</TabsTrigger>
        </TabsList>

        <TabsContent value="quote" className="mt-4">
          <BondPriceSection />
        </TabsContent>

        <TabsContent value="asking" className="mt-4">
          <BondAskingSection />
        </TabsContent>

        <TabsContent value="search" className="mt-4">
          <BondSearchSection />
        </TabsContent>

        <TabsContent value="chart" className="mt-4">
          <BondDailyChartSection />
        </TabsContent>

        <TabsContent value="issue" className="mt-4">
          <BondIssueInfoSection />
        </TabsContent>

        <TabsContent value="balance" className="mt-4">
          <BondBalanceSection />
        </TabsContent>

        <TabsContent value="trade" className="mt-4">
          <BondTradingSection />
        </TabsContent>
      </Tabs>
    </div>
  )
}
