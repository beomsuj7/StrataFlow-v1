'use client'

import { useState } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { RefreshCw, Loader2 } from 'lucide-react'
import { kisPrice, kisRate, kisVol } from '@/lib/utils'
import {
  useKisFuturesPrice,
  useKisFuturesBalance,
  useKisFuturesDisplay,
  useKisFuturesOrder,
} from '@/lib/hooks/use-kis-queries'
import {
  useLsFuturesPrice,
  useLsOptionMatrix,
  useLsOptionGreeks,
  useLsOptionOi,
  useLsFuturesInvestor,
} from '@/lib/hooks/use-ls-queries'

function DisplayBoardSection({ type, label }: { type: string; label: string }) {
  const { data, isLoading, refetch } = useKisFuturesDisplay(type)
  const items = (data ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold">{label}</h3>
          <Button variant="ghost" size="icon" onClick={() => refetch()}>
            <RefreshCw className="h-3.5 w-3.5" />
          </Button>
        </div>
        {isLoading ? (
          <div className="flex justify-center py-8"><Loader2 className="h-5 w-5 animate-spin" /></div>
        ) : items.length === 0 ? (
          <p className="text-xs text-muted-foreground text-center py-4">데이터 없음</p>
        ) : (
          <div className="overflow-auto max-h-[400px]">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-background border-b">
                <tr>
                  <th className="text-left py-1.5 px-2">종목</th>
                  <th className="text-right py-1.5 px-2">현재가</th>
                  <th className="text-right py-1.5 px-2">등락</th>
                  <th className="text-right py-1.5 px-2">등락률</th>
                  <th className="text-right py-1.5 px-2">거래량</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item, i) => {
                  const rate = Number(item.prdy_ctrt || 0) * (item.prdy_vrss_sign === '5' ? -1 : 1)
                  return (
                    <tr key={i} className="border-b last:border-0 hover:bg-muted/50">
                      <td className="py-1.5 px-2 font-medium">{item.hts_kor_isnm ?? item.iscd_stat_cls_code ?? item.pdno ?? '-'}</td>
                      <td className="py-1.5 px-2 text-right">{kisPrice(item.stck_prpr ?? item.futs_prpr)}</td>
                      <td className={`py-1.5 px-2 text-right ${rate >= 0 ? 'text-red-500' : 'text-blue-500'}`}>
                        {kisPrice(item.prdy_vrss)}
                      </td>
                      <td className={`py-1.5 px-2 text-right ${rate >= 0 ? 'text-red-500' : 'text-blue-500'}`}>
                        {kisRate(item.prdy_ctrt)}
                      </td>
                      <td className="py-1.5 px-2 text-right text-muted-foreground">{kisVol(item.acml_vol)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function FuturesPriceSection() {
  const [symbol, setSymbol] = useState('101S03')
  const [input, setInput] = useState('101S03')
  const { data, isLoading } = useKisFuturesPrice(symbol)
  const price = data as Record<string, string> | undefined

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">선물 시세 조회</h3>
        <div className="flex gap-2 mb-3">
          <Input
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && setSymbol(input)}
            placeholder="선물 종목코드"
            className="text-xs h-8"
          />
          <Button size="sm" onClick={() => setSymbol(input)}>조회</Button>
        </div>
        {isLoading ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : price ? (
          <div className="grid grid-cols-2 gap-2 text-xs">
            <div>현재가: <span className="font-semibold">{kisPrice(price.futs_prpr ?? price.stck_prpr)}</span></div>
            <div>전일대비: <span className={Number(price.prdy_vrss ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}>{kisPrice(price.prdy_vrss)}</span></div>
            <div>시가: {kisPrice(price.stck_oprc)}</div>
            <div>고가: {kisPrice(price.stck_hgpr)}</div>
            <div>저가: {kisPrice(price.stck_lwpr)}</div>
            <div>거래량: {kisVol(price.acml_vol)}</div>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">종목코드를 입력하세요</p>
        )}
      </CardContent>
    </Card>
  )
}

function BalanceSection() {
  const { data, isLoading, refetch } = useKisFuturesBalance()
  const items = (data ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold">선물/옵션 잔고</h3>
          <Button variant="ghost" size="icon" onClick={() => refetch()}>
            <RefreshCw className="h-3.5 w-3.5" />
          </Button>
        </div>
        {isLoading ? (
          <div className="flex justify-center py-8"><Loader2 className="h-5 w-5 animate-spin" /></div>
        ) : items.length === 0 ? (
          <p className="text-xs text-muted-foreground text-center py-4">보유 포지션 없음</p>
        ) : (
          <div className="space-y-2">
            {items.map((item, i) => (
              <div key={i} className="flex justify-between py-1.5 border-b last:border-0 text-xs">
                <div>
                  <span className="font-medium">{item.prdt_name ?? item.pdno ?? '-'}</span>
                  <Badge variant="outline" className="ml-1 text-[10px]">{item.sll_buy_dvsn_name ?? ''}</Badge>
                </div>
                <div className="text-right">
                  <div>{item.cblc_qty ?? '0'}계약</div>
                  <div className="text-muted-foreground">평가: {item.evlu_pfls_amt ?? '0'}</div>
                </div>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function FuturesOrderSection() {
  const [symbol, setSymbol] = useState('101S03')
  const [qty, setQty] = useState('')
  const [price, setPrice] = useState('')
  const [side, setSide] = useState<'buy' | 'sell'>('buy')
  const futuresOrder = useKisFuturesOrder()

  const handleOrder = () => {
    if (!symbol.trim() || !qty || !price) return
    futuresOrder.mutate({
      PDNO: symbol.trim(),
      ORD_QTY: qty,
      ORD_UNPR: price,
      SLL_BUY_DVSN_CD: side === 'buy' ? '02' : '01',
    })
  }

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">선물 주문</h3>
        <div className="space-y-2">
          <Input value={symbol} onChange={e => setSymbol(e.target.value)} placeholder="선물 종목코드" className="text-xs h-8" />
          <div className="flex gap-2">
            <Input value={qty} onChange={e => setQty(e.target.value)} placeholder="수량(계약)" type="number" className="text-xs h-8" />
            <Input value={price} onChange={e => setPrice(e.target.value)} placeholder="주문가격" type="number" className="text-xs h-8" />
          </div>
          <div className="flex gap-2">
            <Button
              size="sm"
              variant={side === 'buy' ? 'destructive' : 'outline'}
              className="flex-1 text-xs"
              onClick={() => setSide('buy')}
            >
              매수
            </Button>
            <Button
              size="sm"
              variant={side === 'sell' ? 'default' : 'outline'}
              className="flex-1 text-xs"
              onClick={() => setSide('sell')}
            >
              매도
            </Button>
          </div>
          <Button size="sm" className="w-full text-xs" onClick={handleOrder} disabled={futuresOrder.isPending}>
            {futuresOrder.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin mr-1" /> : null}
            {side === 'buy' ? '매수' : '매도'} 주문 전송
          </Button>
          {futuresOrder.isSuccess && <p className="text-xs text-green-600">주문 전송 완료</p>}
          {futuresOrder.isError && <p className="text-xs text-destructive">주문 실패</p>}
        </div>
      </CardContent>
    </Card>
  )
}

function LsOptionMatrixSection() {
  const { data, isLoading } = useLsOptionMatrix()
  const items = (data ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">옵션 행사가별 매트릭스</h3>
        {isLoading ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : items.length > 0 ? (
          <div className="max-h-[350px] overflow-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-background border-b">
                <tr>
                  <th className="py-1 px-1.5 text-right">콜현재가</th>
                  <th className="py-1 px-1.5 text-right">콜거래량</th>
                  <th className="py-1 px-1.5 text-center font-bold">행사가</th>
                  <th className="py-1 px-1.5 text-right">풋현재가</th>
                  <th className="py-1 px-1.5 text-right">풋거래량</th>
                </tr>
              </thead>
              <tbody>
                {items.map((row, i) => (
                  <tr key={i} className="border-b last:border-0 hover:bg-muted/50">
                    <td className="py-1 px-1.5 text-right text-red-500">{row.call_price ?? row.call_prc ?? '-'}</td>
                    <td className="py-1 px-1.5 text-right text-muted-foreground">{row.call_vol ?? '-'}</td>
                    <td className="py-1 px-1.5 text-center font-bold">{row.strike ?? row.exec_prc ?? '-'}</td>
                    <td className="py-1 px-1.5 text-right text-blue-500">{row.put_price ?? row.put_prc ?? '-'}</td>
                    <td className="py-1 px-1.5 text-right text-muted-foreground">{row.put_vol ?? '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground text-center py-4">데이터 없음</p>
        )}
      </CardContent>
    </Card>
  )
}

function LsGreeksSection() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data, isLoading } = useLsOptionGreeks(symbol)
  const items = (data ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">옵션 Greeks</h3>
        <div className="flex gap-2 mb-2">
          <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="옵션 종목코드" className="text-xs h-7 max-w-[200px]" />
          <Button size="sm" variant="outline" className="h-7 px-2 text-xs" onClick={() => setSymbol(input.trim())}>조회</Button>
        </div>
        {isLoading ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : items.length > 0 ? (
          <div className="max-h-[350px] overflow-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-background border-b">
                <tr>
                  <th className="py-1 px-1.5 text-left">행사가</th>
                  <th className="py-1 px-1.5 text-right">Delta</th>
                  <th className="py-1 px-1.5 text-right">Gamma</th>
                  <th className="py-1 px-1.5 text-right">Theta</th>
                  <th className="py-1 px-1.5 text-right">Vega</th>
                  <th className="py-1 px-1.5 text-right">IV</th>
                </tr>
              </thead>
              <tbody>
                {items.map((row, i) => (
                  <tr key={i} className="border-b last:border-0 hover:bg-muted/50">
                    <td className="py-1 px-1.5 font-medium">{row.strike ?? row.exec_prc ?? '-'}</td>
                    <td className="py-1 px-1.5 text-right font-mono">{row.delta ?? '-'}</td>
                    <td className="py-1 px-1.5 text-right font-mono">{row.gamma ?? '-'}</td>
                    <td className="py-1 px-1.5 text-right font-mono">{row.theta ?? '-'}</td>
                    <td className="py-1 px-1.5 text-right font-mono">{row.vega ?? '-'}</td>
                    <td className="py-1 px-1.5 text-right font-mono">{row.iv ?? row.impl_vol ?? '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground text-center py-4">데이터 없음</p>
        )}
      </CardContent>
    </Card>
  )
}

function LsOiSection() {
  const { data, isLoading } = useLsOptionOi()
  const items = (data ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">옵션 미결제약정 (OI)</h3>
        {isLoading ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : items.length > 0 ? (
          <div className="max-h-[350px] overflow-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-background border-b">
                <tr>
                  <th className="py-1 px-1.5 text-right">콜OI</th>
                  <th className="py-1 px-1.5 text-right">콜OI변동</th>
                  <th className="py-1 px-1.5 text-center font-bold">행사가</th>
                  <th className="py-1 px-1.5 text-right">풋OI</th>
                  <th className="py-1 px-1.5 text-right">풋OI변동</th>
                </tr>
              </thead>
              <tbody>
                {items.map((row, i) => (
                  <tr key={i} className="border-b last:border-0 hover:bg-muted/50">
                    <td className="py-1 px-1.5 text-right">{row.call_oi ?? '-'}</td>
                    <td className={`py-1 px-1.5 text-right ${Number(row.call_oi_chg ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}`}>{row.call_oi_chg ?? '-'}</td>
                    <td className="py-1 px-1.5 text-center font-bold">{row.strike ?? row.exec_prc ?? '-'}</td>
                    <td className="py-1 px-1.5 text-right">{row.put_oi ?? '-'}</td>
                    <td className={`py-1 px-1.5 text-right ${Number(row.put_oi_chg ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}`}>{row.put_oi_chg ?? '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground text-center py-4">데이터 없음</p>
        )}
      </CardContent>
    </Card>
  )
}

function LsFuturesInvestorSection() {
  const { data, isLoading } = useLsFuturesInvestor()
  const items = (data ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">선물 투자자별 매매동향</h3>
        {isLoading ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : items.length > 0 ? (
          <div className="space-y-1.5">
            {items.map((row, i) => (
              <div key={i} className="flex justify-between border-b last:border-0 py-1 text-xs">
                <span className="font-medium">{row.investor ?? row.name ?? '-'}</span>
                <div className="flex gap-3">
                  <span className="text-red-500">매수 {row.buy_vol ?? row.buy ?? '-'}</span>
                  <span className="text-blue-500">매도 {row.sell_vol ?? row.sell ?? '-'}</span>
                  <span className={Number(row.net ?? row.pure ?? 0) >= 0 ? 'text-red-500 font-semibold' : 'text-blue-500 font-semibold'}>
                    순매수 {row.net ?? row.pure ?? '-'}
                  </span>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-muted-foreground text-center py-4">데이터 없음</p>
        )}
      </CardContent>
    </Card>
  )
}

function LsFuturesPriceSection() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data, isLoading } = useLsFuturesPrice(symbol)
  const price = data as Record<string, string> | undefined

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">LS 선물 시세</h3>
        <div className="flex gap-2 mb-3">
          <Input
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())}
            placeholder="선물 종목코드"
            className="text-xs h-8"
          />
          <Button size="sm" onClick={() => setSymbol(input.trim())} disabled={!input.trim()}>조회</Button>
        </div>
        {symbol && (isLoading ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : price ? (
          <div className="grid grid-cols-2 gap-2 text-xs">
            <div className="flex justify-between"><span className="text-muted-foreground">현재가</span><span className="font-bold">{price.price ?? price.close ?? '-'}</span></div>
            <div className="flex justify-between"><span className="text-muted-foreground">전일대비</span><span className={Number(price.change ?? price.diff ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}>{price.change ?? price.diff ?? '-'}</span></div>
            <div className="flex justify-between"><span className="text-muted-foreground">시가</span><span>{price.open ?? '-'}</span></div>
            <div className="flex justify-between"><span className="text-muted-foreground">고가</span><span>{price.high ?? '-'}</span></div>
            <div className="flex justify-between"><span className="text-muted-foreground">저가</span><span>{price.low ?? '-'}</span></div>
            <div className="flex justify-between"><span className="text-muted-foreground">거래량</span><span>{Number(price.volume ?? price.vol ?? 0).toLocaleString()}</span></div>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">데이터 없음</p>
        ))}
      </CardContent>
    </Card>
  )
}

export default function DerivativesTradingPanel() {
  const [activeTab, setActiveTab] = useState('board')

  return (
    <div className="space-y-4">
      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList>
          <TabsTrigger value="board">전광판</TabsTrigger>
          <TabsTrigger value="quote">시세 조회</TabsTrigger>
          <TabsTrigger value="balance">잔고</TabsTrigger>
          <TabsTrigger value="order">주문</TabsTrigger>
          <TabsTrigger value="option-matrix">옵션매트릭스</TabsTrigger>
          <TabsTrigger value="greeks">Greeks</TabsTrigger>
          <TabsTrigger value="oi">OI</TabsTrigger>
          <TabsTrigger value="investor">투자자</TabsTrigger>
        </TabsList>

        <TabsContent value="board" className="mt-4">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <DisplayBoardSection type="futures" label="선물 전광판" />
            <DisplayBoardSection type="options" label="옵션 전광판" />
          </div>
        </TabsContent>

        <TabsContent value="quote" className="mt-4">
          <FuturesPriceSection />
          <div className="mt-6 border-t pt-4">
            <h3 className="text-sm font-semibold mb-2 text-muted-foreground">LS 선물 시세</h3>
            <LsFuturesPriceSection />
          </div>
        </TabsContent>

        <TabsContent value="balance" className="mt-4">
          <BalanceSection />
        </TabsContent>

        <TabsContent value="order" className="mt-4">
          <FuturesOrderSection />
        </TabsContent>

        <TabsContent value="option-matrix" className="mt-4">
          <LsOptionMatrixSection />
        </TabsContent>

        <TabsContent value="greeks" className="mt-4">
          <LsGreeksSection />
        </TabsContent>

        <TabsContent value="oi" className="mt-4">
          <LsOiSection />
        </TabsContent>

        <TabsContent value="investor" className="mt-4">
          <LsFuturesInvestorSection />
        </TabsContent>
      </Tabs>
    </div>
  )
}
