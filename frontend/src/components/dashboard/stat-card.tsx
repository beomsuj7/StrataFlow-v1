'use client'

import { useEffect, useState, useRef } from 'react'
import { cn } from '@/lib/utils'
import { TrendingUp, TrendingDown } from 'lucide-react'

interface StatCardProps {
  title: string
  value: string | number
  change?: number
  changePercent?: number
  prefix?: string
  suffix?: string
  icon?: React.ReactNode
  trend?: 'up' | 'down' | 'neutral'
  loading?: boolean
  className?: string
}

export function StatCard({
  title,
  value,
  change,
  changePercent,
  prefix = '',
  suffix = '',
  icon,
  trend,
  loading = false,
  className,
}: StatCardProps) {
  const numericValue = typeof value === 'number'
    ? (Number.isFinite(value) ? value : 0)
    : parseFloat(value.toString().replace(/[^0-9.-]/g, '')) || 0;
  const prevValueRef = useRef(numericValue)
  const [displayValue, setDisplayValue] = useState(numericValue)
  const isFirstMount = useRef(true)

  // Animated counter: animate from previous value to new value (not from 0)
  useEffect(() => {
    if (loading || isNaN(numericValue)) return

    // Skip animation on first mount -- show the value immediately
    if (isFirstMount.current) {
      isFirstMount.current = false
      setDisplayValue(numericValue)
      prevValueRef.current = numericValue
      return
    }

    const startValue = prevValueRef.current
    const diff = numericValue - startValue
    // Skip animation for tiny or zero changes
    if (Math.abs(diff) < 0.01) {
      setDisplayValue(numericValue)
      prevValueRef.current = numericValue
      return
    }

    const duration = 600
    const steps = 30
    let step = 0

    const timer = setInterval(() => {
      step++
      if (step >= steps) {
        setDisplayValue(numericValue)
        prevValueRef.current = numericValue
        clearInterval(timer)
      } else {
        // Ease-out animation
        const progress = 1 - Math.pow(1 - step / steps, 3)
        setDisplayValue(startValue + diff * progress)
      }
    }, duration / steps)

    return () => clearInterval(timer)
  }, [numericValue, loading])

  // Auto-detect trend from change if not provided
  const autoTrend = trend || (change !== undefined && change !== 0 
    ? change > 0 ? 'up' : 'down' 
    : 'neutral')

  const trendColor = {
    up: 'text-green-500 dark:text-green-400',
    down: 'text-red-500 dark:text-red-400',
    neutral: 'text-muted-foreground',
  }[autoTrend]

  if (loading) {
    return (
      <div className={cn('rounded-lg border bg-card p-6', className)}>
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-medium text-muted-foreground">{title}</h3>
          {icon && <div className="text-muted-foreground">{icon}</div>}
        </div>
        <div className="animate-pulse space-y-3 mt-3">
          <div className="h-8 w-32 bg-muted rounded" />
          <div className="h-3 w-40 bg-muted rounded" />
        </div>
      </div>
    )
  }

  return (
    <div data-testid="stat-card" className={cn('rounded-lg border bg-card p-6 transition-all hover:shadow-lg', className)}>
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium text-muted-foreground">{title}</h3>
        {icon && <div className="text-muted-foreground">{icon}</div>}
      </div>
      
      <div className="mt-3" aria-live="polite" aria-atomic="true">
        <p className="text-xl sm:text-2xl lg:text-3xl font-bold tabular-nums truncate">{prefix}{typeof value === 'number' ? displayValue.toLocaleString('ko-KR', { maximumFractionDigits: 0 }) : value}{suffix}</p>
      </div>

      {(change !== undefined || changePercent !== undefined) && (
        <div className={cn('mt-2 flex items-center space-x-1 text-sm', trendColor)}>
          {autoTrend === 'up' && <TrendingUp className="h-4 w-4" />}
          {autoTrend === 'down' && <TrendingDown className="h-4 w-4" />}
          <span className="font-medium">
            {change !== undefined && (
              <>
                {change >= 0 ? '+' : ''}
                {prefix}{change.toLocaleString()}{suffix}
              </>
            )}
            {change !== undefined && changePercent !== undefined && ' '}
            {changePercent !== undefined && Number.isFinite(Number(changePercent)) && (
              <>
                ({(changePercent ?? 0) >= 0 ? '+' : ''}{Number(changePercent ?? 0).toFixed(2)}%)
              </>
            )}
          </span>
        </div>
      )}
    </div>
  )
}
