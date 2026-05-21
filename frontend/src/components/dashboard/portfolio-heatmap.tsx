'use client'

import { useMemo, useState, useCallback } from 'react'
import { useRouter } from 'next/navigation'
import Link from 'next/link'
import { cn, formatStockLabel, kisNum } from '@/lib/utils'
import { Treemap, ResponsiveContainer, Tooltip as RechartsTooltip } from 'recharts'
import { useTradingStore } from '@/stores/trading-store'
import { Briefcase } from 'lucide-react'

interface HeatmapCell {
  symbol: string
  name?: string
  value: number
  change: number
  changePercent: number
  size: number // 0-100 percentage of total
}

interface PortfolioHeatmapProps {
  data: HeatmapCell[]
  loading?: boolean
  className?: string
}

// Color scale based on change percentage
function getHexColor(changePercent: number): string {
  if (changePercent > 5) return '#16a34a'  // green-600
  if (changePercent > 2) return '#22c55e'  // green-500
  if (changePercent > 0) return '#4ade80'  // green-400
  if (changePercent === 0) return '#6b7280' // gray-500
  if (changePercent > -2) return '#f87171' // red-400
  if (changePercent > -5) return '#ef4444' // red-500
  return '#dc2626' // red-600
}

// Custom Treemap cell renderer
function TreemapCell(props: any) {
  const { x, y, width, height, symbol, name, changePercent, depth, index, onClick } = props
  if (depth !== 1 || width < 2 || height < 2) return null

  const fill = getHexColor(changePercent ?? 0)
  const isLarge = width > 60 && height > 40
  const isMedium = width > 35 && height > 25

  return (
    <g
      onClick={() => onClick?.(symbol)}
      style={{ cursor: 'pointer' }}
      role="button"
      aria-label={`${formatStockLabel(name, symbol)}: ${changePercent >= 0 ? '+' : ''}${kisNum(changePercent).toFixed(1)}%`}
    >
      <rect
        x={x}
        y={y}
        width={width}
        height={height}
        fill={fill}
        stroke="var(--background, #fff)"
        strokeWidth={2}
        rx={4}
        className="transition-opacity hover:opacity-80"
      />
      {isMedium && (
        <>
          <text
            x={x + width / 2}
            y={y + height / 2 - (isLarge ? 8 : 0)}
            textAnchor="middle"
            dominantBaseline="central"
            fill="#fff"
            fontSize={isLarge ? 13 : 10}
            fontWeight="bold"
          >
            {formatStockLabel(name, symbol)}
          </text>
          {isLarge && (
            <>
              <text
                x={x + width / 2}
                y={y + height / 2 + 10}
                textAnchor="middle"
                dominantBaseline="central"
                fill="#fff"
                fontSize={11}
                fontWeight="500"
              >
                {changePercent >= 0 ? '+' : ''}{kisNum(changePercent).toFixed(1)}%
              </text>
              {width > 80 && height > 55 && name && (
                <text
                  x={x + width / 2}
                  y={y + height / 2 + 25}
                  textAnchor="middle"
                  dominantBaseline="central"
                  fill="rgba(255,255,255,0.7)"
                  fontSize={9}
                >
                  <title>{name}</title>
                  {name.length > 8 ? name.slice(0, 8) + '…' : name}
                </text>
              )}
            </>
          )}
        </>
      )}
    </g>
  )
}

// Custom tooltip for recharts
function CustomTooltip({ active, payload }: any) {
  if (!active || !payload?.[0]) return null
  const d = payload[0].payload
  return (
    <div className="rounded-lg border bg-popover p-3 shadow-md text-popover-foreground">
      <p className="font-semibold">{formatStockLabel(d.name, d.symbol)}</p>
      <p className="text-sm">평가금: ₩{Math.round(d.value ?? 0).toLocaleString()}</p>
      <p className="text-sm">
        변동: {d.change >= 0 ? '+' : ''}₩{Math.round(d.change ?? 0).toLocaleString()}
        {' '}({d.changePercent >= 0 ? '+' : ''}{kisNum(d.changePercent).toFixed(2)}%)
      </p>
      <p className="text-xs text-muted-foreground">{kisNum(d.size).toFixed(1)}% (비중)</p>
    </div>
  )
}

export function PortfolioHeatmap({ data, loading = false, className }: PortfolioHeatmapProps) {
  const router = useRouter()
  const setSelectedSymbol = useTradingStore((s) => s.setSelectedSymbol)

  const treemapData = useMemo(() => {
    return data.map(d => ({
      ...d,
      // recharts Treemap uses 'value' or a dataKey for sizing — we use 'size' field
      treemapValue: Math.max(d.size, 0.1), // avoid 0 which breaks layout
    }))
  }, [data])

  const handleCellClick = useCallback((symbol: string) => {
    setSelectedSymbol(symbol)
    router.push('/terminal')
  }, [setSelectedSymbol, router])

  if (loading) {
    return (
      <div data-testid="portfolio-heatmap" className={cn('rounded-lg border bg-card p-6', className)}>
        <div className="animate-pulse space-y-4">
          <div className="h-5 w-48 bg-muted rounded" />
          <div className="grid grid-cols-4 gap-2">
            {[...Array(12)].map((_, i) => (
              <div
                key={i}
                className="aspect-square bg-muted rounded"
                style={{ opacity: 0.5 + (i % 3) * 0.15 }}
              />
            ))}
          </div>
        </div>
      </div>
    )
  }

  if (data.length === 0) {
    return (
      <div data-testid="portfolio-heatmap" className={cn('rounded-lg border bg-card p-6', className)}>
        <h3 className="text-lg font-semibold mb-4">포트폴리오 트리맵</h3>
        <div className="flex flex-col items-center justify-center h-64 text-muted-foreground gap-2">
          <Briefcase className="h-8 w-8 opacity-40" />
          <p>표시할 포지션이 없습니다</p>
          <Link href="/terminal" className="text-primary hover:underline text-xs font-medium">거래하러 가기</Link>
        </div>
      </div>
    )
  }

  return (
    <div data-testid="portfolio-heatmap" className={cn('rounded-lg border bg-card p-6', className)}>
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold">포트폴리오 트리맵</h3>
        <div className="flex items-center space-x-2 text-xs">
          <span className="text-muted-foreground">면적 = 비중</span>
          <span className="text-muted-foreground">•</span>
          <span className="text-muted-foreground">색상 = 수익률</span>
        </div>
      </div>

      <div className="h-56 sm:h-64 md:h-80" role="img" aria-label="포트폴리오 종목별 수익률 트리맵">
        <ResponsiveContainer width="100%" height="100%">
          <Treemap
            data={treemapData}
            dataKey="treemapValue"
            stroke="none"
            content={<TreemapCell onClick={handleCellClick} />}
            isAnimationActive={false}
          >
            <RechartsTooltip content={<CustomTooltip />} />
          </Treemap>
        </ResponsiveContainer>
      </div>

      {/* Legend */}
      <div className="mt-4 flex items-center justify-center space-x-4 text-xs">
        <div className="flex items-center space-x-1.5">
          <div className="h-3 w-3 rounded" style={{ backgroundColor: '#22c55e' }} />
          <span className="text-muted-foreground">수익</span>
        </div>
        <div className="flex items-center space-x-1.5">
          <div className="h-3 w-3 rounded" style={{ backgroundColor: '#6b7280' }} />
          <span className="text-muted-foreground">보합</span>
        </div>
        <div className="flex items-center space-x-1.5">
          <div className="h-3 w-3 rounded" style={{ backgroundColor: '#ef4444' }} />
          <span className="text-muted-foreground">손실</span>
        </div>
      </div>
    </div>
  )
}
