/**
 * Intelligence Hooks (AI, News, Sentiment, News Search)
 */
import { useQuery, useMutation, UseMutationOptions } from '@tanstack/react-query';
import { newsSearchApi } from '@/lib/api/client';
import { crawlerApi } from '@/lib/api/crawler';
import { aiApi } from '@/lib/api/ai';
import { marketApi } from '@/lib/api/client';
import { queryKeys, type QueryOpts } from './query-keys';
import type {
  NewsListResponse,
  TrendingNewsResponse,
} from '@/types/api-types';

// News (Crawler)

export function useLatestNews(
  page: number = 1,
  hours: number = 24,
  pageSize: number = 20,
  options?: QueryOpts<NewsListResponse>,
) {
  return useQuery({
    queryKey: queryKeys.latestNews(page, hours),
    queryFn: () => crawlerApi.getLatestNews({ page, page_size: pageSize, hours }),
    staleTime: 30_000,
    ...options,
  });
}

export function useTrendingNews(
  hours: number = 24,
  options?: QueryOpts<TrendingNewsResponse>,
) {
  return useQuery({
    queryKey: queryKeys.trendingNews(hours),
    queryFn: () => crawlerApi.getTrendingNews({ limit: 20, hours }),
    staleTime: 30_000,
    ...options,
  });
}

// News Search (ES)

export function useESNewsSearch(query: string, searchOptions?: Parameters<typeof newsSearchApi.searchNews>[1], options?: QueryOpts<Awaited<ReturnType<typeof newsSearchApi.searchNews>>>) {
  return useQuery({
    queryKey: ['es-news-search', query, searchOptions] as const,
    queryFn: () => newsSearchApi.searchNews(query, searchOptions),
    enabled: query.length > 0,
    staleTime: 60_000,
    ...options,
  });
}

export function useNewsSuggest(query: string, options?: QueryOpts<Awaited<ReturnType<typeof newsSearchApi.suggestNews>>>) {
  return useQuery({
    queryKey: ['news-suggest', query] as const,
    queryFn: () => newsSearchApi.suggestNews(query),
    enabled: query.length > 0,
    staleTime: 30_000,
    ...options,
  });
}

// AI

export function useAIBriefing(targetDate?: string, options?: QueryOpts<Awaited<ReturnType<typeof aiApi.getBriefing>>>) {
  return useQuery({
    queryKey: ['ai', 'briefing', targetDate] as const,
    queryFn: () => aiApi.getBriefing(targetDate),
    staleTime: 300_000,
    ...options,
  });
}

export function useAIOpportunities(options?: QueryOpts<Awaited<ReturnType<typeof aiApi.getOpportunities>>>) {
  return useQuery({
    queryKey: ['ai', 'opportunities'] as const,
    queryFn: () => aiApi.getOpportunities(),
    staleTime: 300_000,
    ...options,
  });
}

export function useCrawlerRecommendations(limit: number = 30, options?: QueryOpts<Awaited<ReturnType<typeof aiApi.getCrawlerRecommendations>>>) {
  return useQuery({
    queryKey: ['crawler', 'recommendations', limit] as const,
    queryFn: () => aiApi.getCrawlerRecommendations(limit),
    staleTime: 300_000,
    ...options,
  });
}

export function useAIInsights(request?: Parameters<typeof aiApi.generateInsights>[0], options?: QueryOpts<Awaited<ReturnType<typeof aiApi.generateInsights>>>) {
  return useQuery({
    queryKey: ['ai', 'insights', request] as const,
    queryFn: () => aiApi.generateInsights(request),
    staleTime: 300_000,
    ...options,
  });
}

export function useSentimentRecent(symbol: string, limit: number = 10, options?: QueryOpts<Awaited<ReturnType<typeof marketApi.getSentimentRecent>>>) {
  return useQuery({
    queryKey: ['ai', 'sentiment-recent', symbol, limit] as const,
    queryFn: () => marketApi.getSentimentRecent(symbol, limit),
    enabled: !!symbol,
    staleTime: 60_000,
    ...options,
  });
}

export function useSentimentHistory(params?: Parameters<typeof aiApi.getSentimentHistory>[0], options?: QueryOpts<Awaited<ReturnType<typeof aiApi.getSentimentHistory>>>) {
  return useQuery({
    queryKey: ['ai', 'sentiment-history', params] as const,
    queryFn: () => aiApi.getSentimentHistory(params),
    staleTime: 300_000,
    ...options,
  });
}

export function useAIRecommendations(request?: Parameters<typeof aiApi.getRecommendations>[0], options?: QueryOpts<Awaited<ReturnType<typeof aiApi.getRecommendations>>>) {
  return useQuery({
    queryKey: ['ai', 'recommendations', request] as const,
    queryFn: () => aiApi.getRecommendations(request),
    staleTime: 300_000,
    ...options,
  });
}

export function useAnalyzeStock(
  options?: UseMutationOptions<Awaited<ReturnType<typeof aiApi.analyzeStock>>, Error, string>,
) {
  return useMutation({
    mutationFn: (symbol: string) => aiApi.analyzeStock(symbol),
    ...options,
  });
}

export function useAITrendingTopics(params?: Parameters<typeof aiApi.getTrendingTopics>[0], options?: QueryOpts<Awaited<ReturnType<typeof aiApi.getTrendingTopics>>>) {
  return useQuery({
    queryKey: ['ai', 'trending-topics', params] as const,
    queryFn: () => aiApi.getTrendingTopics(params),
    staleTime: 300_000,
    ...options,
  });
}

export function useAILatestNews(params?: Parameters<typeof aiApi.getLatestNews>[0], options?: QueryOpts<Awaited<ReturnType<typeof aiApi.getLatestNews>>>) {
  return useQuery({
    queryKey: ['ai', 'latest-news', params] as const,
    queryFn: () => aiApi.getLatestNews(params),
    staleTime: 60_000,
    ...options,
  });
}

export function useExtractEntities(
  options?: UseMutationOptions<Awaited<ReturnType<typeof aiApi.extractEntities>>, Error, string>,
) {
  return useMutation({
    mutationFn: (text: string) => aiApi.extractEntities(text),
    ...options,
  });
}

export function useNewsSentiment(params?: Parameters<typeof aiApi.getNewsSentiment>[0], options?: QueryOpts<Awaited<ReturnType<typeof aiApi.getNewsSentiment>>>) {
  return useQuery({
    queryKey: ['ai', 'news-sentiment', params] as const,
    queryFn: () => aiApi.getNewsSentiment(params),
    staleTime: 300_000,
    ...options,
  });
}

// =====================================
// ES-powered hooks (Phase 1-6)
// =====================================

/** Sentiment trend from ES date_histogram */
export function useESSentimentTrend(
  options?: { symbol?: string; days?: number; interval?: string },
  queryOpts?: QueryOpts<Awaited<ReturnType<typeof newsSearchApi.getSentimentTrend>>>,
) {
  return useQuery({
    queryKey: ['es', 'sentiment-trend', options] as const,
    queryFn: () => newsSearchApi.getSentimentTrend(options),
    staleTime: 300_000,
    ...queryOpts,
  });
}

/** Global search (Cmd+K) */
export function useGlobalSearch(
  query: string,
  options?: { docTypes?: string; size?: number },
  queryOpts?: QueryOpts<Awaited<ReturnType<typeof newsSearchApi.globalSearch>>>,
) {
  return useQuery({
    queryKey: ['es', 'global-search', query, options] as const,
    queryFn: () => newsSearchApi.globalSearch(query, options),
    enabled: query.length > 0,
    staleTime: 60_000,
    ...queryOpts,
  });
}

/** Journal search */
export function useJournalSearch(
  query: string,
  options?: Parameters<typeof newsSearchApi.searchJournal>[1],
  queryOpts?: QueryOpts<Awaited<ReturnType<typeof newsSearchApi.searchJournal>>>,
) {
  return useQuery({
    queryKey: ['es', 'journal-search', query, options] as const,
    queryFn: () => newsSearchApi.searchJournal(query, options),
    enabled: query.length > 0 || !!(options?.symbol || options?.strategy),
    staleTime: 60_000,
    ...queryOpts,
  });
}
