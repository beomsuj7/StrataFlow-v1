/**
 * Trading Store Unit Tests
 * Tests for trading state management including portfolio, positions, and orders
 */
import { act } from '@testing-library/react';
import { useTradingStore } from '../trading-store';
import type { Position, Order, Portfolio } from '@/types';

describe('TradingStore', () => {
  beforeEach(() => {
    // Reset store to initial state before each test
    act(() => {
      useTradingStore.setState({
        portfolio: null,
        positions: [],
        orders: [],
        selectedSymbol: '005930',
        orderType: 'MARKET',
        orderSide: 'BUY',
        quantity: 0,
        price: 0,
        stopLoss: null,
        takeProfit: null,
        watchlist: ['005930', '000660', '005380', '035720'],
      });
    });
  });

  describe('Portfolio Management', () => {
    it('should set portfolio and update positions', () => {
      const mockPortfolio: Portfolio = {
        totalValue: 10000000,
        cash: 5000000,
        positions: [
          {
            id: 'pos-1',
            symbol: '005930',
            side: 'LONG',
            quantity: 100,
            entryPrice: 65000,
            currentPrice: 70000,
            unrealizedPnL: 500000,
            unrealizedPnLPercent: 7.69,
            openedAt: new Date().toISOString(),
          },
        ],
        todayPnL: 50000,
        todayPnLPercent: 0.5,
        totalPnL: 500000,
        totalPnLPercent: 5.0,
      };

      act(() => {
        useTradingStore.getState().setPortfolio(mockPortfolio);
      });

      const state = useTradingStore.getState();
      expect(state.portfolio).toEqual(mockPortfolio);
      expect(state.positions).toHaveLength(1);
      expect(state.positions[0].symbol).toBe('005930');
    });

    it('should update existing position', () => {
      const initialPosition: Position = {
        id: 'pos-1',
        symbol: '005930',
        side: 'LONG',
        quantity: 100,
        entryPrice: 65000,
        currentPrice: 70000,
        unrealizedPnL: 500000,
        unrealizedPnLPercent: 7.69,
        openedAt: new Date().toISOString(),
      };

      act(() => {
        useTradingStore.setState({ positions: [initialPosition] });
      });

      const updatedPosition: Position = {
        ...initialPosition,
        currentPrice: 72000,
        unrealizedPnL: 700000,
        unrealizedPnLPercent: 10.77,
      };

      act(() => {
        useTradingStore.getState().updatePosition(updatedPosition);
      });

      const state = useTradingStore.getState();
      expect(state.positions).toHaveLength(1);
      expect(state.positions[0].currentPrice).toBe(72000);
      expect(state.positions[0].unrealizedPnL).toBe(700000);
    });

    it('should add new position if not exists', () => {
      const newPosition: Position = {
        id: 'pos-2',
        symbol: '000660',
        side: 'LONG',
        quantity: 50,
        entryPrice: 50000,
        currentPrice: 55000,
        unrealizedPnL: 250000,
        unrealizedPnLPercent: 10.0,
        openedAt: new Date().toISOString(),
      };

      act(() => {
        useTradingStore.getState().updatePosition(newPosition);
      });

      const state = useTradingStore.getState();
      expect(state.positions).toHaveLength(1);
      expect(state.positions[0].symbol).toBe('000660');
    });
  });

  describe('Order Management', () => {
    it('should add order to beginning of orders array', () => {
      const mockOrder: Order = {
        id: 'order-1',
        symbol: '005930',
        side: 'BUY',
        type: 'MARKET',
        quantity: 10,
        status: 'PENDING',
        filledQuantity: 0,
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      };

      act(() => {
        useTradingStore.getState().addOrder(mockOrder);
      });

      const state = useTradingStore.getState();
      expect(state.orders).toHaveLength(1);
      expect(state.orders[0].id).toBe('order-1');
    });

    it('should add multiple orders in LIFO order', () => {
      const order1: Order = {
        id: 'order-1',
        symbol: '005930',
        side: 'BUY',
        type: 'MARKET',
        quantity: 10,
        status: 'PENDING',
        filledQuantity: 0,
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      };

      const order2: Order = {
        id: 'order-2',
        symbol: '000660',
        side: 'SELL',
        type: 'LIMIT',
        quantity: 5,
        price: 55000,
        status: 'PENDING',
        filledQuantity: 0,
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      };

      act(() => {
        useTradingStore.getState().addOrder(order1);
        useTradingStore.getState().addOrder(order2);
      });

      const state = useTradingStore.getState();
      expect(state.orders).toHaveLength(2);
      expect(state.orders[0].id).toBe('order-2'); // Most recent first
      expect(state.orders[1].id).toBe('order-1');
    });

    it('should update order by id', () => {
      const mockOrder: Order = {
        id: 'order-1',
        symbol: '005930',
        side: 'BUY',
        type: 'LIMIT',
        quantity: 10,
        price: 70000,
        status: 'PENDING',
        filledQuantity: 0,
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      };

      act(() => {
        useTradingStore.setState({ orders: [mockOrder] });
      });

      act(() => {
        useTradingStore.getState().updateOrder('order-1', {
          status: 'FILLED',
          filledQuantity: 10,
        });
      });

      const state = useTradingStore.getState();
      expect(state.orders[0].status).toBe('FILLED');
      expect(state.orders[0].filledQuantity).toBe(10);
    });
  });

  describe('Order Form State', () => {
    it('should set selected symbol', () => {
      act(() => {
        useTradingStore.getState().setSelectedSymbol('000660');
      });

      expect(useTradingStore.getState().selectedSymbol).toBe('000660');
    });

    it('should set order type', () => {
      act(() => {
        useTradingStore.getState().setOrderType('LIMIT');
      });

      expect(useTradingStore.getState().orderType).toBe('LIMIT');
    });

    it('should set order side', () => {
      act(() => {
        useTradingStore.getState().setOrderSide('SELL');
      });

      expect(useTradingStore.getState().orderSide).toBe('SELL');
    });

    it('should set quantity', () => {
      act(() => {
        useTradingStore.getState().setQuantity(100);
      });

      expect(useTradingStore.getState().quantity).toBe(100);
    });

    it('should set price', () => {
      act(() => {
        useTradingStore.getState().setPrice(70000);
      });

      expect(useTradingStore.getState().price).toBe(70000);
    });

    it('should set stop loss and take profit', () => {
      act(() => {
        useTradingStore.getState().setStopLoss(65000);
        useTradingStore.getState().setTakeProfit(75000);
      });

      const state = useTradingStore.getState();
      expect(state.stopLoss).toBe(65000);
      expect(state.takeProfit).toBe(75000);
    });

    it('should reset order form to defaults', () => {
      act(() => {
        useTradingStore.getState().setOrderType('LIMIT');
        useTradingStore.getState().setOrderSide('SELL');
        useTradingStore.getState().setQuantity(100);
        useTradingStore.getState().setPrice(70000);
        useTradingStore.getState().setStopLoss(65000);
        useTradingStore.getState().setTakeProfit(75000);
      });

      act(() => {
        useTradingStore.getState().resetOrderForm();
      });

      const state = useTradingStore.getState();
      expect(state.orderType).toBe('MARKET');
      expect(state.orderSide).toBe('BUY');
      expect(state.quantity).toBe(0);
      expect(state.price).toBe(0);
      expect(state.stopLoss).toBeNull();
      expect(state.takeProfit).toBeNull();
    });
  });

  describe('Watchlist Management', () => {
    it('should add symbol to watchlist', () => {
      act(() => {
        useTradingStore.getState().addToWatchlist('035420');
      });

      const state = useTradingStore.getState();
      expect(state.watchlist).toContain('035420');
      expect(state.watchlist).toHaveLength(5);
    });

    it('should not add duplicate symbol to watchlist', () => {
      act(() => {
        useTradingStore.getState().addToWatchlist('005930'); // Already in default watchlist
      });

      const state = useTradingStore.getState();
      expect(state.watchlist.filter((s) => s === '005930')).toHaveLength(1);
    });

    it('should remove symbol from watchlist', () => {
      act(() => {
        useTradingStore.getState().removeFromWatchlist('005930');
      });

      const state = useTradingStore.getState();
      expect(state.watchlist).not.toContain('005930');
      expect(state.watchlist).toHaveLength(3);
    });
  });
});
