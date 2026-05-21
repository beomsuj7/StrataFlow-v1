'use client'

import { useState } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Search, RefreshCw, Loader2 } from 'lucide-react'
import { kisPrice, kisRate, kisVol, kisNum } from '@/lib/utils'
import {
  useKisEtfPrice,
  useKisEtfComponents,
  useKisEtfNavTrend,
  useKisElwIndicatorRank,
  useKisElwVolumeRank,
  useKisElwUdrlAssetList,
  useKisEtfNavDaily,
} from '@/lib/hooks/use-kis-queries'
import {
  useLsEtfCurrent,
  useLsEtfNav,
  useLsEtfComponents,
  useLsEtfTrackingError,
  useLsElwCurrent,
  useLsElwSensitivity,
  useLsElwSearch,
  useLsElwVolumeRank,
} from '@/lib/hooks/use-ls-queries'

import { cn, formatStockLabel } from '@/lib/utils'

const POPULAR_ETFS = [
  { symbol: '069500', name: 'KODEX 200' },
  { symbol: '229200', name: 'KODEX 코스닥150' },
  { symbol: '114800', name: 'KODEX 인버스' },
  { symbol: '122630', name: 'KODEX 레버리지' },
  { symbol: '252670', name: 'KODEX 200선물인버스2X' },
  { symbol: '133690', name: 'TIGER 미국나스닥100' },
  { symbol: '360750', name: 'TIGER 미국S&P500' },
  { symbol: '381180', name: 'TIGER 미국테크TOP10' },
]

function EtfPriceCard({ symbol, name }: { symbol: string; name: string }) {
  const { data, isLoading } = useKisEtfPrice(symbol)
  const price = data as Record<string, string> | undefined

  return (
    <Card className="cursor-pointer hover:shadow-md transition-shadow">
      <CardContent className="p-3">
        <div className="flex items-center justify-between mb-1">
          <span className="text-sm font-semibold">{name}</span>
          <Badge variant="outline" className="text-[10px]">{formatStockLabel(name, symbol)}</Badge>
        </div>
        {isLoading ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : price ? (
          <div className="flex items-center gap-2">
            <span className="text-lg font-bold">{Number(price.stck_prpr ?? 0).toLocaleString()}</span>
            {price.prdy_ctrt && (
              <span className={`text-xs ${Number(price.prdy_ctrt) >= 0 ? 'text-red-500' : 'text-blue-500'}`}>
                {Number(price.prdy_ctrt) >= 0 ? '+' : ''}{price.prdy_ctrt}%
              </span>
            )}
          </div>
        ) : (
          <span className="text-xs text-muted-foreground">-</span>
        )}
      </CardContent>
    </Card>
  )
}

function EtfDetailSection() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: components, isLoading: compLoading } = useKisEtfComponents(symbol)
  const { data: navTrend, isLoading: navLoading } = useKisEtfNavTrend(symbol)

  const today = new Date()
  const start30 = new Date(today.getTime() - 30 * 24 * 60 * 60 * 1000)
  const fmtDate = (d: Date) => d.toISOString().slice(0, 10).replace(/-/g, '')
  const { data: navDailyData, isLoading: navDailyLoading } = useKisEtfNavDaily(symbol, fmtDate(start30), fmtDate(today))

  const comp = components as { output1?: Record<string, string>[]; output2?: Record<string, string>[] } | undefined
  const nav = navTrend as { output1?: Record<string, string>[]; output2?: Record<string, string>[] } | undefined

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">ETF 상세 조회</h3>
        <div className="flex gap-2 mb-3">
          <Input
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())}
            placeholder="ETF 종목코드 (예: 069500)"
            className="text-xs h-8"
          />
          <Button size="sm" onClick={() => setSymbol(input.trim())} disabled={!input.trim()}>
            <Search className="h-3.5 w-3.5 mr-1" />조회
          </Button>
        </div>

        {symbol && (
          <div className="space-y-4">
            {navLoading ? (
              <div className="flex justify-center py-4"><Loader2 className="h-4 w-4 animate-spin" /></div>
            ) : nav?.output1 && nav.output1.length > 0 ? (
              <div>
                <h4 className="text-xs font-medium mb-2">NAV 비교추이</h4>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  {Object.entries(nav.output1[0]).slice(0, 8).map(([k, v]) => (
                    <div key={k}><span className="text-muted-foreground">{k}:</span> {v}</div>
                  ))}
                </div>
              </div>
            ) : null}

            {navDailyLoading ? (
              <div className="flex justify-center py-4"><Loader2 className="h-4 w-4 animate-spin" /></div>
            ) : (() => {
              const navItems = (navDailyData ?? []) as Record<string, string>[]
              return navItems.length > 0 ? (
                <div>
                  <h4 className="text-xs font-medium mb-2">일별 NAV 추이 (최근 10일)</h4>
                  <div className="max-h-48 overflow-y-auto">
                    <table className="w-full text-xs">
                      <thead className="sticky top-0 bg-background border-b">
                        <tr>
                          <th className="text-left py-1 px-2">날짜</th>
                          <th className="text-right py-1 px-2">NAV</th>
                          <th className="text-right py-1 px-2">종가</th>
                          <th className="text-right py-1 px-2">괴리율</th>
                        </tr>
                      </thead>
                      <tbody>
                        {navItems.slice(0, 10).map((row, i) => (
                          <tr key={i} className="border-b last:border-0">
                            <td className="py-1 px-2 text-muted-foreground">{row.stck_bsop_date || row.bsop_date || '-'}</td>
                            <td className="py-1 px-2 text-right font-mono">{Number(row.nav || 0).toLocaleString()}</td>
                            <td className="py-1 px-2 text-right font-mono">{Number(row.stck_clpr || row.clpr || 0).toLocaleString()}</td>
                            <td className="py-1 px-2 text-right text-muted-foreground">{row.divrg_rt || row.dscnt_rt || '-'}%</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ) : null
            })()}

            {compLoading ? (
              <div className="flex justify-center py-4"><Loader2 className="h-4 w-4 animate-spin" /></div>
            ) : comp?.output2 && comp.output2.length > 0 ? (
              <div>
                <h4 className="text-xs font-medium mb-2">구성종목 ({comp.output2.length}개)</h4>
                <div className="max-h-60 overflow-y-auto">
                  <table className="w-full text-xs">
                    <thead className="sticky top-0 bg-background border-b">
                      <tr>
                        <th className="text-left py-1 px-2">종목명</th>
                        <th className="text-right py-1 px-2">현재가</th>
                        <th className="text-right py-1 px-2">비중</th>
                      </tr>
                    </thead>
                    <tbody>
                      {comp.output2.map((s, i) => (
                        <tr key={i} className="border-b last:border-0">
                          <td className="py-1 px-2">{s.hts_kor_isnm ?? s.stck_shrn_iscd ?? '-'}</td>
                          <td className="py-1 px-2 text-right">{Number(s.stck_prpr ?? 0).toLocaleString()}</td>
                          <td className="py-1 px-2 text-right text-muted-foreground">{s.indv_stck_weit ?? '-'}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">구성종목 데이터 없음</p>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function ElwVolumeRankSection() {
  const { data, isLoading, refetch } = useKisElwVolumeRank()
  const items = (data ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold">ELW 거래량 순위</h3>
          <Button variant="ghost" size="icon" onClick={() => refetch()}>
            <RefreshCw className="h-3.5 w-3.5" />
          </Button>
        </div>
        {isLoading ? (
          <div className="flex justify-center py-8"><Loader2 className="h-5 w-5 animate-spin" /></div>
        ) : items.length === 0 ? (
          <p className="text-xs text-muted-foreground text-center py-4">데이터 없음</p>
        ) : (
          <div className="max-h-[400px] overflow-y-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-background border-b">
                <tr>
                  <th className="text-center py-1.5 px-1 w-8">#</th>
                  <th className="text-left py-1.5 px-2">종목명</th>
                  <th className="text-right py-1.5 px-2">현재가</th>
                  <th className="text-right py-1.5 px-2">등락률</th>
                  <th className="text-right py-1.5 px-2">거래량</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item, i) => (
                  <tr key={i} className="border-b last:border-0 hover:bg-muted/50">
                    <td className="py-1.5 px-1 text-center text-muted-foreground">{i + 1}</td>
                    <td className="py-1.5 px-2 font-medium">{item.hts_kor_isnm ?? '-'}</td>
                    <td className="py-1.5 px-2 text-right">{kisPrice(item.stck_prpr)}</td>
                    <td className={`py-1.5 px-2 text-right ${Number(item.prdy_ctrt ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}`}>
                      {kisRate(item.prdy_ctrt)}
                    </td>
                    <td className="py-1.5 px-2 text-right text-muted-foreground">{kisVol(item.acml_vol)}</td>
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

function ElwIndicatorRankSection() {
  const { data, isLoading, refetch } = useKisElwIndicatorRank()
  const items = (data ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold">ELW 지표 순위</h3>
          <Button variant="ghost" size="icon" onClick={() => refetch()}>
            <RefreshCw className="h-3.5 w-3.5" />
          </Button>
        </div>
        {isLoading ? (
          <div className="flex justify-center py-8"><Loader2 className="h-5 w-5 animate-spin" /></div>
        ) : items.length === 0 ? (
          <p className="text-xs text-muted-foreground text-center py-4">데이터 없음</p>
        ) : (
          <div className="max-h-[400px] overflow-y-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-background border-b">
                <tr>
                  <th className="text-center py-1.5 px-1 w-8">#</th>
                  <th className="text-left py-1.5 px-2">종목명</th>
                  <th className="text-right py-1.5 px-2">현재가</th>
                  <th className="text-right py-1.5 px-2">내재변동성</th>
                  <th className="text-right py-1.5 px-2">델타</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item, i) => (
                  <tr key={i} className="border-b last:border-0 hover:bg-muted/50">
                    <td className="py-1.5 px-1 text-center text-muted-foreground">{i + 1}</td>
                    <td className="py-1.5 px-2 font-medium">{item.hts_kor_isnm ?? '-'}</td>
                    <td className="py-1.5 px-2 text-right">{kisPrice(item.stck_prpr)}</td>
                    <td className="py-1.5 px-2 text-right">{kisNum(item.ints_vltl).toFixed(2)}%</td>
                    <td className="py-1.5 px-2 text-right">{kisNum(item.delta).toFixed(4)}</td>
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

function ElwAssetListSection() {
  const { data, isLoading } = useKisElwUdrlAssetList()
  const items = (data ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">ELW 기초자산 목록</h3>
        {isLoading ? (
          <div className="flex justify-center py-4"><Loader2 className="h-4 w-4 animate-spin" /></div>
        ) : items.length > 0 ? (
          <div className="flex flex-wrap gap-2">
            {items.map((item, i) => (
              <Badge key={i} variant="secondary" className="text-xs">
                {item.hts_kor_isnm ?? item.stck_shrn_iscd ?? '-'}
              </Badge>
            ))}
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">데이터 없음</p>
        )}
      </CardContent>
    </Card>
  )
}

function LsEtfSection() {
  const [symbol, setSymbol] = useState('')
  const [input, setInput] = useState('')
  const { data: currentData, isLoading: curLoading } = useLsEtfCurrent(symbol)
  const { data: navData, isLoading: navLoading } = useLsEtfNav(symbol)
  const { data: compData, isLoading: compLoading } = useLsEtfComponents(symbol)
  const { data: teData, isLoading: teLoading } = useLsEtfTrackingError(symbol)
  const current = currentData as Record<string, string> | undefined
  const navItems = (navData ?? []) as Record<string, string>[]
  const compItems = (compData ?? []) as Record<string, string>[]
  const teItems = (teData ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">LS ETF 종합분석</h3>
        <div className="flex gap-2 mb-3">
          <Input
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())}
            placeholder="ETF 종목코드"
            className="text-xs h-8"
          />
          <Button size="sm" onClick={() => setSymbol(input.trim())} disabled={!input.trim()}>
            <Search className="h-3.5 w-3.5 mr-1" />조회
          </Button>
        </div>
        {symbol && (
          <div className="space-y-4">
            {curLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : current ? (
              <div>
                <h4 className="text-xs font-medium mb-2">현재가</h4>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="flex justify-between"><span className="text-muted-foreground">현재가</span><span className="font-bold">{current.price ?? current.close ?? '-'}</span></div>
                  <div className="flex justify-between"><span className="text-muted-foreground">등락률</span><span className={Number(current.rate ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}>{current.rate ?? '-'}%</span></div>
                  <div className="flex justify-between"><span className="text-muted-foreground">NAV</span><span>{current.nav ?? '-'}</span></div>
                  <div className="flex justify-between"><span className="text-muted-foreground">괴리율</span><span>{current.divrg ?? current.premium ?? '-'}%</span></div>
                </div>
              </div>
            ) : null}
            {navLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : navItems.length > 0 ? (
              <div>
                <h4 className="text-xs font-medium mb-2">NAV 추이</h4>
                <div className="max-h-32 overflow-y-auto space-y-0.5">
                  {navItems.slice(0, 10).map((r, i) => (
                    <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                      <span className="text-muted-foreground">{r.date ?? '-'}</span>
                      <span className="font-mono">{r.nav ?? '-'}</span>
                      <span className="text-muted-foreground">{r.divrg ?? '-'}%</span>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
            {compLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : compItems.length > 0 ? (
              <div>
                <h4 className="text-xs font-medium mb-2">LS 구성종목</h4>
                <div className="max-h-32 overflow-y-auto space-y-0.5">
                  {compItems.slice(0, 10).map((r, i) => (
                    <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                      <span>{r.name ? formatStockLabel(r.name, r.symbol) : (r.symbol ?? '-')}</span>
                      <span className="font-mono">{r.weight ?? r.ratio ?? '-'}%</span>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
            {teLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : teItems.length > 0 ? (
              <div>
                <h4 className="text-xs font-medium mb-2">추적오차</h4>
                <div className="max-h-32 overflow-y-auto space-y-0.5">
                  {teItems.slice(0, 10).map((r, i) => (
                    <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                      <span className="text-muted-foreground">{r.date ?? '-'}</span>
                      <span>{r.tracking_error ?? r.te ?? '-'}%</span>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function LsElwSection() {
  const [keyword, setKeyword] = useState('')
  const [searchTerm, setSearchTerm] = useState('')
  const { data: searchData, isLoading: searchLoading } = useLsElwSearch()
  const { data: volRankData, isLoading: volLoading } = useLsElwVolumeRank()
  const searchItems = (searchData ?? []) as Record<string, string>[]
  const volItems = (volRankData ?? []) as Record<string, string>[]

  return (
    <Card>
      <CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-3">LS ELW 분석</h3>
        <div className="flex gap-2 mb-3">
          <Input
            value={keyword}
            onChange={e => setKeyword(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && keyword.trim().length >= 2 && setSearchTerm(keyword.trim())}
            placeholder="ELW 종목 검색..."
            className="text-xs h-8"
          />
          <Button size="sm" onClick={() => setSearchTerm(keyword.trim())} disabled={keyword.trim().length < 2}>
            <Search className="h-3.5 w-3.5" />
          </Button>
        </div>
        {searchLoading && <Loader2 className="h-4 w-4 animate-spin" />}
        {searchItems.length > 0 && (
          <div className="mb-4">
            <h4 className="text-xs font-medium mb-2">검색 결과</h4>
            <div className="max-h-40 overflow-y-auto space-y-1">
              {searchItems.map((r, i) => (
                <div key={i} className="flex justify-between text-xs border-b last:border-0 py-1">
                  <span className="font-medium">{r.name ? formatStockLabel(r.name, r.symbol) : (r.symbol ?? '-')}</span>
                  <div className="flex gap-2">
                    <span>{r.price ?? '-'}</span>
                    <span className="text-muted-foreground">{r.type ?? '-'}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
        <div>
          <h4 className="text-xs font-medium mb-2">LS ELW 거래량 순위</h4>
          {volLoading ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : volItems.length > 0 ? (
            <div className="max-h-48 overflow-y-auto">
              <table className="w-full text-xs">
                <thead className="sticky top-0 bg-background border-b">
                  <tr>
                    <th className="py-1 px-1.5 text-center w-6">#</th>
                    <th className="py-1 px-1.5 text-left">종목</th>
                    <th className="py-1 px-1.5 text-right">현재가</th>
                    <th className="py-1 px-1.5 text-right">거래량</th>
                  </tr>
                </thead>
                <tbody>
                  {volItems.slice(0, 15).map((r, i) => (
                    <tr key={i} className="border-b last:border-0">
                      <td className="py-1 px-1.5 text-center text-muted-foreground">{i + 1}</td>
                      <td className="py-1 px-1.5">{r.name ? formatStockLabel(r.name, r.symbol) : (r.symbol ?? '-')}</td>
                      <td className="py-1 px-1.5 text-right font-mono">{r.price ?? '-'}</td>
                      <td className="py-1 px-1.5 text-right text-muted-foreground">{Number(r.volume ?? r.vol ?? 0).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">데이터 없음</p>
          )}
        </div>
      </CardContent>
    </Card>
  )
}

export default function EtfElwPanel() {
  const [activeTab, setActiveTab] = useState('etf')

  return (
    <div className="space-y-4">
      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList>
          <TabsTrigger value="etf">ETF/ETN</TabsTrigger>
          <TabsTrigger value="etf-detail">ETF 상세</TabsTrigger>
          <TabsTrigger value="elw-volume">ELW 거래량</TabsTrigger>
          <TabsTrigger value="elw-indicator">ELW 지표</TabsTrigger>
          <TabsTrigger value="elw-asset">기초자산</TabsTrigger>
        </TabsList>

        <TabsContent value="etf" className="mt-4">
          <h2 className="text-sm font-semibold mb-3">주요 ETF</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {POPULAR_ETFS.map(e => (
              <EtfPriceCard key={e.symbol} symbol={e.symbol} name={e.name} />
            ))}
          </div>
          <div className="mt-4">
            <LsEtfSection />
          </div>
        </TabsContent>

        <TabsContent value="etf-detail" className="mt-4">
          <EtfDetailSection />
        </TabsContent>

        <TabsContent value="elw-volume" className="mt-4">
          <ElwVolumeRankSection />
          <div className="mt-4">
            <LsElwSection />
          </div>
        </TabsContent>

        <TabsContent value="elw-indicator" className="mt-4">
          <ElwIndicatorRankSection />
        </TabsContent>

        <TabsContent value="elw-asset" className="mt-4">
          <ElwAssetListSection />
        </TabsContent>
      </Tabs>
    </div>
  )
}
