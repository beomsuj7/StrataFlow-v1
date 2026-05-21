/**
 * Trading Bot Service API Client
 *
 * Routes all bot requests through the Backend API gateway (/api/v1/bot/*)
 * which proxies to the TradingBot service.
 *
 * This avoids CORS issues and ensures authentication is handled consistently.
 */

import { API_BASE_URL } from './config';
import { tokenStorage } from './auth';

// =====================================
// Bot API Error
// =====================================

class BotApiError extends Error {
  constructor(
    message: string,
    public status?: number,
    public code?: string
  ) {
    super(message);
    this.name = 'BotApiError';
  }
}

// =====================================
// HTTP Client -- routes through Backend API proxy
// =====================================

async function fetchBotApi<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE_URL}/api/v1/bot${endpoint}`;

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

  try {
    const response = await fetch(url, config);

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new BotApiError(
        errorData.detail || errorData.message || `HTTP ${response.status}`,
        response.status,
        errorData.code
      );
    }

    return await response.json();
  } catch (error) {
    if (error instanceof BotApiError) throw error;
    throw new BotApiError(
      error instanceof Error ? error.message : 'Network error',
      undefined,
      'NETWORK_ERROR'
    );
  }
}

// =====================================
// Bot Status Types
// =====================================

export interface BotHealthResponse {
  status: 'idle' | 'initializing' | 'running' | 'stopping' | 'stopped';
  service: string;
  start_time: string;
  strategy?: string;
  symbols?: string[];
  mode?: 'local' | 'paper' | 'live';
  pending_orders: number;
  active_positions: number;
  timestamp: string;
}

export interface BotInfoResponse {
  service: string;
  status: string;
  timestamp: string;
}

// =====================================
// Bot API Functions
// =====================================

export const botApi = {
  /**
   * Get trading bot health and status
   * Proxied through backend /api/v1/bot/status
   */
  getHealth: async (): Promise<BotHealthResponse> => {
    return fetchBotApi('/status');
  },

  /**
   * Get basic bot information
   * Proxied through backend /api/v1/bot/status
   */
  getInfo: async (): Promise<BotInfoResponse> => {
    return fetchBotApi('/status');
  },

  /**
   * Start the trading bot
   * POST /control/start
   */
  start: async (params?: {
    strategy?: string;
    symbols?: string[];
    dry_run?: boolean;
  }): Promise<{ success: boolean; message: string; status: string }> => {
    return fetchBotApi('/start', {
      method: 'POST',
      body: JSON.stringify({
        strategy: params?.strategy || 'momentum',
        symbols: params?.symbols || [],
        dry_run: params?.dry_run ?? true,
      }),
    });
  },

  /**
   * Stop the trading bot
   * POST /control/stop
   */
  stop: async (): Promise<{ success: boolean; message: string; status: string }> => {
    return fetchBotApi('/stop', { method: 'POST' });
  },

  /**
   * Get detailed bot status
   * GET /control/status
   */
  getStatus: async (): Promise<{
    status: string;
    strategy: string;
    symbols: string[];
    mode: 'local' | 'paper' | 'live';
    pending_orders: number;
    active_positions: number;
    start_time: string;
    uptime_seconds: number;
    cycles: number;
    balance: number;
    equity: number;
    timestamp: string;
  }> => {
    return fetchBotApi('/control/status');
  },

  /**
   * Get bot trading journal (executed trades log)
   * GET /journal
   */
  getJournal: async (params?: {
    limit?: number;
    offset?: number;
  }): Promise<{
    entries: Array<{
      id: number;
      timestamp: string;
      action: string;
      symbol: string;
      quantity: number;
      price: number;
      reason: string;
      result: string;
    }>;
    total: number;
    limit: number;
    offset: number;
  }> => {
    const query = new URLSearchParams();
    if (params?.limit) query.append('limit', String(params.limit));
    if (params?.offset) query.append('offset', String(params.offset));
    const qs = query.toString();
    return fetchBotApi(`/journal${qs ? `?${qs}` : ''}`);
  },

  /**
   * Get bot's current positions
   * GET /positions
   */
  getPositions: async (): Promise<{
    positions: Array<{
      symbol: string;
      quantity: number;
      average_price: number;
      current_price: number;
      unrealized_pnl: number;
      unrealized_pnl_pct: number;
      entry_time: string;
    }>;
    total_positions: number;
    total_value: number;
    total_pnl: number;
  }> => {
    return fetchBotApi('/positions');
  },

  /**
   * Get risk guardrail status (kill switch, MDD, fat finger, slippage)
   * GET /risk/status
   */
  getRiskStatus: async (): Promise<RiskGuardrailStatus> => {
    return fetchBotApi('/risk/status');
  },

  /**
   * Calculate position size using Kelly Criterion
   * POST /position-sizing/calculate
   */
  calculatePositionSize: async (params: PositionSizingRequest): Promise<PositionSizingResult> => {
    return fetchBotApi('/position-sizing/calculate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
  },

  /**
   * List available algorithmic execution algorithms
   * GET /execution/algorithms
   */
  getAlgorithms: async (): Promise<AlgorithmListResponse> => {
    return fetchBotApi('/execution/algorithms');
  },

  /**
   * Simulate algorithmic execution -- generate slice orders
   * POST /execution/simulate
   */
  simulateExecution: async (params: ExecutionSimulateRequest): Promise<ExecutionSimulateResult> => {
    return fetchBotApi('/execution/simulate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
  },

  /**
   * Get sentiment cache -- symbols with positive probability from crawler pipeline
   * GET /sentiment
   */
  getSentiment: async (): Promise<BotSentimentResponse> => {
    return fetchBotApi('/sentiment');
  },
};

// =====================================
// Position Sizing Types
// =====================================

export interface PositionSizingRequest {
  win_rate: number;
  risk_reward_ratio: number;
  account_balance: number;
  kelly_mode: 'full' | 'half' | 'quarter';
}

export interface PositionSizingComparison {
  recommended_size_pct: number;
  actual_size_pct: number;
  capital_to_risk: number;
}

export interface PositionSizingResult {
  kelly_fraction: number;
  recommended_size_pct: number;
  actual_size_pct: number;
  capital_to_risk: number;
  win_rate: number;
  risk_reward_ratio: number;
  confidence_level: 'high' | 'medium' | 'low';
  kelly_mode: string;
  edge: number;
  comparison: {
    full: PositionSizingComparison;
    half: PositionSizingComparison;
    quarter: PositionSizingComparison;
  };
}

// =====================================
// Algorithmic Execution Types
// =====================================

export interface AlgorithmInfo {
  id: string;
  name: string;
  description: string;
  params: string[];
}

export interface AlgorithmListResponse {
  algorithms: AlgorithmInfo[];
}

export interface ExecutionSimulateRequest {
  algorithm: 'twap' | 'vwap' | 'iceberg' | 'smart';
  symbol: string;
  side: 'BUY' | 'SELL';
  total_quantity: number;
  current_price: number;
  duration_minutes?: number;
  interval_minutes?: number;
  visible_quantity?: number;
  avg_daily_volume?: number;
  urgency?: 'LOW' | 'NORMAL' | 'HIGH';
  randomize?: boolean;
  randomize_visible?: boolean;
}

export interface ExecutionSlice {
  slice_number: number;
  total_slices: number;
  quantity: number;
  price: number | null;
  order_type: string;
  execution_time: string;
}

export interface ExecutionSimulateResult {
  algorithm: string;
  symbol: string;
  side: string;
  total_quantity: number;
  current_price: number;
  num_slices: number;
  total_estimated_value: number;
  slices: ExecutionSlice[];
}

// =====================================
// Risk Guardrail Types
// =====================================

export interface KillSwitchStatus {
  enabled: boolean;
  status: string;
  trading_allowed: boolean;
  daily_loss_limit: number;
  daily_loss_limit_percentage: number;
  daily_total_pnl: number;
  remaining_loss_budget: number;
  events_count: number;
}

export interface MddProtectionStatus {
  enabled: boolean;
  status: string;
  trading_allowed: boolean;
  mdd_threshold_percentage: number;
  warning_threshold_percentage: number;
  current_drawdown: number;
  max_drawdown: number;
  peak_balance: number;
  current_balance: number;
  recovery_percentage: number;
}

export interface FatFingerStatus {
  enabled: boolean;
  max_order_value: number;
  max_order_quantity: number;
  max_order_percentage: number;
  max_orders_per_minute: number;
  total_validations: number;
  rejected_orders: number;
  warning_orders: number;
  approval_rate: number;
}

export interface SlippageControlStatus {
  enabled: boolean;
  max_slippage_pct: number;
  action: string;
  total_orders: number;
  slippage_events_count: number;
  average_slippage_pct: number;
}

export interface RiskGuardrailStatus {
  kill_switch: KillSwitchStatus;
  mdd_protection: MddProtectionStatus;
  fat_finger: FatFingerStatus;
  slippage_control: SlippageControlStatus;
}

export interface BotSentimentResponse {
  symbols: Array<{ symbol: string; positive_prob: number }>;
  count: number;
  updated_at: string | null;
}

export { BotApiError };
