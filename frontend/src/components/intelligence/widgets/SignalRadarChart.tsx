'use client'

/**
 * SignalRadarChart — Visualizes 6 ensemble signal components as a SVG radar chart.
 * Components: ML, Timeseries, Anomaly, Technical, Supply/Demand, Sentiment
 */

import { useMemo } from 'react'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { CardSkeleton } from '@/components/ui/skeletons'
import { cn, formatStockLabel } from '@/lib/utils'
import { useStockNames } from '@/lib/hooks/use-queries'
import { usePredictionScore } from '@/lib/hooks/use-prediction-queries'

interface SignalRadarChartProps {
  symbol: string
}

const SIGNAL_LABELS = [
  { key: 'ml_score', label: 'ML', color: '#3b82f6' },
  { key: 'timeseries_score', label: '시계열', color: '#8b5cf6' },
  { key: 'anomaly_score', label: '이상치', color: '#ef4444' },
  { key: 'technical_score', label: '기술적', color: '#f59e0b' },
  { key: 'supply_demand_score', label: '수급', color: '#10b981' },
  { key: 'sentiment_score', label: '감성', color: '#ec4899' },
] as const

const CX = 120
const CY = 120
const R = 90
const LEVELS = 5

function polarToXY(angleDeg: number, radius: number): [number, number] {
  const rad = (angleDeg - 90) * (Math.PI / 180)
  return [CX + radius * Math.cos(rad), CY + radius * Math.sin(rad)]
}

export default function SignalRadarChart({ symbol }: SignalRadarChartProps) {
  const isValidSymbol = /^\d{6}$/.test(symbol)
  const { data: score, isLoading } = usePredictionScore(symbol, {
    enabled: isValidSymbol,
    staleTime: 300_000,
  })
  const { data: nameMap } = useStockNames(isValidSymbol ? [symbol] : [])

  const chartPoints = useMemo(() => {
    if (!score) return null
    const angleStep = 360 / SIGNAL_LABELS.length
    return SIGNAL_LABELS.map((sig, i) => {
      const rawScore = Number(score[sig.key as keyof typeof score] ?? 0)
      // Normalize to 0-1 range (scores are typically 0-100 or 0-1)
      const normalized = rawScore > 1 ? rawScore / 100 : rawScore
      const clamped = Math.max(0, Math.min(1, normalized))
      const angle = i * angleStep
      const [x, y] = polarToXY(angle, R * clamped)
      return { ...sig, score: rawScore, normalized: clamped, angle, x, y }
    })
  }, [score])

  if (!isValidSymbol) return null
  if (isLoading) return <CardSkeleton className="h-64" />
  if (!chartPoints || !score) return null

  const polygonPoints = chartPoints.map(p => `${p.x},${p.y}`).join(' ')
  const angleStep = 360 / SIGNAL_LABELS.length

  return (
    <Card>
      <CardHeader className="py-3 px-4">
        <CardTitle className="text-sm flex items-center gap-1.5">
          앙상블 신호 레이더
        </CardTitle>
        <CardDescription className="text-xs">
          {formatStockLabel(nameMap?.[symbol], symbol)} — 종합 {Number(score.total_score ?? 0).toFixed(1)}점
          {score.action && (
            <Badge variant={score.action === 'buy' ? 'default' : score.action === 'sell' ? 'destructive' : 'secondary'} className="text-[9px] ml-1.5">
              {score.action === 'buy' ? '매수' : score.action === 'sell' ? '매도' : '관망'}
            </Badge>
          )}
        </CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-4 flex flex-col items-center">
        <svg viewBox="0 0 240 240" className="w-full max-w-[280px] h-auto">
          {/* Grid levels */}
          {Array.from({ length: LEVELS }, (_, lvl) => {
            const levelR = R * ((lvl + 1) / LEVELS)
            const pts = SIGNAL_LABELS.map((_, i) => {
              const [px, py] = polarToXY(i * angleStep, levelR)
              return `${px},${py}`
            }).join(' ')
            return (
              <polygon
                key={lvl}
                points={pts}
                fill="none"
                stroke="currentColor"
                strokeOpacity={0.12}
                strokeWidth="0.5"
              />
            )
          })}

          {/* Axis lines */}
          {SIGNAL_LABELS.map((_, i) => {
            const [ex, ey] = polarToXY(i * angleStep, R)
            return (
              <line key={i} x1={CX} y1={CY} x2={ex} y2={ey} stroke="currentColor" strokeOpacity={0.1} strokeWidth="0.5" />
            )
          })}

          {/* Data polygon */}
          <polygon
            points={polygonPoints}
            fill="hsl(var(--primary))"
            fillOpacity={0.15}
            stroke="hsl(var(--primary))"
            strokeWidth="2"
            strokeLinejoin="round"
          />

          {/* Data points and labels */}
          {chartPoints.map(p => (
            <g key={p.key}>
              <circle cx={p.x} cy={p.y} r="4" fill={p.color} stroke="white" strokeWidth="1.5">
                <title>{p.label}: {p.score > 1 ? Number(p.score).toFixed(1) : Number(p.score * 100).toFixed(1)}%</title>
              </circle>
              {/* Axis labels */}
              {(() => {
                const [lx, ly] = polarToXY(p.angle, R + 18)
                return (
                  <text
                    x={lx}
                    y={ly}
                    textAnchor="middle"
                    dominantBaseline="central"
                    className="fill-muted-foreground"
                    fontSize="9"
                  >
                    {p.label}
                  </text>
                )
              })()}
            </g>
          ))}
        </svg>

        {/* Score breakdown table */}
        <div className="grid grid-cols-3 gap-2 mt-3 w-full max-w-[280px]">
          {chartPoints.map(p => (
            <div key={p.key} className="flex items-center gap-1.5 text-[10px]">
              <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: p.color }} />
              <span className="text-muted-foreground">{p.label}</span>
              <span className={cn('ml-auto font-medium tabular-nums', p.normalized >= 0.6 ? 'text-green-500' : p.normalized >= 0.4 ? 'text-yellow-500' : 'text-red-500')}>
                {p.score > 1 ? Number(p.score).toFixed(0) : Number(p.score * 100).toFixed(0)}
              </span>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  )
}
