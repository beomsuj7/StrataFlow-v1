'use client'

import { useState, useMemo } from 'react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Badge } from '@/components/ui/badge'
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from '@/components/ui/select'
import { cn, formatCurrency, formatPercent } from '@/lib/utils'
import { Calculator, TrendingUp, TrendingDown, AlertTriangle, Loader2 } from 'lucide-react'
import { useCalculatePositionSize, useUnifiedPositions } from '@/lib/hooks/use-queries'
import toast from 'react-hot-toast'

export function PositionSizingPanel() {
  const { accountSummary: kisAcct } = useUnifiedPositions()
  const [winRate, setWinRate] = useState('55')
  const [rrRatio, setRrRatio] = useState('2.0')
  const [accountBalance, setAccountBalance] = useState('')
  const [kellyMode, setKellyMode] = useState<'full' | 'half' | 'quarter'>('half')

  const effectiveBalance = accountBalance || String(kisAcct.cashBalance > 0 ? kisAcct.cashBalance : 10000000)

  const calculateMutation = useCalculatePositionSize()

  const handleCalculate = () => {
    calculateMutation.mutate({
      win_rate: parseFloat(winRate) / 100,
      risk_reward_ratio: parseFloat(rrRatio),
      account_balance: parseInt(effectiveBalance, 10),
      kelly_mode: kellyMode,
    }, {
      onError: (err) => {
        toast.error(`계산 실패: ${err.message}`)
      },
    })
  }

  const result = calculateMutation.data

  return (
    <div className="space-y-6" data-testid="position-sizing-panel">
      <div>
        <h2 className="text-lg font-semibold flex items-center gap-2">
          <Calculator className="h-5 w-5" />
          Kelly Criterion 포지션 사이징
        </h2>
        <p className="text-sm text-muted-foreground">
          승률과 위험/보상 비율 기반 최적 포지션 크기 계산
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Input Form */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base">파라미터 입력</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="win-rate">승률 (%)</Label>
              <Input
                id="win-rate"
                type="number"
                value={winRate}
                onChange={(e) => setWinRate(e.target.value)}
                min="1" max="99" step="1"
                data-testid="ps-win-rate"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="rr-ratio">위험/보상 비율 (R:R)</Label>
              <Input
                id="rr-ratio"
                type="number"
                value={rrRatio}
                onChange={(e) => setRrRatio(e.target.value)}
                min="0.1" step="0.1"
                data-testid="ps-rr-ratio"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="account-balance">계좌 잔고 (W)</Label>
              <Input
                id="account-balance"
                type="number"
                value={accountBalance}
                onChange={(e) => setAccountBalance(e.target.value)}
                placeholder={String(kisAcct.cashBalance > 0 ? kisAcct.cashBalance : 10000000)}
                min="0" step="100000"
                data-testid="ps-account-balance"
              />
            </div>
            <div className="space-y-2">
              <Label>Kelly 모드</Label>
              <Select value={kellyMode} onValueChange={(v) => setKellyMode(v as any)}>
                <SelectTrigger data-testid="ps-kelly-mode">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="full">Full Kelly (공격적)</SelectItem>
                  <SelectItem value="half">Half Kelly (권장)</SelectItem>
                  <SelectItem value="quarter">Quarter Kelly (보수적)</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <Button
              onClick={handleCalculate}
              disabled={calculateMutation.isPending}
              className="w-full"
              data-testid="ps-calculate"
            >
              {calculateMutation.isPending ? (
                <Loader2 className="h-4 w-4 mr-2 animate-spin" />
              ) : (
                <Calculator className="h-4 w-4 mr-2" />
              )}
              포지션 크기 계산
            </Button>
          </CardContent>
        </Card>

        {/* Results */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base">계산 결과</CardTitle>
            {result && (
              <CardDescription>
                신뢰도:{' '}
                <Badge variant={
                  result.confidence_level === 'high' ? 'default' :
                  result.confidence_level === 'medium' ? 'secondary' : 'destructive'
                }>
                  {result.confidence_level === 'high' ? '높음' :
                   result.confidence_level === 'medium' ? '보통' : '낮음'}
                </Badge>
              </CardDescription>
            )}
          </CardHeader>
          <CardContent>
            {!result ? (
              <div className="flex items-center justify-center h-48 text-sm text-muted-foreground">
                파라미터를 입력하고 계산 버튼을 누르세요
              </div>
            ) : (
              <div className="space-y-4">
                {/* Main Result */}
                <div className="p-4 rounded-lg bg-primary/10 border border-primary/20 text-center">
                  <p className="text-sm text-muted-foreground">권장 포지션 크기</p>
                  <p className="text-3xl font-bold text-primary">
                    {Number(result.recommended_size_pct).toFixed(1)}%
                  </p>
                  <p className="text-sm text-muted-foreground">
                    투입 자본: {formatCurrency(result.capital_to_risk)}
                  </p>
                </div>

                {/* Kelly Details */}
                <div className="grid grid-cols-2 gap-3">
                  <div className="p-3 rounded-lg bg-muted/50">
                    <p className="text-xs text-muted-foreground">Kelly Fraction</p>
                    <p className="text-lg font-bold">{Number(result.kelly_fraction * 100).toFixed(1)}%</p>
                  </div>
                  <div className="p-3 rounded-lg bg-muted/50">
                    <p className="text-xs text-muted-foreground">Edge</p>
                    <p className={cn('text-lg font-bold',
                      result.edge > 0 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
                    )}>
                      {result.edge > 0 ? '+' : ''}{Number(result.edge * 100).toFixed(2)}%
                    </p>
                  </div>
                </div>

                {/* Mode Comparison */}
                {result.comparison && (
                  <div className="space-y-2">
                    <p className="text-sm font-medium">모드 비교</p>
                    {(['full', 'half', 'quarter'] as const).map((mode) => {
                      const comp = result.comparison[mode]
                      if (!comp) return null
                      return (
                        <div key={mode} className={cn(
                          'flex items-center justify-between p-2 rounded-md border text-sm',
                          mode === kellyMode && 'bg-primary/5 border-primary/30'
                        )}>
                          <span className="font-medium">
                            {mode === 'full' ? 'Full' : mode === 'half' ? 'Half' : 'Quarter'} Kelly
                            {mode === kellyMode && <Badge variant="secondary" className="ml-2 text-[10px]">선택</Badge>}
                          </span>
                          <span className="tabular-nums">
                            {Number(comp.recommended_size_pct).toFixed(1)}% {'->'}  {formatCurrency(comp.capital_to_risk)}
                          </span>
                        </div>
                      )
                    })}
                  </div>
                )}

                {/* Warning for negative edge */}
                {result.edge <= 0 && (
                  <div className="flex items-start gap-2 p-3 rounded-lg bg-destructive/10 border border-destructive/30 text-sm text-destructive">
                    <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0" />
                    <span>Edge가 음수입니다. 이 전략으로는 장기 수익이 어렵습니다. 승률 또는 R:R 비율을 개선하세요.</span>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
