import React from 'react'
import { cn } from '@/lib/utils'

/**
 * Base Skeleton component (Shadcn UI style)
 * Used for loading placeholders
 */
export function Skeleton({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("animate-pulse rounded-md bg-muted", className)}
      {...props}
    />
  )
}

export function CardSkeleton({ className }: { className?: string }) {
  return (
    <div className={cn('rounded-lg border bg-card p-6', className)}>
      <div className="animate-pulse space-y-3">
        <div className="h-4 w-24 bg-muted rounded" />
        <div className="h-8 w-32 bg-muted rounded" />
        <div className="h-3 w-40 bg-muted rounded" />
      </div>
    </div>
  )
}

export function ChartSkeleton({ className }: { className?: string }) {
  return (
    <div className={cn('rounded-lg border bg-card p-6', className)}>
      <div className="animate-pulse space-y-4">
        <div className="flex items-center justify-between">
          <div className="h-5 w-32 bg-muted rounded" />
          <div className="h-4 w-20 bg-muted rounded" />
        </div>
        <div className="space-y-2">
          {[...Array(5)].map((_, i) => (
            <div key={i} className="flex items-end space-x-2 h-32">
              {[...Array(12)].map((_, j) => (
                <div
                  key={j}
                  className="flex-1 bg-muted rounded-t"
                  style={{
                    height: `${20 + ((i * 17 + j * 31) % 80)}%`,
                  }}
                />
              ))}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

export function HeatmapSkeleton({ className }: { className?: string }) {
  return (
    <div className={cn('rounded-lg border bg-card p-6', className)}>
      <div className="animate-pulse space-y-4">
        <div className="h-5 w-32 bg-muted rounded" />
        <div className="grid grid-cols-4 gap-2">
          {[...Array(12)].map((_, i) => (
            <div
              key={i}
              className="aspect-square bg-muted rounded"
              style={{
                opacity: 0.5 + (i % 5) * 0.1,
              }}
            />
          ))}
        </div>
      </div>
    </div>
  )
}

export function TableSkeleton({ rows = 5, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn('rounded-lg border bg-card', className)}>
      <div className="animate-pulse p-4 space-y-3">
        {/* Header */}
        <div className="flex space-x-4 pb-3 border-b">
          <div className="h-4 w-24 bg-muted rounded" />
          <div className="h-4 w-32 bg-muted rounded" />
          <div className="h-4 w-20 bg-muted rounded" />
          <div className="h-4 w-28 bg-muted rounded" />
        </div>
        {/* Rows */}
        {[...Array(rows)].map((_, i) => (
          <div key={i} className="flex space-x-4">
            <div className="h-4 w-24 bg-muted rounded" />
            <div className="h-4 w-32 bg-muted rounded" />
            <div className="h-4 w-20 bg-muted rounded" />
            <div className="h-4 w-28 bg-muted rounded" />
          </div>
        ))}
      </div>
    </div>
  )
}

export function SparklineSkeleton({ className }: { className?: string }) {
  return (
    <div className={cn('h-12 w-full', className)}>
      <div className="animate-pulse flex items-end space-x-1 h-full">
        {[...Array(20)].map((_, i) => (
          <div
            key={i}
            className="flex-1 bg-muted rounded-t"
            style={{
              height: `${20 + ((i * 37 + 13) % 80)}%`,
            }}
          />
        ))}
      </div>
    </div>
  )
}

export function DashboardSkeleton() {
  return (
    <div className="space-y-4 sm:space-y-6">
      {/* Header */}
      <div className="animate-pulse space-y-2">
        <div className="h-7 w-40 bg-muted rounded" />
        <div className="h-4 w-56 bg-muted rounded" />
      </div>

      {/* Portfolio Overview Cards */}
      <div className="grid gap-3 sm:gap-4 grid-cols-2 lg:grid-cols-4">
        {[...Array(4)].map((_, i) => (
          <CardSkeleton key={i} />
        ))}
      </div>

      {/* Main Content: Heatmap + Quick Actions + Favorites */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 space-y-6">
          <HeatmapSkeleton />
          <div className="rounded-lg border bg-card p-6 animate-pulse">
            <div className="h-5 w-24 bg-muted rounded mb-4" />
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {[...Array(4)].map((_, i) => (
                <div key={i} className="h-20 bg-muted rounded" />
              ))}
            </div>
          </div>
        </div>
        <div className="lg:col-span-1">
          <div className="rounded-lg border bg-card animate-pulse">
            <div className="p-4 border-b">
              <div className="h-5 w-24 bg-muted rounded" />
            </div>
            <div className="p-4 space-y-4">
              {[...Array(3)].map((_, i) => (
                <div key={i} className="space-y-2">
                  <div className="h-4 w-20 bg-muted rounded" />
                  <div className="h-12 w-full bg-muted rounded" />
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Market Intelligence Row */}
      <div className="grid gap-6 md:grid-cols-3">
        {[...Array(3)].map((_, i) => (
          <CardSkeleton key={i} />
        ))}
      </div>

      {/* Activity Row */}
      <div className="grid gap-4 sm:gap-6 grid-cols-1 sm:grid-cols-2 lg:grid-cols-4">
        {[...Array(4)].map((_, i) => (
          <div key={i} className="rounded-lg border bg-card animate-pulse">
            <div className="p-4 border-b">
              <div className="h-5 w-24 bg-muted rounded" />
            </div>
            <div className="p-4 space-y-3">
              {[...Array(3)].map((_, j) => (
                <div key={j} className="h-10 bg-muted rounded" />
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
