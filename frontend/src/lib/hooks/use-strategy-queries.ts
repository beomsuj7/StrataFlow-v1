/**
 * Strategy & Bot Hooks (Strategies, Backtest, Bot Control, Bot Direct API)
 */
import { useQuery, useMutation, useQueryClient, UseMutationOptions } from '@tanstack/react-query';
import { strategyApi, botApi, logsApi } from '@/lib/api/client';
import { botApi as botDirectApi } from '@/lib/api/bot';
import type {
  AlgorithmListResponse,
  ExecutionSimulateRequest,
  ExecutionSimulateResult,
  RiskGuardrailStatus,
  BotSentimentResponse,
  PositionSizingRequest,
  PositionSizingResult,
} from '@/lib/api/bot';
import { queryKeys, type QueryOpts } from './query-keys';
import type {
  StrategyConfig,
  StrategyPerformanceResponse,
  BacktestRequest,
  BacktestResponse,
  SuccessResponse,
  OptimizeRequest,
  StrategySchemaResponse,
} from '@/types/api-types';

// Strategy Queries

export function useStrategySchemas(options?: QueryOpts<StrategySchemaResponse[]>) {
  return useQuery({
    queryKey: ['strategy-schemas'] as const,
    queryFn: () => strategyApi.getStrategySchemas(),
    staleTime: 5 * 60 * 1000, // 5 min — schemas rarely change
    ...options,
  });
}

export function useStrategies(options?: QueryOpts<StrategyConfig[]>) {
  return useQuery({
    queryKey: queryKeys.strategies(),
    queryFn: () => strategyApi.getStrategies(),
    staleTime: 60000,
    ...options,
  });
}

export function useStrategyPerformance(
  id: string,
  options?: QueryOpts<StrategyPerformanceResponse>,
) {
  return useQuery({
    queryKey: queryKeys.strategyPerformance(id),
    queryFn: () => strategyApi.getPerformance(id),
    enabled: !!id,
    staleTime: 60_000,
    retry: 1,
    ...options,
  });
}

export function useBacktestHistory(limit: number = 20, options?: QueryOpts<Awaited<ReturnType<typeof strategyApi.listBacktestResults>>>) {
  return useQuery({
    queryKey: ['backtest-history', limit] as const,
    queryFn: () => strategyApi.listBacktestResults({ limit }),
    staleTime: 30_000,
    ...options,
  });
}

export function useStrategiesPerformance(strategyIds: string[], options?: QueryOpts<Record<string, any>>) {
  return useQuery({
    queryKey: ['strategies-performance', strategyIds] as const,
    queryFn: async () => {
      if (strategyIds.length === 0) return {};
      const results: Record<string, any> = {};
      await Promise.allSettled(
        strategyIds.map(async (id) => {
          try {
            const perf = await strategyApi.getPerformance(id);
            results[id] = perf;
          } catch {
            // Strategy may not have performance data yet
          }
        })
      );
      return results;
    },
    enabled: strategyIds.length > 0,
    staleTime: 60_000,
    ...options,
  });
}

// Strategy Mutations

export function useUpdateStrategy(
  options?: UseMutationOptions<StrategyConfig, Error, { id: string; data: Partial<StrategyConfig> }>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: Partial<StrategyConfig> }) =>
      strategyApi.updateStrategy(id, data),
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.strategy(id) });
      queryClient.invalidateQueries({ queryKey: queryKeys.strategies() });
    },
    ...options,
  });
}

export function useRunBacktest(
  options?: UseMutationOptions<BacktestResponse, Error, BacktestRequest>,
) {
  return useMutation({
    mutationFn: (request: BacktestRequest) => strategyApi.runBacktest(request),
    ...options,
  });
}

export function useDeleteStrategy(
  options?: UseMutationOptions<SuccessResponse, Error, string>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => strategyApi.deleteStrategy(id),
    onSuccess: (...args) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.strategies() });
      options?.onSuccess?.(...args);
    },
    ...options,
  });
}

export function useCreateStrategy(
  options?: UseMutationOptions<Awaited<ReturnType<typeof strategyApi.createStrategy>>, Error, Parameters<typeof strategyApi.createStrategy>[0]>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (params: Parameters<typeof strategyApi.createStrategy>[0]) => strategyApi.createStrategy(params),
    onSuccess: (...args) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.strategies() });
      options?.onSuccess?.(...args);
    },
    ...options,
  });
}

export function useOptimizeStrategy(
  options?: UseMutationOptions<Awaited<ReturnType<typeof strategyApi.optimize>>, Error, OptimizeRequest>,
) {
  return useMutation({
    mutationFn: (params: OptimizeRequest) => strategyApi.optimize(params),
    ...options,
  });
}

// Strategy Control Mutations

export function useStartStrategy(options?: UseMutationOptions<SuccessResponse, Error, string>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => strategyApi.startStrategy(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.strategy(id) });
      queryClient.invalidateQueries({ queryKey: queryKeys.strategies() });
    },
    ...options,
  });
}

export function useStopStrategy(options?: UseMutationOptions<SuccessResponse, Error, string>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => strategyApi.stopStrategy(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.strategy(id) });
      queryClient.invalidateQueries({ queryKey: queryKeys.strategies() });
    },
    ...options,
  });
}

export function usePauseStrategy(options?: UseMutationOptions<SuccessResponse, Error, string>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => strategyApi.pauseStrategy(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.strategy(id) });
      queryClient.invalidateQueries({ queryKey: queryKeys.strategies() });
    },
    ...options,
  });
}

// Bot Control (proxy)

export function useBotStatus(
  options?: QueryOpts<Awaited<ReturnType<typeof botApi.getStatus>>>,
) {
  return useQuery({
    queryKey: queryKeys.botStatus(),
    queryFn: () => botApi.getStatus(),
    staleTime: 5_000,
    refetchInterval: 10_000,
    ...options,
  });
}

export function useBotMode(
  options?: QueryOpts<Awaited<ReturnType<typeof botApi.getMode>>>,
) {
  return useQuery({
    queryKey: queryKeys.botMode(),
    queryFn: () => botApi.getMode(),
    staleTime: 10_000,
    ...options,
  });
}

export function useStartBot() {
  const queryClient = useQueryClient();
  return useMutation<SuccessResponse, Error, void>({
    mutationFn: () => botApi.start(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.botStatus() });
    },
  });
}

export function useStopBot() {
  const queryClient = useQueryClient();
  return useMutation<SuccessResponse, Error, void>({
    mutationFn: () => botApi.stop(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.botStatus() });
    },
  });
}

export function useSetBotMode() {
  const queryClient = useQueryClient();
  return useMutation<
    Awaited<ReturnType<typeof botApi.setMode>>,
    Error,
    'paper' | 'live'
  >({
    mutationFn: (mode) => botApi.setMode(mode),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.botMode() });
      queryClient.invalidateQueries({ queryKey: queryKeys.botStatus() });
    },
  });
}

// Bot Direct API

export function useBotPositions(
  options?: QueryOpts<Awaited<ReturnType<typeof botDirectApi.getPositions>>>,
) {
  return useQuery({
    queryKey: queryKeys.botPositions(),
    queryFn: () => botDirectApi.getPositions(),
    staleTime: 10_000,
    refetchInterval: 30_000,
    ...options,
  });
}

export function useBotDirectStatus(
  options?: QueryOpts<Awaited<ReturnType<typeof botDirectApi.getStatus>>>,
) {
  return useQuery({
    queryKey: ['bot', 'direct-status'] as const,
    queryFn: () => botDirectApi.getStatus(),
    staleTime: 5_000,
    ...options,
  });
}

export function useBotJournal(
  params?: { limit?: number; offset?: number },
  options?: QueryOpts<Awaited<ReturnType<typeof botDirectApi.getJournal>>>,
) {
  return useQuery({
    queryKey: queryKeys.botJournal(params?.limit, params?.offset),
    queryFn: () => botDirectApi.getJournal(params),
    staleTime: 10_000,
    ...options,
  });
}

export function useBotSentiment(
  options?: QueryOpts<BotSentimentResponse>,
) {
  return useQuery({
    queryKey: queryKeys.botSentiment(),
    queryFn: () => botDirectApi.getSentiment(),
    staleTime: 30_000,
    refetchInterval: 30_000,
    ...options,
  });
}

export function useBotRiskStatus(
  options?: QueryOpts<RiskGuardrailStatus>,
) {
  return useQuery({
    queryKey: queryKeys.botRiskStatus(),
    queryFn: () => botDirectApi.getRiskStatus(),
    staleTime: 10_000,
    refetchInterval: 10_000,
    ...options,
  });
}

export function useBotAlgorithms(
  options?: QueryOpts<AlgorithmListResponse>,
) {
  return useQuery({
    queryKey: queryKeys.botAlgorithms(),
    queryFn: () => botDirectApi.getAlgorithms(),
    staleTime: 60_000,
    ...options,
  });
}

export function useSimulateExecution() {
  return useMutation<ExecutionSimulateResult, Error, ExecutionSimulateRequest>({
    mutationFn: (params) => botDirectApi.simulateExecution(params),
  });
}

export function useCalculatePositionSize() {
  return useMutation<PositionSizingResult, Error, PositionSizingRequest>({
    mutationFn: (params) => botDirectApi.calculatePositionSize(params),
  });
}

// Recent Logs

export function useRecentLogs(
  params?: { level?: 'INFO' | 'WARNING' | 'ERROR' | 'CRITICAL'; limit?: number; search?: string },
  options?: QueryOpts<Awaited<ReturnType<typeof logsApi.getRecentLogs>>>,
) {
  return useQuery({
    queryKey: ['logs', 'recent', params?.level, params?.limit, params?.search] as const,
    queryFn: () => logsApi.getRecentLogs(params),
    staleTime: 5_000,
    refetchInterval: 5_000,
    ...options,
  });
}
