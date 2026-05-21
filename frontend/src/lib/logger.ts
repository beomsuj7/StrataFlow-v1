/**
 * Frontend Logger Utility
 *
 * Wraps console methods so that debug/info logs are suppressed in production
 * while errors and warnings always pass through.
 *
 * Usage:
 *   import { logger } from '@/lib/logger';
 *   logger.info('[WebSocket] Connected');   // silenced in production
 *   logger.error('[WebSocket] Error:', e);  // always logged
 */

const IS_DEV = process.env.NODE_ENV !== 'production';

/* eslint-disable no-console */
export const logger = {
  /** Debug-level: only in development */
  debug: (...args: unknown[]) => {
    if (IS_DEV) console.debug(...args);
  },

  /** Info-level: only in development */
  info: (...args: unknown[]) => {
    if (IS_DEV) console.log(...args);
  },

  /** Warning: always logged */
  warn: (...args: unknown[]) => {
    console.warn(...args);
  },

  /** Error: always logged */
  error: (...args: unknown[]) => {
    console.error(...args);
  },
};
/* eslint-enable no-console */
