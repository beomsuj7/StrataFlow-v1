/**
 * Performance Utilities Index
 * Central export point for all performance monitoring tools
 */

// Web Vitals Monitor
export {
  initWebVitals,
  reportCustomMetric,
  measureRenderTime,
  PERFORMANCE_THRESHOLDS,
  isPerformanceAcceptable,
} from './web-vitals';

// Lazy-loaded Components
export {
  LazyCandlestickChart,
  LazyBacktestChart,
  LazyOptimizationHeatmap,
  LazyStrategyComparison,
  LazySystemHealthDashboard,
  LazyAITradeExplainerModal,
  preloadComponent,
  preloadOnIdle,
  ChartSkeleton,
  TableSkeleton,
  ModalSkeleton,
} from './lazy-components';

// Performance Monitor
export {
  PerformanceMonitor,
  useRenderPerformance,
  useSlowRenderDetection,
} from './performance-monitor';

// Image Optimization
export {
  customImageLoader,
  getOptimizedImageProps,
  getStockLogoProps,
  getChartThumbnailProps,
  getHeroImageProps,
  preloadImage,
  lazyLoadImage,
} from './image-loader';
