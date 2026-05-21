'use client'

/**
 * Journal Search Widget
 * Full-text search over trading journal entries via Elasticsearch.
 */

import { useState, useCallback } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Badge } from '@/components/ui/badge'
import { CardSkeleton } from '@/components/ui/skeletons'
import { Search, BookOpen, TrendingUp, TrendingDown } from 'lucide-react'
import { useJournalSearch } from '@/lib/hooks/use-intelligence-queries'
import { useStockNames } from '@/lib/hooks/use-queries'
import { formatStockLabel } from '@/lib/utils'

export default function JournalSearchWidget() {
  const [query, setQuery] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')

  const handleSearch = useCallback((value: string) => {
    setQuery(value)
    // Simple debounce via timeout
    const timer = setTimeout(() => setDebouncedQuery(value), 400)
    return () => clearTimeout(timer)
  }, [])

  const { data, isLoading } = useJournalSearch(debouncedQuery, { days: 90, size: 10 })

  const symbols = data?.results?.map((r) => r.symbol).filter(Boolean) ?? []
  const { data: nameMap } = useStockNames(symbols)

  return (
    <Card>
      <CardHeader className="py-3 px-4">
        <CardTitle className="text-sm flex items-center gap-1.5">
          <BookOpen className="h-4 w-4" />
          매매일지 검색 (ES)
        </CardTitle>
      </CardHeader>
      <CardContent className="px-4 pb-3 space-y-3">
        <div className="relative">
          <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
          <Input
            placeholder="전략명, 조건, 메모 검색..."
            value={query}
            onChange={(e) => handleSearch(e.target.value)}
            className="pl-8 h-8 text-xs"
          />
        </div>

        {isLoading && <CardSkeleton className="h-24" />}

        {data && data.results.length > 0 && (
          <div className="space-y-1.5 max-h-60 overflow-y-auto">
            <p className="text-[10px] text-muted-foreground">
              {data.total}건 · {data.took_ms}ms
            </p>
            {data.results.map((entry) => (
              <div
                key={entry.entry_id}
                className="flex items-start gap-2 p-2 rounded-md border text-xs hover:bg-accent/50 transition-colors"
              >
                {entry.side === 'BUY' ? (
                  <TrendingUp className="h-3.5 w-3.5 text-green-500 mt-0.5 shrink-0" />
                ) : (
                  <TrendingDown className="h-3.5 w-3.5 text-red-500 mt-0.5 shrink-0" />
                )}
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-1.5 mb-0.5">
                    <span className="font-medium">
                      {formatStockLabel(nameMap?.[entry.symbol], entry.symbol)}
                    </span>
                    <Badge variant="outline" className="text-[9px] px-1">
                      {entry.side}
                    </Badge>
                    {entry.trigger_strategy_name && (
                      <Badge variant="secondary" className="text-[9px] px-1">
                        {entry.trigger_strategy_name}
                      </Badge>
                    )}
                  </div>
                  {entry.trigger_condition && (
                    <p
                      className="text-muted-foreground truncate"
                      dangerouslySetInnerHTML={{
                        __html: entry.highlight?.trigger_condition?.[0] ?? entry.trigger_condition,
                      }}
                    />
                  )}
                  {entry.realized_pnl != null && (
                    <span className={entry.realized_pnl >= 0 ? 'text-green-600' : 'text-red-600'}>
                      P&L: {entry.realized_pnl >= 0 ? '+' : ''}{Math.round(entry.realized_pnl).toLocaleString()}원
                    </span>
                  )}
                </div>
                <span className="text-[9px] text-muted-foreground shrink-0">
                  {entry.timestamp?.slice(0, 10)}
                </span>
              </div>
            ))}
          </div>
        )}

        {data && data.results.length === 0 && debouncedQuery && (
          <p className="text-xs text-muted-foreground text-center py-4">
            검색 결과가 없습니다
          </p>
        )}
      </CardContent>
    </Card>
  )
}
