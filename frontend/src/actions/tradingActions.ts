'use server'

import { cookies, headers } from 'next/headers'
import { revalidatePath } from 'next/cache'

// ============================================
// Types
// ============================================

export interface Portfolio {
  totalValue: number
  totalPnL: number
  totalPnLPercent: number
  positions: Position[]
  updatedAt: number
}

export interface Position {
  stockCode: string
  stockName: string
  quantity: number
  avgPrice: number
  currentPrice: number
  unrealizedPnL: number
  unrealizedPnLPercent: number
}

export interface Trade {
  id: string
  stockCode: string
  stockName: string
  side: 'buy' | 'sell'
  quantity: number
  price: number
  executedAt: number
  fee: number
  totalAmount: number
}

export interface MarketData {
  stockCode: string
  stockName: string
  currentPrice: number
  change: number
  changePercent: number
  volume: number
  marketCap: number
  updatedAt: number
}

export interface ServerActionResult<T> {
  success: boolean
  data?: T
  error?: string
  errorCode?: string
}

// ============================================
// Utility: Authentication
// ============================================

async function getAuthToken(): Promise<string | null> {
  const cookieStore = await cookies()
  return cookieStore.get('auth_token')?.value || null
}

async function validateAuth(): Promise<boolean> {
  const token = await getAuthToken()
  return !!token
}

// ============================================
// Utility: API Fetch with Auth
// ============================================

async function fetchWithAuth<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<ServerActionResult<T>> {
  try {
    const token = await getAuthToken()

    if (!token) {
      return {
        success: false,
        error: 'Authentication required',
        errorCode: 'AUTH_REQUIRED',
      }
    }

    const baseUrl = process.env.INTERNAL_API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:28001'
    const url = `${baseUrl}${endpoint}`

    const response = await fetch(url, {
      ...options,
      headers: {
        ...options.headers,
        Authorization: `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
    })

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      return {
        success: false,
        error: errorData.message || `HTTP error ${response.status}`,
        errorCode: errorData.code || 'API_ERROR',
      }
    }

    const data = await response.json()

    return {
      success: true,
      data,
    }
  } catch (error) {
    return {
      success: false,
      error: error instanceof Error ? error.message : 'Unknown error',
      errorCode: 'NETWORK_ERROR',
    }
  }
}

// ============================================
// Server Action: getPortfolio
// ============================================

export async function getPortfolio(): Promise<ServerActionResult<Portfolio>> {
  if (!(await validateAuth())) {
    return {
      success: false,
      error: 'Authentication required',
      errorCode: 'AUTH_REQUIRED',
    }
  }

  return fetchWithAuth<Portfolio>('/api/v1/portfolio')
}

// ============================================
// Server Action: getTradeHistory
// ============================================

export async function getTradeHistory(params?: {
  startDate?: string
  endDate?: string
  stockCode?: string
  limit?: number
}): Promise<ServerActionResult<Trade[]>> {
  if (!(await validateAuth())) {
    return {
      success: false,
      error: 'Authentication required',
      errorCode: 'AUTH_REQUIRED',
    }
  }

  const queryParams = new URLSearchParams()
  if (params?.startDate) queryParams.set('start_date', params.startDate)
  if (params?.endDate) queryParams.set('end_date', params.endDate)
  if (params?.stockCode) queryParams.set('stock_code', params.stockCode)
  if (params?.limit) queryParams.set('limit', params.limit.toString())

  const endpoint = `/api/v1/trading/orders${queryParams.toString() ? `?${queryParams}` : ''}`

  return fetchWithAuth<Trade[]>(endpoint)
}

// ============================================
// Server Action: getMarketData
// ============================================

export async function getMarketData(
  stockCodes: string[]
): Promise<ServerActionResult<MarketData[]>> {
  if (!(await validateAuth())) {
    return {
      success: false,
      error: 'Authentication required',
      errorCode: 'AUTH_REQUIRED',
    }
  }

  const queryParams = new URLSearchParams()
  stockCodes.forEach((code) => queryParams.append('symbols', code))

  const endpoint = `/api/v1/market-data/quotes?${queryParams}`

  return fetchWithAuth<MarketData[]>(endpoint)
}

// ============================================
// Server Action: getUserSettings
// ============================================

export interface UserSettings {
  theme: 'light' | 'dark'
  language: 'ko' | 'en'
  notifications: {
    email: boolean
    push: boolean
    trading: boolean
  }
  trading: {
    oneClickEnabled: boolean
    confirmationDelay: number
    defaultQuantity: number
  }
  layout: {
    widgetPositions: Record<string, { x: number; y: number }>
  }
}

export async function getUserSettings(): Promise<ServerActionResult<UserSettings>> {
  if (!(await validateAuth())) {
    return {
      success: false,
      error: 'Authentication required',
      errorCode: 'AUTH_REQUIRED',
    }
  }

  return fetchWithAuth<UserSettings>('/api/v1/users/preferences')
}

// ============================================
// Server Action: updateUserSettings
// ============================================

export async function updateUserSettings(
  settings: Partial<UserSettings>
): Promise<ServerActionResult<UserSettings>> {
  if (!(await validateAuth())) {
    return {
      success: false,
      error: 'Authentication required',
      errorCode: 'AUTH_REQUIRED',
    }
  }

  const result = await fetchWithAuth<UserSettings>('/api/v1/users/preferences', {
    method: 'PUT',
    body: JSON.stringify(settings),
  })

  if (result.success) {
    revalidatePath('/settings')
  }

  return result
}

// ============================================
// Server Action: getAccountBalance
// ============================================

export interface AccountBalance {
  cashBalance: number
  investedAmount: number
  totalAssets: number
  availableCash: number
  marginUsed: number
  marginAvailable: number
  updatedAt: number
}

export async function getAccountBalance(): Promise<ServerActionResult<AccountBalance>> {
  if (!(await validateAuth())) {
    return {
      success: false,
      error: 'Authentication required',
      errorCode: 'AUTH_REQUIRED',
    }
  }

  return fetchWithAuth<AccountBalance>('/api/v1/account/default/balance')
}

// ============================================
// Server Action: getWatchlist
// ============================================

export interface WatchlistItem {
  stockCode: string
  stockName: string
  currentPrice: number
  change: number
  changePercent: number
  addedAt: number
}

export async function getWatchlist(): Promise<ServerActionResult<WatchlistItem[]>> {
  if (!(await validateAuth())) {
    return {
      success: false,
      error: 'Authentication required',
      errorCode: 'AUTH_REQUIRED',
    }
  }

  return fetchWithAuth<WatchlistItem[]>('/api/v1/watchlist')
}

// ============================================
// Server Action: addToWatchlist
// ============================================

export async function addToWatchlist(
  stockCode: string
): Promise<ServerActionResult<WatchlistItem>> {
  if (!(await validateAuth())) {
    return {
      success: false,
      error: 'Authentication required',
      errorCode: 'AUTH_REQUIRED',
    }
  }

  const result = await fetchWithAuth<WatchlistItem>('/api/v1/watchlist', {
    method: 'POST',
    body: JSON.stringify({ stockCode }),
  })

  if (result.success) {
    revalidatePath('/watchlist')
  }

  return result
}

// ============================================
// Server Action: removeFromWatchlist
// ============================================

export async function removeFromWatchlist(
  stockCode: string
): Promise<ServerActionResult<void>> {
  if (!(await validateAuth())) {
    return {
      success: false,
      error: 'Authentication required',
      errorCode: 'AUTH_REQUIRED',
    }
  }

  const result = await fetchWithAuth<void>(`/api/v1/watchlist/${stockCode}`, {
    method: 'DELETE',
  })

  if (result.success) {
    revalidatePath('/watchlist')
  }

  return result
}

// ============================================
// Server Action: getOrderBook
// ============================================

export interface OrderBookLevel {
  price: number
  quantity: number
  orders: number
}

export interface OrderBook {
  stockCode: string
  bids: OrderBookLevel[]
  asks: OrderBookLevel[]
  spread: number
  spreadPercent: number
  updatedAt: number
}

export async function getOrderBook(
  stockCode: string
): Promise<ServerActionResult<OrderBook>> {
  if (!(await validateAuth())) {
    return {
      success: false,
      error: 'Authentication required',
      errorCode: 'AUTH_REQUIRED',
    }
  }

  return fetchWithAuth<OrderBook>(`/api/v1/market/orderbook/${stockCode}`)
}

// ============================================
// Server Action: getBacktestResults
// ============================================

export interface BacktestResult {
  id: string
  strategyName: string
  startDate: string
  endDate: string
  initialCapital: number
  finalCapital: number
  totalReturn: number
  totalReturnPercent: number
  maxDrawdown: number
  sharpeRatio: number
  winRate: number
  trades: number
  createdAt: number
}

export async function getBacktestResults(params?: {
  limit?: number
  strategyName?: string
}): Promise<ServerActionResult<BacktestResult[]>> {
  if (!(await validateAuth())) {
    return {
      success: false,
      error: 'Authentication required',
      errorCode: 'AUTH_REQUIRED',
    }
  }

  const queryParams = new URLSearchParams()
  if (params?.limit) queryParams.set('limit', params.limit.toString())
  if (params?.strategyName) queryParams.set('strategy', params.strategyName)

  const endpoint = `/api/v1/strategies/backtest/results${queryParams.toString() ? `?${queryParams}` : ''}`

  return fetchWithAuth<BacktestResult[]>(endpoint)
}

// ============================================
// Server Action: validateStockCode
// ============================================

export async function validateStockCode(
  stockCode: string
): Promise<ServerActionResult<{ valid: boolean; stockName?: string }>> {
  if (!(await validateAuth())) {
    return {
      success: false,
      error: 'Authentication required',
      errorCode: 'AUTH_REQUIRED',
    }
  }

  return fetchWithAuth<{ valid: boolean; stockName?: string }>(
    `/api/v1/stocks/${stockCode}/summary`
  )
}

// ============================================
// Server Action: getServerTime
// ============================================

export async function getServerTime(): Promise<ServerActionResult<{ timestamp: number }>> {
  return fetchWithAuth<{ timestamp: number }>('/api/v1/system/health')
}
