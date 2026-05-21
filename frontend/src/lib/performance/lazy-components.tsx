/**
 * Lazy-loaded Components Configuration
 * Code-splitting strategy for heavy components
 */

import dynamic from 'next/dynamic';
import { ComponentType } from 'react';

/**
 * Loading fallback components
 */
export const ChartSkeleton = () => (
  <div className="w-full h-[400px] bg-gray-100 dark:bg-gray-800 animate-pulse rounded-lg flex items-center justify-center">
    <div className="text-sm text-gray-500">차트 불러오는 중...</div>
  </div>
);

export const TableSkeleton = () => (
  <div className="w-full space-y-2">
    {[...Array(5)].map((_, i) => (
      <div key={i} className="h-12 bg-gray-100 dark:bg-gray-800 animate-pulse rounded" />
    ))}
  </div>
);

export const ModalSkeleton = () => (
  <div className="w-full h-[300px] bg-gray-100 dark:bg-gray-800 animate-pulse rounded-lg" />
);

/**
 * Lazy-loaded Chart Components
 * These are heavy components that should only load when needed
 */
export const LazyCandlestickChart = dynamic(
  () => import('@/components/charts/candlestick-chart').then(mod => ({ default: mod.SmartChart })),
  {
    loading: ChartSkeleton,
    ssr: false,
  }
);

export const LazyBacktestChart = dynamic(
  () => import('@/components/charts/BacktestChart').then(mod => ({ default: mod.BacktestChart })),
  {
    loading: ChartSkeleton,
    ssr: false,
  }
);

/**
 * Lazy-loaded Strategy Components
 */
export const LazyOptimizationHeatmap = dynamic(
  () => import('@/components/strategy/OptimizationHeatmap').then(mod => ({ default: mod.OptimizationHeatmap })),
  {
    loading: ChartSkeleton,
    ssr: false,
  }
);

export const LazyStrategyComparison = dynamic(
  () => import('@/components/strategy/StrategyComparison').then(mod => ({ default: mod.StrategyComparison })),
  {
    loading: TableSkeleton,
  }
);

/**
 * Lazy-loaded Admin Components
 */
export const LazySystemHealthDashboard = dynamic(
  () => import('@/components/admin/SystemHealthDashboard').then(mod => ({ default: mod.SystemHealthDashboard })),
  {
    loading: () => (
      <div className="grid grid-cols-2 gap-4">
        {[...Array(4)].map((_, i) => (
          <div key={i} className="h-32 bg-gray-100 dark:bg-gray-800 animate-pulse rounded-lg" />
        ))}
      </div>
    ),
  }
);

/**
 * Lazy-loaded AI Components
 */
export const LazyAITradeExplainerModal = dynamic(
  () => import('@/components/ai/AITradeExplainerModal').then(mod => ({ default: mod.AITradeExplainerModal })),
  {
    loading: ModalSkeleton,
  }
);

/**
 * Preload component
 * Use this to preload heavy components before they're needed
 */
export const preloadComponent = (component: ComponentType<any>) => {
  // Next.js dynamic components have a preload method
  if ('preload' in component && typeof component.preload === 'function') {
    component.preload();
  }
};

/**
 * Preload on idle
 * Preload components when browser is idle
 */
export const preloadOnIdle = (components: ComponentType<any>[]) => {
  if (typeof window === 'undefined') return;
  
  if ('requestIdleCallback' in window) {
    window.requestIdleCallback(() => {
      components.forEach(preloadComponent);
    });
  } else {
    // Fallback for browsers without requestIdleCallback
    setTimeout(() => {
      components.forEach(preloadComponent);
    }, 1000);
  }
};
