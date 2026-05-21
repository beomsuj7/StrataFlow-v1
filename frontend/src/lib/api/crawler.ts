/**
 * Crawler Service API Client - News and Data Collection
 * 
 * Routes all requests through the Backend API proxy (/api/v1/ai/news/*)
 * to avoid CORS issues and maintain authentication consistency.
 * 
 * The Backend proxies these calls to the Crawler microservice internally.
 */

import type { NewsArticleResponse, NewsListResponse, TrendingNewsResponse } from '@/types/api-types';
import { API_BASE_URL } from '@/lib/api/config';
import { tokenStorage } from '@/lib/api/auth';

// Direct crawler URL for admin endpoints (not proxied)
const CRAWLER_BASE_URL = process.env.NEXT_PUBLIC_CRAWLER_URL || 'http://localhost:28002';

// =====================================
// Crawler API Error
// =====================================

class CrawlerApiError extends Error {
  constructor(
    message: string,
    public status?: number,
    public code?: string
  ) {
    super(message);
    this.name = 'CrawlerApiError';
  }
}

// =====================================
// HTTP Client -- routes through Backend proxy
// =====================================

async function fetchCrawlerApi<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  // Route through backend proxy instead of direct crawler access
  const url = `${API_BASE_URL}${endpoint}`;

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  };

  // Inject auth token if available
  const token = tokenStorage.getAccessToken();
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const config: RequestInit = {
    ...options,
    headers,
  };

  try {
    const response = await fetch(url, config);

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new CrawlerApiError(
        errorData.detail || `HTTP ${response.status}`,
        response.status,
        errorData.code
      );
    }

    return await response.json();
  } catch (error) {
    if (error instanceof CrawlerApiError) throw error;
    throw new CrawlerApiError(
      error instanceof Error ? error.message : 'Network error',
      undefined,
      'NETWORK_ERROR'
    );
  }
}

// =====================================
// Crawler API Functions (via Backend proxy)
// =====================================

export const crawlerApi = {
  /**
   * Get latest news articles (proxied through Backend -> Crawler)
   * 
   * @param page - Page number (default: 1, min: 1) -- mapped to limit offset
   * @param pageSize - Items per page (default: 20, min: 1, max: 100)
   * @param hours - Lookback hours (default: 24, min: 1, max: 168)
   */
  getLatestNews: async (params?: {
    page?: number;
    page_size?: number;
    hours?: number;
  }): Promise<NewsListResponse> => {
    const query = new URLSearchParams();
    const pageSize = params?.page_size ?? 20;
    const page = params?.page ?? 1;
    query.append('page', String(page));
    query.append('limit', String(pageSize));
    if (params?.hours) query.append('hours', String(params.hours));

    const data = await fetchCrawlerApi<{
      articles: any[];
      total?: number;
    }>(`/api/v1/ai/news/latest?${query}`);

    // Normalize response to match NewsListResponse shape
    return {
      articles: data.articles || [],
      total: data.total ?? data.articles?.length ?? 0,
      page: page,
      page_size: pageSize,
    } as NewsListResponse;
  },

  /**
   * Get trending news (proxied through Backend -> Crawler)
   * 
   * @param limit - Number of articles (default: 10, min: 1, max: 50)
   * @param hours - Lookback hours (default: 24, min: 1, max: 168)
   */
  getTrendingNews: async (params?: {
    limit?: number;
    hours?: number;
  }): Promise<TrendingNewsResponse> => {
    const query = new URLSearchParams();
    if (params?.limit) query.append('limit', String(params.limit));
    if (params?.hours) query.append('hours', String(params.hours));

    const data = await fetchCrawlerApi<{
      trending_symbols?: any[];
      articles: any[];
      total?: number;
    }>(`/api/v1/ai/news/trending?${query}`);

    return {
      trending_symbols: data.trending_symbols || [],
      articles: data.articles || [],
      total: data.total ?? data.articles?.length ?? 0,
    } as TrendingNewsResponse;
  },

  /**
   * Search news by symbol or keyword (proxied through Backend -> Crawler)
   * 
   * Uses /api/v1/ai/news/latest with symbols filter.
   * For keyword search, falls back to fetching more articles and filtering client-side.
   */
  searchNews: async (params: {
    symbol?: string;
    keyword?: string;
    page?: number;
    page_size?: number;
    hours?: number;
  }): Promise<NewsListResponse> => {
    const query = new URLSearchParams();
    const limit = params.page_size ?? 20;
    query.append('limit', String(limit));
    if (params.symbol) query.append('symbols', params.symbol);
    if (params.hours) query.append('hours', String(params.hours));

    const data = await fetchCrawlerApi<{
      articles: any[];
      total?: number;
    }>(`/api/v1/ai/news/latest?${query}`);

    let articles = data.articles || [];

    // Client-side keyword filtering if needed
    if (params.keyword) {
      const kw = params.keyword.toLowerCase();
      articles = articles.filter(
        (a: any) =>
          a.title?.toLowerCase().includes(kw) ||
          a.summary?.toLowerCase().includes(kw) ||
          a.content?.toLowerCase().includes(kw)
      );
    }

    return {
      articles,
      total: data.total ?? articles.length,
      page: params.page ?? 1,
      page_size: limit,
    } as NewsListResponse;
  },

  /**
   * Get crawler service health check (via backend health)
   */
  getHealth: async (): Promise<{
    status: string;
    service: string;
    timestamp: string;
  }> => {
    // Use backend AI health check as proxy
    try {
      const data = await fetchCrawlerApi<any>('/api/v1/ai/health');
      return {
        status: data.status ?? 'ok',
        service: 'crawler',
        timestamp: new Date().toISOString(),
      };
    } catch {
      return {
        status: 'unavailable',
        service: 'crawler',
        timestamp: new Date().toISOString(),
      };
    }
  },
};

// =====================================
// Direct Crawler Admin API (bypasses backend proxy)
// For admin panel: scheduler, pipeline, article detail
// =====================================

async function fetchCrawlerDirect<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${CRAWLER_BASE_URL}${endpoint}`;
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  };
  const config: RequestInit = { ...options, headers };

  const response = await fetch(url, config);
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new CrawlerApiError(
      errorData.detail || `HTTP ${response.status}`,
      response.status,
      errorData.code
    );
  }
  return await response.json();
}

export const crawlerAdminApi = {
  /** Get crawler service info */
  getInfo: (): Promise<{ service: string; status: string; version?: string }> =>
    fetchCrawlerDirect('/'),

  /** Get scheduler status (all tasks and their next run times) */
  getSchedulerStatus: (): Promise<{
    running: boolean;
    tasks: Array<{
      task_id: string;
      name: string;
      next_run?: string;
      last_run?: string;
      status: string;
    }>;
  }> => fetchCrawlerDirect('/scheduler/status'),

  /** Manually trigger a scheduler task */
  triggerTask: (taskId: string): Promise<{ message: string; task_id: string }> =>
    fetchCrawlerDirect(`/scheduler/tasks/${encodeURIComponent(taskId)}/trigger`, { method: 'POST' }),

  /** Trigger recommendation pipeline run */
  runRecommendationPipeline: (): Promise<{ message: string; run_id?: string }> =>
    fetchCrawlerDirect('/pipeline/recommendations/run', { method: 'POST' }),

  /** Get latest recommendation pipeline results */
  getLatestRecommendations: (): Promise<{
    run_date: string;
    recommendations: Array<{
      rank: number;
      symbol: string;
      name: string;
      total_score: number;
      summary?: string;
      ensemble_action?: string | null;
      ensemble_confidence?: number | null;
      ensemble_ml_score?: number | null;
      ensemble_ts_score?: number | null;
      ensemble_anomaly_score?: number | null;
      ensemble_risk_flags?: string | null;
    }>;
  }> => fetchCrawlerDirect('/pipeline/recommendations/latest'),

  /** Get pipeline run history */
  getPipelineRuns: (): Promise<{
    runs: Array<{
      run_id: string;
      run_date: string;
      status: string;
      recommendation_count: number;
      duration_seconds?: number;
    }>;
  }> => fetchCrawlerDirect('/pipeline/runs'),

  /** Get individual news article by ID */
  getNewsArticle: (newsId: string): Promise<NewsArticleResponse> =>
    fetchCrawlerDirect(`/api/news/${encodeURIComponent(newsId)}`),

  /** Get news sub-service health */
  getNewsHealth: (): Promise<{ status: string; indexed_count?: number }> =>
    fetchCrawlerDirect('/api/news/health'),

  /** Manually trigger news crawl */
  triggerNewsCrawl: (): Promise<{ message: string; task_id?: string }> =>
    fetchCrawlerDirect('/api/news/trigger', { method: 'POST' }),
};

export { CrawlerApiError };
