/**
 * AI API Client - LLM-powered market insights and analysis
 * 
 * Provides access to AI-generated market insights, news analysis,
 * and intelligent stock recommendations via Backend API (/api/v1/ai/*)
 */

import { tokenStorage } from './auth';
import { API_BASE_URL } from './config';

// =====================================
// Types
// =====================================

export interface CrawlerRecommendation {
  rank: number;
  symbol: string;
  name: string;
  total_score: number;
  dart_score: number;
  llm_strength: number;
  volume_ratio: number;
  summary: string | null;
  keywords: string[];
  catalyst_strength: number | null;
  current_price: number | null;
  price_change_pct: number | null;
  positive_prob: number | null;
  run_date: string;
}

export interface MarketInsight {
  sentiment: string;
  sentiment_score: number;
  market_summary: string;
  key_sectors: Array<{ name: string; momentum: string }>;
  opportunities: Array<{ symbol?: string; reason?: string }>;
  risk_factors: string[];
  short_term_strategy: string;
  generated_at: string;
  model_name: string;
}

export interface InsightRequest {
  lookback_hours?: number;
  symbols?: string[];
  categories?: string[];
  topic?: string;
}

export interface StockRecommendation {
  symbol: string;
  name?: string;
  allocation_pct?: number;
  allocation_krw?: number;
  reason?: string;
}

/** Response from GET /ai/briefing */
export interface DailyBriefingResponse {
  date: string;
  briefing: string;
  format: string;
  generated_at: string;
  market_summary: string;
  top_news_count: number;
}

export interface StockRecommendationResponse {
  recommendations: StockRecommendation[];
  strategy: string;
  risk_tolerance: string;
  budget: number;
  summary: string;
  generated_at: string;
}

export interface AIRecommendRequest {
  strategy?: 'growth' | 'value' | 'dividend' | 'momentum';
  risk_tolerance?: 'low' | 'medium' | 'high';
  time_horizon?: 'short' | 'medium' | 'long';
}

// =====================================
// API Functions
// =====================================

async function fetchAiApi<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`;

  // Auto-inject JWT token if available
  const token = tokenStorage.getAccessToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const config: RequestInit = {
    ...options,
    headers,
    credentials: 'include',
  };

  const response = await fetch(url, config);

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new Error(errorData.detail || `HTTP ${response.status}`);
  }

  return await response.json();
}

export const aiApi = {
  /**
   * Generate market insights using LLM
   */
  generateInsights: async (request: InsightRequest = {}): Promise<MarketInsight> => {
    return fetchAiApi('/api/v1/ai/insights', {
      method: 'POST',
      body: JSON.stringify(request),
    });
  },

  /**
   * Get AI-powered stock recommendations
   */
  getRecommendations: async (request: AIRecommendRequest = {}): Promise<StockRecommendationResponse> => {
    return fetchAiApi('/api/v1/ai/recommend', {
      method: 'POST',
      body: JSON.stringify(request),
    });
  },

  /**
   * Get trading opportunities
   */
  getOpportunities: async (params?: {
    min_score?: number;
    limit?: number;
  }): Promise<any[]> => {
    const query = new URLSearchParams();
    if (params?.min_score !== undefined) query.append('min_score', String(params.min_score));
    if (params?.limit) query.append('limit', String(params.limit));

    return fetchAiApi(`/api/v1/ai/opportunities?${query}`);
  },

  /**
   * Get daily crawler pipeline recommendations (Top 30 from DB)
   */
  getCrawlerRecommendations: async (limit?: number): Promise<CrawlerRecommendation[]> => {
    const query = new URLSearchParams();
    if (limit) query.append('limit', String(limit));
    return fetchAiApi(`/api/v1/ai/crawler-recommendations?${query}`);
  },

  /**
   * Get sentiment analysis history for trend charting
   */
  getSentimentHistory: async (params?: {
    hours?: number;
    limit?: number;
  }): Promise<{
    count: number;
    lookback_hours: number;
    data: Array<{
      timestamp: string;
      sentiment: string;
      score: number;
      source: string;
      details: Record<string, unknown>;
    }>;
  }> => {
    const query = new URLSearchParams();
    if (params?.hours) query.append('hours', String(params.hours));
    if (params?.limit) query.append('limit', String(params.limit));
    const qs = query.toString();
    return fetchAiApi(`/api/v1/ai/sentiment/history${qs ? `?${qs}` : ''}`);
  },

  /**
   * Get AI explanation for a specific trade decision
   */
  explainTrade: async (orderId: string): Promise<{
    explanation: string;
    confidence: number;
    indicators: { name: string; value: number; interpretation: string }[];
    news_sentiment?: { score: number; headlines: string[] };
    chart_snapshot?: string;
  }> => {
    return fetchAiApi(`/api/v1/ai/trades/${orderId}/explain`);
  },

  /**
   * Get daily market briefing from AI
   */
  getBriefing: async (targetDate?: string): Promise<DailyBriefingResponse> => {
    const query = new URLSearchParams();
    if (targetDate) query.append('target_date', targetDate);
    const qs = query.toString();
    return fetchAiApi(`/api/v1/ai/briefing${qs ? `?${qs}` : ''}`);
  },

  /**
   * AI-powered analysis for a specific stock symbol
   */
  analyzeStock: async (symbol: string): Promise<{
    symbol: string;
    sentiment: string;
    sentiment_score: number;
    market_summary: string;
    opportunities: Array<{ symbol?: string; reason?: string }>;
    risk_factors: string[];
    short_term_strategy: string;
  }> => {
    return fetchAiApi(`/api/v1/ai/analyze/${encodeURIComponent(symbol)}`);
  },

  /**
   * Analyze sentiment of news articles for specified symbols
   */
  getNewsSentiment: async (params?: {
    symbols?: string[];
    hours?: number;
    limit?: number;
  }): Promise<{
    overall_sentiment: string;
    overall_score: number;
    article_count: number;
    detailed_sentiments: Array<{
      title: string;
      sentiment: string;
      score: number;
      source: string;
      published_at: string;
    }>;
  }> => {
    return fetchAiApi('/api/v1/ai/news/sentiment', {
      method: 'POST',
      body: JSON.stringify(params ?? {}),
    });
  },

  /**
   * Get latest financial news articles via AI service
   */
  getLatestNews: async (params?: {
    symbols?: string[];
    limit?: number;
    hours?: number;
  }): Promise<{
    articles: Array<{
      id: string;
      title: string;
      summary: string;
      source: string;
      published_at: string;
      symbols: string[];
      sentiment: string;
      sentiment_score: number;
    }>;
    total: number;
  }> => {
    const query = new URLSearchParams();
    if (params?.limit) query.append('limit', String(params.limit));
    if (params?.hours) query.append('hours', String(params.hours));
    if (params?.symbols?.length) query.append('symbols', params.symbols.join(','));
    const qs = query.toString();
    return fetchAiApi(`/api/v1/ai/news/latest${qs ? `?${qs}` : ''}`);
  },

  /**
   * Get trending topics in financial news
   */
  getTrendingTopics: async (params?: {
    hours?: number;
    limit?: number;
  }): Promise<{
    trending_symbols: string[];
    articles: Array<{
      id: string;
      title: string;
      summary: string;
      source: string;
      published_at: string;
      symbols: string[];
      sentiment: string;
      sentiment_score: number;
    }>;
    total: number;
  }> => {
    const query = new URLSearchParams();
    if (params?.hours) query.append('hours', String(params.hours));
    if (params?.limit) query.append('limit', String(params.limit));
    const qs = query.toString();
    return fetchAiApi(`/api/v1/ai/news/trending${qs ? `?${qs}` : ''}`);
  },

  /**
   * Extract stock entities (company names) from text using NER
   */
  extractEntities: async (text: string): Promise<{
    entities: Array<{
      text: string;
      label: string;
      symbol?: string;
      confidence: number;
    }>;
  }> => {
    return fetchAiApi('/api/v1/ai/extract-entities', {
      method: 'POST',
      body: JSON.stringify({ text }),
    });
  },

  /**
   * Check AI service health status
   */
  getHealth: async (): Promise<{
    status: string;
    provider: string;
    model: string;
    timestamp: string;
  }> => {
    return fetchAiApi('/api/v1/ai/health');
  },
};
