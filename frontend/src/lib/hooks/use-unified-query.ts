/**
 * Unified Query Hook — KIS-first with LS fallback
 *
 * Tries KIS data first; if KIS fails or returns empty, falls back to LS.
 * Returns the data from whichever source responded, plus metadata about
 * which source was used ("kis" | "ls" | null).
 */
import { type UseQueryResult } from '@tanstack/react-query'

export type DataSource = 'kis' | 'ls' | null

interface UnifiedQueryResult<T> {
  data: T | undefined
  isLoading: boolean
  isError: boolean
  source: DataSource
  refetch: () => void
}

/**
 * Check if query data is "empty" (null, undefined, empty array, empty object).
 */
function isEmpty(data: unknown): boolean {
  if (data == null) return true
  if (Array.isArray(data) && data.length === 0) return true
  if (typeof data === 'object' && Object.keys(data as object).length === 0) return true
  return false
}

/**
 * useUnifiedQuery — combine KIS and LS queries with automatic fallback.
 *
 * @param kisQuery - TanStack Query result from a KIS hook
 * @param lsQuery  - TanStack Query result from an LS hook
 * @param options  - { preferLs?: boolean } to invert priority
 */
export function useUnifiedQuery<T>(
  kisQuery: UseQueryResult<T>,
  lsQuery: UseQueryResult<T>,
  options?: { preferLs?: boolean },
): UnifiedQueryResult<T> {
  const primary = options?.preferLs ? lsQuery : kisQuery
  const fallback = options?.preferLs ? kisQuery : lsQuery
  const primarySource: DataSource = options?.preferLs ? 'ls' : 'kis'
  const fallbackSource: DataSource = options?.preferLs ? 'kis' : 'ls'

  // Primary succeeded with data
  if (!primary.isLoading && !primary.isError && !isEmpty(primary.data)) {
    return {
      data: primary.data,
      isLoading: false,
      isError: false,
      source: primarySource,
      refetch: () => { primary.refetch(); fallback.refetch() },
    }
  }

  // Primary failed or empty → check fallback
  if (!primary.isLoading) {
    if (!fallback.isLoading && !fallback.isError && !isEmpty(fallback.data)) {
      return {
        data: fallback.data,
        isLoading: false,
        isError: false,
        source: fallbackSource,
        refetch: () => { primary.refetch(); fallback.refetch() },
      }
    }

    // Both done, both empty/error
    if (!fallback.isLoading) {
      return {
        data: undefined,
        isLoading: false,
        isError: primary.isError && fallback.isError,
        source: null,
        refetch: () => { primary.refetch(); fallback.refetch() },
      }
    }
  }

  // Still loading
  return {
    data: undefined,
    isLoading: true,
    isError: false,
    source: null,
    refetch: () => { primary.refetch(); fallback.refetch() },
  }
}

/**
 * DataSourceBadge props — use in UI to show which data source is active.
 * Import and render: <DataSourceBadge source={source} />
 */
export function getSourceLabel(source: DataSource): string {
  switch (source) {
    case 'kis': return 'KIS'
    case 'ls': return 'LS'
    default: return ''
  }
}
