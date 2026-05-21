'use client'

/**
 * StockComparisonView — Compare 2-3 symbols side-by-side with AI scores,
 * sentiment, and financial data.
 */

import { useState, useMemo, useCallback } from 'react'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn, formatStockLabel } from '@/lib/utils'
import { Plus, X, GitCompareArrows } from 'lucide-react'
import { useStockNames, useSentimentSummary } from '@/lib/hooks/use-queries'
import { usePredictionBatchScores } from '@/lib/hooks/use-prediction-queries'

interface StockComparisonViewProps {
  onSelectSymbol?: (symbol: string) => void
}

const MAX_COMPARE = 3

export default function StockComparisonView({ onSelectSymbol }: StockComparisonViewProps) {
  const [symbols, setSymbols] = useState<string[]>([])
  const [inputValue, setInputValue] = useState('')

  const addSymbol = useCallback(() => {
    const s = inputValue.trim().replace(/[^0-9]/g, '').slice(0, 6)
    if (s.length === 6 && !symbols.includes(s) && symbols.length < MAX_COMPARE) {
      setSymbols(prev => [...prev, s])
      setInputValue('')
    }
  }, [inputValue, symbols])

  const removeSymbol = useCallback((s: string) => {
    setSymbols(prev => prev.filter(sym => sym !== s))
  }, [])

  const { data: nameMap } = useStockNames(symbols)
  const { data: batchScores } = usePredictionBatchScores(symbols, 30, {
    enabled: symbols.length >= 2,
    staleTime: 300_000,
  })

  // Build comparison rows
  const comparisonData = useMemo(() => {
    if (!batchScores || symbols.length < 2) return null
    const scoreMap = new Map<string, typeof batchScores[number]>()
    for (const s of batchScores) {
      scoreMap.set(s.symbol, s)
    }
    return symbols.map(sym => ({
      symbol: sym,
      name: nameMap?.[sym] || sym,
      score: scoreMap.get(sym),
    }))
  }, [batchScores, symbols, nameMap])

  const metricRows = [
    { key: 'total_score', label: '종합 점수', format: (v: number) => v != null ? Number(v).toFixed(1) : '-' },
    { key: 'action', label: '신호', format: (v: string) => v === 'buy' ? '매수' : v === 'sell' ? '매도' : '관망' },
    { key: 'confidence', label: '신뢰도', format: (v: number) => v ? `${Number(Number(v) * 100).toFixed(0)}%` : '-' },
    { key: 'ml_score', label: 'ML', format: (v: number) => v != null ? Number(v).toFixed(1) : '-' },
    { key: 'timeseries_score', label: '시계열', format: (v: number) => v != null ? Number(v).toFixed(1) : '-' },
    { key: 'anomaly_score', label: '이상치', format: (v: number) => v != null ? Number(v).toFixed(1) : '-' },
    { key: 'technical_score', label: '기술적', format: (v: number) => v != null ? Number(v).toFixed(1) : '-' },
    { key: 'supply_demand_score', label: '수급', format: (v: number) => v != null ? Number(v).toFixed(1) : '-' },
    { key: 'sentiment_score', label: '감성', format: (v: number) => v != null ? Number(v).toFixed(1) : '-' },
  ]

  return (
    <Card>
      <CardHeader className="py-3 px-4">
        <CardTitle className="text-sm flex items-center gap-1.5">
          <GitCompareArrows className="h-4 w-4 text-primary" /> 종목간 비교 분석
        </CardTitle>
        <CardDescription className="text-xs">최대 {MAX_COMPARE}종목의 AI 점수를 비교합니다</CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-4 space-y-3">
        {/* Symbol input */}
        <div className="flex items-center gap-2">
          <Input
            placeholder="종목코드 입력 (예: 005930)"
            className="h-8 text-sm flex-1"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value.replace(/[^0-9]/g, '').slice(0, 6))}
            onKeyDown={(e) => { if (e.key === 'Enter') addSymbol() }}
          />
          <Button
            size="sm"
            variant="outline"
            className="h-8 text-xs"
            disabled={inputValue.length !== 6 || symbols.length >= MAX_COMPARE || symbols.includes(inputValue)}
            onClick={addSymbol}
          >
            <Plus className="h-3 w-3 mr-1" /> 추가
          </Button>
        </div>

        {/* Selected symbols chips */}
        {symbols.length > 0 && (
          <div className="flex items-center gap-1.5 flex-wrap">
            {symbols.map(s => (
              <div key={s} className="inline-flex items-center gap-1 px-2 py-1 rounded-full border text-xs bg-muted/30">
                <button className="hover:underline" onClick={() => onSelectSymbol?.(s)}>
                  {formatStockLabel(nameMap?.[s], s)}
                </button>
                <button className="p-0.5 hover:text-destructive" onClick={() => removeSymbol(s)} aria-label={`${formatStockLabel(nameMap?.[s], s)} 제거`}>
                  <X className="h-3 w-3" />
                </button>
              </div>
            ))}
            <span className="text-[10px] text-muted-foreground">{symbols.length}/{MAX_COMPARE}</span>
          </div>
        )}

        {/* Comparison Table */}
        {comparisonData && comparisonData.length >= 2 && (
          <div className="overflow-auto">
            <table className="w-full text-xs border-collapse">
              <thead>
                <tr className="border-b">
                  <th className="text-left py-2 px-2 text-muted-foreground font-normal w-24">지표</th>
                  {comparisonData.map(d => (
                    <th key={d.symbol} className="text-center py-2 px-2 font-medium">
                      {formatStockLabel(d.name, d.symbol)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {metricRows.map(row => {
                  const values = comparisonData.map(d => d.score?.[row.key as keyof typeof d.score])
                  const numericValues = values.map(v => Number(v ?? 0)).filter(v => !isNaN(v))
                  const maxVal = Math.max(...numericValues)
                  const minVal = Math.min(...numericValues)

                  return (
                    <tr key={row.key} className="border-b last:border-0 hover:bg-muted/30">
                      <td className="py-1.5 px-2 text-muted-foreground">{row.label}</td>
                      {comparisonData.map(d => {
                        const rawVal = d.score?.[row.key as keyof typeof d.score]
                        const numVal = Number(rawVal ?? 0)
                        const formatted = row.format(rawVal as never)
                        const isBest = row.key !== 'action' && numVal === maxVal && numericValues.length > 1 && maxVal !== minVal
                        const isWorst = row.key !== 'action' && numVal === minVal && numericValues.length > 1 && maxVal !== minVal

                        return (
                          <td key={d.symbol} className={cn('py-1.5 px-2 text-center tabular-nums font-medium',
                            isBest && 'text-green-500',
                            isWorst && 'text-red-500',
                          )}>
                            {row.key === 'action' ? (
                              <Badge
                                variant={rawVal === 'buy' ? 'default' : rawVal === 'sell' ? 'destructive' : 'secondary'}
                                className="text-[9px]"
                              >
                                {formatted}
                              </Badge>
                            ) : formatted}
                          </td>
                        )
                      })}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}

        {symbols.length > 0 && symbols.length < 2 && (
          <p className="text-[11px] text-muted-foreground text-center py-4">
            비교하려면 최소 2종목을 추가하세요
          </p>
        )}

        {symbols.length === 0 && (
          <p className="text-[11px] text-muted-foreground text-center py-4">
            종목 코드를 입력하고 추가 버튼을 눌러 비교를 시작하세요
          </p>
        )}
      </CardContent>
    </Card>
  )
}
