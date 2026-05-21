/**
 * Prediction API Client - AI-powered stock prediction & ensemble scoring
 *
 * Provides access to ML ensemble scoring, time-series forecasting,
 * and anomaly detection via Backend API (/api/v1/prediction/*)
 */

import { tokenStorage } from './auth';
import { API_BASE_URL } from './config';

// =====================================
// Types
// =====================================

export interface SignalComponent {
  name: string;
  normalized_score: number;
  weight: number;
  weighted_score: number;
  confidence: number;
  description: string;
}

export interface EnsembleScoreResponse {
  symbol: string;
  total_score: number;
  action: 'strong_buy' | 'buy' | 'hold' | 'sell' | 'strong_sell';
  confidence: number;
  ml_score: number;
  timeseries_score: number;
  anomaly_score: number;
  technical_score: number;
  supply_demand_score: number;
  sentiment_score: number;
  risk_flags: string[];
  components: SignalComponent[];
  scored_at: string;
}

export interface ForecastPoint {
  date: string;
  predicted_price: number;
  lower_bound: number;
  upper_bound: number;
}

export interface HistoricalFitPoint {
  date: string;
  actual_price: number;
  fitted_price: number;
}

export interface ForecastResponse {
  symbol: string;
  model_type: string;
  trend_direction: 'strong_up' | 'up' | 'sideways' | 'down' | 'strong_down';
  predicted_return_pct: number;
  confidence_score: number;
  mape: number | null;
  forecast_points: ForecastPoint[];
  historical_fit: HistoricalFitPoint[];
}

export interface AnomalyAlertResponse {
  symbol: string;
  anomaly_type: string;
  event_sentiment: 'bullish' | 'bearish' | 'neutral';
  severity: number;
  description: string;
  score: number;
  detected_at: string;
  metadata: Record<string, number>;
}

export interface BatchScoreRequest {
  symbols: string[];
  top_n?: number;
}

// =====================================
// API Functions
// =====================================

async function fetchPredictionApi<T>(
  endpoint: string,
  options: RequestInit = {},
): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`;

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

export const predictionApi = {
  /**
   * Get ensemble AI score for a single stock
   */
  getEnsembleScore: async (symbol: string): Promise<EnsembleScoreResponse> => {
    return fetchPredictionApi(`/api/v1/prediction/score/${encodeURIComponent(symbol)}`);
  },

  /**
   * Get batch ensemble AI scores for multiple stocks
   */
  getBatchScores: async (request: BatchScoreRequest): Promise<EnsembleScoreResponse[]> => {
    return fetchPredictionApi('/api/v1/prediction/score/batch', {
      method: 'POST',
      body: JSON.stringify(request),
    });
  },

  /**
   * Get time-series price forecast for a stock
   */
  getForecast: async (symbol: string, days: number = 5): Promise<ForecastResponse> => {
    const query = new URLSearchParams();
    if (days !== 5) query.append('days', String(days));
    const qs = query.toString();
    return fetchPredictionApi(
      `/api/v1/prediction/forecast/${encodeURIComponent(symbol)}${qs ? `?${qs}` : ''}`,
    );
  },

  /**
   * Get anomaly alerts for a stock (news volume spikes, sentiment shifts, etc.)
   */
  getAnomalyAlerts: async (symbol: string): Promise<AnomalyAlertResponse[]> => {
    return fetchPredictionApi(`/api/v1/prediction/anomalies/${encodeURIComponent(symbol)}`);
  },
};
