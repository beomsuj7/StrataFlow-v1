'use client'

import { useState } from 'react'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import {
  useLsTimeTrade,
  useLsTradeChart,
  useLsPivot,
  useLsShortSell,
  useLsBrokerTrade,
  useLsForeignInst,
} from '@/lib/hooks/use-ls-queries'

/* ─── Tick Trade Table (시간대별 체결) ─── */
function TickTradeSection({ symbol }: { symbol: string }) {
  const { data, isLoading } = useLsTimeTrade(symbol, { refetchInterval: 5000 })
  const rows = Array.isArray(data) ? data : (data as Record<string, unknown>)?.output1 ? (data as Record<string, unknown[]>).output1 : []

  if (isLoading) return <div className="flex items-center justify-center h-20 text-xs text-muted-foreground">로딩 중...</div>

  return (
    <div className="overflow-auto max-h-full">
      <table className="w-full text-[11px]">
        <thead className="sticky top-0 bg-background border-b">
          <tr className="text-muted-foreground">
            <th className="text-left py-1 px-1">시간</th>
            <th className="text-right py-1 px-1">가격</th>
            <th className="text-right py-1 px-1">수량</th>
            <th className="text-center py-1 px-1">구분</th>
          </tr>
        </thead>
        <tbody>
          {(rows as Record<string, string>[]).slice(0, 50).map((row, i) => {
            const price = Number(row.price || row.chetime || 0)
            const vol = Number(row.cvolume || row.mdvolume || row.msvolume || 0)
            const isBuy = row.sign === '2' || row.buysell === '1' || Number(row.cvolume || 0) > 0
            return (
              <tr key={`tick-${i}`} className="border-b border-border/30 hover:bg-accent/30">
                <td className="py-0.5 px-1 tabular-nums">{row.chetime || row.time || '-'}</td>
                <td className="py-0.5 px-1 text-right tabular-nums font-medium">{price.toLocaleString()}</td>
                <td className="py-0.5 px-1 text-right tabular-nums">{vol.toLocaleString()}</td>
                <td className={cn('py-0.5 px-1 text-center font-medium', isBuy ? 'text-red-500' : 'text-blue-500')}>
                  {isBuy ? '매수' : '매도'}
                </td>
              </tr>
            )
          })}
          {rows.length === 0 && (
            <tr><td colSpan={4} className="text-center py-4 text-muted-foreground">데이터 없음</td></tr>
          )}
        </tbody>
      </table>
    </div>
  )
}

/* ─── Trade Strength Chart (체결강도 추이) ─── */
function TradeStrengthSection({ symbol }: { symbol: string }) {
  const { data, isLoading } = useLsTradeChart(symbol, { refetchInterval: 10000 })
  const rows = Array.isArray(data) ? data : (data as Record<string, unknown>)?.output1 ? (data as Record<string, unknown[]>).output1 : []

  if (isLoading) return <div className="flex items-center justify-center h-20 text-xs text-muted-foreground">로딩 중...</div>

  return (
    <div className="space-y-2 p-1">
      <div className="text-xs font-medium text-muted-foreground">체결강도 추이 (매수/매도 비율)</div>
      <div className="overflow-auto max-h-full">
        <table className="w-full text-[11px]">
          <thead className="sticky top-0 bg-background border-b">
            <tr className="text-muted-foreground">
              <th className="text-left py-1 px-1">시간</th>
              <th className="text-right py-1 px-1">매수체결</th>
              <th className="text-right py-1 px-1">매도체결</th>
              <th className="text-right py-1 px-1">강도</th>
            </tr>
          </thead>
          <tbody>
            {(rows as Record<string, string>[]).slice(0, 30).map((row, i) => {
              const buyVol = Number(row.mdvolume || row.buy_volume || 0)
              const sellVol = Number(row.msvolume || row.sell_volume || 0)
              const strength = sellVol > 0 ? Number((buyVol / sellVol) * 100).toFixed(1) : '-'
              return (
                <tr key={`ts-${i}`} className="border-b border-border/30">
                  <td className="py-0.5 px-1 tabular-nums">{row.time || row.chetime || '-'}</td>
                  <td className="py-0.5 px-1 text-right tabular-nums text-red-500">{buyVol.toLocaleString()}</td>
                  <td className="py-0.5 px-1 text-right tabular-nums text-blue-500">{sellVol.toLocaleString()}</td>
                  <td className={cn('py-0.5 px-1 text-right font-medium tabular-nums', Number(strength) > 100 ? 'text-red-500' : 'text-blue-500')}>
                    {strength}%
                  </td>
                </tr>
              )
            })}
            {rows.length === 0 && (
              <tr><td colSpan={4} className="text-center py-4 text-muted-foreground">데이터 없음</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

/* ─── Pivot/Support-Resistance (피봇 포인트) ─── */
function PivotSection({ symbol }: { symbol: string }) {
  const { data, isLoading } = useLsPivot(symbol)
  const d = data as Record<string, string | number> | undefined

  if (isLoading) return <div className="flex items-center justify-center h-20 text-xs text-muted-foreground">로딩 중...</div>
  if (!d) return <div className="text-center py-4 text-xs text-muted-foreground">데이터 없음</div>

  const items = [
    { label: 'R3', value: d.r3 || d.resist3, color: 'text-red-500' },
    { label: 'R2', value: d.r2 || d.resist2, color: 'text-red-400' },
    { label: 'R1', value: d.r1 || d.resist1, color: 'text-red-300' },
    { label: 'Pivot', value: d.pivot || d.pivotprice, color: 'text-yellow-500 font-bold' },
    { label: 'S1', value: d.s1 || d.support1, color: 'text-blue-300' },
    { label: 'S2', value: d.s2 || d.support2, color: 'text-blue-400' },
    { label: 'S3', value: d.s3 || d.support3, color: 'text-blue-500' },
  ]

  return (
    <div className="space-y-2 p-2">
      <div className="text-xs font-medium text-muted-foreground">피봇 포인트 (지지/저항)</div>
      <div className="grid grid-cols-2 gap-1">
        {items.map((item) => (
          <div key={item.label} className="flex justify-between items-center px-2 py-1 bg-accent/20 rounded text-xs">
            <span className="text-muted-foreground">{item.label}</span>
            <span className={cn('tabular-nums font-medium', item.color)}>
              {item.value ? Number(item.value).toLocaleString() : '-'}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

/* ─── Short Sell (공매도) ─── */
function ShortSellSection({ symbol }: { symbol: string }) {
  const { data, isLoading } = useLsShortSell(symbol)
  const d = data as Record<string, string | number> | undefined

  if (isLoading) return <div className="flex items-center justify-center h-20 text-xs text-muted-foreground">로딩 중...</div>
  if (!d) return <div className="text-center py-4 text-xs text-muted-foreground">데이터 없음</div>

  return (
    <div className="space-y-2 p-2">
      <div className="text-xs font-medium text-muted-foreground">공매도 현황</div>
      <div className="grid grid-cols-2 gap-2 text-xs">
        {Object.entries(d).slice(0, 10).map(([key, val]) => (
          <div key={key} className="flex justify-between px-2 py-1 bg-accent/20 rounded">
            <span className="text-muted-foreground">{key}</span>
            <span className="tabular-nums font-medium">{typeof val === 'number' ? val.toLocaleString() : String(val)}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

/* ─── Broker Trade (증권사별 매매) ─── */
function BrokerTradeSection({ symbol }: { symbol: string }) {
  const { data, isLoading } = useLsBrokerTrade(symbol)
  const rows = Array.isArray(data) ? data : (data as Record<string, unknown>)?.output1 ? (data as Record<string, unknown[]>).output1 : []

  if (isLoading) return <div className="flex items-center justify-center h-20 text-xs text-muted-foreground">로딩 중...</div>

  return (
    <div className="overflow-auto max-h-full">
      <div className="text-xs font-medium text-muted-foreground p-1">증권사별 매매 동향</div>
      <table className="w-full text-[11px]">
        <thead className="sticky top-0 bg-background border-b">
          <tr className="text-muted-foreground">
            <th className="text-left py-1 px-1">증권사</th>
            <th className="text-right py-1 px-1">매수</th>
            <th className="text-right py-1 px-1">매도</th>
            <th className="text-right py-1 px-1">순매수</th>
          </tr>
        </thead>
        <tbody>
          {(rows as Record<string, string>[]).slice(0, 20).map((row, i) => {
            const net = Number(row.netamt || 0)
            return (
              <tr key={`broker-${i}`} className="border-b border-border/30">
                <td className="py-0.5 px-1">{row.tradname || row.membname || '-'}</td>
                <td className="py-0.5 px-1 text-right tabular-nums text-red-500">{Number(row.buyamt || row.mdvol || 0).toLocaleString()}</td>
                <td className="py-0.5 px-1 text-right tabular-nums text-blue-500">{Number(row.sellamt || row.msvol || 0).toLocaleString()}</td>
                <td className={cn('py-0.5 px-1 text-right tabular-nums font-medium', net > 0 ? 'text-red-500' : 'text-blue-500')}>
                  {net > 0 ? '+' : ''}{net.toLocaleString()}
                </td>
              </tr>
            )
          })}
          {rows.length === 0 && (
            <tr><td colSpan={4} className="text-center py-4 text-muted-foreground">데이터 없음</td></tr>
          )}
        </tbody>
      </table>
    </div>
  )
}

/* ─── Foreign/Inst (외인/기관 동향) ─── */
function ForeignInstSection({ symbol }: { symbol: string }) {
  const { data, isLoading } = useLsForeignInst(symbol)
  const d = data as Record<string, string | number> | undefined

  if (isLoading) return <div className="flex items-center justify-center h-20 text-xs text-muted-foreground">로딩 중...</div>
  if (!d) return <div className="text-center py-4 text-xs text-muted-foreground">데이터 없음</div>

  return (
    <div className="space-y-2 p-2">
      <div className="text-xs font-medium text-muted-foreground">외인/기관 매매 동향</div>
      <div className="grid grid-cols-2 gap-2 text-xs">
        {Object.entries(d).slice(0, 12).map(([key, val]) => (
          <div key={key} className="flex justify-between px-2 py-1 bg-accent/20 rounded">
            <span className="text-muted-foreground">{key}</span>
            <span className="tabular-nums font-medium">{typeof val === 'number' ? val.toLocaleString() : String(val)}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

/* ─── Main Panel ─── */
export default function LsDataPanel({ symbol }: { symbol: string }) {
  const [tab, setTab] = useState('tick-trade')

  return (
    <Tabs value={tab} onValueChange={setTab} className="flex flex-col h-full">
      <TabsList className="w-full justify-start rounded-none border-b bg-transparent px-1 shrink-0 overflow-x-auto">
        <TabsTrigger value="tick-trade" className="text-[11px]">체결</TabsTrigger>
        <TabsTrigger value="trade-strength" className="text-[11px]">체결강도</TabsTrigger>
        <TabsTrigger value="pivot" className="text-[11px]">피봇</TabsTrigger>
        <TabsTrigger value="short-sell" className="text-[11px]">공매도</TabsTrigger>
        <TabsTrigger value="broker" className="text-[11px]">증권사</TabsTrigger>
        <TabsTrigger value="foreign-inst" className="text-[11px]">외인/기관</TabsTrigger>
      </TabsList>

      <TabsContent value="tick-trade" className="flex-1 overflow-auto mt-0">
        <TickTradeSection symbol={symbol} />
      </TabsContent>
      <TabsContent value="trade-strength" className="flex-1 overflow-auto mt-0">
        <TradeStrengthSection symbol={symbol} />
      </TabsContent>
      <TabsContent value="pivot" className="flex-1 overflow-auto mt-0">
        <PivotSection symbol={symbol} />
      </TabsContent>
      <TabsContent value="short-sell" className="flex-1 overflow-auto mt-0">
        <ShortSellSection symbol={symbol} />
      </TabsContent>
      <TabsContent value="broker" className="flex-1 overflow-auto mt-0">
        <BrokerTradeSection symbol={symbol} />
      </TabsContent>
      <TabsContent value="foreign-inst" className="flex-1 overflow-auto mt-0">
        <ForeignInstSection symbol={symbol} />
      </TabsContent>
    </Tabs>
  )
}
