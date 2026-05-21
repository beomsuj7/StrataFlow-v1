'use client'

import { useState } from 'react'
import { useAIBriefing } from '@/lib/hooks/use-queries'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { CardSkeleton } from '@/components/ui/skeletons'
import { Input } from '@/components/ui/input'
import { RefreshCw, CalendarDays, TrendingUp, AlertTriangle, Lightbulb, Clock, AlertCircle } from 'lucide-react'

function getIconType(title: string): string {
  if (/시장|개요|요약/.test(title)) return 'trend'
  if (/위험|리스크|경고/.test(title)) return 'alert'
  if (/추천|전략|기회/.test(title)) return 'idea'
  return 'clock'
}

function parseBriefingSections(text: string) {
  const sections: { title: string; icon: string; content: string }[] = []
  const lines = text.split('\n')
  let current: { title: string; icon: string; lines: string[] } | null = null

  for (const line of lines) {
    const headerMatch = /^#{1,3}\s+(.+)/.exec(line)
    if (headerMatch) {
      if (current) sections.push({ title: current.title, icon: current.icon, content: current.lines.join('\n').trim() })
      const title = headerMatch[1].trim()
      current = { title, icon: getIconType(title), lines: [] }
    } else {
      current ??= { title: '시장 개요', icon: 'trend', lines: [] }
      current.lines.push(line)
    }
  }
  if (current) sections.push({ title: current.title, icon: current.icon, content: current.lines.join('\n').trim() })
  return sections
}

const SECTION_ICONS: Record<string, typeof TrendingUp> = {
  trend: TrendingUp,
  alert: AlertTriangle,
  idea: Lightbulb,
  clock: Clock,
}

export default function BriefingTab() {
  const today = new Date().toISOString().slice(0, 10)
  const [targetDate, setTargetDate] = useState(today)
  const { data: briefing, isLoading, isError, refetch, dataUpdatedAt } = useAIBriefing(
    targetDate === today ? undefined : targetDate,
    { staleTime: 600_000 },
  )

  if (isLoading) return <CardSkeleton className="h-64" />

  if (isError) return (
    <div className="p-3 space-y-3">
      <h3 className="text-sm font-semibold">AI 일일 마켓 브리핑</h3>
      <div className="flex flex-col items-center justify-center gap-3 py-12">
        <AlertCircle className="h-8 w-8 text-destructive" />
        <p className="text-sm text-muted-foreground">브리핑 데이터를 불러오는데 실패했습니다</p>
        <Button size="sm" variant="outline" onClick={() => refetch()}>
          <RefreshCw className="h-3 w-3 mr-1" /> 다시 시도
        </Button>
      </div>
    </div>
  )

  const rawText = briefing?.briefing || briefing?.market_summary || ''
  const sections = rawText ? parseBriefingSections(rawText) : []
  const hasSections = sections.length > 1

  return (
    <div className="p-3 space-y-3">
      {/* Header with date picker */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-semibold">AI 일일 마켓 브리핑</h3>
          {dataUpdatedAt > 0 && (
            <span className="text-[10px] text-muted-foreground">
              {new Date(dataUpdatedAt).toLocaleTimeString('ko-KR')} 갱신
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1">
            <CalendarDays className="h-3.5 w-3.5 text-muted-foreground" />
            <Input
              type="date"
              className="h-8 sm:h-7 text-xs w-full sm:w-36"
              value={targetDate}
              max={today}
              onChange={(e) => setTargetDate(e.target.value)}
            />
          </div>
          <Button size="sm" variant="ghost" className="h-7 text-xs" onClick={() => refetch()}>
            <RefreshCw className="h-3 w-3 mr-1" /> 새로고침
          </Button>
        </div>
      </div>

      {!briefing && (
        <Card>
          <CardContent className="py-12 text-center">
            <p className="text-sm text-muted-foreground">브리핑 데이터를 불러올 수 없습니다</p>
            <Button size="sm" variant="outline" className="mt-3" onClick={() => refetch()}>
              <RefreshCw className="h-3 w-3 mr-1" /> 다시 시도
            </Button>
          </CardContent>
        </Card>
      )}

      {briefing && !hasSections && (
        <Card>
          <CardHeader className="py-3 px-4">
            <CardTitle className="text-sm">마켓 브리핑</CardTitle>
            <CardDescription className="text-xs">
              {briefing.date || new Date().toLocaleDateString('ko-KR', { year: 'numeric', month: 'long', day: 'numeric' })}
            </CardDescription>
          </CardHeader>
          <CardContent className="px-4 pb-4">
            <div className="prose prose-sm dark:prose-invert max-w-none">
              <div className="whitespace-pre-wrap text-sm leading-relaxed">{rawText || JSON.stringify(briefing, null, 2)}</div>
            </div>
          </CardContent>
        </Card>
      )}

      {briefing && hasSections && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {sections.map((section) => {
            const Icon = SECTION_ICONS[section.icon] || Clock
            return (
              <Card key={section.title} className={sections.indexOf(section) === 0 ? 'md:col-span-2' : ''}>
                <CardHeader className="py-3 px-4">
                  <CardTitle className="text-sm flex items-center gap-1.5">
                    <Icon className="h-4 w-4 text-primary" />
                    {section.title}
                  </CardTitle>
                </CardHeader>
                <CardContent className="px-4 pb-4">
                  <div className="prose prose-sm dark:prose-invert max-w-none">
                    <div className="whitespace-pre-wrap text-sm leading-relaxed">{section.content}</div>
                  </div>
                </CardContent>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
