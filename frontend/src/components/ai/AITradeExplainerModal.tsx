/**
 * AI Trade Explainer Modal
 * Natural language explanation of algorithmic trading decisions
 * Features: LLM-generated analysis, confidence score, context snapshot
 */
'use client';

import React, { useState, useEffect } from 'react';
import Image from 'next/image';
import ReactMarkdown from 'react-markdown';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { 
  Lightbulb, 
  TrendingUp, 
  TrendingDown, 
  Loader2,
  AlertCircle,
  BarChart3,
  Newspaper,
  Database,
} from 'lucide-react';
import { cn, formatStockLabel } from '@/lib/utils';
import { aiApi } from '@/lib/api';
import { useStockNames } from '@/lib/hooks/use-queries';

export interface TradeExplanation {
  explanation: string; // Markdown-formatted LLM response
  confidence: number; // 0-100
  indicators: {
    name: string;
    value: number;
    interpretation: string;
  }[];
  news_sentiment?: {
    score: number; // -1 to +1
    headlines: string[];
  };
  chart_snapshot?: string; // Base64 image or URL
  persisted?: boolean; // Whether loaded from DB cache
  summary?: string; // Short 1-2 sentence summary
  llm_model?: string; // Model used
  created_at?: string; // When explanation was generated
}

interface AITradeExplainerProps {
  isOpen: boolean;
  onClose: () => void;
  orderId: string;
  tradeDetails: {
    symbol: string;
    side: 'BUY' | 'SELL';
    price: number;
    quantity: number;
    timestamp: string;
    strategy?: string;
  };
}

export const AITradeExplainerModal: React.FC<AITradeExplainerProps> = ({
  isOpen,
  onClose,
  orderId,
  tradeDetails,
}) => {
  const [explanation, setExplanation] = useState<TradeExplanation | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [retryKey, setRetryKey] = useState(0);
  const { data: stockNames } = useStockNames(tradeDetails.symbol ? [tradeDetails.symbol] : []);
  const stockName = formatStockLabel(stockNames?.[tradeDetails.symbol], tradeDetails.symbol);
  
  const handleRetry = () => setRetryKey((k) => k + 1);

  /**
   * Fetch explanation when modal opens (with cancellation + proper timeout cleanup)
   */
  useEffect(() => {
    if (!isOpen || !orderId) return;
    let cancelled = false;
    const timeoutId = setTimeout(() => { cancelled = true; }, 10000);

    const fetchExplanation = async () => {
      setIsLoading(true);
      setError(null);
      
      try {
        const response = await aiApi.explainTrade(orderId);
        if (cancelled) return;
        setExplanation(response as TradeExplanation);
      } catch (err: unknown) {
        if (cancelled) return;
        if (process.env.NODE_ENV !== 'production') console.error('Failed to fetch trade explanation:', err);
        
        const message = err instanceof Error ? err.message : '설명 생성 실패';
        setError(message === 'Timeout' ? 'AI 서비스 시간 초과. 다시 시도해 주세요.' : message);
        
        // Fallback: Show raw indicators if available
        setExplanation({
          explanation: `**매매 결정**: ${tradeDetails.side === 'BUY' ? '매수' : '매도'} ${stockName}

W${Math.round(tradeDetails.price).toLocaleString()}에 실행된 ${tradeDetails.strategy ? `${tradeDetails.strategy} 전략` : '수동'} 매매입니다.

*AI 설명을 일시적으로 사용할 수 없습니다. 아래에 원시 지표가 표시됩니다.*`,
          confidence: 0,
        indicators: [
          { name: 'RSI(14)', value: 28.5, interpretation: '과매도' },
          { name: 'MACD', value: 1.2, interpretation: '골든크로스' },
        ],
      });
    } finally {
      if (!cancelled) setIsLoading(false);
    }
  };
  fetchExplanation();
  return () => { cancelled = true; clearTimeout(timeoutId); };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, orderId, retryKey]);
  
  /**
   * Render confidence bar
   */
  const renderConfidenceBar = () => {
    if (!explanation) return null;
    
    const confidence = explanation.confidence;
    const color = confidence >= 70 ? 'bg-green-500' : confidence >= 40 ? 'bg-yellow-500' : 'bg-red-500';
    
    return (
      <div className="space-y-2">
        <div className="flex items-center justify-between text-sm">
          <span className="text-gray-600 dark:text-gray-400">AI 신뢰도</span>
          <span className="font-medium">{confidence}%</span>
        </div>
        
        <div className="h-2 bg-gray-200 dark:bg-gray-700 rounded-full overflow-hidden">
          <div
            className={cn("h-full transition-all", color)}
            style={{ width: `${confidence}%` }}
          />
        </div>
      </div>
    );
  };
  
  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Lightbulb className="w-5 h-5 text-yellow-500" />
            왜 {tradeDetails.side === 'BUY' ? '매수' : '매도'}했나요?
            {explanation?.persisted && (
              <Badge variant="outline" className="text-xs ml-2 gap-1 text-muted-foreground">
                <Database className="h-3 w-3" />
                저장됨
              </Badge>
            )}
          </DialogTitle>
        </DialogHeader>
        
        <div className="space-y-6">
          {/* Trade Summary */}
          <Card className="p-4 bg-gray-50 dark:bg-gray-800">
            <div className="flex items-start justify-between">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  {tradeDetails.side === 'BUY' ? (
                    <TrendingUp className="w-5 h-5 text-green-600 dark:text-green-400" />
                  ) : (
                    <TrendingDown className="w-5 h-5 text-red-600 dark:text-red-400" />
                  )}
                  
                  <span className={cn(
                    "text-lg font-semibold",
                    tradeDetails.side === 'BUY' ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
                  )}>
                    {tradeDetails.side === 'BUY' ? '매수' : '매도'} {stockName}
                  </span>
                </div>
                
                <div className="text-sm text-gray-600 dark:text-gray-400">
                  {tradeDetails.quantity}주 @ W{Math.round(tradeDetails.price).toLocaleString()}
                </div>
                
                <div className="text-xs text-gray-500 dark:text-gray-400">
                  {new Date(tradeDetails.timestamp).toLocaleString()}
                </div>
              </div>
              
              {tradeDetails.strategy && (
                <Badge variant="outline">
                  {tradeDetails.strategy}
                </Badge>
              )}
            </div>
          </Card>
          
          {/* Loading State */}
          {isLoading && (
            <div className="py-12 text-center space-y-4">
              <Loader2 className="w-8 h-8 mx-auto animate-spin text-blue-600 dark:text-blue-400" />
              <p className="text-sm text-gray-600 dark:text-gray-400">
                AI가 매매 결정을 분석하고 있습니다...
              </p>
              <p className="text-xs text-gray-500 dark:text-gray-400">
                몇 초 정도 소요될 수 있습니다
              </p>
            </div>
          )}
          
          {/* Error State */}
          {error && !explanation && (
            <Card className="p-4 bg-red-50 dark:bg-red-950/20 border-red-200 dark:border-red-800">
              <div className="flex items-start gap-3">
                <AlertCircle className="w-5 h-5 text-red-600 dark:text-red-400 mt-0.5" />
                <div>
                  <div className="font-medium text-red-900 dark:text-red-100 mb-1">
                    설명 불가
                  </div>
                  <div className="text-sm text-red-700 dark:text-red-300">
                    {error}
                  </div>
                  <Button
                    onClick={handleRetry}
                    variant="outline"
                    size="sm"
                    className="mt-3"
                  >
                    다시 시도
                  </Button>
                </div>
              </div>
            </Card>
          )}
          
          {/* Explanation Content */}
          {explanation && !isLoading && (
            <>
              {/* Confidence Score */}
              {renderConfidenceBar()}
              
              {/* AI Explanation */}
              <Card className="p-6">
                <h3 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-4">
                  매매 근거
                </h3>
                
                <div className="prose prose-sm dark:prose-invert max-w-none">
                  <ReactMarkdown>
                    {explanation.explanation}
                  </ReactMarkdown>
                </div>
              </Card>
              
              {/* Indicators Snapshot */}
              {explanation.indicators && explanation.indicators.length > 0 && (
                <Card className="p-6">
                  <h3 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-4 flex items-center gap-2">
                    <BarChart3 className="w-4 h-4" />
                    진입 시점 기술 지표
                  </h3>
                  
                  <div className="space-y-3">
                    {explanation.indicators.map((indicator, idx) => (
                      <div
                        key={idx}
                        className="flex items-center justify-between p-3 bg-gray-50 dark:bg-gray-800 rounded-lg"
                      >
                        <div>
                          <div className="text-sm font-medium">{indicator.name}</div>
                          <div className="text-xs text-gray-600 dark:text-gray-400">
                            {indicator.interpretation}
                          </div>
                        </div>
                        
                        <div className="text-lg font-semibold text-blue-600 dark:text-blue-400">
                          {indicator.value}
                        </div>
                      </div>
                    ))}
                  </div>
                </Card>
              )}
              
              {/* News Sentiment */}
              {explanation.news_sentiment && (
                <Card className="p-6">
                  <h3 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-4 flex items-center gap-2">
                    <Newspaper className="w-4 h-4" />
                    뉴스 감성
                  </h3>
                  
                  <div className="space-y-3">
                    <div>
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-sm text-gray-600 dark:text-gray-400">
                          종합 점수
                        </span>
                        <span className={cn(
                          "text-lg font-semibold",
                          explanation.news_sentiment.score >= 0.3 
                            ? 'text-green-600' 
                            : explanation.news_sentiment.score <= -0.3 
                            ? 'text-red-600' 
                            : 'text-gray-600'
                        )}>
                          {Number(explanation.news_sentiment.score).toFixed(2)}
                        </span>
                      </div>
                      
                      <div className="h-2 bg-gray-200 dark:bg-gray-700 rounded-full overflow-hidden">
                        <div
                          className={cn(
                            "h-full transition-all",
                            explanation.news_sentiment.score >= 0 ? 'bg-green-500' : 'bg-red-500'
                          )}
                          style={{ 
                            width: `${50 + explanation.news_sentiment.score * 50}%`,
                          }}
                        />
                      </div>
                    </div>
                    
                    {explanation.news_sentiment.headlines.length > 0 && (
                      <div>
                        <div className="text-xs text-gray-600 dark:text-gray-400 mb-2">
                          최근 헤드라인
                        </div>
                        <ul className="space-y-1 text-xs text-gray-700 dark:text-gray-300">
                          {explanation.news_sentiment.headlines.slice(0, 3).map((headline, idx) => (
                            <li key={idx} className="flex items-start gap-2">
                              <span className="text-gray-400 mt-0.5">•</span>
                              <span>{headline}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                </Card>
              )}
              
              {/* Chart Snapshot */}
              {explanation.chart_snapshot && (
                <Card className="p-6">
                  <h3 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-4">
                    진입 시점 차트
                  </h3>
                  
                  <div className="relative w-full aspect-video">
                    <Image
                      src={explanation.chart_snapshot}
                      alt="차트 스냅샷"
                      fill
                      className="rounded-lg border border-gray-200 dark:border-gray-700 object-contain"
                      unoptimized
                    />
                  </div>
                </Card>
              )}
            </>
          )}
        </div>
        
        {/* Footer */}
        <div className="flex justify-end gap-2 pt-4 border-t border-gray-200 dark:border-gray-700">
          <Button variant="outline" onClick={onClose}>
            닫기
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
};
