/**
 * Shared API Configuration
 *
 * Single source of truth for API base URL used across
 * the frontend application. Import this instead of
 * hardcoding `process.env.NEXT_PUBLIC_API_URL`.
 *
 * Uses empty string for API_BASE_URL in the browser so that
 * requests hit the Next.js server (which proxies via rewrites
 * to the backend). Falls back to the env-var URL for SSR or
 * when running outside Docker.
 */

// Use relative URLs in the browser to leverage Next.js rewrites (avoids CORS).
// SSR / server components can use the absolute URL directly.
// In test environments (Jest/jsdom), node-fetch requires absolute URLs.
const isServer = typeof window === 'undefined';
const isTest = typeof process !== 'undefined' && process.env.NODE_ENV === 'test';

export const API_BASE_URL: string = (isServer || isTest)
  ? (process.env.INTERNAL_API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:28001')
  : '';

// WebSocket must always use an absolute URL
const wsHost = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:28001';
export const WS_BASE_URL =
  process.env.NEXT_PUBLIC_WS_URL ||
  (wsHost.replace(/^http/, 'ws') + '/api/v1/ws/market-data');

/**
 * Build a fallback WebSocket URL derived from the current browser location.
 * Extracts the port from the configured WS_BASE_URL (or defaults to 28001)
 * and replaces the hostname with `window.location.hostname`.
 * Returns null on the server side.
 */
export function getWsFallbackUrl(): string | null {
  if (typeof window === 'undefined') return null;
  try {
    const configured = new URL(WS_BASE_URL);
    const port = configured.port || '28001';
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    return `${protocol}//${window.location.hostname}:${port}${configured.pathname}`;
  } catch {
    return null;
  }
}
