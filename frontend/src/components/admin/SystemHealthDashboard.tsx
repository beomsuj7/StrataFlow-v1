/**
 * System Health Dashboard
 * Real-time monitoring of system vitals, connections, and alerts
 * Uses systemApi + adminApi for real backend data
 */
'use client';

import React, { useState } from 'react';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Progress } from '@/components/ui/progress';
import {
  Cpu,
  HardDrive,
  Activity,
  Server,
  AlertTriangle,
  CheckCircle,
  Wifi,
  Database,
  RefreshCw,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { useMetricsSummary, useAdminHealth, useSystemConnections, useSystemAlerts, useBotStatus } from '@/lib/hooks/use-queries';
import { useAllServices } from '@/stores/connection-store';

interface SystemHealthDashboardProps {
  className?: string;
}

export const SystemHealthDashboard: React.FC<SystemHealthDashboardProps> = ({
  className,
}) => {
  const [autoRefresh, setAutoRefresh] = useState(true);
  const allSvc = useAllServices();

  const svcColor = (name: keyof typeof allSvc) => {
    const s = allSvc[name].status;
    if (s === 'connected') return 'text-green-600 dark:text-green-400';
    if (s === 'degraded') return 'text-yellow-600 dark:text-yellow-400';
    return 'text-red-600 dark:text-red-400';
  };
  const svcLabel = (name: keyof typeof allSvc) => {
    const s = allSvc[name].status;
    if (s === 'connected') return 'healthy';
    if (s === 'degraded') return 'degraded';
    if (s === 'checking') return 'checking';
    return 'unhealthy';
  };

  const { data: metrics, dataUpdatedAt: metricsUpdatedAt, isError: metricsError } = useMetricsSummary({
    refetchInterval: autoRefresh ? 5000 : false,
  });

  const { data: health, isError: healthError, refetch: refetchHealth } = useAdminHealth({
    refetchInterval: autoRefresh ? 10000 : false,
  });

  const { data: connections, isError: connectionsError } = useSystemConnections({
    refetchInterval: autoRefresh ? 10000 : false,
  });

  const { data: alertsData, isError: alertsError } = useSystemAlerts({ limit: 10 }, {
    refetchInterval: autoRefresh ? 15000 : false,
  });

  const { data: botStatus, isError: botError } = useBotStatus({
    refetchInterval: autoRefresh ? 10000 : false,
  });

  const getUsageColor = (percent: number) => {
    if (percent < 50) return 'text-green-600 dark:text-green-400';
    if (percent < 80) return 'text-yellow-600 dark:text-yellow-400';
    return 'text-red-600 dark:text-red-400';
  };

  const formatUptime = (seconds: number) => {
    const d = Math.floor(seconds / 86400);
    const h = Math.floor((seconds % 86400) / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    if (d > 0) return `${d}d ${h}h ${m}m`;
    if (h > 0) return `${h}h ${m}m`;
    return `${m}m`;
  };

  const lastUpdate = metricsUpdatedAt ? new Date(metricsUpdatedAt) : null;

  const hasAnyError = metricsError || healthError || connectionsError || alertsError || botError;

  return (
    <div className={cn("space-y-6", className)}>
      {/* Error Banner */}
      {hasAnyError && (
        <div className="flex items-center gap-3 p-3 rounded-lg border border-destructive/50 bg-destructive/5">
          <AlertTriangle className="h-5 w-5 text-destructive shrink-0" />
          <div className="flex-1">
            <p className="text-sm font-medium text-destructive">일부 모니터링 데이터를 불러오지 못했습니다</p>
            <p className="text-xs text-muted-foreground">
              {[metricsError && '메트릭', healthError && '헬스', connectionsError && '연결', alertsError && '알림', botError && '봇 상태'].filter(Boolean).join(', ')} 조회 실패
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={() => refetchHealth()}>
            <RefreshCw className="mr-1 h-3 w-3" />
            재시도
          </Button>
        </div>
      )}

      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold">시스템 상태</h2>
          <p className="text-sm text-gray-600 dark:text-gray-400">
            시스템 자원 및 활동 실시간 모니터링
          </p>
        </div>
        <div className="flex items-center gap-4">
          {lastUpdate && (
            <div className="text-xs text-gray-500 dark:text-gray-400">
              마지막 업데이트: {lastUpdate.toLocaleTimeString()}
            </div>
          )}
          <Button
            variant="outline"
            size="sm"
            onClick={() => setAutoRefresh(!autoRefresh)}
          >
            <RefreshCw className={cn("w-4 h-4 mr-2", autoRefresh && 'animate-spin')} />
            {autoRefresh ? '자동' : '수동'}
          </Button>
        </div>
      </div>

      {/* Metrics Grid */}
      {metrics ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {/* CPU */}
          <Card className="p-6">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-blue-50 dark:bg-blue-950/20 rounded-lg">
                  <Cpu className="w-6 h-6 text-blue-600" />
                </div>
                <h3 className="font-semibold">CPU</h3>
              </div>
              <div className={cn("text-3xl font-bold", getUsageColor(metrics.cpu_usage ?? 0))}>
                {Number(metrics.cpu_usage ?? 0).toFixed(1)}%
              </div>
            </div>
            <Progress value={metrics.cpu_usage ?? 0} className="h-3" />
          </Card>

          {/* Memory */}
          <Card className="p-6">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-purple-50 dark:bg-purple-950/20 rounded-lg">
                  <Activity className="w-6 h-6 text-purple-600" />
                </div>
                <h3 className="font-semibold">메모리</h3>
              </div>
              <div className={cn("text-3xl font-bold", getUsageColor(metrics.memory_usage ?? 0))}>
                {Number(metrics.memory_usage ?? 0).toFixed(1)}%
              </div>
            </div>
            <Progress value={metrics.memory_usage ?? 0} className="h-3" />
            <div className="mt-2 flex items-center gap-2">
              {(metrics.memory_usage ?? 0) < 80 ? (
                <CheckCircle className="w-4 h-4 text-green-600" />
              ) : (
                <AlertTriangle className="w-4 h-4 text-red-600" />
              )}
              <span className="text-xs text-gray-600 dark:text-gray-400">
                {(metrics.memory_usage ?? 0) < 80 ? '정상' : '높은 사용량'}
              </span>
            </div>
          </Card>

          {/* Disk */}
          <Card className="p-6">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-green-50 dark:bg-green-950/20 rounded-lg">
                  <HardDrive className="w-6 h-6 text-green-600" />
                </div>
                <h3 className="font-semibold">디스크</h3>
              </div>
              <div className={cn("text-3xl font-bold", getUsageColor(metrics.disk_usage ?? 0))}>
                {Number(metrics.disk_usage ?? 0).toFixed(1)}%
              </div>
            </div>
            <Progress value={metrics.disk_usage ?? 0} className="h-3" />
          </Card>

          {/* Uptime / Connections */}
          <Card className="p-6">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-orange-50 dark:bg-orange-950/20 rounded-lg">
                  <Server className="w-6 h-6 text-orange-600" />
                </div>
                <h3 className="font-semibold">가동 시간</h3>
              </div>
              <div className="text-2xl font-bold">{formatUptime(metrics.uptime_seconds)}</div>
            </div>
            <div className="text-sm text-gray-600 dark:text-gray-400">
              활성 커넥션: <span className="font-semibold">{metrics.active_connections}</span>
            </div>
          </Card>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => (
            <Card key={i} className="p-6 animate-pulse">
              <div className="h-6 bg-gray-200 dark:bg-gray-700 rounded w-1/2 mb-4" />
              <div className="h-3 bg-gray-200 dark:bg-gray-700 rounded" />
            </Card>
          ))}
        </div>
      )}

      {/* Service Connections */}
      {(health || connections) && (
        <Card className="p-6">
          <div className="flex items-center gap-3 mb-4">
            <div className="p-2 bg-cyan-50 dark:bg-cyan-950/20 rounded-lg">
              <Wifi className="w-6 h-6 text-cyan-600" />
            </div>
            <h3 className="text-lg font-semibold">서비스 커넥션</h3>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
            {/* Database */}
            <div className="p-4 bg-gray-50 dark:bg-gray-800 rounded-lg text-center">
              <Database className="w-8 h-8 mx-auto mb-2 text-blue-600" />
              <div className="font-semibold text-sm">데이터베이스</div>
              <Badge variant="outline" className={cn("mt-1 text-xs", svcColor('database'))}>
                {svcLabel('database')}
              </Badge>
              {health?.database?.pool_size != null && (
                <div className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                  풀: {health.database.active_connections}/{health.database.pool_size}
                </div>
              )}
            </div>

            {/* Redis */}
            <div className="p-4 bg-gray-50 dark:bg-gray-800 rounded-lg text-center">
              <Server className="w-8 h-8 mx-auto mb-2 text-red-500" />
              <div className="font-semibold text-sm">Redis</div>
              <Badge variant="outline" className={cn("mt-1 text-xs", svcColor('redis'))}>
                {svcLabel('redis')}
              </Badge>
              {health?.redis?.connected_clients != null && (
                <div className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                  클라이언트: {health.redis.connected_clients}
                </div>
              )}
            </div>

            {/* WebSocket */}
            <div className="p-4 bg-gray-50 dark:bg-gray-800 rounded-lg text-center">
              <Wifi className="w-8 h-8 mx-auto mb-2 text-purple-600" />
              <div className="font-semibold text-sm">WebSocket</div>
              <Badge variant="outline" className={cn("mt-1 text-xs", svcColor('websocket'))}>
                {svcLabel('websocket')}
              </Badge>
            </div>

            {/* System TCP */}
            <div className="p-4 bg-gray-50 dark:bg-gray-800 rounded-lg text-center">
              <Activity className="w-8 h-8 mx-auto mb-2 text-orange-600" />
              <div className="font-semibold text-sm">TCP</div>
              <Badge variant="outline" className="mt-1 text-xs">
                {connections?.connections?.system?.tcp_established ?? 0} 연결됨
              </Badge>
            </div>

            {/* TradingBot */}
            <div className="p-4 bg-gray-50 dark:bg-gray-800 rounded-lg text-center">
              <Activity className="w-8 h-8 mx-auto mb-2 text-emerald-600" />
              <div className="font-semibold text-sm">트레이딩봇</div>
              <Badge variant="outline" className={cn("mt-1 text-xs", svcColor('tradingBot'))}>
                {svcLabel('tradingBot')}
              </Badge>
              {botStatus && (
                <div className="text-xs text-gray-500 dark:text-gray-400 mt-1 space-y-0.5">
                  <div>모드: {botStatus.mode === 'live' ? 'KIS 실전투자' : botStatus.mode === 'paper' ? 'KIS 모의투자' : '로컬 시뮬레이션'}</div>
                  <div>전략: {botStatus.active_strategies}개</div>
                  {botStatus.uptime != null && (
                    <div>가동: {formatUptime(botStatus.uptime)}</div>
                  )}
                </div>
              )}
            </div>
          </div>
        </Card>
      )}

      {/* Alerts */}
      <Card className="p-6">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-red-50 dark:bg-red-950/20 rounded-lg">
              <AlertTriangle className="w-6 h-6 text-red-600" />
            </div>
            <div>
              <h3 className="font-semibold">최근 알림</h3>
              <p className="text-xs text-gray-500 dark:text-gray-400">최근 24시간</p>
            </div>
          </div>
          {alertsData && (
            <Badge variant="outline">
              {alertsData.alerts.filter(a => a.level === 'ERROR' || a.level === 'CRITICAL').length} 심각
            </Badge>
          )}
        </div>
        <div className="space-y-2 max-h-[240px] overflow-y-auto">
          {!alertsData || alertsData.alerts.length === 0 ? (
            <div className="text-center text-gray-500 dark:text-gray-400 py-4">최근 알림이 없습니다</div>
          ) : (
            alertsData.alerts.map((alert) => (
              <div
                key={alert.id}
                className={cn("p-3 rounded-lg border text-xs", {
                  'bg-red-50 dark:bg-red-950/20 border-red-200 dark:border-red-800': alert.level === 'ERROR' || alert.level === 'CRITICAL',
                  'bg-yellow-50 dark:bg-yellow-950/20 border-yellow-200 dark:border-yellow-800': alert.level === 'WARNING',
                  'bg-blue-50 dark:bg-blue-950/20 border-blue-200 dark:border-blue-800': alert.level === 'INFO',
                })}
              >
                <div className="flex items-start gap-2">
                  {alert.level === 'ERROR' || alert.level === 'CRITICAL' ? (
                    <AlertTriangle className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
                  ) : alert.level === 'WARNING' ? (
                    <AlertTriangle className="w-4 h-4 text-yellow-600 shrink-0 mt-0.5" />
                  ) : (
                    <CheckCircle className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />
                  )}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span className="font-semibold truncate">{alert.message}</span>
                      <span className="text-gray-500 whitespace-nowrap">
                        {new Date(alert.timestamp).toLocaleTimeString()}
                      </span>
                    </div>
                    {alert.source && (
                      <Badge variant="outline" className="text-xs">{alert.source}</Badge>
                    )}
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      </Card>
    </div>
  );
};
