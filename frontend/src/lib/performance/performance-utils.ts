/**
 * Performance Testing Utilities
 * Helper functions for testing and measuring performance
 */
import { logger } from '@/lib/logger';

/**
 * Measure function execution time
 */
export const measureExecutionTime = async <T>(
  fn: () => T | Promise<T>,
  label?: string
): Promise<{ result: T; duration: number }> => {
  const startTime = performance.now();
  const result = await fn();
  const endTime = performance.now();
  const duration = endTime - startTime;
  
  if (label) {
    logger.info(`⏱️ [${label}] ${duration.toFixed(2)}ms`);
  }
  
  return { result, duration };
};

/**
 * Measure multiple iterations for average performance
 */
export const measureAverageTime = async <T>(
  fn: () => T | Promise<T>,
  iterations = 10,
  label?: string
): Promise<{ results: T[]; averageDuration: number; min: number; max: number }> => {
  const durations: number[] = [];
  const results: T[] = [];
  
  for (let i = 0; i < iterations; i++) {
    const { result, duration } = await measureExecutionTime(fn);
    durations.push(duration);
    results.push(result);
  }
  
  const averageDuration = durations.reduce((a, b) => a + b, 0) / iterations;
  const min = Math.min(...durations);
  const max = Math.max(...durations);
  
  if (label) {
    logger.info(
      `⏱️ [${label}] Avg: ${averageDuration.toFixed(2)}ms | Min: ${min.toFixed(2)}ms | Max: ${max.toFixed(2)}ms`
    );
  }
  
  return { results, averageDuration, min, max };
};

/**
 * Check if component is visible in viewport
 */
export const isInViewport = (element: HTMLElement): boolean => {
  const rect = element.getBoundingClientRect();
  return (
    rect.top >= 0 &&
    rect.left >= 0 &&
    rect.bottom <= (window.innerHeight || document.documentElement.clientHeight) &&
    rect.right <= (window.innerWidth || document.documentElement.clientWidth)
  );
};

/**
 * Wait for idle time before executing
 */
export const runOnIdle = (callback: () => void, options?: IdleRequestOptions): number => {
  if ('requestIdleCallback' in window) {
    return window.requestIdleCallback(callback, options);
  }
  
  // Fallback for browsers without requestIdleCallback
  return (globalThis as unknown as Window).setTimeout(callback, 1) as unknown as number;
};

/**
 * Cancel idle callback
 */
export const cancelIdle = (id: number): void => {
  if ('cancelIdleCallback' in window) {
    window.cancelIdleCallback(id);
  } else {
    clearTimeout(id);
  }
};

/**
 * Get browser performance metrics
 */
export const getPerformanceMetrics = (): {
  navigation?: PerformanceNavigationTiming;
  memory?: { usedJSHeapSize: number; totalJSHeapSize: number; jsHeapSizeLimit: number };
  entries: PerformanceEntryList;
} => {
  if (typeof performance === 'undefined') {
    return { entries: [] };
  }
  
  const navigation = performance.getEntriesByType('navigation')[0] as
    | PerformanceNavigationTiming
    | undefined;
  
  const memory = (performance as any).memory;
  
  const entries = performance.getEntries();
  
  return { navigation, memory, entries };
};

/**
 * Log performance metrics in a readable format
 */
export const logPerformanceMetrics = (): void => {
  const { navigation, memory, entries } = getPerformanceMetrics();
  
  logger.info('🚀 Performance Metrics');
  
  if (navigation) {
    logger.info('⏱️ Navigation Timing:');
    logger.info(`  DNS Lookup: ${(navigation.domainLookupEnd - navigation.domainLookupStart).toFixed(2)}ms`);
    logger.info(`  TCP Connection: ${(navigation.connectEnd - navigation.connectStart).toFixed(2)}ms`);
    logger.info(`  Request Time: ${(navigation.responseStart - navigation.requestStart).toFixed(2)}ms`);
    logger.info(`  Response Time: ${(navigation.responseEnd - navigation.responseStart).toFixed(2)}ms`);
    logger.info(`  DOM Processing: ${(navigation.domComplete - navigation.domInteractive).toFixed(2)}ms`);
    logger.info(`  Load Complete: ${(navigation.loadEventEnd - navigation.loadEventStart).toFixed(2)}ms`);
  }
  
  if (memory) {
    logger.info('\n💾 Memory Usage:');
    logger.info(`  Used: ${(memory.usedJSHeapSize / 1048576).toFixed(2)} MB`);
    logger.info(`  Total: ${(memory.totalJSHeapSize / 1048576).toFixed(2)} MB`);
    logger.info(`  Limit: ${(memory.jsHeapSizeLimit / 1048576).toFixed(2)} MB`);
  }
  
  logger.info(`\n📊 Total Performance Entries: ${entries.length}`);
};

/**
 * Mark performance milestone
 */
export const markPerformance = (name: string): void => {
  if (typeof performance !== 'undefined' && performance.mark) {
    performance.mark(name);
  }
};

/**
 * Measure between two performance marks
 */
export const measureBetweenMarks = (
  measureName: string,
  startMark: string,
  endMark: string
): number | null => {
  if (typeof performance === 'undefined' || !performance.measure) {
    return null;
  }
  
  try {
    performance.measure(measureName, startMark, endMark);
    const measure = performance.getEntriesByName(measureName)[0] as PerformanceMeasure;
    return measure ? measure.duration : null;
  } catch (error) {
    logger.error('Performance measurement failed:', error);
    return null;
  }
};

/**
 * Clear performance marks and measures
 */
export const clearPerformanceMarks = (name?: string): void => {
  if (typeof performance !== 'undefined') {
    if (name) {
      performance.clearMarks(name);
      performance.clearMeasures(name);
    } else {
      performance.clearMarks();
      performance.clearMeasures();
    }
  }
};
