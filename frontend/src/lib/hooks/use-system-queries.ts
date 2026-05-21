/**
 * System, Admin, Crawler Admin, Circuit Breaker, Dashboard BFF & Notification Hooks
 */
import { useQuery, useMutation, useQueryClient, UseMutationOptions } from '@tanstack/react-query';
import { systemApi, adminApi, circuitBreakerApi, dashboardApi } from '@/lib/api/client';
import type { DashboardSummaryResponse } from '@/lib/api/client';
import { crawlerAdminApi } from '@/lib/api/crawler';
import { authApi } from '@/lib/api/auth';
import { queryKeys, type QueryOpts } from './query-keys';
import { useUserSettingsStore } from '@/stores/user-settings-store';
import type {
  CrawlerLog,
  HealthCheckResponse,
  SuccessResponse,
  SystemMetrics,
  CircuitBreakerStatusResponse,
  CircuitBreakerResetResponse,
  DLQTaskListResponse,
  DLQReplayResponse,
} from '@/types/api-types';

// System

export function useCrawlerLogs(limit: number = 50, options?: QueryOpts<CrawlerLog[]>) {
  return useQuery({
    queryKey: queryKeys.crawlerLogs(limit),
    queryFn: () => systemApi.getCrawlerLogs(limit),
    staleTime: 10000,
    refetchInterval: 30000,
    ...options,
  });
}

export function useDetailedHealth(
  options?: QueryOpts<HealthCheckResponse>,
) {
  return useQuery({
    queryKey: queryKeys.detailedHealth(),
    queryFn: () => systemApi.getDetailedHealth(),
    staleTime: 15_000,
    refetchInterval: 30_000,
    ...options,
  });
}

export function useAdminHealth(
  options?: QueryOpts<Awaited<ReturnType<typeof adminApi.getHealth>>>,
) {
  return useQuery({
    queryKey: ['admin', 'health'] as const,
    queryFn: () => adminApi.getHealth(),
    staleTime: 15_000,
    refetchInterval: 30_000,
    ...options,
  });
}

export function useSystemConnections(
  options?: QueryOpts<Awaited<ReturnType<typeof systemApi.getConnections>>>,
) {
  return useQuery({
    queryKey: queryKeys.systemConnections(),
    queryFn: () => systemApi.getConnections(),
    staleTime: 10_000,
    refetchInterval: 30_000,
    ...options,
  });
}

export function useSystemAlerts(
  params?: { level?: string; limit?: number; acknowledged?: boolean },
  options?: QueryOpts<Awaited<ReturnType<typeof systemApi.getAlerts>>>,
) {
  return useQuery({
    queryKey: queryKeys.systemAlerts(params?.level),
    queryFn: () => systemApi.getAlerts(params),
    staleTime: 15_000,
    refetchInterval: 30_000,
    ...options,
  });
}

export function useMetricsSummary(
  options?: QueryOpts<SystemMetrics>,
) {
  return useQuery({
    queryKey: queryKeys.metricsSummary(),
    queryFn: () => systemApi.getMetricsSummary(),
    staleTime: 15_000,
    refetchInterval: 30_000,
    ...options,
  });
}

export function useSystemVersion(options?: QueryOpts<Awaited<ReturnType<typeof systemApi.getVersion>>>) {
  return useQuery({
    queryKey: ['system', 'version'] as const,
    queryFn: () => systemApi.getVersion(),
    staleTime: 300_000,
    ...options,
  });
}

export function useCurrentUser(options?: QueryOpts<Awaited<ReturnType<typeof authApi.getCurrentUser>>>) {
  return useQuery({
    queryKey: ['auth', 'me'] as const,
    queryFn: () => authApi.getCurrentUser(),
    staleTime: 60_000,
    ...options,
  });
}

// Notification

export function useNotificationSettings(
  options?: QueryOpts<Awaited<ReturnType<typeof systemApi.getNotificationSettings>>>,
) {
  return useQuery({
    queryKey: queryKeys.notificationSettings(),
    queryFn: () => systemApi.getNotificationSettings(),
    staleTime: 60_000,
    ...options,
  });
}

export function useSendTelegramTest() {
  return useMutation<
    Awaited<ReturnType<typeof systemApi.sendTelegramTest>>,
    Error,
    string | undefined
  >({
    mutationFn: (message) => systemApi.sendTelegramTest(message),
  });
}

// Admin DLQ

export function useDLQTasks(options?: QueryOpts<DLQTaskListResponse>) {
  return useQuery({
    queryKey: queryKeys.dlqTasks(),
    queryFn: () => adminApi.getDLQTasks(),
    staleTime: 10_000,
    refetchInterval: 15_000,
    ...options,
  });
}

export function useReplayDLQ() {
  const queryClient = useQueryClient();
  return useMutation<DLQReplayResponse, Error, string[]>({
    mutationFn: (taskIds: string[]) => adminApi.replayDLQTasks(taskIds),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.dlqTasks() });
    },
  });
}

// Admin

export function useAdminSystemInfo(options?: QueryOpts<Awaited<ReturnType<typeof adminApi.getSystemInfo>>>) {
  return useQuery({
    queryKey: ['admin', 'system'] as const,
    queryFn: () => adminApi.getSystemInfo(),
    staleTime: 30_000,
    ...options,
  });
}

export function useAdminUsers(search?: string, options?: QueryOpts<Awaited<ReturnType<typeof adminApi.getUsers>>>) {
  return useQuery({
    queryKey: ['admin', 'users', search] as const,
    queryFn: () => adminApi.getUsers({ search }),
    staleTime: 30_000,
    ...options,
  });
}

export function useUpdateConfig(
  options?: UseMutationOptions<Awaited<ReturnType<typeof adminApi.updateConfig>>, Error, Parameters<typeof adminApi.updateConfig>[0]>,
) {
  return useMutation({
    mutationFn: (cfg: Parameters<typeof adminApi.updateConfig>[0]) => adminApi.updateConfig(cfg),
    ...options,
  });
}

export function useFlushCache(
  options?: UseMutationOptions<Awaited<ReturnType<typeof adminApi.flushCache>>, Error, void>,
) {
  return useMutation({
    mutationFn: () => adminApi.flushCache(),
    ...options,
  });
}

export function useMaintenanceMode(
  options?: UseMutationOptions<Awaited<ReturnType<typeof adminApi.updateConfig>>, Error, void>,
) {
  return useMutation({
    mutationFn: () => adminApi.updateConfig({ key: 'maintenance_mode', value: true }),
    ...options,
  });
}

export function useTriggerESSync(
  options?: UseMutationOptions<Awaited<ReturnType<typeof adminApi.triggerESSync>>, Error, void>,
) {
  return useMutation({
    mutationFn: () => adminApi.triggerESSync(),
    ...options,
  });
}

export function useUpdateUserRole(
  options?: UseMutationOptions<Awaited<ReturnType<typeof adminApi.updateUserRole>>, Error, { userId: number; data: { is_active?: boolean; is_superuser?: boolean; scopes?: string } }>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ userId, data }: { userId: number; data: { is_active?: boolean; is_superuser?: boolean; scopes?: string } }) => adminApi.updateUserRole(userId, data),
    onSuccess: (...args) => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'users'] });
      options?.onSuccess?.(...args);
    },
    ...options,
  });
}

// Circuit Breaker

export function useCircuitBreakerStatus(
  options?: QueryOpts<{ count: number; circuit_breakers: CircuitBreakerStatusResponse[] }>,
) {
  return useQuery({
    queryKey: queryKeys.circuitBreakerStatus(),
    queryFn: () => circuitBreakerApi.getStatus(),
    staleTime: 10_000,
    refetchInterval: 15_000,
    ...options,
  });
}

export function useCircuitBreakerHealth(
  options?: QueryOpts<Awaited<ReturnType<typeof circuitBreakerApi.getHealthCheck>>>,
) {
  return useQuery({
    queryKey: queryKeys.circuitBreakerHealth(),
    queryFn: () => circuitBreakerApi.getHealthCheck(),
    staleTime: 10_000,
    refetchInterval: 15_000,
    ...options,
  });
}

export function useCircuitBreakerEvents(
  params?: { limit?: number; breaker_name?: string },
  options?: QueryOpts<Awaited<ReturnType<typeof circuitBreakerApi.getEvents>>>,
) {
  return useQuery({
    queryKey: queryKeys.circuitBreakerEvents(params?.limit),
    queryFn: () => circuitBreakerApi.getEvents(params),
    staleTime: 10_000,
    ...options,
  });
}

export function useTradingLockStatus(
  options?: QueryOpts<Awaited<ReturnType<typeof circuitBreakerApi.getTradingLockStatus>>>,
) {
  return useQuery({
    queryKey: queryKeys.tradingLockStatus(),
    queryFn: () => circuitBreakerApi.getTradingLockStatus(),
    staleTime: 5_000,
    refetchInterval: 10_000,
    ...options,
  });
}

export function useResetCircuitBreaker() {
  const queryClient = useQueryClient();
  return useMutation<CircuitBreakerResetResponse, Error, string>({
    mutationFn: (name: string) => circuitBreakerApi.resetBreaker(name),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['circuit-breaker'] });
    },
  });
}

export function useResetAllCircuitBreakers() {
  const queryClient = useQueryClient();
  return useMutation<SuccessResponse, Error, void>({
    mutationFn: () => circuitBreakerApi.resetAll(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['circuit-breaker'] });
    },
  });
}

export function useSetTradingLock() {
  const queryClient = useQueryClient();
  return useMutation<
    Awaited<ReturnType<typeof circuitBreakerApi.setTradingLock>>,
    Error,
    { action: 'lock' | 'unlock'; reason?: string }
  >({
    mutationFn: (params) => circuitBreakerApi.setTradingLock(params),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.tradingLockStatus() });
    },
  });
}

export function useForceOpenCircuitBreaker() {
  const queryClient = useQueryClient();
  return useMutation<CircuitBreakerResetResponse, Error, string>({
    mutationFn: (name) => circuitBreakerApi.forceOpen(name),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.circuitBreakerStatus() });
    },
  });
}

// Crawler Admin

export function useCrawlerScheduler(options?: QueryOpts<Awaited<ReturnType<typeof crawlerAdminApi.getSchedulerStatus>>>) {
  return useQuery({
    queryKey: ['crawler', 'scheduler'] as const,
    queryFn: () => crawlerAdminApi.getSchedulerStatus(),
    staleTime: 30_000,
    ...options,
  });
}

export function usePipelineRuns(options?: QueryOpts<Awaited<ReturnType<typeof crawlerAdminApi.getPipelineRuns>>>) {
  return useQuery({
    queryKey: ['crawler', 'pipeline-runs'] as const,
    queryFn: () => crawlerAdminApi.getPipelineRuns(),
    staleTime: 30_000,
    ...options,
  });
}

export function useCrawlerNewsHealth(options?: QueryOpts<Awaited<ReturnType<typeof crawlerAdminApi.getNewsHealth>>>) {
  return useQuery({
    queryKey: ['crawler', 'news-health'] as const,
    queryFn: () => crawlerAdminApi.getNewsHealth(),
    staleTime: 30_000,
    ...options,
  });
}

export function useTriggerCrawlerTask(
  options?: UseMutationOptions<Awaited<ReturnType<typeof crawlerAdminApi.triggerTask>>, Error, string>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (taskId: string) => crawlerAdminApi.triggerTask(taskId),
    onSuccess: (...args) => {
      queryClient.invalidateQueries({ queryKey: ['crawler'] });
      options?.onSuccess?.(...args);
    },
    ...options,
  });
}

export function useRunRecommendationPipeline(
  options?: UseMutationOptions<Awaited<ReturnType<typeof crawlerAdminApi.runRecommendationPipeline>>, Error, void>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => crawlerAdminApi.runRecommendationPipeline(),
    onSuccess: (...args) => {
      queryClient.invalidateQueries({ queryKey: ['crawler'] });
      options?.onSuccess?.(...args);
    },
    ...options,
  });
}

export function useTriggerNewsCrawl(
  options?: UseMutationOptions<Awaited<ReturnType<typeof crawlerAdminApi.triggerNewsCrawl>>, Error, void>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => crawlerAdminApi.triggerNewsCrawl(),
    onSuccess: (...args) => {
      queryClient.invalidateQueries({ queryKey: ['crawler'] });
      options?.onSuccess?.(...args);
    },
    ...options,
  });
}

// Dashboard BFF

export function useDashboardSummary(options?: QueryOpts<DashboardSummaryResponse>) {
  const accountNumber = useUserSettingsStore((state) => state.accountNumber);
  return useQuery({
    queryKey: ['dashboard', 'summary', accountNumber] as const,
    queryFn: () => dashboardApi.getSummary(accountNumber, { orders_limit: 10, filled_limit: 200 }),
    staleTime: 15_000,
    refetchInterval: 30_000,
    enabled: !!accountNumber,
    ...options,
  });
}
