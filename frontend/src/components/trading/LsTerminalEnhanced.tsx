'use client'

import { useState } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import {
  useLsOrderbook,
  useLsTimeTrade,
  useLsTradeDetail,
  useLsVolumeSurge,
  useLsAfterHoursExpected,
  useLsPivot,
  useLsMinuteChart,
  useLsTickChart,
  useLsWeeklyMonthlyChart,
} from '@/lib/hooks/use-ls-queries'

interface LsTerminalEnhancedProps {
  symbol: string
}

export default function LsTerminalEnhanced({ symbol }: LsTerminalEnhancedProps) {
  const [tab, setTab] = useState('orderbook')

  return (
    <Tabs value={tab} onValueChange={setTab} className="h-full flex flex-col">
      <TabsList className="flex-wrap h-auto gap-0.5">
        <TabsTrigger value="orderbook" className="text-[10px] px-2">LS호가</TabsTrigger>
        <TabsTrigger value="tick" className="text-[10px] px-2">틱체결</TabsTrigger>
        <TabsTrigger value="volume" className="text-[10px] px-2">거래량급등</TabsTrigger>
        <TabsTrigger value="overtime" className="text-[10px] px-2">시간외</TabsTrigger>
        <TabsTrigger value="pivot" className="text-[10px] px-2">피봇</TabsTrigger>
        <TabsTrigger value="chart" className="text-[10px] px-2">LS차트</TabsTrigger>
      </TabsList>

      <TabsContent value="orderbook" className="flex-1 overflow-auto mt-1">
        <LsOrderbookPanel symbol={symbol} />
      </TabsContent>
      <TabsContent value="tick" className="flex-1 overflow-auto mt-1">
        <LsTickTradePanel symbol={symbol} />
      </TabsContent>
      <TabsContent value="volume" className="flex-1 overflow-auto mt-1">
        <LsVolumeSurgePanel />
      </TabsContent>
      <TabsContent value="overtime" className="flex-1 overflow-auto mt-1">
        <LsOvertimePanel symbol={symbol} />
      </TabsContent>
      <TabsContent value="pivot" className="flex-1 overflow-auto mt-1">
        <LsPivotPanel symbol={symbol} />
      </TabsContent>
      <TabsContent value="chart" className="flex-1 overflow-auto mt-1">
        <LsChartPanel symbol={symbol} />
      </TabsContent>
    </Tabs>
  )
}

function LsOrderbookPanel({ symbol }: { symbol: string }) {
  const { data, isLoading } = useLsOrderbook(symbol)
  const ob = data && typeof data === 'object' ? (data as Record<string, string>) : null

  if (isLoading) return <div className="text-xs text-center py-4 text-muted-foreground">로딩중...</div>
  if (!ob) return <div className="text-xs text-center py-4 text-muted-foreground">LS 호가 데이터 없음</div>

  return (
    <Card>
      <CardContent className="p-2 space-y-1">
        <div className="grid grid-cols-2 gap-1 text-[10px]">
          {[1,2,3,4,5].map(n => {
            const askP = ob[`offerho${n}`] || ob[`askp${n}`]
            const bidP = ob[`bidho${n}`] || ob[`bidp${n}`]
            const askQ = ob[`offerrem${n}`] || ob[`askq${n}`]
            const bidQ = ob[`bidrem${n}`] || ob[`bidq${n}`]
            return (
              <div key={n} className="contents">
                <div className="flex justify-between bg-blue-50 dark:bg-blue-950/20 px-1.5 py-0.5 rounded">
                  <span className="text-blue-600 font-mono">{askP ? Number(askP).toLocaleString() : '-'}</span>
                  <span className="font-mono text-muted-foreground">{askQ ? Number(askQ).toLocaleString() : '-'}</span>
                </div>
                <div className="flex justify-between bg-red-50 dark:bg-red-950/20 px-1.5 py-0.5 rounded">
                  <span className="text-red-600 font-mono">{bidP ? Number(bidP).toLocaleString() : '-'}</span>
                  <span className="font-mono text-muted-foreground">{bidQ ? Number(bidQ).toLocaleString() : '-'}</span>
                </div>
              </div>
            )
          })}
        </div>
        <div className="grid grid-cols-3 gap-1 text-[10px] text-center border-t pt-1">
          {ob.totofferrem && <div><span className="text-muted-foreground">총매도잔량</span><div className="font-mono">{Number(ob.totofferrem).toLocaleString()}</div></div>}
          {ob.totbidrem && <div><span className="text-muted-foreground">총매수잔량</span><div className="font-mono">{Number(ob.totbidrem).toLocaleString()}</div></div>}
          {ob.close && <div><span className="text-muted-foreground">현재가</span><div className="font-mono font-bold">{Number(ob.close).toLocaleString()}</div></div>}
        </div>
      </CardContent>
    </Card>
  )
}

function LsTickTradePanel({ symbol }: { symbol: string }) {
  const { data: timeTrade, isLoading: l1 } = useLsTimeTrade(symbol)
  const { data: detail, isLoading: l2 } = useLsTradeDetail(symbol)

  const rows = Array.isArray(timeTrade) ? timeTrade : (timeTrade as Record<string, unknown>)?.output1 ? (timeTrade as Record<string, unknown[]>).output1 : []
  const detailRows = Array.isArray(detail) ? detail : (detail as Record<string, unknown>)?.output1 ? (detail as Record<string, unknown[]>).output1 : []
  const allRows = [...(rows as Record<string, string>[]), ...(detailRows as Record<string, string>[])].slice(0, 30)

  if (l1 || l2) return <div className="text-xs text-center py-4 text-muted-foreground">로딩중...</div>

  return (
    <div className="max-h-60 overflow-auto">
      <table className="w-full text-[10px]">
        <thead className="sticky top-0 bg-background border-b">
          <tr><th className="py-0.5 px-1 text-left">시간</th><th className="py-0.5 px-1 text-right">가격</th><th className="py-0.5 px-1 text-right">수량</th><th className="py-0.5 px-1 text-right">구분</th></tr>
        </thead>
        <tbody>
          {allRows.map((r, i) => (
            <tr key={i} className="border-b last:border-0">
              <td className="py-0.5 px-1 font-mono">{r.chetime || r.time || '-'}</td>
              <td className="py-0.5 px-1 text-right font-mono">{r.price ? Number(r.price).toLocaleString() : r.close ? Number(r.close).toLocaleString() : '-'}</td>
              <td className="py-0.5 px-1 text-right font-mono">{r.cvolume || r.vol || '-'}</td>
              <td className="py-0.5 px-1 text-right">{r.sign === '1' || r.sign === '2' ? <Badge variant="destructive" className="text-[8px] h-3.5 px-1">매수</Badge> : r.sign === '4' || r.sign === '5' ? <Badge variant="outline" className="text-[8px] h-3.5 px-1 text-blue-500">매도</Badge> : '-'}</td>
            </tr>
          ))}
          {allRows.length === 0 && <tr><td colSpan={4} className="py-4 text-center text-muted-foreground">체결 데이터 없음</td></tr>}
        </tbody>
      </table>
    </div>
  )
}

function LsVolumeSurgePanel() {
  const { data, isLoading } = useLsVolumeSurge()
  const rows = Array.isArray(data) ? data : (data as Record<string, unknown>)?.output1 ? (data as Record<string, unknown[]>).output1 : []

  if (isLoading) return <div className="text-xs text-center py-4 text-muted-foreground">로딩중...</div>

  return (
    <div className="max-h-60 overflow-auto">
      <table className="w-full text-[10px]">
        <thead className="sticky top-0 bg-background border-b">
          <tr><th className="py-0.5 px-1 text-left">종목</th><th className="py-0.5 px-1 text-right">현재가</th><th className="py-0.5 px-1 text-right">등락률</th><th className="py-0.5 px-1 text-right">거래량</th></tr>
        </thead>
        <tbody>
          {(rows as Record<string, string>[]).slice(0, 20).map((r, i) => (
            <tr key={i} className="border-b last:border-0 hover:bg-muted/50">
              <td className="py-0.5 px-1 font-medium truncate max-w-[80px]">{r.hname || r.name || r.shcode || '-'}</td>
              <td className="py-0.5 px-1 text-right font-mono">{r.price ? Number(r.price).toLocaleString() : '-'}</td>
              <td className={`py-0.5 px-1 text-right font-mono ${Number(r.diff || r.change || 0) > 0 ? 'text-red-500' : Number(r.diff || r.change || 0) < 0 ? 'text-blue-500' : ''}`}>{r.rate || r.pct || '-'}%</td>
              <td className="py-0.5 px-1 text-right font-mono">{r.volume ? Number(r.volume).toLocaleString() : '-'}</td>
            </tr>
          ))}
          {rows.length === 0 && <tr><td colSpan={4} className="py-4 text-center text-muted-foreground">데이터 없음</td></tr>}
        </tbody>
      </table>
    </div>
  )
}

function LsOvertimePanel({ symbol }: { symbol: string }) {
  const { data, isLoading } = useLsAfterHoursExpected(symbol)
  const info = data && typeof data === 'object' ? (data as Record<string, string>) : null

  if (isLoading) return <div className="text-xs text-center py-4 text-muted-foreground">로딩중...</div>
  if (!info) return <div className="text-xs text-center py-4 text-muted-foreground">시간외 데이터 없음</div>

  return (
    <Card>
      <CardContent className="p-3">
        <h4 className="text-xs font-semibold mb-2">시간외 예상체결</h4>
        <div className="grid grid-cols-2 gap-2 text-xs">
          {info.price && <div><span className="text-muted-foreground">예상가</span> <span className="font-semibold">{Number(info.price).toLocaleString()}</span></div>}
          {info.sign && <div><span className="text-muted-foreground">등락</span> <span className={Number(info.change || 0) > 0 ? 'text-red-500 font-semibold' : 'text-blue-500 font-semibold'}>{info.change || '-'}</span></div>}
          {info.volume && <div><span className="text-muted-foreground">거래량</span> <span className="font-mono">{Number(info.volume).toLocaleString()}</span></div>}
          {info.bidho && <div><span className="text-muted-foreground">매수호가</span> <span className="font-mono">{Number(info.bidho).toLocaleString()}</span></div>}
          {info.offerho && <div><span className="text-muted-foreground">매도호가</span> <span className="font-mono">{Number(info.offerho).toLocaleString()}</span></div>}
          {info.bidrem && <div><span className="text-muted-foreground">매수잔량</span> <span className="font-mono">{Number(info.bidrem).toLocaleString()}</span></div>}
        </div>
      </CardContent>
    </Card>
  )
}

function LsPivotPanel({ symbol }: { symbol: string }) {
  const { data, isLoading } = useLsPivot(symbol)
  const pivot = data && typeof data === 'object' ? (data as Record<string, string>) : null

  if (isLoading) return <div className="text-xs text-center py-4 text-muted-foreground">로딩중...</div>
  if (!pivot) return <div className="text-xs text-center py-4 text-muted-foreground">피봇 데이터 없음</div>

  return (
    <Card>
      <CardContent className="p-3">
        <h4 className="text-xs font-semibold mb-2">피봇 포인트</h4>
        <div className="space-y-1 text-xs">
          {['R3', 'R2', 'R1', 'PP', 'S1', 'S2', 'S3'].map(label => {
            const key = label.toLowerCase()
            const val = pivot[key] || pivot[`pivot_${key}`] || pivot[`${key}_price`]
            const isResist = label.startsWith('R')
            const isSupport = label.startsWith('S')
            return val ? (
              <div key={label} className="flex items-center justify-between">
                <Badge variant={isResist ? 'destructive' : isSupport ? 'default' : 'secondary'} className="text-[10px] h-4 w-8 justify-center">{label}</Badge>
                <span className="font-mono">{Number(val).toLocaleString()}</span>
              </div>
            ) : null
          })}
        </div>
      </CardContent>
    </Card>
  )
}

function LsChartPanel({ symbol }: { symbol: string }) {
  const [chartType, setChartType] = useState<'minute' | 'tick' | 'weekly'>('minute')
  const { data: minute } = useLsMinuteChart(symbol, 5, { enabled: chartType === 'minute' })
  const { data: tick } = useLsTickChart(symbol, { enabled: chartType === 'tick' })
  const { data: weekly } = useLsWeeklyMonthlyChart(symbol, 'W', { enabled: chartType === 'weekly' })

  const chartData = chartType === 'minute' ? minute : chartType === 'tick' ? tick : weekly
  const rows = Array.isArray(chartData) ? chartData : (chartData as Record<string, unknown>)?.output1 ? (chartData as Record<string, unknown[]>).output1 : []

  return (
    <div className="space-y-2">
      <div className="flex gap-1">
        <Button size="sm" variant={chartType === 'minute' ? 'default' : 'outline'} className="text-[10px] h-6 px-2" onClick={() => setChartType('minute')}>5분봉</Button>
        <Button size="sm" variant={chartType === 'tick' ? 'default' : 'outline'} className="text-[10px] h-6 px-2" onClick={() => setChartType('tick')}>틱봉</Button>
        <Button size="sm" variant={chartType === 'weekly' ? 'default' : 'outline'} className="text-[10px] h-6 px-2" onClick={() => setChartType('weekly')}>주봉</Button>
      </div>
      <div className="max-h-48 overflow-auto">
        <table className="w-full text-[10px]">
          <thead className="sticky top-0 bg-background border-b">
            <tr><th className="py-0.5 px-1 text-left">일시</th><th className="py-0.5 px-1 text-right">시</th><th className="py-0.5 px-1 text-right">고</th><th className="py-0.5 px-1 text-right">저</th><th className="py-0.5 px-1 text-right">종</th><th className="py-0.5 px-1 text-right">거래량</th></tr>
          </thead>
          <tbody>
            {(rows as Record<string, string>[]).slice(0, 20).map((r, i) => (
              <tr key={i} className="border-b last:border-0">
                <td className="py-0.5 px-1 font-mono">{r.date || r.time || r.dt || '-'}</td>
                <td className="py-0.5 px-1 text-right font-mono">{r.open ? Number(r.open).toLocaleString() : '-'}</td>
                <td className="py-0.5 px-1 text-right font-mono">{r.high ? Number(r.high).toLocaleString() : '-'}</td>
                <td className="py-0.5 px-1 text-right font-mono">{r.low ? Number(r.low).toLocaleString() : '-'}</td>
                <td className="py-0.5 px-1 text-right font-mono">{r.close ? Number(r.close).toLocaleString() : '-'}</td>
                <td className="py-0.5 px-1 text-right font-mono">{r.vol || r.volume ? Number(r.vol || r.volume).toLocaleString() : '-'}</td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={6} className="py-4 text-center text-muted-foreground">차트 데이터 없음</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}
