'use client'

import { useEffect, useRef, useState, useMemo } from 'react'
import { cn } from '@/lib/utils'
import { Terminal, Search, ArrowDown } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

interface LogEntry {
  timestamp: string
  level: 'INFO' | 'SUCCESS' | 'ERROR' | 'WARNING' | 'CRITICAL'
  message: string
}

export interface LiveLogsProps {
  logs: LogEntry[]
  className?: string
}

const levelColors: Record<string, string> = {
  INFO: 'text-blue-400',
  SUCCESS: 'text-green-400',
  ERROR: 'text-red-400',
  WARNING: 'text-yellow-400',
  CRITICAL: 'text-red-600',
}

const ALL_LEVELS: LogEntry['level'][] = ['INFO', 'SUCCESS', 'WARNING', 'ERROR', 'CRITICAL']

export function LiveLogs({ logs, className }: Readonly<LiveLogsProps>) {
  const containerRef = useRef<HTMLDivElement>(null)
  const [autoScroll, setAutoScroll] = useState(true)
  const [searchText, setSearchText] = useState('')
  const [activeLevels, setActiveLevels] = useState<Set<string>>(new Set(ALL_LEVELS))

  const toggleLevel = (level: string) => {
    setActiveLevels((prev) => {
      const next = new Set(prev)
      if (next.has(level)) next.delete(level)
      else next.add(level)
      return next
    })
  }

  const filteredLogs = useMemo(() => {
    return logs.filter((log) => {
      if (!activeLevels.has(log.level)) return false
      if (searchText && !log.message.toLowerCase().includes(searchText.toLowerCase())) return false
      return true
    })
  }, [logs, activeLevels, searchText])

  // Auto-scroll to bottom when new logs arrive
  useEffect(() => {
    if (autoScroll && containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight
    }
  }, [filteredLogs, autoScroll])

  return (
    <div className={cn('rounded-lg border bg-card', className)} data-testid="live-logs">
      {/* Header */}
      <div className="flex items-center justify-between p-4 border-b bg-muted/50 gap-2 flex-wrap">
        <div className="flex items-center space-x-2">
          <Terminal className="h-5 w-5" />
          <h3 className="font-semibold">실시간 로그</h3>
          <span className="text-xs text-muted-foreground">({filteredLogs.length}/{logs.length})</span>
        </div>
        <div className="flex items-center gap-1">
          <Button
            variant={autoScroll ? 'secondary' : 'ghost'}
            size="sm"
            className="h-7 text-xs"
            onClick={() => setAutoScroll(!autoScroll)}
          >
            <ArrowDown className="h-3 w-3 mr-1" />
            {autoScroll ? '자동스크롤 ON' : '자동스크롤 OFF'}
          </Button>
        </div>
      </div>

      {/* Filter Bar */}
      <div className="p-3 border-b flex flex-col sm:flex-row gap-2">
        <div className="relative flex-1">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
          <Input
            placeholder="로그 검색..."
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            className="pl-8 h-8 text-xs"
          />
        </div>
        <div className="flex gap-1 flex-wrap">
          {ALL_LEVELS.map((level) => (
            <button
              key={level}
              onClick={() => toggleLevel(level)}
              className={cn(
                'px-2 py-0.5 rounded text-xs font-mono transition-all border',
                activeLevels.has(level)
                  ? cn(levelColors[level], 'bg-current/10 border-current/30')
                  : 'text-muted-foreground/40 border-transparent line-through'
              )}
            >
              {level}
            </button>
          ))}
        </div>
      </div>

      {/* Terminal Display */}
      <div
        ref={containerRef}
        className="h-96 overflow-y-auto p-4 font-mono text-sm bg-black/90 text-white"
      >
        {filteredLogs.length === 0 ? (
          <div className="flex items-center justify-center h-full text-muted-foreground">
            <p>{logs.length === 0 ? '로그가 없습니다. 전략을 시작하면 실시간 출력이 표시됩니다.' : '필터 조건에 맞는 로그가 없습니다.'}</p>
          </div>
        ) : (
          filteredLogs.map((log, i) => (
            <div key={`${log.timestamp}-${i}`} className="py-1 hover:bg-white/5" data-testid={`log-entry-${i}`}>
              <span className="text-gray-500">[{log.timestamp}]</span>{' '}
              <span className={cn('font-bold', levelColors[log.level])}>{log.level}</span>{' '}
              <span>{log.message}</span>
            </div>
          ))
        )}
      </div>
    </div>
  )
}
