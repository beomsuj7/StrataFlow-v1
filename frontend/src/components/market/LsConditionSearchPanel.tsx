'use client'

import { useState, useMemo } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { useLsConditionList } from '@/lib/hooks/use-ls-queries'

export default function LsConditionSearchPanel() {
  const { data: conditions, isLoading } = useLsConditionList()
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null)

  const condList = Array.isArray(conditions) ? conditions : (conditions as Record<string, unknown>)?.output1 ? (conditions as Record<string, unknown[]>).output1 : []

  return (
    <div className="space-y-3">
      <div className="text-sm text-muted-foreground">
        LS 저장된 조건검색식 목록입니다. 조건검색 실행은 백엔드 API를 통해 수행됩니다.
      </div>

      {isLoading && (
        <div className="text-center py-8 text-sm text-muted-foreground">조건검색식 로딩 중...</div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
        {(condList as Record<string, string>[]).map((cond, i) => (
          <Card
            key={`cond-${i}`}
            className={cn('cursor-pointer transition-colors hover:bg-accent/30', selectedIdx === i && 'ring-2 ring-primary')}
            onClick={() => setSelectedIdx(selectedIdx === i ? null : i)}
          >
            <CardContent className="p-3">
              <div className="text-xs font-medium">{cond.cond_name || cond.name || cond.title || `조건 ${i + 1}`}</div>
              {cond.cond_no && <div className="text-[10px] text-muted-foreground mt-0.5">번호: {cond.cond_no}</div>}
              {cond.grtno && <div className="text-[10px] text-muted-foreground">그룹: {cond.grtno}</div>}
              {cond.cnt && <div className="text-[10px] text-muted-foreground">결과: {cond.cnt}건</div>}
            </CardContent>
          </Card>
        ))}
      </div>

      {condList.length === 0 && !isLoading && (
        <div className="text-center py-12 text-muted-foreground text-sm">저장된 조건검색식이 없습니다.</div>
      )}

      {selectedIdx !== null && (condList as Record<string, string>[])[selectedIdx] && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">조건 상세</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-1">
              {Object.entries((condList as Record<string, string>[])[selectedIdx]).map(([key, val]) => (
                <div key={key} className="flex justify-between text-[11px] px-1 py-0.5 bg-accent/20 rounded">
                  <span className="text-muted-foreground">{key}</span>
                  <span className="tabular-nums">{String(val || '-')}</span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  )
}
