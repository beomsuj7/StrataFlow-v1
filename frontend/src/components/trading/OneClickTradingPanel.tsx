/**
 * One-Click Trading Panel
 * Floating action panel for ultra-fast order execution
 * Features: Draggable, quantity presets, optional confirmation
 */
'use client';

import React, { useState, useCallback, useMemo } from 'react';
import Draggable from 'react-draggable';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Switch } from '@/components/ui/switch';
import { Label } from '@/components/ui/label';
import { ArrowUp, ArrowDown, GripVertical, Settings, Check, X } from 'lucide-react';
import { cn, formatStockLabel } from '@/lib/utils';
import { useRealtimeStore } from '@/stores/realtime-store';
import { useUserSettingsStore } from '@/stores/user-settings-store';
import { useUnifiedPositions, useOrderExecution } from '@/lib/hooks/use-queries';
import { useToastActions } from '@/lib/ui/toast';
import { OrderSide, OrderType } from '@/types/api-types';
import type { OrderCreateRequest } from '@/types/api-types';

export interface OneClickTradingPanelProps {
  symbol: string;
  className?: string;
}

const QUANTITY_PRESETS = [1, 10, 50, 100];

export const OneClickTradingPanel: React.FC<OneClickTradingPanelProps> = ({
  symbol,
  className,
}) => {
  const prices = useRealtimeStore(state => state.prices);
  const toast = useToastActions();
  
  const [selectedQuantity, setSelectedQuantity] = useState(10);
  const [requireConfirmation, setRequireConfirmation] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [pendingOrder, setPendingOrder] = useState<{ side: 'BUY' | 'SELL' } | null>(null);

  const soundsEnabled = useUserSettingsStore((s) => s.soundEnabled);

  /**
   * Play sound effect
   */
  const playSound = useCallback((type: 'success' | 'error') => {
    if (!soundsEnabled) return;
    
    try {
      const audio = new Audio(`/sounds/${type}.mp3`);
      audio.volume = 0.3;
      audio.play().catch(() => {});
    } catch (error) {
      if (process.env.NODE_ENV !== 'production') console.error('Failed to play sound:', error);
    }
  }, [soundsEnabled]);

  // 공통 주문 실행 훅
  const symbolList = useMemo(() => symbol ? [symbol] : [], [symbol]);
  const { execute: executeOrderAction, isSubmitting, formatSymbol: stockName } = useOrderExecution(symbolList, {
    preValidate: true,
    onSound: playSound,
    onSuccess: () => setPendingOrder(null),
  });

  // Fetch portfolio data -- unified (KIS-priority)
  const { summary: portfolioData, accountSummary } = useUnifiedPositions();

  // Derive available cash from KIS account summary
  const availableCash = useMemo(() => {
    if (accountSummary.availableCash > 0) return accountSummary.availableCash;
    if (!portfolioData) return 0;
    const investedValue = portfolioData.positions.reduce(
      (sum, pos) => sum + pos.currentPrice * pos.quantity,
      0,
    );
    return Math.max(0, portfolioData.totalValue - investedValue);
  }, [portfolioData, accountSummary]);
  
  // Get current quote
  const currentQuote = useMemo(() => {
    return prices[symbol] ?? null;
  }, [prices, symbol]);
  
  // Calculate max quantity based on buying power
  const maxQuantity = useMemo(() => {
    if (!currentQuote || currentQuote.price <= 0) return 0;
    return Math.floor(availableCash / currentQuote.price);
  }, [availableCash, currentQuote]);
  
  /**
   * Execute order via useOrderExecution hook (validation + submission + toast)
   */
  const executeOrder = useCallback(async (side: 'BUY' | 'SELL') => {
    if (!currentQuote) {
      toast.error('가격 정보 없음');
      return;
    }
    
    const order: OrderCreateRequest = {
      symbol,
      side: side === 'BUY' ? OrderSide.BUY : OrderSide.SELL,
      order_type: OrderType.MARKET,
      quantity: selectedQuantity,
    };
    
    await executeOrderAction(order);
  }, [symbol, selectedQuantity, currentQuote, toast, executeOrderAction]);
  
  /**
   * Handle quick order click
   */
  const handleQuickOrder = useCallback((side: 'BUY' | 'SELL') => {
    if (requireConfirmation) {
      setPendingOrder({ side });
    } else {
      executeOrder(side);
    }
  }, [requireConfirmation, executeOrder]);
  
  /**
   * Confirm pending order
   */
  const handleConfirm = useCallback(() => {
    if (pendingOrder) {
      executeOrder(pendingOrder.side);
    }
  }, [pendingOrder, executeOrder]);
  
  /**
   * Cancel pending order
   */
  const handleCancel = useCallback(() => {
    setPendingOrder(null);
  }, []);
  
  /**
   * Handle max quantity
   */
  const handleMaxQuantity = useCallback(() => {
    setSelectedQuantity(maxQuantity);
  }, [maxQuantity]);
  
  return (
    <Draggable handle=".drag-handle" bounds="parent">
      <div className={cn("fixed bottom-6 right-6 z-50", className)}>
        <Card className="p-4 shadow-2xl bg-white/95 dark:bg-gray-900/95 backdrop-blur-sm border-2 border-gray-200 dark:border-gray-700 min-w-[280px]" data-testid="one-click-panel">
          {/* Header */}
          <div className="flex items-center justify-between mb-3 drag-handle cursor-move">
            <div className="flex items-center gap-2">
              <GripVertical className="w-4 h-4 text-gray-400" />
              <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300">
                빠른 거래
              </h3>
            </div>
            
            <button
              onClick={() => setShowSettings(!showSettings)}
              className="p-1 hover:bg-gray-100 dark:hover:bg-gray-800 rounded transition-colors"
              aria-label="빠른 거래 설정"
            >
              <Settings className="w-4 h-4 text-gray-500" />
            </button>
          </div>
          
          {/* Settings Panel */}
          {showSettings && (
            <div className="mb-4 p-3 bg-gray-50 dark:bg-gray-800 rounded-lg space-y-2">
              <div className="flex items-center justify-between">
                <Label htmlFor="confirmation-toggle" className="text-xs text-gray-600 dark:text-gray-400">주문 확인</Label>
                <Switch
                  id="confirmation-toggle"
                  checked={requireConfirmation}
                  onCheckedChange={setRequireConfirmation}
                  aria-label="주문 확인 토글"
                />
              </div>
            </div>
          )}
          
          {/* Symbol & Price */}
          <div className="mb-4 p-3 bg-gray-50 dark:bg-gray-800 rounded-lg">
            <div className="text-xs text-gray-600 dark:text-gray-400 mb-1">종목</div>
            <div className="text-lg font-bold">{stockName(symbol)}</div>
            
            {currentQuote && (
              <div className="mt-2 flex items-center justify-between">
                <span className="text-xs text-gray-600 dark:text-gray-400">가격</span>
                <span className={cn(
                  "text-sm font-medium",
                  currentQuote.change >= 0 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
                )}>
                  W{currentQuote.price.toLocaleString()}
                </span>
              </div>
            )}
          </div>
          
          {/* Quantity Presets */}
          <div className="mb-4">
            <Label className="text-xs text-gray-600 dark:text-gray-400 mb-2 block">수량</Label>
            <div className="grid grid-cols-5 gap-2">
              {QUANTITY_PRESETS.map((qty) => (
                <Button
                  key={qty}
                  variant={selectedQuantity === qty ? 'default' : 'outline'}
                  size="sm"
                  onClick={() => setSelectedQuantity(qty)}
                  aria-label={`${qty}주 선택`}
                  aria-pressed={selectedQuantity === qty}
                  className="text-xs h-8"
                  data-testid={`one-click-qty-${qty}`}
                >
                  {qty}
                </Button>
              ))}
              
              <Button
                variant={selectedQuantity === maxQuantity ? 'default' : 'outline'}
                size="sm"
                onClick={handleMaxQuantity}
                className="text-xs h-8"
                disabled={maxQuantity === 0}
              >
                최대
              </Button>
            </div>
            
            <div className="mt-2 text-xs text-gray-500 text-center">
              선택: {selectedQuantity}주
              {maxQuantity > 0 && ` (최대: ${maxQuantity})`}
            </div>
          </div>
          
          {/* Pending Confirmation */}
          {pendingOrder && (
            <div className="mb-4 p-3 bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded-lg">
              <div className="text-xs text-yellow-800 dark:text-yellow-200 mb-2">
                {pendingOrder.side === 'BUY' ? '매수' : '매도'} 주문을 확인하시겠습니까?
              </div>
              
              <div className="flex gap-2">
                <Button
                  onClick={handleConfirm}
                  className="flex-1 bg-green-600 hover:bg-green-700"
                  size="sm"
                  disabled={isSubmitting}
                  aria-label="주문 확인"
                >
                  <Check className="w-4 h-4 mr-1" />
                  확인
                </Button>
                
                <Button
                  onClick={handleCancel}
                  variant="outline"
                  className="flex-1"
                  size="sm"
                  disabled={isSubmitting}
                  aria-label="주문 취소"
                >
                  <X className="w-4 h-4 mr-1" />
                  취소
                </Button>
              </div>
            </div>
          )}
          
          {/* Action Buttons */}
          {!pendingOrder && (
            <div className="space-y-2">
              <Button
                onClick={() => handleQuickOrder('BUY')}
                disabled={isSubmitting || selectedQuantity === 0 || !currentQuote}
                className="w-full h-16 bg-green-600 hover:bg-green-700 text-white font-semibold text-lg shadow-lg hover:shadow-xl transition-all"
                aria-label="빠른 매수"
                data-testid="one-click-buy"
              >
                <ArrowUp className="w-6 h-6 mr-2" />
                {isSubmitting ? '제출 중...' : !currentQuote ? '가격 대기 중' : '매수'}
              </Button>
              
              <Button
                onClick={() => handleQuickOrder('SELL')}
                disabled={isSubmitting || selectedQuantity === 0 || !currentQuote}
                className="w-full h-16 bg-red-600 hover:bg-red-700 text-white font-semibold text-lg shadow-lg hover:shadow-xl transition-all"
                aria-label="빠른 매도"
                data-testid="one-click-sell"
              >
                <ArrowDown className="w-6 h-6 mr-2" />
                {isSubmitting ? '제출 중...' : !currentQuote ? '가격 대기 중' : '매도'}
              </Button>
            </div>
          )}
          
          {/* Latency indicator (for performance tracking) */}
          {currentQuote && (
            <div className="mt-3 pt-3 border-t border-gray-200 dark:border-gray-700">
              <div className="flex items-center justify-between text-xs text-gray-500">
                <span>마지막 업데이트</span>
                <Badge variant="outline" className="text-xs">
                  {new Date(currentQuote.timestamp).toLocaleTimeString()}
                </Badge>
              </div>
            </div>
          )}
        </Card>
      </div>
    </Draggable>
  );
};
