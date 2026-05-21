/**
 * Circuit Breaker Control Panel
 * System-level service monitoring and manual override controls
 * Features: Service status grid, manual override, failure log streaming
 */
'use client';

import React, { useState, useMemo } from 'react';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Switch } from '@/components/ui/switch';
import {
  useCircuitBreakerStatus,
  useCircuitBreakerEvents,
  useTradingLockStatus,
  useForceOpenCircuitBreaker,
  useResetCircuitBreaker,
  useResetAllCircuitBreakers,
  useSetTradingLock,
} from '@/lib/hooks/use-queries';
import toast from 'react-hot-toast';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from '@/components/ui/dialog';
import {
  Server,
  Database,
  Zap,
  Cloud,
  Bot,
  Mail,
  Radio,
  Brain,
  AlertTriangle,
  CheckCircle,
  XCircle,
  RefreshCw,
  Activity,
} from 'lucide-react';
import { cn } from '@/lib/utils';

type CircuitBreakerStatus = 'CLOSED' | 'HALF_OPEN' | 'OPEN';

interface ServiceStatus {
  name: string;
  status: CircuitBreakerStatus;
  last_failure?: string;
  failure_count: number;
  success_rate: number; // 0-100
  last_check: string;
  metrics: {
    requests_5min: number;
    failures_5min: number;
    avg_response_ms: number;
  };
}

interface FailureLog {
  id: string;
  service: string;
  error_type: string;
  message: string;
  timestamp: string;
  details?: string;
}

const SERVICE_ICONS: Record<string, React.ReactNode> = {
  'KIS_API': <Server className="w-5 h-5" />,
  'DATABASE': <Database className="w-5 h-5" />,
  'REDIS': <Zap className="w-5 h-5" />,
  'CRAWLER': <Cloud className="w-5 h-5" />,
  'TRADING_BOT': <Bot className="w-5 h-5" />,
  'WEBSOCKET': <Radio className="w-5 h-5" />,
  'AI_LLM': <Brain className="w-5 h-5" />,
  'EMAIL': <Mail className="w-5 h-5" />,
};

interface CircuitBreakerControlPanelProps {
  className?: string;
}

export const CircuitBreakerControlPanel: React.FC<CircuitBreakerControlPanelProps> = ({
  className,
}) => {
  const [isPolling, setIsPolling] = useState(true);
  const [confirmDialog, setConfirmDialog] = useState<{
    service: string;
    action: 'force-open' | 'reset';
  } | null>(null);

  // Query hooks
  const { data: statusResponse, isError: statusError, refetch: refetchStatus } = useCircuitBreakerStatus({
    refetchInterval: isPolling ? 5000 : false,
  });
  const { data: eventsResponse, isError: eventsError } = useCircuitBreakerEvents({ limit: 50 }, {
    refetchInterval: isPolling ? 5000 : false,
  });
  const { data: tradingLock, isError: lockError } = useTradingLockStatus({
    refetchInterval: isPolling ? 5000 : false,
  });

  // Mutation hooks
  const forceOpenMutation = useForceOpenCircuitBreaker();
  const resetMutation = useResetCircuitBreaker();
  const resetAllMutation = useResetAllCircuitBreakers();
  const setTradingLockMutation = useSetTradingLock();

  // Transform status response to Map
  const services = useMemo(() => {
    const servicesMap = new Map<string, ServiceStatus>();
    if (!statusResponse) return servicesMap;
    const breakers = Array.isArray(statusResponse)
      ? statusResponse
      : statusResponse.circuit_breakers ?? [];
    breakers.forEach((breaker) => {
      const total = (breaker.failure_count || 0) + (breaker.success_count || 0);
      const successRate = total > 0 ? ((breaker.success_count || 0) / total) * 100 : 100;
      servicesMap.set(breaker.name, {
        name: breaker.name,
        status: breaker.state as CircuitBreakerStatus,
        failure_count: breaker.failure_count || 0,
        success_rate: successRate,
        last_check: new Date().toISOString(),
        last_failure: breaker.last_failure_time
          ? new Date(breaker.last_failure_time * 1000).toISOString()
          : undefined,
        metrics: {
          requests_5min: 0,
          failures_5min: breaker.failure_count || 0,
          avg_response_ms: 0,
        },
      });
    });
    return servicesMap;
  }, [statusResponse]);

  // Transform events response to FailureLog[]
  const failureLogs = useMemo<FailureLog[]>(() => {
    if (!eventsResponse?.events) return [];
    return eventsResponse.events.map((event, idx) => ({
      id: `${event.breaker_name}-${event.timestamp}-${idx}`,
      service: event.breaker_name,
      error_type: event.action,
      message: `${event.previous_state} -> ${event.new_state}`,
      timestamp: new Date(event.timestamp * 1000).toISOString(),
    }));
  }, [eventsResponse]);

  // Trading Lock toggle
  const [lockToggling, setLockToggling] = useState(false);

  /**
   * Handle force open
   */
  const handleForceOpen = async (service: string) => {
    forceOpenMutation.mutate(service, {
      onError: (error) => {
        toast.error(`서킷 브레이커 강제 열기 실패: ${error.message}`);
      },
    });
  };

  /**
   * Handle reset
   */
  const handleReset = async (service: string) => {
    resetMutation.mutate(service, {
      onError: (error) => {
        toast.error(`서킷 브레이커 초기화 실패: ${error.message}`);
      },
    });
  };

  /**
   * Handle trading lock toggle
   */
  const handleToggleTradingLock = async () => {
    setLockToggling(true);
    const action = tradingLock?.is_locked ? 'unlock' : 'lock';
    const reason = action === 'lock' ? 'MANUAL_ADMIN' : undefined;
    setTradingLockMutation.mutate({ action, reason }, {
      onSuccess: (result) => {
        if (result.success) {
          toast.success(action === 'lock' ? '글로벌 매매 잠금 활성화' : '글로벌 매매 잠금 해제');
        }
        setLockToggling(false);
      },
      onError: (error) => {
        toast.error(`Trading Lock 변경 실패: ${error.message}`);
        setLockToggling(false);
      },
    });
  };

  /**
   * Render service card
   */
  const ServiceCard: React.FC<{ service: string; status: ServiceStatus }> = ({
    service,
    status,
  }) => {
    const getBorderColor = () => {
      switch (status.status) {
        case 'CLOSED':
          return 'border-green-500';
        case 'HALF_OPEN':
          return 'border-yellow-500';
        case 'OPEN':
          return 'border-red-500';
      }
    };

    const getStatusIcon = () => {
      switch (status.status) {
        case 'CLOSED':
          return <CheckCircle className="w-5 h-5 text-green-500" />;
        case 'HALF_OPEN':
          return <AlertTriangle className="w-5 h-5 text-yellow-500 animate-pulse" />;
        case 'OPEN':
          return <XCircle className="w-5 h-5 text-red-500 animate-pulse" />;
      }
    };

    return (
      <Card className={cn("p-4 border-2 transition-all", getBorderColor())}>
        <div className="space-y-4">
          {/* Header */}
          <div className="flex items-start justify-between">
            <div className="flex items-center gap-3">
              <div className={cn(
                "p-2 rounded-lg",
                status.status === 'CLOSED' && 'bg-green-50 dark:bg-green-950/20',
                status.status === 'HALF_OPEN' && 'bg-yellow-50 dark:bg-yellow-950/20',
                status.status === 'OPEN' && 'bg-red-50 dark:bg-red-950/20'
              )}>
                {SERVICE_ICONS[service]}
              </div>

              <div>
                <h3 className="font-semibold">{status.name}</h3>
                <div className="text-xs text-gray-600 dark:text-gray-400">
                  {status.last_check && `업데이트: ${new Date(status.last_check).toLocaleTimeString()}`}
                </div>
              </div>
            </div>

            {getStatusIcon()}
          </div>

          {/* Status Badge */}
          <div>
            <Badge
              variant="outline"
              className={cn(
                "text-xs",
                status.status === 'CLOSED' && 'border-green-500 text-green-700 dark:text-green-400',
                status.status === 'HALF_OPEN' && 'border-yellow-500 text-yellow-700 dark:text-yellow-400',
                status.status === 'OPEN' && 'border-red-500 text-red-700 dark:text-red-400'
              )}
            >
              {status.status.replace('_', ' ')}
            </Badge>
          </div>

          {/* Metrics */}
          <div className="space-y-2 text-xs">
            <div className="flex justify-between">
              <span className="text-gray-600 dark:text-gray-400">최근 5분</span>
              <span className="font-medium">
                {status.metrics.requests_5min}요청, {status.metrics.failures_5min}실패
              </span>
            </div>

            <div className="flex justify-between">
              <span className="text-gray-600 dark:text-gray-400">성공률</span>
              <span className={cn(
                "font-medium",
                status.success_rate >= 95 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
              )}>
                {Number(status.success_rate).toFixed(1)}%
              </span>
            </div>

            <div className="flex justify-between">
              <span className="text-gray-600 dark:text-gray-400">평균 응답</span>
              <span className="font-medium">{status.metrics.avg_response_ms}ms</span>
            </div>
          </div>

          {/* Actions */}
          <div className="flex gap-2 pt-2 border-t border-gray-200 dark:border-gray-700">
            <Button
              variant="outline"
              size="sm"
              className="flex-1 text-xs"
              onClick={() => setConfirmDialog({ service, action: 'force-open' })}
              disabled={status.status === 'OPEN'}
            >
              강제 열기
            </Button>

            <Button
              variant="outline"
              size="sm"
              className="flex-1 text-xs"
              onClick={() => setConfirmDialog({ service, action: 'reset' })}
              disabled={status.status === 'CLOSED' && status.failure_count === 0}
            >
              <RefreshCw className="w-3 h-3 mr-1" />
              초기화
            </Button>
          </div>
        </div>
      </Card>
    );
  };

  return (
    <div className={cn("space-y-6", className)}>
      {/* Error Banner */}
      {(statusError || eventsError || lockError) && (
        <div className="flex items-center gap-3 p-3 rounded-lg border border-destructive/50 bg-destructive/5">
          <AlertTriangle className="h-5 w-5 text-destructive shrink-0" />
          <div className="flex-1">
            <p className="text-sm font-medium text-destructive">서킷 브레이커 데이터 조회 실패</p>
            <p className="text-xs text-muted-foreground">
              {[statusError && '상태', eventsError && '이벤트', lockError && '매매 잠금'].filter(Boolean).join(', ')} 조회에 실패했습니다
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={() => refetchStatus()}>
            <RefreshCw className="mr-1 h-3 w-3" />
            재시도
          </Button>
        </div>
      )}

      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold">서킷 브레이커 제어</h2>
          <p className="text-sm text-gray-600 dark:text-gray-400">
            시스템 레벨 서비스 보호 모니터링 및 제어
          </p>
        </div>

        <div className="flex items-center gap-4">
          <Button
            variant="outline"
            size="sm"
            onClick={async () => {
              if (!confirm('모든 서킷 브레이커를 초기화하시겠습니까?')) return;
              resetAllMutation.mutate(undefined, {
                onSuccess: () => toast.success('모든 서킷 브레이커가 초기화되었습니다'),
                onError: () => toast.error('전체 초기화 실패'),
              });
            }}
          >
            전체 초기화
          </Button>
          <div className="flex items-center gap-2">
            <Switch checked={isPolling} onCheckedChange={setIsPolling} />
            <span className="text-sm text-gray-600 dark:text-gray-400">자동 새로고침</span>
          </div>

          <Badge variant="outline" className="flex items-center gap-2">
            <Activity className="w-3 h-3" />
            {Array.from(services.values()).filter((s) => s.status === 'OPEN').length} 위험
          </Badge>
        </div>
      </div>

      {/* Trading Lock Panel */}
      <Card className={cn(
        'p-4 border-2',
        tradingLock?.is_locked ? 'border-red-500 bg-red-50/50 dark:bg-red-950/20' : 'border-green-500 bg-green-50/50 dark:bg-green-950/20'
      )}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            {tradingLock?.is_locked ? (
              <XCircle className="w-6 h-6 text-red-500 animate-pulse" />
            ) : (
              <CheckCircle className="w-6 h-6 text-green-500" />
            )}
            <div>
              <h3 className="font-semibold text-sm">글로벌 매매 잠금 (Trading Lock)</h3>
              <p className="text-xs text-muted-foreground">
                {tradingLock?.is_locked
                  ? `잠금 중 -- 사유: ${tradingLock.reason || '알 수 없음'} | 시각: ${tradingLock.locked_at ? new Date(tradingLock.locked_at).toLocaleString() : '--'}`
                  : '해제 -- 모든 매매 정상 진행'}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <Badge variant={tradingLock?.is_locked ? 'destructive' : 'default'}>
              {tradingLock?.is_locked ? '🔒 LOCKED' : '🔓 UNLOCKED'}
            </Badge>
            <Button
              size="sm"
              variant={tradingLock?.is_locked ? 'default' : 'destructive'}
              disabled={lockToggling}
              onClick={handleToggleTradingLock}
            >
              {lockToggling ? <RefreshCw className="w-3 h-3 mr-1 animate-spin" /> : null}
              {tradingLock?.is_locked ? '잠금 해제' : '매매 잠금'}
            </Button>
          </div>
        </div>
      </Card>

      {/* Service Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {Array.from(services.entries()).map(([service, status]) => (
          <ServiceCard key={service} service={service} status={status} />
        ))}
      </div>

      {/* Failure Log Stream */}
      <Card className="p-6">
        <h3 className="text-lg font-semibold mb-4">최근 장애 로그</h3>

        {failureLogs.length === 0 ? (
          <div className="text-center text-gray-500 dark:text-gray-400 py-8">
            최근 장애가 없습니다
          </div>
        ) : (
          <div className="space-y-2 max-h-[400px] overflow-y-auto">
            {failureLogs.map((log) => (
              <div
                key={log.id}
                className="p-3 bg-gray-50 dark:bg-gray-800 rounded-lg text-sm font-mono"
              >
                <div className="flex items-start justify-between mb-1">
                  <div className="flex items-center gap-2">
                    <Badge variant="outline" className="text-xs">
                      {log.service}
                    </Badge>
                    <Badge variant="outline" className="text-xs text-red-600 dark:text-red-400">
                      {log.error_type}
                    </Badge>
                  </div>

                  <span className="text-xs text-gray-500">
                    {new Date(log.timestamp).toLocaleTimeString()}
                  </span>
                </div>

                <div className="text-gray-700 dark:text-gray-300">
                  {log.message}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Confirmation Dialog */}
      {confirmDialog && (
        <Dialog open={true} onOpenChange={() => setConfirmDialog(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>
                {confirmDialog.action === 'force-open' ? '강제 열기' : '초기화'} 서킷 브레이커
              </DialogTitle>
              <DialogDescription>
                {confirmDialog.action === 'force-open' ? (
                  <>
                    <strong>{confirmDialog.service}</strong> 서킷 브레이커를 강제로 열겠습니까?
                    이 서비스에 대한 모든 요청이 차단됩니다.
                  </>
                ) : (
                  <>
                    <strong>{confirmDialog.service}</strong> 서킷 브레이커를 초기화하겠습니까?
                    요청이 다시 재개됩니다.
                  </>
                )}
              </DialogDescription>
            </DialogHeader>

            <DialogFooter>
              <Button variant="outline" onClick={() => setConfirmDialog(null)}>
                취소
              </Button>

              <Button
                variant={confirmDialog.action === 'force-open' ? 'destructive' : 'default'}
                onClick={() => {
                  if (confirmDialog.action === 'force-open') {
                    handleForceOpen(confirmDialog.service);
                  } else {
                    handleReset(confirmDialog.service);
                  }
                  setConfirmDialog(null);
                }}
              >
                확인
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </div>
  );
};
