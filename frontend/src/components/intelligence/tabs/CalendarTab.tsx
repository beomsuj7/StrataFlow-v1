'use client'

import { useState, useMemo } from 'react'
import { useEconomicCalendar } from '@/lib/hooks/use-queries'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { CardSkeleton } from '@/components/ui/skeletons'
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip'
import { ChevronLeft, ChevronRight, Calendar as CalendarIcon, AlertCircle, RefreshCw } from 'lucide-react'
import { cn } from '@/lib/utils'

// --- Importance helpers ---
const IMPORTANCE_LABEL: Record<string, string> = { high: '중요', medium: '보통', low: '낮음' }
const IMPORTANCE_DOT: Record<string, string> = {
  high: 'bg-red-500',
  medium: 'bg-yellow-500',
  low: 'bg-blue-400',
}
const IMPORTANCE_BADGE: Record<string, 'destructive' | 'default' | 'secondary'> = {
  high: 'destructive',
  medium: 'default',
  low: 'secondary',
}

function dowColor(dow: number, isHeader?: boolean): string {
  if (dow === 0) return 'text-red-500'
  if (dow === 6) return 'text-blue-500'
  return isHeader ? 'text-muted-foreground' : 'text-foreground'
}

function eventBg(importance?: string): string {
  if (importance === 'high') return 'bg-red-500/10'
  if (importance === 'medium') return 'bg-yellow-500/10'
  return 'bg-blue-500/5'
}

// --- Date helpers (local timezone, no UTC shift) ---
function toDateKey(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

function getDaysInMonth(date: Date): Date[] {
  const year = date.getFullYear()
  const month = date.getMonth()
  const firstDay = new Date(year, month, 1)
  const lastDay = new Date(year, month + 1, 0)
  const days: Date[] = []

  // Padding for prev month (week starts on Sunday)
  const firstDow = firstDay.getDay()
  for (let i = firstDow - 1; i >= 0; i--) {
    days.push(new Date(year, month, -i))
  }

  // Current month
  for (let d = 1; d <= lastDay.getDate(); d++) {
    days.push(new Date(year, month, d))
  }

  // Padding for next month
  const lastDow = lastDay.getDay()
  for (let i = 1; i < 7 - lastDow; i++) {
    days.push(new Date(year, month + 1, i))
  }

  return days
}

// --- Types ---
interface CalendarEvent {
  date?: string
  datetime?: string
  title?: string
  event?: string
  country?: string
  region?: string
  importance?: string
  actual?: string | number
  forecast?: string | number
  previous?: string | number
}

// --- Component ---
export default function CalendarTab() {
  const [currentDate, setCurrentDate] = useState(new Date())
  const { data: calendarData, isLoading, isError, refetch } = useEconomicCalendar()

  const events: CalendarEvent[] = calendarData?.events || []

  // Group events by date key
  const eventsByDate = useMemo(() => {
    const map = new Map<string, CalendarEvent[]>()
    for (const evt of events) {
      const raw = evt.date || evt.datetime
      if (!raw) continue
      const d = new Date(raw)
      if (Number.isNaN(d.getTime())) continue
      const key = toDateKey(d)
      if (!map.has(key)) map.set(key, [])
      map.get(key)!.push(evt)
    }
    return map
  }, [events])

  // Calendar grid days
  const days = useMemo(() => getDaysInMonth(currentDate), [currentDate])

  // Navigate month
  const navigate = (dir: 'prev' | 'next') => {
    setCurrentDate((prev) => {
      const d = new Date(prev)
      d.setMonth(d.getMonth() + (dir === 'prev' ? -1 : 1))
      return d
    })
  }

  // Stats for the month
  const monthStats = useMemo(() => {
    let total = 0
    let high = 0
    for (const [key, evts] of eventsByDate.entries()) {
      const d = new Date(key)
      if (d.getFullYear() === currentDate.getFullYear() && d.getMonth() === currentDate.getMonth()) {
        total += evts.length
        high += evts.filter((e) => e.importance === 'high').length
      }
    }
    return { total, high }
  }, [eventsByDate, currentDate])

  if (isLoading) return <CardSkeleton className="h-96" />

  if (isError) return (
    <div className="flex flex-col items-center justify-center gap-3 py-12">
      <AlertCircle className="h-8 w-8 text-destructive" />
      <p className="text-sm text-muted-foreground">경제 캘린더를 불러오는데 실패했습니다</p>
      <Button size="sm" variant="outline" onClick={() => refetch()}>
        <RefreshCw className="h-3 w-3 mr-1" /> 다시 시도
      </Button>
    </div>
  )

  const monthLabel = currentDate.toLocaleString('ko-KR', { month: 'long', year: 'numeric' })
  const todayKey = toDateKey(new Date())

  return (
    <div className="p-3 space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <CalendarIcon className="h-5 w-5 text-primary" />
          <h3 className="font-semibold">경제 캘린더</h3>
          <span className="text-xs text-muted-foreground ml-2">
            이번 달 {monthStats.total}건 . 중요 {monthStats.high}건
          </span>
        </div>
        <div className="flex items-center gap-1">
          <Button variant="outline" size="icon" className="h-9 w-9 sm:h-7 sm:w-7" onClick={() => navigate('prev')} aria-label="이전 달">
            <ChevronLeft className="h-4 w-4" />
          </Button>
          <div className="font-semibold text-sm min-w-[120px] text-center">{monthLabel}</div>
          <Button variant="outline" size="icon" className="h-9 w-9 sm:h-7 sm:w-7" onClick={() => navigate('next')} aria-label="다음 달">
            <ChevronRight className="h-4 w-4" />
          </Button>
          <Button
            variant="ghost"
            size="sm"
            className="text-xs ml-1"
            onClick={() => setCurrentDate(new Date())}
          >
            오늘
          </Button>
        </div>
      </div>

      {/* Calendar Grid */}
      <Card>
        <CardContent className="p-3">
          {/* Weekday headers */}
          <div className="grid grid-cols-7 mb-1">
            {['일', '월', '화', '수', '목', '금', '토'].map((d, i) => (
              <div
                key={d}
                className={cn(
                  'text-center text-xs font-semibold py-1.5',
                  dowColor(i, true),
                )}
              >
                {d}
              </div>
            ))}
          </div>

          {/* Days */}
          <TooltipProvider delayDuration={200}>
            <div className="grid grid-cols-7 gap-px bg-border rounded-lg overflow-hidden">
              {days.map((day, idx) => {
                const key = toDateKey(day)
                const isCurrentMonth = day.getMonth() === currentDate.getMonth()
                const isToday = key === todayKey
                const dayEvents = eventsByDate.get(key) || []
                const dow = day.getDay()

                return (
                  <Tooltip key={`day-${key}`}>
                    <TooltipTrigger asChild>
                      <div
                        className={cn(
                          'min-h-[70px] p-1 bg-card transition-colors hover:bg-accent/50 relative',
                          !isCurrentMonth && 'opacity-40 bg-muted/30',
                          isToday && 'ring-2 ring-inset ring-primary',
                        )}
                      >
                        {/* Day number */}
                        <div
                          className={cn(
                            'text-xs font-medium mb-0.5',
                            dowColor(dow),
                            isToday && 'font-bold',
                          )}
                        >
                          {day.getDate()}
                        </div>

                        {/* Event dots / mini labels */}
                        <div className="space-y-0.5">
                          {dayEvents.slice(0, 3).map((evt, ei) => (
                            <div
                              key={`${key}-evt-${ei}`}
                              className={cn(
                                'flex items-center gap-0.5 rounded px-0.5',
                                eventBg(evt.importance),
                              )}
                            >
                              <span
                                className={cn(
                                  'w-1 h-1 rounded-full shrink-0',
                                  IMPORTANCE_DOT[evt.importance || 'low'] || IMPORTANCE_DOT.low,
                                )}
                              />
                              <span className="text-[9px] leading-tight truncate">
                                {evt.title || evt.event}
                              </span>
                            </div>
                          ))}
                          {dayEvents.length > 3 && (
                            <span className="text-[9px] text-muted-foreground pl-1.5">
                              +{dayEvents.length - 3}건
                            </span>
                          )}
                        </div>
                      </div>
                    </TooltipTrigger>

                    {dayEvents.length > 0 && (
                      <TooltipContent side="bottom" className="max-w-xs p-0">
                        <div className="p-2 space-y-1.5">
                          <p className="text-xs font-semibold border-b pb-1">
                            {day.toLocaleDateString('ko-KR', { month: 'long', day: 'numeric', weekday: 'short' })}
                          </p>
                          {dayEvents.map((evt, ei) => (
                            <div key={`${key}-tip-${ei}`} className="flex items-start gap-2 text-xs">
                              <span
                                className={cn(
                                  'mt-1 w-1.5 h-1.5 rounded-full shrink-0',
                                  IMPORTANCE_DOT[evt.importance || 'low'] || IMPORTANCE_DOT.low,
                                )}
                              />
                              <div className="min-w-0">
                                <p className="font-medium leading-tight">{evt.title || evt.event}</p>
                                <div className="flex items-center gap-1.5 text-muted-foreground">
                                  {(evt.country || evt.region) && <span>{evt.country || evt.region}</span>}
                                  <Badge
                                    variant={IMPORTANCE_BADGE[evt.importance || 'low'] || 'secondary'}
                                    className="text-[9px] h-3.5 px-1"
                                  >
                                    {IMPORTANCE_LABEL[evt.importance || 'low'] || '낮음'}
                                  </Badge>
                                </div>
                                {(evt.actual != null || evt.forecast != null || evt.previous != null) && (
                                  <div className="flex gap-2 text-[10px] text-muted-foreground mt-0.5">
                                    {evt.actual != null && <span>실제: <b className="text-foreground">{evt.actual}</b></span>}
                                    {evt.forecast != null && <span>예상: {evt.forecast}</span>}
                                    {evt.previous != null && <span>이전: {evt.previous}</span>}
                                  </div>
                                )}
                              </div>
                            </div>
                          ))}
                        </div>
                      </TooltipContent>
                    )}
                  </Tooltip>
                )
              })}
            </div>
          </TooltipProvider>
        </CardContent>
      </Card>

      {/* Legend */}
      <div className="flex items-center justify-center gap-4 text-xs text-muted-foreground">
        <div className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-red-500" />{' '}
          중요
        </div>
        <div className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-yellow-500" />{' '}
          보통
        </div>
        <div className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-blue-400" />{' '}
          낮음
        </div>
      </div>
    </div>
  )
}
