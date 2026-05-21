/**
 * Trading Hooks (Orders, Positions, Calculator, Rebalance, Export, Account)
 */
import { useQuery, useMutation, useQueryClient, UseMutationOptions } from '@tanstack/react-query';
import { tradingApi, accountApi, exportApi, calculatorApi } from '@/lib/api/client';
import { useUserSettingsStore } from '@/stores/user-settings-store';
import { queryKeys, type QueryOpts } from './query-keys';
import type {
  AccountBalanceResponse,
  OrderResponse,
  OrderCreateRequest,
  OrderCancelRequest,
  PositionResponse,
  SuccessResponse,
  JournalListResponse,
  JournalEntryCreate,
  JournalEntryUpdate,
  FeeCalculationRequest,
  FeeCalculationResponse,
  ProfitLossCalculationRequest,
  ProfitLossCalculationResponse,
  OrderValidationRequest,
  OrderValidationResponse,
  RebalanceRequest,
  RebalanceResponse,
} from '@/types/api-types';

export function useAccountBalance(options?: QueryOpts<AccountBalanceResponse>) {
  const accountNumber = useUserSettingsStore((state) => state.accountNumber);
  return useQuery({
    queryKey: [...queryKeys.accountBalance(), accountNumber],
    queryFn: () => accountApi.getBalance(accountNumber),
    staleTime: 10000,
    refetchInterval: 30000,
    refetchIntervalInBackground: false,
    enabled: !!accountNumber,
    ...options,
  });
}

export function useOpenOrders(options?: QueryOpts<OrderResponse[]>) {
  return useQuery({
    queryKey: queryKeys.openOrders(),
    queryFn: () => tradingApi.getOrders({ status: 'PENDING' }),
    staleTime: 5000,
    refetchInterval: 10000,
    refetchIntervalInBackground: false,
    ...options,
  });
}

export function useOrderHistory(limit: number = 100, options?: QueryOpts<OrderResponse[]>) {
  return useQuery({
    queryKey: queryKeys.orderHistory(limit),
    queryFn: () => tradingApi.getOrders({ limit }),
    staleTime: 30000,
    ...options,
  });
}

export function useFilledOrders(limit: number = 200, options?: QueryOpts<OrderResponse[]>) {
  return useQuery({
    queryKey: [...queryKeys.orderHistory(limit), 'filled'] as const,
    queryFn: () => tradingApi.getOrders({ status: 'FILLED', limit }),
    staleTime: 60_000,
    ...options,
  });
}

export function usePositions(options?: QueryOpts<PositionResponse[]>) {
  const accountNumber = useUserSettingsStore((state) => state.accountNumber);
  return useQuery({
    queryKey: [...queryKeys.positions(), accountNumber],
    queryFn: () => accountApi.getPositions(accountNumber),
    staleTime: 10000,
    refetchInterval: 30000,
    refetchIntervalInBackground: false,
    enabled: !!accountNumber,
    ...options,
  });
}

// Trading Mutations

export function usePlaceOrder(options?: UseMutationOptions<OrderResponse, Error, OrderCreateRequest>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (request: OrderCreateRequest) => tradingApi.createOrder(request),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trading', 'orders'] });
      queryClient.invalidateQueries({ queryKey: queryKeys.accountBalance() });
      queryClient.invalidateQueries({ queryKey: queryKeys.positions() });
      queryClient.invalidateQueries({ queryKey: queryKeys.portfolio() });
    },
    ...options,
  });
}

export function useCancelOrder(options?: UseMutationOptions<SuccessResponse, Error, OrderCancelRequest>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (request: OrderCancelRequest) => tradingApi.cancelOrder(request.order_id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trading', 'orders'] });
      queryClient.invalidateQueries({ queryKey: queryKeys.accountBalance() });
      queryClient.invalidateQueries({ queryKey: queryKeys.positions() });
      queryClient.invalidateQueries({ queryKey: queryKeys.portfolio() });
    },
    ...options,
  });
}

export function useModifyOrder(
  options?: UseMutationOptions<Awaited<ReturnType<typeof tradingApi.modifyOrder>>, Error, { orderId: string; data: { price?: number; quantity?: number } }>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ orderId, data }: { orderId: string; data: { price?: number; quantity?: number } }) => tradingApi.modifyOrder(orderId, data),
    onSuccess: (...args) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.openOrders() });
      queryClient.invalidateQueries({ queryKey: queryKeys.orderHistory() });
      options?.onSuccess?.(...args);
    },
    ...options,
  });
}

// Journal

export function useJournalEntries(
  params?: { symbol?: string; strategy?: string; limit?: number },
  options?: QueryOpts<JournalListResponse>,
) {
  return useQuery({
    queryKey: queryKeys.journal(params?.symbol, params?.strategy),
    queryFn: () => tradingApi.getJournalEntries(params),
    staleTime: 30_000,
    ...options,
  });
}

export function useCreateJournalEntry() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (entry: JournalEntryCreate) => tradingApi.createJournalEntry(entry),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trading', 'journal'] });
    },
  });
}

export function useDeleteJournalEntry() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (entryId: string) => tradingApi.deleteJournalEntry(entryId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trading', 'journal'] });
    },
  });
}

export function useUpdateJournalEntry() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ entryId, data }: { entryId: string; data: JournalEntryUpdate }) =>
      tradingApi.updateJournalEntry(entryId, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trading', 'journal'] });
    },
  });
}

// Calculator

export function useCalculateFees(
  request: FeeCalculationRequest | null,
  options?: QueryOpts<FeeCalculationResponse>,
) {
  return useQuery({
    queryKey: ['calculator', 'fees', request] as const,
    queryFn: () => calculatorApi.calculateFees(request!),
    enabled: !!request,
    staleTime: 5_000,
    ...options,
  });
}

export function useCalculatePnL(
  request: ProfitLossCalculationRequest | null,
  options?: QueryOpts<ProfitLossCalculationResponse>,
) {
  return useQuery({
    queryKey: ['calculator', 'pnl', request] as const,
    queryFn: () => calculatorApi.calculateProfitLoss(request!),
    enabled: !!request,
    staleTime: 5_000,
    ...options,
  });
}

export function useFeeSchedule(options?: QueryOpts<Record<string, unknown>>) {
  return useQuery({
    queryKey: queryKeys.feeSchedule(),
    queryFn: () => calculatorApi.getFeeSchedule(),
    staleTime: 300_000,
    ...options,
  });
}

export function useValidateOrder() {
  return useMutation<OrderValidationResponse, Error, OrderValidationRequest>({
    mutationFn: (request) => tradingApi.validateOrder(request),
  });
}

// Rebalance

export function useRebalance() {
  const queryClient = useQueryClient();
  return useMutation<RebalanceResponse, Error, RebalanceRequest>({
    mutationFn: (request) => tradingApi.rebalance(request),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.positions() });
      queryClient.invalidateQueries({ queryKey: queryKeys.portfolio() });
      queryClient.invalidateQueries({ queryKey: queryKeys.accountBalance() });
    },
  });
}

// Export

export function useExportOrders() {
  return useMutation({
    mutationFn: (params: Parameters<typeof exportApi.exportOrders>[0]) =>
      exportApi.exportOrders(params),
  });
}

export function useExportTrades() {
  return useMutation({
    mutationFn: (params: Parameters<typeof exportApi.exportTrades>[0]) =>
      exportApi.exportTrades(params),
  });
}

export function useExportPositions() {
  return useMutation({
    mutationFn: (params?: Parameters<typeof exportApi.exportPositions>[0]) =>
      exportApi.exportPositions(params),
  });
}

export function useExportPortfolio() {
  return useMutation({
    mutationFn: (params?: Parameters<typeof exportApi.exportPortfolio>[0]) =>
      exportApi.exportPortfolio(params),
  });
}

export function useExportPnL() {
  return useMutation({
    mutationFn: (params: Parameters<typeof exportApi.exportPnL>[0]) =>
      exportApi.exportPnL(params),
  });
}

// Account Sync

export function useAccountSync(
  options?: UseMutationOptions<Awaited<ReturnType<typeof accountApi.sync>>, Error, Parameters<typeof accountApi.sync>[0]>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (request: Parameters<typeof accountApi.sync>[0]) => accountApi.sync(request),
    onSuccess: (...args) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.accountBalance() });
      queryClient.invalidateQueries({ queryKey: queryKeys.positions() });
      queryClient.invalidateQueries({ queryKey: queryKeys.portfolio() });
      options?.onSuccess?.(...args);
    },
    ...options,
  });
}
