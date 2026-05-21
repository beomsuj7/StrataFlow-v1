'use client'

/**
 * ES Anomaly Alerts Widget
 * Displays ML-based anomaly detections from Elasticsearch.
 * Uses /api/v1/alerts/anomalies and /api/v1/alerts/anomalies/stats endpoints.
 */

import { useQuery } from '@tanstack/react-query'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { CardSkeleton } from '@/components/ui/skeletons'
import { cn } from '@/lib/utils'
import { AlertTriangle, Shield, Bell, Activity } from 'lucide-react'
import { esAlertsApi } from '@/lib/api/client'

export default function ESAnomalyAlertsWidget() {
  const { data: stats, isLoading: statsLoading } = useQuery({
    queryKey: ['es', 'anomaly-stats'],
    queryFn: () => esAlertsApi.getAnomalyStats(24),
    staleTime: 120_000,
  })

  const { data: anomalies, isLoading: anomaliesLoading } = useQuery({
    queryKey: ['es', 'anomalies', { hours: 24, minScore: 50 }],
    queryFn: () => esAlertsApi.getAnomalies({ hours: 24, minScore: 50, size: 10 }),
    staleTime: 120_000,
  })

  if (statsLoading || anomaliesLoading) return <CardSkeleton className="h-48" />

  const totalAlerts = stats?.total_anomalies_24h ?? 0

  return (
    <Card className={cn(
      'border',
      (stats?.critical_count ?? 0) > 0 && 'border-red-500/40',
      (stats?.critical_count ?? 0) === 0 && (stats?.warning_count ?? 0) > 0 && 'border-orange-500/30',
    )}>
      <CardHeader className="py-3 px-4">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm flex items-center gap-1.5">
            <Shield className="h-4 w-4" />
            이상 탐지 (ML)
          </CardTitle>
          {totalAlerts > 0 && (
            <Badge variant="destructive" className="text-[10px]">
              {totalAlerts}건
            </Badge>
          )}
        </div>
        <CardDescription className="text-xs">
          최근 24시간 · ES ML Jobs
        </CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-3 space-y-3">
        {/* Severity summary */}
        {stats && totalAlerts > 0 && (
          <div className="grid grid-cols-3 gap-2 text-center">
            <div className="rounded-md bg-red-500/10 p-1.5">
              <p className="text-lg font-bold text-red-600">{stats.critical_count}</p>
              <p className="text-[9px] text-muted-foreground">심각</p>
            </div>
            <div className="rounded-md bg-orange-500/10 p-1.5">
              <p className="text-lg font-bold text-orange-600">{stats.warning_count}</p>
              <p className="text-[9px] text-muted-foreground">경고</p>
            </div>
            <div className="rounded-md bg-yellow-500/10 p-1.5">
              <p className="text-lg font-bold text-yellow-600">{stats.info_count}</p>
              <p className="text-[9px] text-muted-foreground">정보</p>
            </div>
          </div>
        )}

        {/* Recent anomaly list */}
        {anomalies && anomalies.anomalies.length > 0 && (
          <div className="space-y-1.5 max-h-40 overflow-y-auto">
            {anomalies.anomalies.slice(0, 5).map((a, i) => (
              <div
                key={`${a.job_id}-${a.timestamp}-${i}`}
                className={cn(
                  'flex items-start gap-2 p-2 rounded-md text-xs',
                  a.record_score >= 75 && 'bg-red-500/5',
                  a.record_score >= 50 && a.record_score < 75 && 'bg-orange-500/5',
                  a.record_score < 50 && 'bg-yellow-500/5',
                )}
              >
                <AlertTriangle className={cn(
                  'h-3.5 w-3.5 mt-0.5 shrink-0',
                  a.record_score >= 75 && 'text-red-500',
                  a.record_score >= 50 && a.record_score < 75 && 'text-orange-500',
                  a.record_score < 50 && 'text-yellow-500',
                )} />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span className="font-medium">{a.partition_field_value || a.job_id}</span>
                    <Badge variant="outline" className="text-[9px] px-1">
                      {Math.round(a.record_score)}점
                    </Badge>
                  </div>
                  <p className="text-muted-foreground truncate">
                    {a.function_description || a.function}
                    {a.actual && a.typical && (
                      <> — 실제: {a.actual[0]?.toFixed(1)}, 일반: {a.typical[0]?.toFixed(1)}</>
                    )}
                  </p>
                </div>
                <span className="text-[9px] text-muted-foreground shrink-0">
                  {a.timestamp?.slice(11, 16)}
                </span>
              </div>
            ))}
          </div>
        )}

        {/* Top services */}
        {stats?.top_services && stats.top_services.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {stats.top_services.slice(0, 5).map((s) => (
              <Badge key={s.service} variant="secondary" className="text-[9px]">
                <Activity className="h-2.5 w-2.5 mr-0.5" />
                {s.service}: {s.count}
              </Badge>
            ))}
          </div>
        )}

        {totalAlerts === 0 && (
          <div className="flex items-center justify-center py-4 text-xs text-muted-foreground">
            <Bell className="h-4 w-4 mr-1.5 opacity-50" />
            이상 탐지 없음 (정상)
          </div>
        )}
      </CardContent>
    </Card>
  )
}
