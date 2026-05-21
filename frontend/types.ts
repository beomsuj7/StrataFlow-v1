// Type definitions for the trading platform

// Journal Entry Types
export interface JournalEntry {
  id: string;
  createdAt: string;
  content: string;
  analysis?: JournalAnalysis;
}

export interface JournalAnalysis {
  sentiment: string;
  sentimentScore: number;
  color: string;
  emoji: string;
  keywords: string[];
  advice: string;
  mood?: string;
  tags?: string[];
}

// Trading Types
export interface Position {
  id: number;
  symbol: string;
  quantity: number;
  entry_price: number;
  current_price: number;
  pnl: number;
  pnl_percentage: number;
  side: 'long' | 'short';
  status: 'open' | 'closed';
  opened_at: string;
  closed_at?: string;
}

export interface Order {
  id: number;
  symbol: string;
  side: 'buy' | 'sell';
  order_type: 'market' | 'limit' | 'stop';
  quantity: number;
  price?: number;
  status: 'pending' | 'filled' | 'cancelled';
  created_at: string;
  filled_at?: string;
}

export interface Trade {
  id: number;
  symbol: string;
  side: 'buy' | 'sell';
  quantity: number;
  price: number;
  executed_at: string;
  pnl?: number;
}

export interface Account {
  id: number;
  name: string;
  balance: number;
  equity: number;
  margin_used: number;
  margin_available: number;
  pnl: number;
  pnl_percentage: number;
}

export interface Strategy {
  id: number;
  name: string;
  description: string;
  status: 'active' | 'inactive';
  parameters: Record<string, any>;
  performance: StrategyPerformance;
}

export interface StrategyPerformance {
  total_trades: number;
  win_rate: number;
  profit_factor: number;
  total_pnl: number;
  sharpe_ratio: number;
}

// Market Data Types
export interface Candle {
  timestamp: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface MarketData {
  symbol: string;
  price: number;
  change: number;
  change_percentage: number;
  volume: number;
  timestamp: string;
}

// Backtest Types
export interface BacktestConfig {
  strategy_id: number;
  symbol: string;
  start_date: string;
  end_date: string;
  initial_capital: number;
  commission: number;
  parameters?: Record<string, any>;
}

export interface BacktestResult {
  id: number;
  strategy_id: number;
  config: BacktestConfig;
  performance: BacktestPerformance;
  trades: Trade[];
  equity_curve: EquityPoint[];
  created_at: string;
}

export interface BacktestPerformance {
  total_return: number;
  total_return_percentage: number;
  sharpe_ratio: number;
  max_drawdown: number;
  win_rate: number;
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  profit_factor: number;
  average_win: number;
  average_loss: number;
}

export interface EquityPoint {
  timestamp: string;
  equity: number;
}

// API Response Types
export interface ApiResponse<T> {
  success: boolean;
  data?: T;
  error?: string;
  message?: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

// UI Types
export interface ChartDataPoint {
  timestamp: string;
  value: number;
  label?: string;
}

export interface TableColumn<T> {
  key: keyof T;
  label: string;
  sortable?: boolean;
  render?: (value: any, row: T) => React.ReactNode;
}

export interface FilterOption {
  label: string;
  value: string | number;
}

// System Types
export interface SystemStatus {
  status: 'online' | 'offline' | 'maintenance';
  uptime: number;
  version: string;
  database_connected: boolean;
  api_healthy: boolean;
}

export interface UserSettings {
  theme: 'light' | 'dark' | 'auto';
  notifications_enabled: boolean;
  timezone: string;
  language: string;
}
