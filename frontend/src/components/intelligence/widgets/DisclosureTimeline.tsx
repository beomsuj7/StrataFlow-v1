'use client'

/**
 * DisclosureTimeline — Shows corporate disclosure events in a timeline.
 * Uses useDisclosures and useCorporateActions hooks.
 */

import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { CardSkeleton } from '@/components/ui/skeletons'
import { cn, formatStockLabel } from '@/lib/utils'
import { FileText, Calendar } from 'lucide-react'
import { useStockNames } from '@/lib/hooks/use-queries'
import { useDisclosures, useCorporateActions } from '@/lib/hooks/use-stock-queries'

interface DisclosureTimelineProps {
  symbol: string
  days?: number
}

function typeColor(type?: string) {
  if (type?.includes('배당') || type?.includes('dividend')) return 'border-green-500 bg-green-500'
  if (type?.includes('분할') || type?.includes('split')) return 'border-purple-500 bg-purple-500'
  if (type?.includes('공시') || type?.includes('filing')) return 'border-blue-500 bg-blue-500'
  if (type?.includes('실적') || type?.includes('earning')) return 'border-orange-500 bg-orange-500'
  return 'border-gray-400 bg-gray-400'
}

export default function DisclosureTimeline({ symbol, days = 90 }: DisclosureTimelineProps) {
  const valid = /^\d{6}$/.test(symbol)
  const { data: disclosures, isLoading: dLoading } = useDisclosures(symbol, days, {
    enabled: valid,
    staleTime: 300_000,
  })
  const { data: corpActions, isLoading: cLoading } = useCorporateActions(symbol, {
    enabled: valid,
    staleTime: 300_000,
  })
  const { data: nameMap } = useStockNames(valid ? [symbol] : [])

  if (!valid) return null
  if (dLoading || cLoading) return <CardSkeleton className="h-40" />

  // Merge and sort events
  const events: { date: string; title: string; type: string; detail?: string }[] = []

  if (disclosures && Array.isArray(disclosures)) {
    disclosures.forEach((d: { date?: string; filing_date?: string; title?: string; type?: string; summary?: string }) => {
      events.push({
        date: d.date || d.filing_date || '',
        title: d.title || '공시',
        type: d.type || '공시',
        detail: d.summary,
      })
    })
  }

  if (corpActions && Array.isArray(corpActions)) {
    corpActions.forEach((ca: { date?: string; action_date?: string; action_type?: string; description?: string }) => {
      events.push({
        date: ca.date || ca.action_date || '',
        title: ca.description || ca.action_type || '기업 이벤트',
        type: ca.action_type || 'event',
      })
    })
  }

  events.sort((a, b) => b.date.localeCompare(a.date))

  if (events.length === 0) return null

  return (
    <Card>
      <CardHeader className="py-3 px-4">
        <CardTitle className="text-sm flex items-center gap-1.5">
          <FileText className="h-4 w-4 text-primary" /> 공시/이벤트 타임라인
        </CardTitle>
        <CardDescription className="text-xs">
          {formatStockLabel(nameMap?.[symbol], symbol)} — 최근 {days}일 ({events.length}건)
        </CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-3">
        <div className="relative pl-4 border-l border-border space-y-3">
          {events.slice(0, 10).map((evt, i) => (
            <div key={`${evt.date}-${i}`} className="relative">
              {/* Timeline dot */}
              <div className={cn('absolute -left-[21px] top-1 w-2.5 h-2.5 rounded-full border-2', typeColor(evt.type))} />
              <div className="flex items-start gap-2">
                <div className="flex items-center gap-1 text-[9px] text-muted-foreground shrink-0 w-16">
                  <Calendar className="h-2.5 w-2.5" />
                  {evt.date.slice(5) || 'N/A'}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="text-[11px] font-medium line-clamp-1">{evt.title}</p>
                  {evt.detail && <p className="text-[10px] text-muted-foreground line-clamp-1 mt-0.5">{evt.detail}</p>}
                  <Badge variant="outline" className="text-[9px] mt-0.5">{evt.type}</Badge>
                </div>
              </div>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  )
}
