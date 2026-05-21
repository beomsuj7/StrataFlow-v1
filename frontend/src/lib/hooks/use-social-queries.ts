/**
 * Social Hooks (Watchlist, Alerts, Notes, User/Settings)
 */
import { useQuery, useMutation, useQueryClient, UseMutationOptions } from '@tanstack/react-query';
import { watchlistApi, alertsApi, notesApi, userApi } from '@/lib/api/client';
import type { NoteItem, NoteListResponse, NoteSummaryResponse } from '@/lib/api/client';
import { queryKeys, type QueryOpts } from './query-keys';
import type {
  SuccessResponse,
  PriceAlert,
  CreateAlertRequest,
  UpdateAlertRequest,
  AlertListResponse,
  AlertSummaryResponse,
} from '@/types/api-types';

// Watchlist

export function useWatchlist(options?: QueryOpts<{ symbols: string[]; count: number }>) {
  return useQuery({
    queryKey: ['watchlist'],
    queryFn: () => watchlistApi.getWatchlist(),
    staleTime: 30000,
    ...options,
  });
}

export function useAddToWatchlist(options?: UseMutationOptions<SuccessResponse, Error, string>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (symbol: string) => watchlistApi.addSymbol(symbol),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['watchlist'] });
    },
    ...options,
  });
}

export function useRemoveFromWatchlist(options?: UseMutationOptions<SuccessResponse, Error, string>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (symbol: string) => watchlistApi.removeSymbol(symbol),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['watchlist'] });
    },
    ...options,
  });
}

// Watchlist Groups

export function useWatchlistGroups(options?: QueryOpts<any>) {
  return useQuery({
    queryKey: ['watchlist-groups'],
    queryFn: () => watchlistApi.getWatchlistLists(),
    staleTime: 30_000,
    ...options,
  });
}

export function useCreateWatchlistGroup() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: { name: string; description?: string; color?: string }) =>
      watchlistApi.createWatchlistList(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['watchlist-groups'] });
    },
  });
}

export function useDeleteWatchlistGroup() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (listId: string) => watchlistApi.deleteWatchlistList(listId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['watchlist-groups'] });
    },
  });
}

export function useAddToWatchlistGroup() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ listId, symbol }: { listId: string; symbol: string }) =>
      watchlistApi.addSymbolToList(listId, symbol),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['watchlist-groups'] });
    },
  });
}

export function useRemoveFromWatchlistGroup() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ listId, symbol }: { listId: string; symbol: string }) =>
      watchlistApi.removeSymbolFromList(listId, symbol),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['watchlist-groups'] });
    },
  });
}

// Alerts

export function useAlertSummary(options?: QueryOpts<AlertSummaryResponse>) {
  return useQuery({
    queryKey: queryKeys.alertSummary(),
    queryFn: () => alertsApi.getSummary(),
    staleTime: 15_000,
    refetchInterval: 30_000,
    ...options,
  });
}

export function useAlerts(
  filter?: 'active' | 'triggered' | 'inactive' | 'all',
  options?: QueryOpts<AlertListResponse>,
) {
  return useQuery({
    queryKey: queryKeys.alerts(filter),
    queryFn: () =>
      alertsApi.getAlerts({
        filter_status: filter === 'all' ? undefined : filter,
      }),
    staleTime: 10_000,
    refetchInterval: 15_000,
    ...options,
  });
}

export function useCreateAlert(options?: UseMutationOptions<PriceAlert, Error, CreateAlertRequest>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: CreateAlertRequest) => alertsApi.createAlert(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['alerts'] });
    },
    ...options,
  });
}

export function useUpdateAlert(
  options?: UseMutationOptions<PriceAlert, Error, { id: number; data: UpdateAlertRequest }>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: number; data: UpdateAlertRequest }) =>
      alertsApi.updateAlert(id, data),
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: ['alerts'] });
      queryClient.invalidateQueries({ queryKey: queryKeys.alert(id) });
    },
    ...options,
  });
}

export function useDeleteAlert(options?: UseMutationOptions<void, Error, number>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => alertsApi.deleteAlert(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['alerts'] });
    },
    ...options,
  });
}

// Notes / Journal

export function useNoteSummary(options?: QueryOpts<NoteSummaryResponse>) {
  return useQuery({
    queryKey: queryKeys.noteSummary(),
    queryFn: () => notesApi.getSummary(),
    staleTime: 30_000,
    ...options,
  });
}

export function useNotes(
  search?: string,
  noteType?: string | null,
  options?: QueryOpts<NoteListResponse>,
) {
  return useQuery({
    queryKey: queryKeys.notes(search, noteType),
    queryFn: () =>
      notesApi.list({
        page_size: 50,
        search: search || undefined,
        note_type: noteType || undefined,
      }),
    staleTime: 10_000,
    ...options,
  });
}

export function useCreateNote(
  options?: UseMutationOptions<NoteItem, Error, Parameters<typeof notesApi.create>[0]>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: Parameters<typeof notesApi.create>[0]) => notesApi.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notes'] });
    },
    ...options,
  });
}

export function useTogglePinNote(options?: UseMutationOptions<NoteItem, Error, number>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (noteId: number) => notesApi.togglePin(noteId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notes'] });
    },
    ...options,
  });
}

export function useDeleteNote(options?: UseMutationOptions<void, Error, number>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (noteId: number) => notesApi.delete(noteId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notes'] });
    },
    ...options,
  });
}

export function useUpdateNote(
  options?: UseMutationOptions<NoteItem, Error, { noteId: number; data: { title?: string; content?: string; note_type?: string; symbol?: string; tags?: string[] } }>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ noteId, data }: { noteId: number; data: { title?: string; content?: string; note_type?: string; symbol?: string; tags?: string[] } }) =>
      notesApi.update(noteId, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notes'] });
    },
    ...options,
  });
}

export function useArchiveNote(
  options?: UseMutationOptions<NoteItem, Error, number>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (noteId: number) => notesApi.update(noteId, { is_archived: true }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notes'] });
    },
    ...options,
  });
}

// User / Settings

type UserProfile = {
  id: number;
  username: string;
  email: string;
  full_name: string | null;
  phone: string | null;
  is_active: boolean;
  is_verified: boolean;
  created_at: string | null;
};

type UserPreferences = Record<string, unknown>;

export function useUserProfile(options?: QueryOpts<UserProfile>) {
  return useQuery({
    queryKey: queryKeys.userProfile(),
    queryFn: () => userApi.getProfile(),
    staleTime: 60_000,
    ...options,
  });
}

export function useUserPreferences(options?: QueryOpts<UserPreferences>) {
  return useQuery({
    queryKey: queryKeys.userPreferences(),
    queryFn: () => userApi.getPreferences(),
    staleTime: 60_000,
    ...options,
  });
}

export function useUpdateProfile(
  options?: UseMutationOptions<UserProfile, Error, Parameters<typeof userApi.updateProfile>[0]>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: Parameters<typeof userApi.updateProfile>[0]) => userApi.updateProfile(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.userProfile() });
    },
    ...options,
  });
}

export function useUpdatePreferences(
  options?: UseMutationOptions<UserPreferences, Error, UserPreferences>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: UserPreferences) => userApi.updatePreferences(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.userPreferences() });
    },
    ...options,
  });
}
