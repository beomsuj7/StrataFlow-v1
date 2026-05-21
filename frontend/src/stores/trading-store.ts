import { create } from 'zustand'
import { devtools, persist } from 'zustand/middleware'
import { immer } from 'zustand/middleware/immer'
import type { Position, Order, Portfolio } from '@/types'

interface TradingState {
  // Trading Mode: 'local' (로컬 시뮬레이션), 'paper' (KIS 모의투자), 'live' (KIS 실전투자)
  tradingMode: 'local' | 'paper' | 'live'
  
  // Portfolio
  portfolio: Portfolio | null
  positions: Position[]
  orders: Order[]
  
  // Active Trade
  selectedSymbol: string
  orderType: 'MARKET' | 'LIMIT' | 'STOP' | 'STOP_LIMIT'
  orderSide: 'BUY' | 'SELL'
  quantity: number
  price: number
  stopLoss: number | null
  takeProfit: number | null
  
  // Watchlist
  watchlist: string[]
  
  // Actions
  setTradingMode: (mode: 'local' | 'paper' | 'live') => void
  setPortfolio: (portfolio: Portfolio) => void
  updatePosition: (position: Position) => void
  addOrder: (order: Order) => void
  updateOrder: (orderId: string, updates: Partial<Order>) => void
  
  setSelectedSymbol: (symbol: string) => void
  setOrderType: (type: 'MARKET' | 'LIMIT' | 'STOP' | 'STOP_LIMIT') => void
  setOrderSide: (side: 'BUY' | 'SELL') => void
  setQuantity: (quantity: number) => void
  setPrice: (price: number) => void
  setStopLoss: (price: number | null) => void
  setTakeProfit: (price: number | null) => void
  
  addToWatchlist: (symbol: string) => void
  removeFromWatchlist: (symbol: string) => void
  
  resetOrderForm: () => void
}

const DEFAULT_ORDER_STATE = {
  orderType: 'MARKET' as const,
  orderSide: 'BUY' as const,
  quantity: 0,
  price: 0,
  stopLoss: null,
  takeProfit: null,
}

export const useTradingStore = create<TradingState>()(
  devtools(
    persist(
      immer((set) => ({
        tradingMode: 'paper' as const,
        portfolio: null,
        positions: [],
        orders: [],
        
        selectedSymbol: '',
        ...DEFAULT_ORDER_STATE,
        
        watchlist: [],
        
        setTradingMode: (mode) =>
          set((state) => {
            state.tradingMode = mode
          }),
        
        setPortfolio: (portfolio) =>
          set((state) => {
            state.portfolio = portfolio
            state.positions = portfolio.positions
          }),
        
        updatePosition: (position) =>
          set((state) => {
            const index = state.positions.findIndex((p) => p.id === position.id)
            if (index !== -1) {
              state.positions[index] = position
            } else {
              state.positions.push(position)
            }
            
            // Update portfolio if exists
            if (state.portfolio) {
              state.portfolio.positions = state.positions
            }
          }),
        
        addOrder: (order) =>
          set((state) => {
            state.orders.unshift(order)
          }),
        
        updateOrder: (orderId, updates) =>
          set((state) => {
            const index = state.orders.findIndex((o) => o.id === orderId)
            if (index !== -1) {
              state.orders[index] = { ...state.orders[index], ...updates }
            }
          }),
        
        setSelectedSymbol: (symbol) =>
          set((state) => {
            // Only accept valid KRX stock codes (6 alphanumeric chars)
            state.selectedSymbol = /^[A-Z0-9]{6}$/i.test(symbol) ? symbol : ''
          }),
        
        setOrderType: (type) =>
          set((state) => {
            state.orderType = type
          }),
        
        setOrderSide: (side) =>
          set((state) => {
            state.orderSide = side
          }),
        
        setQuantity: (quantity) =>
          set((state) => {
            state.quantity = quantity
          }),
        
        setPrice: (price) =>
          set((state) => {
            state.price = price
          }),
        
        setStopLoss: (price) =>
          set((state) => {
            state.stopLoss = price
          }),
        
        setTakeProfit: (price) =>
          set((state) => {
            state.takeProfit = price
          }),
        
        addToWatchlist: (symbol) =>
          set((state) => {
            if (!state.watchlist.includes(symbol)) {
              state.watchlist.push(symbol)
            }
          }),
        
        removeFromWatchlist: (symbol) =>
          set((state) => {
            state.watchlist = state.watchlist.filter((s) => s !== symbol)
          }),
        
        resetOrderForm: () =>
          set((state) => {
            Object.assign(state, DEFAULT_ORDER_STATE)
          }),
      })),
      {
        name: 'trading-storage',
        skipHydration: true,
        version: 1,
        migrate: (persisted: unknown, version: number) => {
          const state = persisted as Record<string, unknown>
          if (version === 0) {
            // Clear invalid selectedSymbol (e.g. stock names instead of codes)
            const sym = state.selectedSymbol as string | undefined
            if (sym && !/^[A-Z0-9]{6}$/i.test(sym)) {
              state.selectedSymbol = ''
            }
            // Clear invalid watchlist entries
            const wl = state.watchlist as string[] | undefined
            if (Array.isArray(wl)) {
              state.watchlist = wl.filter(s => /^[A-Z0-9]{6}$/i.test(s))
            }
          }
          return state as Record<string, unknown>
        },
        partialize: (state) => ({
          selectedSymbol: state.selectedSymbol,
          watchlist: state.watchlist,
          // tradingMode deliberately NOT persisted -- always default to 'paper' on fresh load for safety
        }),
      }
    ),
    { name: 'TradingStore' }
  )
)
