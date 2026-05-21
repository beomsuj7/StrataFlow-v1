/**
 * React Query Client Configuration
 * 
 * Singleton QueryClient instance with optimized default settings
 * for caching, refetching, and error handling.
 * 
 * Global error handler: API errors are automatically displayed as toast
 * notifications. Components can still override with per-query onError callbacks.
 */

import { QueryClient, QueryCache, MutationCache } from '@tanstack/react-query'
import toast from 'react-hot-toast'

/** Map common HTTP status codes to user-friendly messages */
function getErrorToastMessage(error: unknown): string | null {
  if (error && typeof error === 'object' && 'status' in error) {
    const status = (error as { status?: number }).status;
    const message = (error as { message?: string }).message;
    
    // 401 -- handled by fetchJson (redirect to /login), skip toast
    if (status === 401) return null;
    
    // 403 -- permission denied
    if (status === 403) return message || '권한이 부족합니다. 관리자에게 문의하세요.';
    
    // 404 -- not found (often expected, e.g. empty portfolio), skip toast
    if (status === 404) return null;
    
    // 422 -- validation error (usually shown inline by forms, skip global toast)
    if (status === 422) return null;
    
    // 429 -- rate limited
    if (status === 429) return '요청이 너무 많습니다. 잠시 후 다시 시도해주세요.';
    
    // 500+ -- server errors
    if (status && status >= 500) return message || '서버 오류가 발생했습니다. 잠시 후 다시 시도해주세요.';
    
    // Other errors with a message
    if (message && message !== `HTTP ${status}`) return message;
  }
  
  // Network errors
  if (error && typeof error === 'object' && 'code' in error) {
    if ((error as { code?: string }).code === 'NETWORK_ERROR') {
      return '네트워크 연결을 확인해주세요.';
    }
  }
  
  return null;
}

let clientQueryClientSingleton: QueryClient | undefined = undefined

export function getQueryClient() {
  if (typeof window === 'undefined') {
    // Server: always create a new query client
    return createQueryClient()
  }
  
  // Browser: reuse singleton
  return (clientQueryClientSingleton ??= createQueryClient())
}

function createQueryClient() {
  return new QueryClient({
    queryCache: new QueryCache({
      onError: (error, query) => {
        // Only show toast for queries that have been displayed (not background prefetches)
        // and don't have their own error handling
        if (query.state.data !== undefined) {
          // Data was previously loaded -- background refetch failed
          const msg = getErrorToastMessage(error);
          if (msg) toast.error(`데이터 갱신 실패: ${msg}`, { id: `query-error-${query.queryHash}` });
        }
      },
    }),
    mutationCache: new MutationCache({
      onError: (error, _variables, _context, mutation) => {
        // Show toast for mutations that don't have their own onError handler
        if (!mutation.options.onError) {
          const msg = getErrorToastMessage(error);
          if (msg) toast.error(msg, { id: 'mutation-error' });
        }
      },
    }),
    defaultOptions: {
      queries: {
        // Stale time: Data is fresh for 1 minute
        staleTime: 60 * 1000,
        
        // Cache time: Data stays in cache for 5 minutes after becoming unused
        gcTime: 5 * 60 * 1000,
        
        // Retry failed requests
        retry: 1,
        retryDelay: (attemptIndex) => Math.min(1000 * 2 ** attemptIndex, 30000),
        
        // Don't refetch on window focus in development
        refetchOnWindowFocus: process.env.NODE_ENV === 'production',
        
        // Don't refetch on mount if data is fresh
        refetchOnMount: true,
        
        // Refetch on reconnect -- critical for trading platform with live data
        refetchOnReconnect: true,
      },
      mutations: {
        // Retry mutations once
        retry: 1,
        retryDelay: 1000,
      },
    },
  })
}
