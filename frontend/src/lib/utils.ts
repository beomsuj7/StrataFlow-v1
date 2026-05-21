/**
 * Utility Functions - Common helpers for formatting, validation, and manipulation
 */

import { type ClassValue, clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

// =====================================
// CSS Class Utilities
// =====================================

/**
 * Merge Tailwind CSS classes with conflict resolution
 */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

// =====================================
// Number Formatting
// =====================================

/**
 * Safely convert KIS API string values to number.
 * KIS returns all numeric fields as strings (e.g., "23500", "12.50", "-3.21").
 */
export function kisNum(value: unknown): number {
  if (value == null || value === '' || value === '-') return 0;
  const n = Number(value);
  return Number.isFinite(n) ? n : 0;
}

/**
 * Format KIS API numeric string as Korean won with thousand separators.
 * Returns '-' for null/undefined/empty values.
 */
export function kisPrice(value: unknown, fallback = '-'): string {
  if (value == null || value === '' || value === '-') return fallback;
  const n = Number(value);
  if (!Number.isFinite(n)) return fallback;
  return Math.round(n).toLocaleString('ko-KR');
}

/**
 * Format KIS API numeric string as rate/percentage (e.g., "+3.21%").
 */
export function kisRate(value: unknown, decimals = 2): string {
  if (value == null || value === '' || value === '-') return '-';
  const n = Number(value);
  if (!Number.isFinite(n)) return '-';
  return `${n >= 0 ? '+' : ''}${n.toFixed(decimals)}%`;
}

/**
 * Format KIS volume as locale string.
 */
export function kisVol(value: unknown, fallback = '-'): string {
  if (value == null || value === '' || value === '-') return fallback;
  const n = Number(value);
  if (!Number.isFinite(n)) return fallback;
  return n.toLocaleString('ko-KR');
}

/**
 * Format number as Korean currency (KRW)
 */
export function formatCurrency(value: number, options?: { compact?: boolean; decimals?: number }): string {
  const { compact = false, decimals = 0 } = options || {};

  if (compact && Math.abs(value) >= 100000000) {
    // 억 단위
    return `₩${Math.round(value / 100000000).toLocaleString('ko-KR')}억`;
  } else if (compact && Math.abs(value) >= 10000) {
    // 만 단위
    return `₩${Math.round(value / 10000).toLocaleString('ko-KR')}만`;
  }

  return new Intl.NumberFormat('ko-KR', {
    style: 'currency',
    currency: 'KRW',
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(value);
}

/**
 * Format number as percentage
 */
export function formatPercent(value: number, decimals: number = 2): string {
  const v = Number(value) || 0;
  return `${v >= 0 ? '+' : ''}${v.toFixed(decimals)}%`;
}

/**
 * 종목명(종목코드) 통일 포맷
 * - name + symbol → "삼성전자(005930)"
 * - symbol only   → "005930"
 */
export function formatStockLabel(name?: string | null, symbol?: string): string {
  if (!symbol) return name || '';
  if (!name || name === symbol) return symbol;
  return `${name}(${symbol})`;
}

/**
 * Return Tailwind color classes for positive/negative P&L values.
 */
export function pnlColor(value: number): string {
  return value >= 0
    ? 'text-green-600 dark:text-green-400'
    : 'text-red-600 dark:text-red-400';
}

/** Pie chart palette (module-level constant). */
export const PIE_COLORS = ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4', '#ec4899', '#84cc16'] as const;

/**
 * Format large numbers with K/M/B suffixes
 */
export function formatCompactNumber(value: number): string {
  if (Math.abs(value) >= 1_000_000_000) {
    return `${Math.round(value / 1_000_000_000).toLocaleString('ko-KR')}B`;
  } else if (Math.abs(value) >= 1_000_000) {
    return `${Math.round(value / 1_000_000).toLocaleString('ko-KR')}M`;
  } else if (Math.abs(value) >= 1_000) {
    return `${Math.round(value / 1_000).toLocaleString('ko-KR')}K`;
  }
  return Math.round(value).toLocaleString('ko-KR');
}

/**
 * Format number with thousand separators
 */
export function formatNumber(value: number, decimals: number = 0): string {
  return new Intl.NumberFormat('ko-KR', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(value);
}

// =====================================
// Date/Time Formatting
// =====================================

/**
 * Format ISO date string to Korean locale
 */
export function formatDate(dateString: string, options?: Intl.DateTimeFormatOptions): string {
  const date = new Date(dateString);
  return new Intl.DateTimeFormat('ko-KR', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    ...options,
  }).format(date);
}

/**
 * Format ISO date string to time
 */
export function formatTime(dateString: string): string {
  const date = new Date(dateString);
  return new Intl.DateTimeFormat('ko-KR', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }).format(date);
}

/**
 * Format ISO date string to relative time (e.g., "2시간 전")
 */
export function formatRelativeTime(dateString: string): string {
  const date = new Date(dateString);
  if (isNaN(date.getTime())) return dateString; // Guard: invalid date string
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();

  // Guard: future dates should not show negative relative time
  if (diffMs < 0) return formatDate(dateString);

  const diffSec = Math.floor(diffMs / 1000);
  const diffMin = Math.floor(diffSec / 60);
  const diffHour = Math.floor(diffMin / 60);
  const diffDay = Math.floor(diffHour / 24);

  if (diffSec < 60) return '방금 전';
  if (diffMin < 60) return `${diffMin}분 전`;
  if (diffHour < 24) return `${diffHour}시간 전`;
  if (diffDay < 7) return `${diffDay}일 전`;
  
  return formatDate(dateString);
}

// =====================================
// Validation
// =====================================

/**
 * Validate Korean stock code (6 digits)
 */
export function isValidStockCode(code: string): boolean {
  return /^\d{6}$/.test(code);
}

/**
 * Validate email format
 */
export function isValidEmail(email: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
}

// =====================================
// String Manipulation
// =====================================

/**
 * Truncate string with ellipsis
 */
export function truncate(str: string, maxLength: number): string {
  if (str.length <= maxLength) return str;
  return str.slice(0, maxLength - 3) + '...';
}

/**
 * Capitalize first letter
 */
export function capitalize(str: string): string {
  return str.charAt(0).toUpperCase() + str.slice(1);
}

// =====================================
// Color Utilities
// =====================================

/**
 * Get color class based on value (positive/negative)
 */
export function getChangeColor(value: number): string {
  if (value > 0) return 'text-green-600 dark:text-green-400';
  if (value < 0) return 'text-red-600 dark:text-red-400';
  return 'text-gray-600 dark:text-gray-400';
}

/**
 * Get background color class based on value
 */
export function getChangeBgColor(value: number): string {
  if (value > 0) return 'bg-green-100 dark:bg-green-900/20';
  if (value < 0) return 'bg-red-100 dark:bg-red-900/20';
  return 'bg-gray-100 dark:bg-gray-900/20';
}

// =====================================
// Array Utilities
// =====================================

/**
 * Group array by key
 */
export function groupBy<T>(array: T[], keyFn: (item: T) => string): Record<string, T[]> {
  return array.reduce((result, item) => {
    const key = keyFn(item);
    if (!result[key]) result[key] = [];
    result[key].push(item);
    return result;
  }, {} as Record<string, T[]>);
}

/**
 * Sort array by multiple keys
 */
export function sortBy<T>(array: T[], ...keyFns: ((item: T) => any)[]): T[] {
  return [...array].sort((a, b) => {
    for (const keyFn of keyFns) {
      const aVal = keyFn(a);
      const bVal = keyFn(b);
      if (aVal < bVal) return -1;
      if (aVal > bVal) return 1;
    }
    return 0;
  });
}

// =====================================
// Async Utilities
// =====================================

/**
 * Sleep for specified milliseconds
 */
export function sleep(ms: number): Promise<void> {
  return new Promise(resolve => setTimeout(resolve, ms));
}

/**
 * Debounce function calls
 */
export function debounce<T extends (...args: any[]) => any>(
  func: T,
  wait: number
): (...args: Parameters<T>) => void {
  let timeout: NodeJS.Timeout | null = null;
  
  return function(...args: Parameters<T>) {
    if (timeout) clearTimeout(timeout);
    timeout = setTimeout(() => func(...args), wait);
  };
}

/**
 * Throttle function calls
 */
export function throttle<T extends (...args: any[]) => any>(
  func: T,
  limit: number
): (...args: Parameters<T>) => void {
  let inThrottle: boolean = false;
  
  return function(...args: Parameters<T>) {
    if (!inThrottle) {
      func(...args);
      inThrottle = true;
      setTimeout(() => inThrottle = false, limit);
    }
  };
}
