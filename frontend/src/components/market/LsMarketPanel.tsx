'use client'

import { useState } from 'react'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import {
  useLsPriceChange,
  useLsVolumeRank,
  useLsAmountRank,
  useLsPriceSurge,
  useLsPriceDrop,
  useLsJiga,
  useLsTickCount,
  useLsThemeGroup,
  useLsThemeSearch,
  useLsIndustryList,
  useLsIndustryPrice,
  useLsIndustryCompare,
  useLsSectorList,
  useLsSectorStocks,
  useLsSectorPrice,
} from '@/lib/hooks/use-ls-queries'

/* ─── Generic Ranking Table ─── */
function RankingTable({ data, title }: { data: unknown; title: string }) {
  const rows = Array.isArray(data) ? data : (data as Record<string, unknown>)?.output1 ? (data as Record<string, unknown[]>).output1 : []

  return (
    <div className="space-y-1">
      <div className="text-xs font-medium text-muted-foreground px-1">{title}</div>
      <div className="overflow-auto max-h-[60vh]">
        <table className="w-full text-[11px]">
          <thead className="sticky top-0 bg-background border-b">
            <tr className="text-muted-foreground">
              <th className="text-left py-1 px-1">#</th>
              <th className="text-left py-1 px-1">종목</th>
              <th className="text-right py-1 px-1">현재가</th>
              <th className="text-right py-1 px-1">등락률</th>
              <th className="text-right py-1 px-1">거래량</th>
            </tr>
          </thead>
          <tbody>
            {(rows as Record<string, string>[]).slice(0, 30).map((row, i) => {
              const change = Number(row.diff || row.change || row.prdyctrt || 0)
              return (
                <tr key={`rank-${i}`} className="border-b border-border/30 hover:bg-accent/30">
                  <td className="py-0.5 px-1 text-muted-foreground">{i + 1}</td>
                  <td className="py-0.5 px-1 font-medium">{row.hname || row.shtnIscd || row.name || '-'}</td>
                  <td className="py-0.5 px-1 text-right tabular-nums">{Number(row.price || row.close || 0).toLocaleString()}</td>
                  <td className={cn('py-0.5 px-1 text-right tabular-nums font-medium', change > 0 ? 'text-red-500' : change < 0 ? 'text-blue-500' : '')}>
                    {change > 0 ? '+' : ''}{typeof change === 'number' ? Number(change).toFixed(2) : change}%
                  </td>
                  <td className="py-0.5 px-1 text-right tabular-nums">{Number(row.volume || row.vol || 0).toLocaleString()}</td>
                </tr>
              )
            })}
            {rows.length === 0 && (
              <tr><td colSpan={5} className="text-center py-8 text-muted-foreground">데이터 없음</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

/* ─── LS Rankings Sub-Panel ─── */
function LsRankingsSection() {
  const [rankTab, setRankTab] = useState('price-change')
  const { data: priceChange } = useLsPriceChange(undefined, { enabled: rankTab === 'price-change' })
  const { data: volume } = useLsVolumeRank(undefined, { enabled: rankTab === 'volume' })
  const { data: amount } = useLsAmountRank(undefined, { enabled: rankTab === 'amount' })
  const { data: surge } = useLsPriceSurge({ enabled: rankTab === 'surge' })
  const { data: drop } = useLsPriceDrop({ enabled: rankTab === 'drop' })
  const { data: jiga } = useLsJiga({ enabled: rankTab === 'jiga' })
  const { data: tickCount } = useLsTickCount({ enabled: rankTab === 'tick-count' })

  const tabMap: Record<string, { data: unknown; title: string }> = {
    'price-change': { data: priceChange, title: '등락률 순위' },
    volume: { data: volume, title: '거래량 순위' },
    amount: { data: amount, title: '거래대금 순위' },
    surge: { data: surge, title: '급등주' },
    drop: { data: drop, title: '급락주' },
    jiga: { data: jiga, title: '시가총액 순위' },
    'tick-count': { data: tickCount, title: '체결건수 순위' },
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-1 px-1">
        {Object.entries(tabMap).map(([key, { title }]) => (
          <Button
            key={key}
            variant={rankTab === key ? 'default' : 'outline'}
            size="sm"
            className="text-[11px] h-6 px-2"
            onClick={() => setRankTab(key)}
          >
            {title}
          </Button>
        ))}
      </div>
      <RankingTable data={tabMap[rankTab]?.data} title={tabMap[rankTab]?.title || ''} />
    </div>
  )
}

/* ─── Theme Section ─── */
function ThemeSection() {
  const [keyword, setKeyword] = useState('')
  const { data: themes } = useLsThemeGroup()
  const { data: searchResults } = useLsThemeSearch(keyword, { enabled: keyword.length >= 2 })
  const rows = keyword.length >= 2
    ? (Array.isArray(searchResults) ? searchResults : [])
    : (Array.isArray(themes) ? themes : (themes as Record<string, unknown>)?.output1 ? (themes as Record<string, unknown[]>).output1 : [])

  return (
    <div className="space-y-2">
      <Input
        placeholder="테마 검색 (예: AI, 2차전지)"
        value={keyword}
        onChange={(e) => setKeyword(e.target.value)}
        className="h-7 text-xs"
      />
      <div className="overflow-auto max-h-[55vh]">
        <table className="w-full text-[11px]">
          <thead className="sticky top-0 bg-background border-b">
            <tr className="text-muted-foreground">
              <th className="text-left py-1 px-1">테마명</th>
              <th className="text-right py-1 px-1">등락률</th>
              <th className="text-right py-1 px-1">종목수</th>
            </tr>
          </thead>
          <tbody>
            {(rows as Record<string, string>[]).slice(0, 30).map((row, i) => {
              const change = Number(row.diff || row.change || row.uprate || 0)
              return (
                <tr key={`theme-${i}`} className="border-b border-border/30 hover:bg-accent/30 cursor-pointer">
                  <td className="py-1 px-1 font-medium">{row.tmname || row.theme_name || row.name || '-'}</td>
                  <td className={cn('py-1 px-1 text-right tabular-nums', change > 0 ? 'text-red-500' : 'text-blue-500')}>
                    {change > 0 ? '+' : ''}{Number(change).toFixed(2)}%
                  </td>
                  <td className="py-1 px-1 text-right tabular-nums">{row.cnt || row.stock_cnt || '-'}</td>
                </tr>
              )
            })}
            {rows.length === 0 && (
              <tr><td colSpan={3} className="text-center py-8 text-muted-foreground">데이터 없음</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

/* ─── Industry/Sector Section ─── */
function IndustrySectorSection() {
  const [mode, setMode] = useState<'industry' | 'sector'>('industry')
  const [selectedCode, setSelectedCode] = useState('')
  const { data: industryList } = useLsIndustryList({ enabled: mode === 'industry' })
  const { data: sectorList } = useLsSectorList({ enabled: mode === 'sector' })
  const { data: industryPrice } = useLsIndustryPrice(selectedCode, { enabled: mode === 'industry' && !!selectedCode })
  const { data: sectorPrice } = useLsSectorPrice(selectedCode, { enabled: mode === 'sector' && !!selectedCode })
  const { data: sectorStocks } = useLsSectorStocks(selectedCode, { enabled: mode === 'sector' && !!selectedCode })
  const { data: industryCompare } = useLsIndustryCompare({ enabled: mode === 'industry' })

  const items = mode === 'industry'
    ? (Array.isArray(industryList) ? industryList : (industryList as Record<string, unknown>)?.output1 ? (industryList as Record<string, unknown[]>).output1 : [])
    : (Array.isArray(sectorList) ? sectorList : (sectorList as Record<string, unknown>)?.output1 ? (sectorList as Record<string, unknown[]>).output1 : [])

  const priceData = mode === 'industry' ? industryPrice : sectorPrice

  return (
    <div className="space-y-2">
      <div className="flex gap-1">
        <Button variant={mode === 'industry' ? 'default' : 'outline'} size="sm" className="text-[11px] h-6" onClick={() => { setMode('industry'); setSelectedCode('') }}>업종</Button>
        <Button variant={mode === 'sector' ? 'default' : 'outline'} size="sm" className="text-[11px] h-6" onClick={() => { setMode('sector'); setSelectedCode('') }}>섹터/테마</Button>
      </div>
      <div className="grid grid-cols-2 gap-2">
        <div className="overflow-auto max-h-[50vh] border rounded">
          {(items as Record<string, string>[]).slice(0, 40).map((item, i) => {
            const code = item.upcode || item.sector_code || item.code || String(i)
            return (
              <button
                key={`ind-${i}`}
                onClick={() => setSelectedCode(code)}
                className={cn(
                  'w-full text-left px-2 py-1 text-[11px] hover:bg-accent/50 border-b border-border/30',
                  selectedCode === code && 'bg-primary/10 font-medium'
                )}
              >
                {item.hname || item.upname || item.sector_name || item.name || '-'}
              </button>
            )
          })}
          {items.length === 0 && <div className="text-center py-4 text-xs text-muted-foreground">로딩 중...</div>}
        </div>
        <div className="space-y-2">
          {selectedCode && priceData ? (
            <div className="space-y-1 text-xs">
              <div className="font-medium">시세 정보</div>
              {Object.entries(priceData as Record<string, unknown>).slice(0, 8).map(([key, val]) => (
                <div key={key} className="flex justify-between px-1 py-0.5 bg-accent/20 rounded text-[11px]">
                  <span className="text-muted-foreground">{key}</span>
                  <span className="tabular-nums">{typeof val === 'number' ? val.toLocaleString() : String(val || '-')}</span>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-center py-8 text-xs text-muted-foreground">
              {selectedCode ? '로딩 중...' : '좌측에서 업종/섹터를 선택하세요'}
            </div>
          )}
          {mode === 'sector' && !!sectorStocks && (
            <div className="space-y-1">
              <div className="text-xs font-medium">구성종목</div>
              {(Array.isArray(sectorStocks) ? sectorStocks : []).slice(0, 10).map((s: Record<string, string>, i: number) => (
                <div key={`ss-${i}`} className="flex justify-between text-[11px] px-1">
                  <span>{s.hname || s.name || '-'}</span>
                  <span className="tabular-nums">{Number(s.price || 0).toLocaleString()}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

/* ─── Main Panel ─── */
export default function LsMarketPanel() {
  const [tab, setTab] = useState('rankings')

  return (
    <div className="p-2">
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="w-full justify-start bg-transparent border-b px-0 overflow-x-auto">
          <TabsTrigger value="rankings" className="text-xs">LS 순위</TabsTrigger>
          <TabsTrigger value="themes" className="text-xs">테마</TabsTrigger>
          <TabsTrigger value="industry" className="text-xs">업종/섹터</TabsTrigger>
        </TabsList>

        <TabsContent value="rankings" className="mt-2">
          <LsRankingsSection />
        </TabsContent>
        <TabsContent value="themes" className="mt-2">
          <ThemeSection />
        </TabsContent>
        <TabsContent value="industry" className="mt-2">
          <IndustrySectorSection />
        </TabsContent>
      </Tabs>
    </div>
  )
}
