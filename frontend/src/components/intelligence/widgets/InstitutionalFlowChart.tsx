'use client'

/**
 * InstitutionalFlowChart — Displays institutional/foreign investor flow trends.
 * Uses useInstitutionalFlow hook.
 */

import { useMemo } from 'react'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { CardSkeleton } from '@/components/ui/skeletons'
import { cn, formatStockLabel } from '@/lib/utils'
import { BarChart3 } from 'lucide-react'
import { useStockNames } from '@/lib/hooks/use-queries'
import { useInstitutionalFlow } from '@/lib/hooks/use-market-queries'

interface InstitutionalFlowChartProps {
  symbol: string
  days?: number
}

export default function InstitutionalFlowChart({ symbol, days = 30 }: InstitutionalFlowChartProps) {
  const valid = /^\d{6}$/.test(symbol)
  const { data: flowData, isLoading } = useInstitutionalFlow(valid ? symbol : undefined, days, {
    enabled: valid,
    staleTime: 300_000,
  })
  const { data: nameMap } = useStockNames(valid ? [symbol] : [])

  const chartBars = useMemo(() => {
    if (!flowData?.flows?.length) return null
    return flowData.flows.map((d) => ({
      date: d.date,
      inst: d.institutions || 0,
      foreign: d.foreigners || 0,
      individual: d.individuals || 0,
    }))
  }, [flowData])

  if (!valid) return null
  if (isLoading) return <CardSkeleton className="h-48" />
  if (!flowData) return null

  const netFlow = flowData.net_flow ?? 0
  const hasDaily = chartBars && chartBars.length > 0

  // Compute totals from flows
  const totalInst = flowData.flows?.reduce((s, f) => s + (f.institutions || 0), 0) ?? 0
  const totalForeign = flowData.flows?.reduce((s, f) => s + (f.foreigners || 0), 0) ?? 0
  const totalIndividual = flowData.flows?.reduce((s, f) => s + (f.individuals || 0), 0) ?? 0

  return (
    <Card>
      <CardHeader className="py-3 px-4">
        <div className="flex items-center justify-between">
          <div>
            <CardTitle className="text-sm flex items-center gap-1.5">
              <BarChart3 className="h-4 w-4 text-primary" /> 수급 동향
            </CardTitle>
            <CardDescription className="text-xs">
              {formatStockLabel(nameMap?.[symbol], symbol)} — 최근 {days}일
            </CardDescription>
          </div>
          <Badge variant={netFlow >= 0 ? 'default' : 'destructive'} className="text-[10px]">
            순매수 {netFlow >= 0 ? '+' : ''}{netFlow.toLocaleString()}
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="px-4 pb-3">
        {/* Summary stats */}
        <div className="grid grid-cols-3 gap-2 mb-3">
          <div className="text-center">
            <span className="text-[10px] text-muted-foreground">기관 순매수</span>
            <p className={cn('text-xs font-medium tabular-nums', totalInst >= 0 ? 'text-green-500' : 'text-red-500')}>
              {totalInst.toLocaleString()}
            </p>
          </div>
          <div className="text-center">
            <span className="text-[10px] text-muted-foreground">외인 순매수</span>
            <p className={cn('text-xs font-medium tabular-nums', totalForeign >= 0 ? 'text-green-500' : 'text-red-500')}>
              {totalForeign.toLocaleString()}
            </p>
          </div>
          <div className="text-center">
            <span className="text-[10px] text-muted-foreground">개인 순매수</span>
            <p className={cn('text-xs font-medium tabular-nums', totalIndividual >= 0 ? 'text-green-500' : 'text-red-500')}>
              {totalIndividual.toLocaleString()}
            </p>
          </div>
        </div>

        {/* Daily flow bars */}
        {hasDaily && (
          <div className="flex items-end gap-px h-16">
            {chartBars.map((bar) => {
              const total = bar.inst + bar.foreign
              const maxAbs = Math.max(...chartBars.map((b: typeof bar) => Math.abs(b.inst + b.foreign)), 1)
              const pct = Math.abs(total) / maxAbs
              return (
                <div
                  key={bar.date}
                  className={cn('flex-1 rounded-t transition-all', total >= 0 ? 'bg-green-500/70' : 'bg-red-500/70')}
                  style={{ height: `${Math.max(pct * 100, 4)}%` }}
                  title={`${bar.date}: 기관 ${bar.inst.toLocaleString()}, 외인 ${bar.foreign.toLocaleString()}`}
                />
              )
            })}
          </div>
        )}
      </CardContent>
    </Card>
  )
}
