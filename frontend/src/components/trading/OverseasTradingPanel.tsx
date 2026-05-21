'use client'

import { useState, useCallback } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Search, RefreshCw, ArrowUpRight, ArrowDownRight, Loader2 } from 'lucide-react'
import {
  useKisOverseasPrice,
  useKisOverseasDaily,
  useKisOverseasBalance,
  useKisOverseasSearch,
  useKisOverseasMarketTime,
  useKisOverseasOrder,
} from '@/lib/hooks/use-kis-queries'
import { cn, formatStockLabel, kisPrice, kisVol, kisRate, kisNum } from '@/lib/utils'
import {
  useLsOverseasPrice,
  useLsOverseasDailyChart,
} from '@/lib/hooks/use-ls-queries'

const EXCHANGES = [
  { code: 'NASD', label: 'NASDAQ' },
  { code: 'NYSE', label: 'NYSE' },
  { code: 'AMEX', label: 'AMEX' },
  { code: 'SEHK', label: '홍콩' },
  { code: 'SHAA', label: '상해A' },
  { code: 'SZAA', label: '심천A' },
  { code: 'TKSE', label: '도쿄' },
  { code: 'HASE', label: '하노이' },
  { code: 'VNSE', label: '호치민' },
]

const POPULAR_SYMBOLS = [
  { exchange: 'NASD', symbol: 'AAPL', name: 'Apple' },
  { exchange: 'NASD', symbol: 'MSFT', name: 'Microsoft' },
  { exchange: 'NASD', symbol: 'NVDA', name: 'NVIDIA' },
  { exchange: 'NASD', symbol: 'GOOGL', name: 'Alphabet' },
  { exchange: 'NASD', symbol: 'AMZN', name: 'Amazon' },
  { exchange: 'NASD', symbol: 'TSLA', name: 'Tesla' },
  { exchange: 'NASD', symbol: 'META', name: 'Meta' },
  { exchange: 'NYSE', symbol: 'BRK.B', name: 'Berkshire' },
]

function PriceCard({ exchange, symbol, name }: { exchange: string; symbol: string; name: string }) {
  const { data, isLoading } = useKisOverseasPrice(exchange, symbol)
  const price = data as Record<string, string> | undefined

  return (
    <Card className="cursor-pointer hover:shadow-md transition-shadow">
      <CardContent className="p-3">
        <div className="flex items-center justify-between mb-1">
          <div>
            <span className="text-sm font-semibold">{formatStockLabel(name, symbol)}</span>
            <span className="text-xs text-muted-foreground ml-1.5">{name}</span>
          </div>
          <Badge variant="outline" className="text-[10px]">{exchange}</Badge>
        </div>
        {isLoading ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : price ? (
          <div className="flex items-center gap-2">
            <span className="text-lg font-bold">${kisPrice(price.last ?? price.stck_prpr)}</span>
            {price.prdy_ctrt && (
              <span className={`text-xs flex items-center ${Number(price.prdy_ctrt) >= 0 ? 'text-red-500' : 'text-blue-500'}`}>
                {Number(price.prdy_ctrt) >= 0 ? <ArrowUpRight className="h-3 w-3" /> : <ArrowDownRight className="h-3 w-3" />}
                {kisRate(price.prdy_ctrt)}
              </span>
            )}
          </div>
        ) : (
          <span className="text-xs text-muted-foreground">데이터 없음</span>
        )}
      </CardContent>
    </Card>
  )
}

function BalanceSection() {
  const { data, isLoading, refetch } = useKisOverseasBalance()
  const items = (data ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold">해외주식 잔고</h3>
          <Button variant="ghost" size="icon" onClick={() => refetch()}>
            <RefreshCw className="h-3.5 w-3.5" />
          </Button>
        </div>
        {isLoading ? (
          <div className="flex items-center justify-center py-8"><Loader2 className="h-5 w-5 animate-spin" /></div>
        ) : items.length === 0 ? (
          <p className="text-xs text-muted-foreground text-center py-4">보유 종목이 없습니다</p>
        ) : (
          <div className="space-y-2">
            {items.map((item, i) => (
              <div key={i} className="flex items-center justify-between py-1.5 border-b last:border-0 text-xs">
                <div>
                  <span className="font-medium">{item.ovrs_pdno ?? item.pdno}</span>
                  <span className="ml-1 text-muted-foreground">{item.ovrs_item_name ?? ''}</span>
                </div>
                <div className="text-right">
                  <div>{kisVol(item.ovrs_cblc_qty ?? item.hldg_qty, '0')}주</div>
                  <div className="text-muted-foreground">${kisPrice(item.frcr_evlu_pfls_amt, '0')}</div>
                </div>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function SearchSection() {
  const [keyword, setKeyword] = useState('')
  const [searchTerm, setSearchTerm] = useState('')
  const { data, isLoading } = useKisOverseasSearch(searchTerm)
  const results = (data ?? []) as Record<string, string>[]

  const handleSearch = useCallback(() => {
    if (keyword.trim().length >= 2) setSearchTerm(keyword.trim())
  }, [keyword])

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">해외종목 검색</h3>
        <div className="flex gap-2 mb-3">
          <Input
            value={keyword}
            onChange={e => setKeyword(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && handleSearch()}
            placeholder="종목명 또는 티커 검색..."
            className="text-xs h-8"
          />
          <Button size="sm" onClick={handleSearch} disabled={keyword.trim().length < 2}>
            <Search className="h-3.5 w-3.5" />
          </Button>
        </div>
        {isLoading && <div className="flex justify-center py-4"><Loader2 className="h-4 w-4 animate-spin" /></div>}
        {results.length > 0 && (
          <div className="max-h-60 overflow-y-auto space-y-1">
            {results.map((r, i) => (
              <div key={i} className="flex items-center justify-between py-1 text-xs border-b last:border-0">
                <div>
                  <span className="font-medium">{r.symb ?? r.pdno}</span>
                  <span className="ml-1 text-muted-foreground">{r.prdt_name ?? ''}</span>
                </div>
                <Badge variant="outline" className="text-[10px]">{r.excg_cd ?? ''}</Badge>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function MarketTimeSection() {
  const { data, isLoading } = useKisOverseasMarketTime()
  const items = (data ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">해외 장 운영시간</h3>
        {isLoading ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : items.length > 0 ? (
          <div className="space-y-1.5">
            {items.slice(0, 10).map((item, i) => (
              <div key={i} className="flex justify-between text-xs">
                <span>{item.hts_kor_isnm ?? item.natn_name ?? ''}</span>
                <span className="text-muted-foreground">{item.opnm_time ?? ''} ~ {item.clos_time ?? ''}</span>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">데이터 없음</p>
        )}
      </CardContent>
    </Card>
  )
}

function PriceDetailSection() {
  const [exchange, setExchange] = useState('NASD')
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: dailyData, isLoading } = useKisOverseasDaily(exchange, symbol)
  const items = (dailyData ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">해외종목 일별시세</h3>
        <div className="flex gap-2 mb-3">
          <select
            value={exchange}
            onChange={e => setExchange(e.target.value)}
            className="text-xs h-8 border rounded px-2 bg-background"
          >
            {EXCHANGES.map(ex => (
              <option key={ex.code} value={ex.code}>{ex.label}</option>
            ))}
          </select>
          <Input
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())}
            placeholder="종목 티커 (예: AAPL)"
            className="text-xs h-8"
          />
          <Button size="sm" onClick={() => setSymbol(input.trim())} disabled={!input.trim()}>
            <Search className="h-3.5 w-3.5" />
          </Button>
        </div>
        {isLoading ? (
          <div className="flex justify-center py-4"><Loader2 className="h-4 w-4 animate-spin" /></div>
        ) : items.length > 0 ? (
          <div className="max-h-60 overflow-y-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-background border-b">
                <tr>
                  <th className="text-left py-1 px-2">날짜</th>
                  <th className="text-right py-1 px-2">종가</th>
                  <th className="text-right py-1 px-2">등락</th>
                  <th className="text-right py-1 px-2">거래량</th>
                </tr>
              </thead>
              <tbody>
                {items.slice(0, 15).map((row, i) => (
                  <tr key={i} className="border-b last:border-0">
                    <td className="py-1 px-2 text-muted-foreground">{row.xymd || row.stck_bsop_date || '-'}</td>
                    <td className="py-1 px-2 text-right font-mono">{kisPrice(row.ovrs_nmix_prpr || row.clos)}</td>
                    <td className={`py-1 px-2 text-right ${Number(row.prdy_vrss || row.diff || 0) >= 0 ? 'text-red-500' : 'text-blue-500'}`}>
                      {kisPrice(row.prdy_vrss || row.diff)}
                    </td>
                    <td className="py-1 px-2 text-right text-muted-foreground">{kisVol(row.acml_vol || row.tvol)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : symbol ? (
          <p className="text-xs text-muted-foreground text-center py-4">데이터 없음</p>
        ) : (
          <p className="text-xs text-muted-foreground text-center py-4">종목 티커를 입력하세요</p>
        )}
      </CardContent>
    </Card>
  )
}

function LsOverseasSection() {
  const [exchange, setExchange] = useState('NASD')
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: priceData, isLoading: priceLoading } = useLsOverseasPrice(symbol)
  const { data: chartData, isLoading: chartLoading } = useLsOverseasDailyChart(symbol)
  const price = priceData as Record<string, string> | undefined
  const chartItems = (chartData ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">LS 해외종목 시세/차트</h3>
        <div className="flex gap-2 mb-3">
          <select
            value={exchange}
            onChange={e => setExchange(e.target.value)}
            className="text-xs h-8 border rounded px-2 bg-background"
          >
            {EXCHANGES.map(ex => (
              <option key={ex.code} value={ex.code}>{ex.label}</option>
            ))}
          </select>
          <Input
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())}
            placeholder="종목 티커 (예: AAPL)"
            className="text-xs h-8"
          />
          <Button size="sm" onClick={() => setSymbol(input.trim())} disabled={!input.trim()}>
            <Search className="h-3.5 w-3.5" />
          </Button>
        </div>

        {symbol && (
          <div className="space-y-4">
            {/* 현재가 */}
            <div>
              <h4 className="text-xs font-medium mb-2">현재가</h4>
              {priceLoading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : price ? (
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="flex justify-between"><span className="text-muted-foreground">현재가</span><span className="font-mono font-bold">${price.price ?? price.last ?? '-'}</span></div>
                  <div className="flex justify-between"><span className="text-muted-foreground">전일대비</span><span className={Number(price.change ?? price.diff ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}>{price.change ?? price.diff ?? '-'}</span></div>
                  <div className="flex justify-between"><span className="text-muted-foreground">거래량</span><span className="font-mono">{Number(price.volume ?? price.vol ?? 0).toLocaleString()}</span></div>
                  <div className="flex justify-between"><span className="text-muted-foreground">시가</span><span className="font-mono">${price.open ?? '-'}</span></div>
                  <div className="flex justify-between"><span className="text-muted-foreground">고가</span><span className="font-mono">${price.high ?? '-'}</span></div>
                  <div className="flex justify-between"><span className="text-muted-foreground">저가</span><span className="font-mono">${price.low ?? '-'}</span></div>
                </div>
              ) : (
                <p className="text-xs text-muted-foreground">데이터 없음</p>
              )}
            </div>

            {/* 일별차트 */}
            <div>
              <h4 className="text-xs font-medium mb-2">일별차트</h4>
              {chartLoading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : chartItems.length > 0 ? (
                <div className="max-h-48 overflow-y-auto">
                  <table className="w-full text-xs">
                    <thead className="sticky top-0 bg-background border-b">
                      <tr>
                        <th className="text-left py-1 px-2">날짜</th>
                        <th className="text-right py-1 px-2">종가</th>
                        <th className="text-right py-1 px-2">등락률</th>
                        <th className="text-right py-1 px-2">거래량</th>
                      </tr>
                    </thead>
                    <tbody>
                      {chartItems.slice(0, 15).map((row, i) => (
                        <tr key={i} className="border-b last:border-0">
                          <td className="py-1 px-2 text-muted-foreground">{row.date ?? row.xymd ?? '-'}</td>
                          <td className="py-1 px-2 text-right font-mono">{row.close ?? row.clos ?? '-'}</td>
                          <td className={`py-1 px-2 text-right ${Number(row.rate ?? row.diff_rate ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}`}>
                            {row.rate ?? row.diff_rate ?? '-'}%
                          </td>
                          <td className="py-1 px-2 text-right text-muted-foreground">{Number(row.volume ?? row.vol ?? 0).toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-xs text-muted-foreground">차트 데이터 없음</p>
              )}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function OverseasOrderSection() {
  const [exchange, setExchange] = useState('NASD')
  const [symbol, setSymbol] = useState('')
  const [qty, setQty] = useState('')
  const [price, setPrice] = useState('')
  const [side, setSide] = useState<'buy' | 'sell'>('buy')
  const overseasOrder = useKisOverseasOrder()

  const handleOrder = () => {
    if (!symbol.trim() || !qty) return
    overseasOrder.mutate({
      exchange,
      symbol: symbol.trim(),
      side: side === 'buy' ? 'BUY' : 'SELL',
      qty: Number(qty),
      price: price || undefined,
    })
  }

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">해외주식 주문</h3>
        <div className="space-y-2">
          <div className="flex gap-2">
            <select
              value={exchange}
              onChange={e => setExchange(e.target.value)}
              className="text-xs h-8 border rounded px-2 bg-background"
            >
              {EXCHANGES.map(ex => (
                <option key={ex.code} value={ex.code}>{ex.label}</option>
              ))}
            </select>
            <Input value={symbol} onChange={e => setSymbol(e.target.value)} placeholder="티커" className="text-xs h-8" />
          </div>
          <div className="flex gap-2">
            <Input value={qty} onChange={e => setQty(e.target.value)} placeholder="수량" type="number" className="text-xs h-8" />
            <Input value={price} onChange={e => setPrice(e.target.value)} placeholder="가격 (시장가=비워두기)" type="number" className="text-xs h-8" />
          </div>
          <div className="flex gap-2">
            <Button size="sm" variant={side === 'buy' ? 'destructive' : 'outline'} className="flex-1 text-xs" onClick={() => setSide('buy')}>매수</Button>
            <Button size="sm" variant={side === 'sell' ? 'default' : 'outline'} className="flex-1 text-xs" onClick={() => setSide('sell')}>매도</Button>
          </div>
          <Button size="sm" className="w-full text-xs" onClick={handleOrder} disabled={overseasOrder.isPending}>
            {overseasOrder.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin mr-1" /> : null}
            {side === 'buy' ? '매수' : '매도'} 주문 전송
          </Button>
          {overseasOrder.isSuccess && <p className="text-xs text-green-600">주문 전송 완료</p>}
          {overseasOrder.isError && <p className="text-xs text-destructive">주문 실패</p>}
        </div>
      </CardContent>
    </Card>
  )
}

export default function OverseasTradingPanel() {
  const [activeTab, setActiveTab] = useState('overview')

  return (
    <div className="space-y-4">
      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList>
          <TabsTrigger value="overview">시장 개요</TabsTrigger>
          <TabsTrigger value="daily">일별시세</TabsTrigger>
          <TabsTrigger value="balance">잔고</TabsTrigger>
          <TabsTrigger value="search">종목 검색</TabsTrigger>
          <TabsTrigger value="market-time">운영시간</TabsTrigger>
          <TabsTrigger value="order">주문</TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="mt-4">
          <div>
            <h2 className="text-sm font-semibold mb-3">주요 해외종목</h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {POPULAR_SYMBOLS.map(s => (
                <PriceCard key={`${s.exchange}-${s.symbol}`} exchange={s.exchange} symbol={s.symbol} name={s.name} />
              ))}
            </div>
          </div>
          <div className="mt-4">
            <h2 className="text-sm font-semibold mb-3">거래소</h2>
            <div className="flex flex-wrap gap-2">
              {EXCHANGES.map(ex => (
                <Badge key={ex.code} variant="secondary">{ex.label} ({ex.code})</Badge>
              ))}
            </div>
          </div>
        </TabsContent>

        <TabsContent value="daily" className="mt-4">
          <PriceDetailSection />
          <div className="mt-4">
            <LsOverseasSection />
          </div>
        </TabsContent>

        <TabsContent value="balance" className="mt-4">
          <BalanceSection />
        </TabsContent>

        <TabsContent value="search" className="mt-4">
          <SearchSection />
        </TabsContent>

        <TabsContent value="market-time" className="mt-4">
          <MarketTimeSection />
        </TabsContent>

        <TabsContent value="order" className="mt-4">
          <OverseasOrderSection />
        </TabsContent>
      </Tabs>
    </div>
  )
}
