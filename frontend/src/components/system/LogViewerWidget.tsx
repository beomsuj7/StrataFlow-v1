'use client'

/**
 * Log Viewer Widget (ELK)
 * Real-time application log search and viewing from Elasticsearch.
 * Shows structured logs from Filebeat → ES pipeline.
 */

import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { CardSkeleton } from '@/components/ui/skeletons'
import { cn } from '@/lib/utils'
import { Search, Terminal, AlertCircle, RefreshCw, ChevronDown, ChevronRight } from 'lucide-react'
import { esAlertsApi } from '@/lib/api/client'

const SERVICES = ['backend', 'crawler', 'tradingbot', 'frontend'] as const
const LEVELS = ['ERROR', 'WARNING', 'INFO', 'DEBUG'] as const

function levelColor(level: string) {
  switch (level.toUpperCase()) {
    case 'ERROR':
    case 'CRITICAL':
      return 'text-red-500 bg-red-500/10'
    case 'WARNING':
    case 'WARN':
      return 'text-orange-500 bg-orange-500/10'
    case 'INFO':
      return 'text-blue-500 bg-blue-500/10'
    case 'DEBUG':
      return 'text-gray-400 bg-gray-500/10'
    default:
      return 'text-muted-foreground bg-muted'
  }
}

export default function LogViewerWidget() {
  const [query, setQuery] = useState('')
  const [service, setService] = useState<string>('')
  const [level, setLevel] = useState<string>('')
  const [hours, setHours] = useState(1)
  const [expanded, setExpanded] = useState<string | null>(null)

  const { data, isLoading, refetch, isFetching } = useQuery({
    queryKey: ['es', 'logs', { q: query, service, level, hours }],
    queryFn: () => esAlertsApi.searchLogs({ q: query || undefined, service: service || undefined, level: level || undefined, hours, size: 100 }),
    staleTime: 30_000,
    refetchInterval: 30_000,
  })

  const { data: stats } = useQuery({
    queryKey: ['es', 'log-stats', hours],
    queryFn: () => esAlertsApi.getLogStats(hours),
    staleTime: 30_000,
  })

  return (
    <Card className="h-full flex flex-col">
      <CardHeader className="py-3 px-4 shrink-0">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm flex items-center gap-1.5">
            <Terminal className="h-4 w-4" />
            로그 뷰어 (ELK)
          </CardTitle>
          <div className="flex items-center gap-2">
            {stats && (
              <div className="flex items-center gap-1.5 text-[10px]">
                <Badge variant="secondary">{stats.total_logs.toLocaleString()} logs</Badge>
                {stats.error_rate_percent > 0 && (
                  <Badge variant="destructive" className="text-[9px]">
                    <AlertCircle className="h-2.5 w-2.5 mr-0.5" />
                    {stats.error_rate_percent}% errors
                  </Badge>
                )}
              </div>
            )}
            <Button
              variant="ghost"
              size="icon"
              className="h-7 w-7"
              onClick={() => refetch()}
              disabled={isFetching}
            >
              <RefreshCw className={cn('h-3.5 w-3.5', isFetching && 'animate-spin')} />
            </Button>
          </div>
        </div>

        {/* Filters */}
        <div className="flex flex-wrap gap-2 mt-2">
          <div className="relative flex-1 min-w-[120px]">
            <Search className="absolute left-2 top-2 h-3 w-3 text-muted-foreground" />
            <Input
              placeholder="로그 검색..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="pl-7 h-7 text-xs"
            />
          </div>
          <select
            value={service}
            onChange={(e) => setService(e.target.value)}
            className="h-7 text-xs border rounded px-2 bg-background"
          >
            <option value="">전체 서비스</option>
            {SERVICES.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
          <select
            value={level}
            onChange={(e) => setLevel(e.target.value)}
            className="h-7 text-xs border rounded px-2 bg-background"
          >
            <option value="">전체 레벨</option>
            {LEVELS.map((l) => (
              <option key={l} value={l}>{l}</option>
            ))}
          </select>
          <select
            value={hours}
            onChange={(e) => setHours(Number(e.target.value))}
            className="h-7 text-xs border rounded px-2 bg-background"
          >
            <option value={1}>1시간</option>
            <option value={6}>6시간</option>
            <option value={24}>24시간</option>
            <option value={72}>3일</option>
          </select>
        </div>
      </CardHeader>

      <CardContent className="flex-1 overflow-auto px-2 pb-2">
        {isLoading && <CardSkeleton className="h-48" />}

        {data && data.logs.length === 0 && (
          <div className="flex items-center justify-center py-8 text-xs text-muted-foreground">
            <Terminal className="h-4 w-4 mr-1.5 opacity-50" />
            로그 없음
          </div>
        )}

        {data && data.logs.length > 0 && (
          <div className="space-y-0.5 font-mono text-[11px]">
            <p className="text-[9px] text-muted-foreground px-1 mb-1">
              {data.total.toLocaleString()}건 · {data.took_ms}ms
            </p>
            {data.logs.map((log, i) => {
              const id = `${log.timestamp}-${i}`
              const isExpanded = expanded === id
              return (
                <div
                  key={id}
                  className={cn(
                    'px-2 py-1 rounded cursor-pointer hover:bg-accent/50 transition-colors',
                    log.level === 'ERROR' && 'bg-red-500/5',
                  )}
                  onClick={() => setExpanded(isExpanded ? null : id)}
                >
                  <div className="flex items-start gap-1.5">
                    {isExpanded ? (
                      <ChevronDown className="h-3 w-3 mt-0.5 shrink-0 text-muted-foreground" />
                    ) : (
                      <ChevronRight className="h-3 w-3 mt-0.5 shrink-0 text-muted-foreground" />
                    )}
                    <span className="text-muted-foreground shrink-0 w-[52px]">
                      {log.timestamp?.slice(11, 19)}
                    </span>
                    <span className={cn('shrink-0 w-[60px] text-[9px] px-1 py-0.5 rounded', levelColor(log.level))}>
                      {log.level}
                    </span>
                    <span className="text-muted-foreground shrink-0 w-[70px] truncate">
                      {log.service}
                    </span>
                    <span className="flex-1 truncate">
                      {log.message}
                    </span>
                    {log.http_status && (
                      <Badge variant={log.http_status >= 400 ? 'destructive' : 'secondary'} className="text-[8px] shrink-0">
                        {log.http_status}
                      </Badge>
                    )}
                  </div>
                  {isExpanded && (
                    <div className="mt-1 ml-6 pl-2 border-l-2 border-muted space-y-1 text-[10px]">
                      {log.logger_name && <div><span className="text-muted-foreground">logger:</span> {log.logger_name}</div>}
                      {log.http_method && <div><span className="text-muted-foreground">request:</span> {log.http_method} {log.http_path}</div>}
                      {log.duration_ms != null && <div><span className="text-muted-foreground">duration:</span> {log.duration_ms.toFixed(1)}ms</div>}
                      {log.trace_id && <div><span className="text-muted-foreground">trace:</span> {log.trace_id}</div>}
                      {log.error_type && <div className="text-red-500"><span className="text-muted-foreground">error:</span> {log.error_type}</div>}
                      {log.error_traceback && (
                        <pre className="text-[9px] bg-muted/50 p-2 rounded overflow-x-auto max-h-32 whitespace-pre-wrap">
                          {log.error_traceback}
                        </pre>
                      )}
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </CardContent>
    </Card>
  )
}
