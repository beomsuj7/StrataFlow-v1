// Global type definitions for the Trading Platform

// Export all API types (Backend schema mappings)
export * from './api-types';

// Legacy/UI-specific types below (keep for backward compatibility)
// TODO: Gradually migrate components to use api-types.ts instead

export interface User {
  id: string
  name: string
  email: string
  avatar?: string
  role: 'admin' | 'trader' | 'viewer'
  preferences: UserPreferences
}

export interface UserPreferences {
  theme: 'light' | 'dark' | 'system'
  defaultSymbol: string
  notifications: boolean
  soundEnabled: boolean
}

// Trading Types
export interface Symbol {
  symbol: string
  name: string
  market: 'KR' | 'US' | 'CRYPTO'
  exchange: string
  type: 'STOCK' | 'FUTURES' | 'OPTIONS' | 'CRYPTO'
}

export interface StockPrice {
  symbol: string
  time: string
  open: number
  high: number
  low: number
  close: number
  volume: number
  change: number
  changePercent: number
}

export interface Position {
  id: string
  symbol: string
  side: 'LONG' | 'SHORT'
  quantity: number
  entryPrice: number
  currentPrice: number
  unrealizedPnL: number
  unrealizedPnLPercent: number
  stopLoss?: number
  takeProfit?: number
  openedAt: string
}

export interface Order {
  id: string
  symbol: string
  side: 'BUY' | 'SELL'
  type: 'MARKET' | 'LIMIT' | 'STOP_LOSS' | 'TAKE_PROFIT'
  quantity: number
  price?: number
  stopPrice?: number
  status: 'PENDING' | 'FILLED' | 'CANCELLED' | 'REJECTED'
  filledQuantity: number
  averagePrice?: number
  createdAt: string
  updatedAt: string
}

export interface Portfolio {
  totalValue: number
  cash: number
  positions: Position[]
  todayPnL: number
  todayPnLPercent: number
  totalPnL: number
  totalPnLPercent: number
}

// Bot & Strategy Types
export interface Strategy {
  id: string
  name: string
  description: string
  status: 'ACTIVE' | 'PAUSED' | 'STOPPED'
  symbols: string[]
  parameters: Record<string, string | number | boolean>
  performance: StrategyPerformance
  createdAt: string
  updatedAt: string
}

export interface StrategyPerformance {
  totalTrades: number
  winRate: number
  profitFactor: number
  sharpeRatio: number
  maxDrawdown: number
  totalReturn: number
  averageWin: number
  averageLoss: number
}

export interface BacktestResult {
  strategyId: string
  startDate: string
  endDate: string
  initialCapital: number
  finalCapital: number
  totalReturn: number
  trades: BacktestTrade[]
  equityCurve: EquityPoint[]
  metrics: StrategyPerformance
}

export interface BacktestTrade {
  symbol: string
  side: 'BUY' | 'SELL'
  entryTime: string
  exitTime: string
  entryPrice: number
  exitPrice: number
  quantity: number
  pnl: number
  pnlPercent: number
}

export interface EquityPoint {
  time: string
  equity: number
}

// Real-time Data Types
export interface RealtimePrice {
  symbol: string
  price: number
  change: number
  changePercent: number
  volume: number
  timestamp: string
}

export interface OrderBookLevel {
  price: number
  volume: number
  orders: number
}

export interface OrderBook {
  symbol: string
  bids: OrderBookLevel[]
  asks: OrderBookLevel[]
  timestamp: string
}

// API Response Types
export interface ApiResponse<T> {
  success: boolean
  data: T
  error?: ApiError
  timestamp: string
}

export interface ApiError {
  code: string
  message: string
  details?: Record<string, any>
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

// Chart Types
export interface CandlestickData {
  time: number
  open: number
  high: number
  low: number
  close: number
  volume?: number
}

export interface Indicator {
  name: string
  type: 'overlay' | 'oscillator'
  visible: boolean
  settings: Record<string, string | number | boolean>
}

export interface ChartDrawing {
  id: string
  type: 'line' | 'ray' | 'trendline' | 'horizontal' | 'vertical' | 'fibonacci' | 'rectangle'
  points: { x: number; y: number }[]
  color?: string
  lineWidth?: number
}

export interface ChartState {
  symbol: string
  interval: '1m' | '5m' | '15m' | '1h' | '4h' | '1d'
  indicators: Indicator[]
  drawings: ChartDrawing[]
}

// WebSocket Message Types
export type WsMessageType = 
  | 'subscribe'
  | 'unsubscribe'
  | 'price_update'
  | 'order_update'
  | 'position_update'
  | 'trade_execution'
  | 'bot_log'

export interface WsMessage<T = any> {
  type: WsMessageType
  payload: T
  timestamp: string
}

// UI State Types
export interface UIState {
  sidebarCollapsed: boolean
  theme: 'light' | 'dark' | 'system'
  notifications: Notification[]
}

export interface Notification {
  id: string
  type: 'info' | 'success' | 'warning' | 'error'
  title: string
  message: string
  timestamp: string
  read: boolean
}

// Navigation Types
export interface NavItem {
  title: string
  href: string
  icon?: string
  badge?: string | number
  children?: NavItem[]
}
