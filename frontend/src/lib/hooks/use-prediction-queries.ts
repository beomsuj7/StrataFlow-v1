/**
 * Prediction Hooks (AI Ensemble Scoring, Forecasting, Anomaly Detection)
 *
 * React Query hooks for the /api/v1/prediction/* endpoints.
 * Uses predictionApi from @/lib/api/prediction.
 */
import { useQuery, useMutation } from '@tanstack/react-query';
import { predictionApi } from '@/lib/api/prediction';
import type {
  EnsembleScoreResponse,
  ForecastResponse,
  AnomalyAlertResponse,
  BatchScoreRequest,
} from '@/lib/api/prediction';
import { queryKeys, type QueryOpts } from './query-keys';

/**
 * Get ensemble AI score for a single stock.
 *
 * Combines ML prediction, time-series, anomaly detection,
 * technical indicators, supply/demand, and sentiment into 0-100 score.
 */
export function usePredictionScore(
  symbol: string,
  options?: QueryOpts<EnsembleScoreResponse>,
) {
  return useQuery({
    queryKey: queryKeys.predictionScore(symbol),
    queryFn: () => predictionApi.getEnsembleScore(symbol),
    enabled: !!symbol,
    staleTime: 5 * 60_000, // 5 minutes
    ...options,
  });
}

/**
 * Get batch ensemble AI scores for multiple stocks.
 */
export function usePredictionBatchScores(
  symbols: string[],
  topN: number = 30,
  options?: QueryOpts<EnsembleScoreResponse[]>,
) {
  return useQuery({
    queryKey: queryKeys.predictionBatchScores(symbols),
    queryFn: () => predictionApi.getBatchScores({ symbols, top_n: topN }),
    enabled: symbols.length > 0,
    staleTime: 5 * 60_000,
    ...options,
  });
}

/**
 * Mutation for on-demand batch scoring.
 */
export function usePredictionBatchScoresMutation() {
  return useMutation({
    mutationFn: (request: BatchScoreRequest) => predictionApi.getBatchScores(request),
  });
}

/**
 * Get time-series price forecast (Prophet/ARIMA).
 */
export function usePredictionForecast(
  symbol: string,
  days: number = 5,
  options?: QueryOpts<ForecastResponse>,
) {
  return useQuery({
    queryKey: queryKeys.predictionForecast(symbol, days),
    queryFn: () => predictionApi.getForecast(symbol, days),
    enabled: !!symbol,
    staleTime: 10 * 60_000, // 10 minutes (forecasting is expensive)
    ...options,
  });
}

/**
 * Get anomaly alerts for a stock (news spikes, sentiment shifts, keyword events).
 */
export function usePredictionAnomalies(
  symbol: string,
  options?: QueryOpts<AnomalyAlertResponse[]>,
) {
  return useQuery({
    queryKey: queryKeys.predictionAnomalies(symbol),
    queryFn: () => predictionApi.getAnomalyAlerts(symbol),
    enabled: !!symbol,
    staleTime: 5 * 60_000,
    ...options,
  });
}
