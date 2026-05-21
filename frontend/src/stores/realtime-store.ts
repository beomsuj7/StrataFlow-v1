import { create } from 'zustand'
import { devtools } from 'zustand/middleware'
import { immer } from 'zustand/middleware/immer'

interface RealtimeData {
  [symbol: string]: RealtimePrice
}

interface RealtimePrice {
  symbol: string
  price: number
  change: number
  changePercent: number
  volume: number
  timestamp: string
  bid?: number
  ask?: number
  high24h?: number
  low24h?: number
}

interface RealtimeState {
  // Connection Status
  connected: boolean
  connecting: boolean
  
  // Real-time Data
  prices: RealtimeData
  orderBooks: Record<string, OrderBook>
  
  // Subscriptions
  subscribedSymbols: Set<string>
  
  // Actions
  setConnected: (connected: boolean) => void
  setConnecting: (connecting: boolean) => void
  updatePrice: (symbol: string, data: RealtimePrice) => void
  updateOrderBook: (symbol: string, orderBook: OrderBook) => void
  subscribe: (symbols: string[]) => void
  unsubscribe: (symbols: string[]) => void
  clearData: () => void
}

interface OrderBook {
  symbol: string
  bids: Array<{ price: number; volume: number; total: number }>
  asks: Array<{ price: number; volume: number; total: number }>
  timestamp: string
}

export const useRealtimeStore = create<RealtimeState>()(
  devtools(
    immer((set, get) => ({
      connected: false,
      connecting: false,
      prices: {},
      orderBooks: {},
      subscribedSymbols: new Set(),
      
      setConnected: (connected) =>
        set((state) => {
          state.connected = connected
          state.connecting = false
        }),
      
      setConnecting: (connecting) =>
        set((state) => {
          state.connecting = connecting
        }),
      
      updatePrice: (symbol, data) =>
        set((state) => {
          state.prices[symbol] = data
        }),
      
      updateOrderBook: (symbol, orderBook) =>
        set((state) => {
          state.orderBooks[symbol] = orderBook
        }),
      
      subscribe: (symbols) =>
        set((state) => {
          symbols.forEach((symbol) => state.subscribedSymbols.add(symbol))
        }),
      
      unsubscribe: (symbols) =>
        set((state) => {
          symbols.forEach((symbol) => state.subscribedSymbols.delete(symbol))
        }),
      
      clearData: () =>
        set((state) => {
          state.prices = {}
          state.orderBooks = {}
          state.subscribedSymbols.clear()
        }),
    })),
    { name: 'RealtimeStore' }
  )
)
