/**
 * Web Vitals Performance Monitoring
 * Tracks Core Web Vitals (LCP, FID, CLS) and reports to analytics
 */

import { getCLS, getFCP, getFID, getLCP, getTTFB } from 'web-vitals';
import { logger } from '@/lib/logger';

type WebVitalsMetric = {
  id: string;
  name: string;
  value: number;
  rating: 'good' | 'needs-improvement' | 'poor';
  delta: number;
  navigationType: string;
};

/**
 * Send metric to analytics endpoint
 */
const sendToAnalytics = (metric: WebVitalsMetric) => {
  // In production, send to your analytics service
  // Example: Google Analytics, Sentry, custom backend
  
  if (process.env.NODE_ENV === 'development') {
    logger.info(`[Web Vitals] ${metric.name}:`, {
      value: `${metric.value.toFixed(2)}ms`,
      rating: metric.rating,
      id: metric.id,
    });
  }
  
  // Example: Send to custom analytics endpoint
  if (typeof window !== 'undefined' && process.env.NEXT_PUBLIC_ANALYTICS_ENDPOINT) {
    fetch(process.env.NEXT_PUBLIC_ANALYTICS_ENDPOINT, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        metric: metric.name,
        value: metric.value,
        rating: metric.rating,
        page: window.location.pathname,
        timestamp: Date.now(),
      }),
      keepalive: true, // Ensure request completes even if page unloads
    }).catch((error) => {
      logger.error('Failed to send web vitals:', error);
    });
  }
};

/**
 * Initialize Web Vitals monitoring
 */
export const initWebVitals = () => {
  if (typeof window === 'undefined') return;
  
  // Largest Contentful Paint (LCP) - Target: < 2.5s
  getLCP(sendToAnalytics);
  
  // First Input Delay (FID) - Target: < 100ms
  getFID(sendToAnalytics);
  
  // Cumulative Layout Shift (CLS) - Target: < 0.1
  getCLS(sendToAnalytics);
  
  // First Contentful Paint (FCP) - Target: < 1.8s
  getFCP(sendToAnalytics);
  
  // Time to First Byte (TTFB) - Target: < 600ms
  getTTFB(sendToAnalytics);
};

/**
 * Report custom performance metric
 */
export const reportCustomMetric = (name: string, value: number, unit = 'ms') => {
  if (process.env.NODE_ENV === 'development') {
    logger.info(`[Custom Metric] ${name}: ${value}${unit}`);
  }
  
  // Send to analytics
  if (typeof window !== 'undefined' && process.env.NEXT_PUBLIC_ANALYTICS_ENDPOINT) {
    fetch(process.env.NEXT_PUBLIC_ANALYTICS_ENDPOINT, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        metric: name,
        value,
        unit,
        page: window.location.pathname,
        timestamp: Date.now(),
      }),
      keepalive: true,
    }).catch(() => {});
  }
};

/**
 * Measure component render time
 */
export const measureRenderTime = (componentName: string) => {
  if (typeof window === 'undefined') return () => {};
  
  const startTime = performance.now();
  
  return () => {
    const endTime = performance.now();
    const duration = endTime - startTime;
    reportCustomMetric(`render_${componentName}`, duration);
  };
};

/**
 * Performance thresholds
 */
export const PERFORMANCE_THRESHOLDS = {
  LCP: {
    good: 2500,
    needsImprovement: 4000,
  },
  FID: {
    good: 100,
    needsImprovement: 300,
  },
  CLS: {
    good: 0.1,
    needsImprovement: 0.25,
  },
  FCP: {
    good: 1800,
    needsImprovement: 3000,
  },
  TTFB: {
    good: 600,
    needsImprovement: 1500,
  },
} as const;

/**
 * Check if performance is within acceptable range
 */
export const isPerformanceAcceptable = (metric: WebVitalsMetric): boolean => {
  const thresholds = PERFORMANCE_THRESHOLDS[metric.name as keyof typeof PERFORMANCE_THRESHOLDS];
  if (!thresholds) return true;
  
  return metric.value <= thresholds.needsImprovement;
};
