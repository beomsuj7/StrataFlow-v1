'use client'

/**
 * WsTypesPanel — KIS WebSocket 구독 유형 탐색기
 *
 * /kis/ws-types API를 통해 7개 카테고리, 60개 실시간 구독 유형을 보여줍니다.
 * 각 구독 유형의 이름, 설명, TR ID를 카테고리별로 그룹핑하여 표시합니다.
 */

import { useState } from 'react'
import { useKisWsTypes } from '@/lib/hooks/use-kis-queries'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeletons'
import { Radio, Wifi, WifiOff } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { KisWsType, KisWsTypesResponse } from '@/lib/api/kis'
import { useRealtimeStore } from '@/stores/realtime-store'

const CATEGORY_LABELS: Record<string, string> = {
  domestic_stock: '국내주식',
  overseas_stock: '해외주식',
  domestic_futureoption: '국내선물옵션',
  overseas_futureoption: '해외선물옵션',
  elw: 'ELW',
  etf: 'ETF/ETN',
  bond: '채권',
}

const CATEGORY_COLORS: Record<string, string> = {
  domestic_stock: 'bg-blue-500/10 text-blue-600 border-blue-500/30',
  overseas_stock: 'bg-emerald-500/10 text-emerald-600 border-emerald-500/30',
  domestic_futureoption: 'bg-orange-500/10 text-orange-600 border-orange-500/30',
  overseas_futureoption: 'bg-purple-500/10 text-purple-600 border-purple-500/30',
  elw: 'bg-pink-500/10 text-pink-600 border-pink-500/30',
  etf: 'bg-cyan-500/10 text-cyan-600 border-cyan-500/30',
  bond: 'bg-amber-500/10 text-amber-600 border-amber-500/30',
}

export default function WsTypesPanel() {
  const [selectedCategory, setSelectedCategory] = useState<string | undefined>(undefined)
  const { data, isLoading, isError, refetch } = useKisWsTypes(selectedCategory)
  const wsConnected = useRealtimeStore((s) => s.connected)

  // Group types by category when no filter
  const grouped = (() => {
    if (!data?.types) return {} as Record<string, KisWsType[]>
    const map: Record<string, KisWsType[]> = {}
    for (const t of data.types) {
      if (!map[t.category]) map[t.category] = []
      map[t.category].push(t)
    }
    return map
  })()

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div className="flex items-center gap-2">
          <Radio className="h-4 w-4 text-primary" />
          <h3 className="font-semibold text-sm">KIS WebSocket 실시간 구독 유형</h3>
          <Badge variant="outline" className="text-xs">
            {data?.total ?? 60}개
          </Badge>
          <div className="flex items-center gap-1">
            {wsConnected ? (
              <Wifi className="h-3.5 w-3.5 text-green-500" />
            ) : (
              <WifiOff className="h-3.5 w-3.5 text-muted-foreground" />
            )}
            <span className="text-xs text-muted-foreground">
              {wsConnected ? '연결됨' : '미연결'}
            </span>
          </div>
        </div>
      </div>

      {/* Category filter buttons */}
      <div className="flex flex-wrap gap-1.5">
        <Button
          variant={selectedCategory === undefined ? 'default' : 'outline'}
          size="sm"
          className="h-7 text-xs"
          onClick={() => setSelectedCategory(undefined)}
        >
          전체
        </Button>
        {(data?.categories ?? Object.keys(CATEGORY_LABELS)).map((cat) => (
          <Button
            key={cat}
            variant={selectedCategory === cat ? 'default' : 'outline'}
            size="sm"
            className="h-7 text-xs"
            onClick={() => setSelectedCategory(cat)}
          >
            {CATEGORY_LABELS[cat] ?? cat}
          </Button>
        ))}
      </div>

      {/* Loading */}
      {isLoading && (
        <div className="space-y-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full rounded-lg" />
          ))}
        </div>
      )}

      {/* Error */}
      {isError && (
        <Card className="border-destructive">
          <CardContent className="p-4 text-sm text-destructive flex items-center gap-2">
            <span>데이터 로드 실패</span>
            <Button variant="outline" size="sm" onClick={() => refetch()}>
              재시도
            </Button>
          </CardContent>
        </Card>
      )}

      {/* Category groups */}
      {!isLoading && !isError && Object.entries(grouped).map(([category, types]) => (
        <Card key={category} className="overflow-hidden">
          <CardHeader className="pb-2 pt-3 px-4">
            <CardTitle className="text-sm flex items-center gap-2">
              <Badge
                variant="outline"
                className={cn('text-[10px] px-1.5', CATEGORY_COLORS[category])}
              >
                {CATEGORY_LABELS[category] ?? category}
              </Badge>
              <span className="text-muted-foreground text-xs font-normal">
                {types.length}개 구독 유형
              </span>
            </CardTitle>
          </CardHeader>
          <CardContent className="px-4 pb-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
              {types.map((t) => (
                <div
                  key={`${t.category}-${t.name}`}
                  className="border rounded-md p-2.5 hover:bg-muted/50 transition-colors"
                >
                  <div className="flex items-start justify-between gap-1">
                    <span className="text-xs font-medium truncate">{t.description}</span>
                    <Badge variant="secondary" className="text-[10px] shrink-0 font-mono">
                      {t.tr_id}
                    </Badge>
                  </div>
                  <p className="text-[10px] text-muted-foreground mt-1 font-mono">{t.name}</p>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  )
}
