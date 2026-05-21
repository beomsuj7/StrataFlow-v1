'use client'

import { useState } from 'react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Badge } from '@/components/ui/badge'
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from '@/components/ui/select'
import { formatCurrency } from '@/lib/utils'
import { Cpu, Loader2, Play, Clock } from 'lucide-react'
import { useBotAlgorithms, useSimulateExecution } from '@/lib/hooks/use-queries'
import { useLsExpectedVolume } from '@/lib/hooks/use-ls-queries'
import { useTradingStore } from '@/stores/trading-store'
import { useRealtimeStore } from '@/stores/realtime-store'
import { useUserSettingsStore } from '@/stores/user-settings-store'
import type { AlgorithmInfo, ExecutionSlice } from '@/lib/api/bot'
import toast from 'react-hot-toast'

export function AlgoExecutionPanel() {
  const selectedSymbol = useTradingStore((s) => s.selectedSymbol)
  const realtimePrice = useRealtimeStore((s) => s.prices[selectedSymbol])
  const defaultQuantity = useUserSettingsStore((s) => s.defaultOrderQuantity)

  const [selectedAlgo, setSelectedAlgo] = useState<string>('twap')
  const [symbol, setSymbol] = useState(selectedSymbol)
  const [side, setSide] = useState<'BUY' | 'SELL'>('BUY')
  const [quantity, setQuantity] = useState(String(defaultQuantity))
  const [price, setPrice] = useState(realtimePrice ? String(realtimePrice.price) : '')
  const [duration, setDuration] = useState('60')

  const { data: algorithms, isLoading: algosLoading } = useBotAlgorithms()
  const { data: expectedVolume } = useLsExpectedVolume({ enabled: selectedAlgo === 'vwap', staleTime: 60_000 })
  const expectedVolumeRows = Array.isArray(expectedVolume) ? expectedVolume : (expectedVolume as Record<string, unknown>)?.output1 ? (expectedVolume as Record<string, unknown[]>).output1 : []
  const matchingVolume = (expectedVolumeRows as Record<string, string>[]).find(r => (r.shcode || r.symbol) === symbol)

  const simulateMutation = useSimulateExecution()

  const result = simulateMutation.data

  return (
    <div className="space-y-6" data-testid="algo-execution-panel">
      <div>
        <h2 className="text-lg font-semibold flex items-center gap-2">
          <Cpu className="h-5 w-5" />
          알고리즘 실행 시뮬레이터
        </h2>
        <p className="text-sm text-muted-foreground">
          TWAP/VWAP/Iceberg/Smart 알고리즘으로 대량 주문 분할 실행 시뮬레이션
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Configuration */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base">알고리즘 설정</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {/* Algorithm Selection */}
            <div className="space-y-2">
              <Label>실행 알고리즘</Label>
              {algosLoading ? (
                <div className="flex items-center gap-2 text-sm text-muted-foreground">
                  <Loader2 className="h-4 w-4 animate-spin" /> 로딩 중...
                </div>
              ) : (
                <div className="grid grid-cols-2 gap-2">
                  {(algorithms?.algorithms || []).map((algo: AlgorithmInfo) => (
                    <Button
                      key={algo.id}
                      variant={selectedAlgo === algo.id ? 'default' : 'outline'}
                      className="h-auto py-3 flex-col"
                      onClick={() => setSelectedAlgo(algo.id)}
                      data-testid={`algo-select-${algo.id}`}
                    >
                      <span className="font-medium">{algo.name}</span>
                      <span className="text-[10px] opacity-80 mt-0.5">{algo.description}</span>
                    </Button>
                  ))}
                  {(!algorithms?.algorithms || algorithms.algorithms.length === 0) && (
                    <>
                      {['twap', 'vwap', 'iceberg', 'smart'].map((id) => (
                        <Button
                          key={id}
                          variant={selectedAlgo === id ? 'default' : 'outline'}
                          onClick={() => setSelectedAlgo(id)}
                        >
                          {id.toUpperCase()}
                        </Button>
                      ))}
                    </>
                  )}
                </div>
              )}
            </div>

            {/* Order Parameters */}
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-2">
                <Label htmlFor="algo-symbol">종목 코드</Label>
                <Input id="algo-symbol" value={symbol} onChange={(e) => setSymbol(e.target.value)} data-testid="algo-symbol" />
              </div>
              <div className="space-y-2">
                <Label>매매 구분</Label>
                <Select value={side} onValueChange={(v) => setSide(v as any)}>
                  <SelectTrigger data-testid="algo-side">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="BUY">매수</SelectItem>
                    <SelectItem value="SELL">매도</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-2">
                <Label htmlFor="algo-qty">총 수량</Label>
                <Input id="algo-qty" type="number" value={quantity} onChange={(e) => setQuantity(e.target.value)} data-testid="algo-quantity" />
              </div>
              <div className="space-y-2">
                <Label htmlFor="algo-price">현재가 (W)</Label>
                <Input id="algo-price" type="number" value={price} onChange={(e) => setPrice(e.target.value)} data-testid="algo-price" />
              </div>
            </div>

            <div className="space-y-2">
              <Label htmlFor="algo-duration">실행 시간 (분)</Label>
              <Input id="algo-duration" type="number" value={duration} onChange={(e) => setDuration(e.target.value)} min="1" data-testid="algo-duration" />
            </div>

            {/* VWAP: LS 예상 거래량 참조 */}
            {selectedAlgo === 'vwap' && matchingVolume && (
              <div className="p-2 rounded-md border border-indigo-200 bg-indigo-50/30 dark:border-indigo-800 dark:bg-indigo-950/20 text-xs space-y-1">
                <div className="font-medium text-indigo-600 dark:text-indigo-400">LS 예상 거래량 (VWAP 참조)</div>
                <div className="grid grid-cols-2 gap-1">
                  {matchingVolume.hname && <div>종목: <span className="font-semibold">{matchingVolume.hname}</span></div>}
                  {matchingVolume.volume && <div>예상 거래량: <span className="font-mono font-semibold">{Number(matchingVolume.volume).toLocaleString()}</span></div>}
                  {matchingVolume.price && <div>예상가: <span className="font-mono">{Number(matchingVolume.price).toLocaleString()}</span></div>}
                  {matchingVolume.rate && <div>등락률: <span className="font-mono">{matchingVolume.rate}%</span></div>}
                </div>
              </div>
            )}

            <Button
              onClick={() => simulateMutation.mutate({
                algorithm: selectedAlgo as any,
                symbol,
                side,
                total_quantity: Number.parseInt(quantity, 10),
                current_price: Number.parseFloat(price),
                duration_minutes: Number.parseInt(duration, 10),
              }, {
                onError: (err) => {
                  toast.error(`시뮬레이션 실패: ${err instanceof Error ? err.message : '알 수 없는 오류'}`)
                },
              })}
              disabled={simulateMutation.isPending}
              className="w-full"
              data-testid="algo-simulate"
            >
              {simulateMutation.isPending ? (
                <Loader2 className="h-4 w-4 mr-2 animate-spin" />
              ) : (
                <Play className="h-4 w-4 mr-2" />
              )}
              시뮬레이션 실행
            </Button>
          </CardContent>
        </Card>

        {/* Results */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base">시뮬레이션 결과</CardTitle>
            {result && (
              <CardDescription>
                {result.algorithm.toUpperCase()} -- {result.num_slices}개 슬라이스
              </CardDescription>
            )}
          </CardHeader>
          <CardContent>
            {result ? (
              <div className="space-y-4">
                {/* Summary */}
                <div className="grid grid-cols-3 gap-3">
                  <div className="p-3 rounded-lg bg-muted/50 text-center">
                    <p className="text-xs text-muted-foreground">총 수량</p>
                    <p className="text-lg font-bold">{result.total_quantity.toLocaleString()}</p>
                  </div>
                  <div className="p-3 rounded-lg bg-muted/50 text-center">
                    <p className="text-xs text-muted-foreground">슬라이스</p>
                    <p className="text-lg font-bold">{result.num_slices}</p>
                  </div>
                  <div className="p-3 rounded-lg bg-muted/50 text-center">
                    <p className="text-xs text-muted-foreground">예상 총액</p>
                    <p className="text-lg font-bold">{formatCurrency(result.total_estimated_value)}</p>
                  </div>
                </div>

                {/* Slice Table */}
                <div className="max-h-[300px] overflow-auto rounded-md border">
                  <table className="w-full text-xs">
                    <thead className="sticky top-0 bg-background border-b">
                      <tr className="text-muted-foreground">
                        <th className="text-center p-2">#</th>
                        <th className="text-center p-2">
                          <Clock className="h-3 w-3 inline mr-1" />시간
                        </th>
                        <th className="text-right p-2">수량</th>
                        <th className="text-right p-2">가격</th>
                        <th className="text-left p-2">유형</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.slices.map((slice: ExecutionSlice) => (
                        <tr key={slice.slice_number} className="border-b hover:bg-muted/50">
                          <td className="text-center p-2 font-medium">{slice.slice_number}</td>
                          <td className="text-center p-2 text-muted-foreground font-mono">
                            {new Date(slice.execution_time).toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' })}
                          </td>
                          <td className="text-right p-2 tabular-nums font-medium">{slice.quantity.toLocaleString()}</td>
                          <td className="text-right p-2 tabular-nums">
                            {slice.price ? `₩${slice.price.toLocaleString()}` : '시장가'}
                          </td>
                          <td className="text-left p-2">
                            <Badge variant="outline" className="text-[10px]">{slice.order_type}</Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : (
              <div className="flex items-center justify-center h-48 text-sm text-muted-foreground">
                파라미터를 설정하고 시뮬레이션을 실행하세요
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
