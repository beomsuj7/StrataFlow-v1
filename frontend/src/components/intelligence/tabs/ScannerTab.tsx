'use client'

import { useState } from 'react'
import { useScanStocks, useAnalyzeCointegration, useCompareVolatility } from '@/lib/hooks/use-queries'
import { cn, formatStockLabel } from '@/lib/utils'
import { StockLabel } from '@/components/ui/stock-label'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Badge } from '@/components/ui/badge'
import { Search, GitBranch, Loader2, BarChart3, ScanLine, Zap } from 'lucide-react'

const PRESETS = [
  { label: '🔥 급등주', criteria: { min_change_pct: 5, min_volume_surge: 3, trend: 'up' as const } },
  { label: '📉 급락 반등', criteria: { max_change_pct: -3, min_volume_surge: 2, trend: 'down' as const } },
  { label: '📊 거래량 급증', criteria: { min_volume_surge: 5 } },
  { label: '📈 상승 추세', criteria: { min_change_pct: 2, trend: 'up' as const } },
]

function percentileVariant(p: number): 'default' | 'destructive' | 'secondary' {
  if (p > 75) return 'destructive'
  if (p > 50) return 'default'
  return 'secondary'
}

export default function ScannerTab({ onSelectSymbol }: { onSelectSymbol?: (symbol: string) => void }) {
  const [criteria, setCriteria] = useState({ min_volume: 100000, min_change_percent: 3 })
  const { data: scanResults, isLoading, refetch } = useScanStocks(criteria as any, undefined, {
    enabled: false,
  })

  // Cointegration analysis state
  const [pairSymbols, setPairSymbols] = useState({ symbolA: '', symbolB: '' })
  const [pairPeriod, setPairPeriod] = useState(90)
  const cointegrationMutation = useAnalyzeCointegration()

  // Volatility comparison state
  const [volSymbols, setVolSymbols] = useState('')
  const [volPeriod, setVolPeriod] = useState(30)
  const volCompareMutation = useCompareVolatility()

  return (
    <div className="p-3 space-y-3">
      <Card>
        <CardHeader className="py-3 px-4">
          <CardTitle className="text-sm">종목 스캐너</CardTitle>
          <CardDescription className="text-xs">조건 기반 종목 발굴</CardDescription>
        </CardHeader>
        <CardContent className="px-4 pb-3">
          {/* Preset Buttons */}
          <div className="flex flex-wrap gap-1.5 mb-3">
            {PRESETS.map((preset) => (
              <Button
                key={preset.label}
                size="sm"
                variant="outline"
                className="h-7 text-xs gap-1"
                onClick={() => {
                  setCriteria({ ...criteria, ...preset.criteria } as any)
                  // Auto-trigger scan after applying preset
                  setTimeout(() => refetch(), 100)
                }}
              >
                <Zap className="h-3 w-3" />
                {preset.label}
              </Button>
            ))}
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
            <div>
              <label htmlFor="scan-min-volume" className="text-xs text-muted-foreground">최소 거래량</label>
              <Input
                id="scan-min-volume"
                type="number"
                className="h-8 text-sm"
                value={criteria.min_volume}
                onChange={(e) => setCriteria({ ...criteria, min_volume: Number(e.target.value) })}
              />
            </div>
            <div>
              <label htmlFor="scan-min-change" className="text-xs text-muted-foreground">최소 등락률 (%)</label>
              <Input
                id="scan-min-change"
                type="number"
                className="h-8 text-sm"
                value={criteria.min_change_percent}
                onChange={(e) => setCriteria({ ...criteria, min_change_percent: Number(e.target.value) })}
              />
            </div>
            <div className="flex items-end">
              <Button size="sm" onClick={() => refetch()} disabled={isLoading}>
                <Search className="h-3 w-3 mr-1" /> 스캔
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {scanResults ? (
        <Card>
          <CardContent className="p-0">
            <table className="w-full text-xs">
              <thead className="border-b">
                <tr className="text-muted-foreground">
                  <th className="text-left p-2">종목</th>
                  <th className="text-right p-2">현재가</th>
                  <th className="text-right p-2">등락률</th>
                  <th className="text-right p-2">거래량</th>
                </tr>
              </thead>
              <tbody>
                {(scanResults.matches || []).map((item: any) => (
                  <tr key={item.symbol || item.name} className="border-b hover:bg-muted/50 cursor-pointer" onClick={() => onSelectSymbol?.(item.symbol)}>
                    <td className="p-2">
                      <div className="font-medium">{formatStockLabel(item.name, item.symbol)}</div>
                    </td>
                    <td className="p-2 text-right tabular-nums">{item.price?.toLocaleString('ko-KR')}</td>
                    <td className={cn('p-2 text-right', item.change_percent >= 0 ? 'text-green-500' : 'text-red-500')}>
                      {item.change_percent >= 0 ? '+' : ''}{Number(item.change_percent ?? 0).toFixed(2)}%
                    </td>
                    <td className="p-2 text-right tabular-nums">{item.volume?.toLocaleString('ko-KR')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardContent className="py-12 text-center">
            <ScanLine className="h-8 w-8 mx-auto text-muted-foreground/40 mb-3" />
            <p className="text-sm text-muted-foreground">조건을 설정하고 "스캔" 버튼을 눌러 종목을 발굴하세요</p>
            <p className="text-xs text-muted-foreground/70 mt-1">거래량, 등락률 등 조건 기반 필터링</p>
          </CardContent>
        </Card>
      )}

      {/* Cointegration Analysis for Pair Trading */}
      <Card>
        <CardHeader className="py-3 px-4">
          <CardTitle className="text-sm flex items-center gap-2">
            <GitBranch className="h-4 w-4 text-purple-500" />
            공적분 분석 (페어 트레이딩)
          </CardTitle>
          <CardDescription className="text-xs">두 종목 간 공적분 관계를 분석하여 페어 트레이딩 적합도를 평가</CardDescription>
        </CardHeader>
        <CardContent className="px-4 pb-3 space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2">
            <div>
              <label htmlFor="pair-symbol-a" className="text-xs text-muted-foreground">종목 A</label>
              <Input
                id="pair-symbol-a"
                className="h-8 text-sm font-mono"
                placeholder="005930"
                value={pairSymbols.symbolA}
                onChange={(e) => setPairSymbols({ ...pairSymbols, symbolA: e.target.value })}
              />
            </div>
            <div>
              <label htmlFor="pair-symbol-b" className="text-xs text-muted-foreground">종목 B</label>
              <Input
                id="pair-symbol-b"
                className="h-8 text-sm font-mono"
                placeholder="000660"
                value={pairSymbols.symbolB}
                onChange={(e) => setPairSymbols({ ...pairSymbols, symbolB: e.target.value })}
              />
            </div>
            <div>
              <label htmlFor="pair-period" className="text-xs text-muted-foreground">기간 (일)</label>
              <Input
                id="pair-period"
                type="number"
                className="h-8 text-sm"
                value={pairPeriod}
                min={10}
                max={365}
                onChange={(e) => setPairPeriod(Number(e.target.value))}
              />
            </div>
            <div className="sm:col-span-2 lg:col-span-2 flex items-end">
              <Button
                size="sm"
                variant="outline"
                onClick={() => cointegrationMutation.mutate({
                  symbols: [pairSymbols.symbolA.trim().toUpperCase(), pairSymbols.symbolB.trim().toUpperCase()],
                  period_days: pairPeriod,
                })}
                disabled={cointegrationMutation.isPending || !pairSymbols.symbolA || !pairSymbols.symbolB}
              >
                {cointegrationMutation.isPending ? (
                  <Loader2 className="h-3 w-3 mr-1 animate-spin" />
                ) : (
                  <GitBranch className="h-3 w-3 mr-1" />
                )}
                공적분 검정
              </Button>
            </div>
          </div>

          {cointegrationMutation.data && (
            <div className="rounded-lg border p-3 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium">
                  {cointegrationMutation.data.symbols?.join(' ↔ ')}
                </span>
                <Badge variant={cointegrationMutation.data.is_cointegrated ? 'default' : 'secondary'}>
                  {cointegrationMutation.data.is_cointegrated ? '공적분 확인 [OK]' : '공적분 미확인'}
                </Badge>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                <div>
                  <span className="text-muted-foreground">p-value</span>
                  <p className={cn('font-mono font-medium', cointegrationMutation.data.p_value < 0.05 ? 'text-green-500' : 'text-red-500')}>
                    {Number(cointegrationMutation.data.p_value ?? 0).toFixed(4)}
                  </p>
                </div>
                <div>
                  <span className="text-muted-foreground">검정 통계량</span>
                  <p className="font-mono font-medium">{Number(cointegrationMutation.data.test_statistic ?? 0).toFixed(4)}</p>
                </div>
                <div>
                  <span className="text-muted-foreground">헤지 비율</span>
                  <p className="font-mono font-medium">{Number(cointegrationMutation.data.hedge_ratio ?? 0).toFixed(4)}</p>
                </div>
                <div>
                  <span className="text-muted-foreground">반감기</span>
                  <p className="font-mono font-medium">{Number(cointegrationMutation.data.half_life ?? 0).toFixed(1)}일</p>
                </div>
                <div>
                  <span className="text-muted-foreground">스프레드 평균</span>
                  <p className="font-mono font-medium">{Number(cointegrationMutation.data.spread_mean ?? 0).toFixed(2)}</p>
                </div>
                <div>
                  <span className="text-muted-foreground">스프레드 표준편차</span>
                  <p className="font-mono font-medium">{Number(cointegrationMutation.data.spread_std ?? 0).toFixed(2)}</p>
                </div>
              </div>
              {cointegrationMutation.data.critical_values && (
                <div className="text-xs">
                  <span className="text-muted-foreground">임계값:</span>
                  <span className="font-mono ml-2">
                    {Object.entries(cointegrationMutation.data.critical_values).map(([k, v]) => `${k}: ${Number(v).toFixed(3)}`).join(' | ')}
                  </span>
                </div>
              )}
            </div>
          )}

          {cointegrationMutation.isError && (
            <p className="text-xs text-destructive">분석 실패: 종목 코드를 확인해 주세요</p>
          )}
        </CardContent>
      </Card>

      {/* Volatility Comparison Tool */}
      <Card>
        <CardHeader className="py-3 px-4">
          <div className="flex items-center gap-2">
            <BarChart3 className="h-4 w-4 text-orange-500" />
            <CardTitle className="text-sm">변동성 비교</CardTitle>
          </div>
          <CardDescription className="text-xs">여러 종목의 변동성을 한눈에 비교합니다</CardDescription>
        </CardHeader>
        <CardContent className="px-4 pb-3 space-y-3">
          <div className="flex items-end gap-2">
            <div className="flex-1">
              <label htmlFor="vol-symbols" className="text-xs text-muted-foreground">종목 (쉼표 구분)</label>
              <Input
                id="vol-symbols"
                className="h-8 text-sm font-mono"
                placeholder="005930, 000660, 035720"
                value={volSymbols}
                onChange={(e) => setVolSymbols(e.target.value)}
              />
            </div>
            <div className="w-24">
              <label htmlFor="vol-period" className="text-xs text-muted-foreground">기간(일)</label>
              <Input
                id="vol-period"
                type="number"
                className="h-8 text-sm"
                value={volPeriod}
                onChange={(e) => setVolPeriod(Number(e.target.value))}
              />
            </div>
            <Button
              size="sm"
              className="h-8"
              disabled={!volSymbols.trim() || volCompareMutation.isPending}
              onClick={() => {
                const symbols = volSymbols.split(',').map(s => s.trim().toUpperCase()).filter(Boolean)
                volCompareMutation.mutate({ symbols, periodDays: volPeriod })
              }}
            >
              {volCompareMutation.isPending ? <Loader2 className="h-3 w-3 animate-spin" /> : '비교'}
            </Button>
          </div>

          {volCompareMutation.data?.results && volCompareMutation.data.results.length > 0 && (
            <div className="space-y-2">
              {volCompareMutation.data.results.map((r) => (
                <div key={r.symbol} className="flex items-center gap-3 text-xs">
                  <StockLabel symbol={r.symbol} className="font-medium w-20 truncate" />
                  <div className="flex-1 bg-muted rounded-full h-4 overflow-hidden">
                    <div
                      className="h-full bg-orange-500 rounded-full transition-all"
                      style={{ width: `${Math.min(r.percentile, 100)}%` }}
                    />
                  </div>
                  <span className="font-mono w-16 text-right">{Number(r.volatility * 100).toFixed(1)}%</span>
                  <Badge variant={percentileVariant(r.percentile)} className="text-[10px] w-14 justify-center">
                    P{Number(r.percentile).toFixed(0)}
                  </Badge>
                </div>
              ))}
            </div>
          )}

          {volCompareMutation.isError && (
            <p className="text-xs text-destructive">비교 실패: 종목 코드를 확인해 주세요</p>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
