import { NextResponse } from 'next/server';
import type { NextRequest } from 'next/server';

/**
 * Next.js Middleware: Route protection
 * Redirects unauthenticated users to /login for protected routes.
 * Checks for 'access_token' cookie or header.
 *
 * Note: Client-side token is in localStorage (not accessible in middleware),
 * so we also set a lightweight 'auth_session' cookie from the login page.
 * As a fallback, we check for the 'access_token' cookie.
 */

// Public routes that don't require authentication
const PUBLIC_PATHS = ['/login', '/register', '/forgot-password', '/reset-password', '/verify-email'];

// Static asset patterns to skip
const SKIP_PATTERNS = [
  '/_next/',
  '/api/',
  '/favicon',
  '/icon',
  '/manifest',
  '/robots.txt',
  '/sitemap.xml',
];

/**
 * Quick JWT expiry check (parse payload without verification)
 */
function isTokenExpired(token: string): boolean {
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return true;
    const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    const payload = JSON.parse(atob(base64));
    return typeof payload.exp === 'number' && payload.exp * 1000 < Date.now();
  } catch {
    return true;
  }
}

/**
 * Extract scopes from JWT payload (without verification -- this is UI-level only)
 */
function getScopesFromToken(token: string): string[] {
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return [];
    const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    const payload = JSON.parse(atob(base64));
    if (Array.isArray(payload.scopes)) return payload.scopes;
    if (typeof payload.scope === 'string') return payload.scope.split(' ');
    return [];
  } catch {
    return [];
  }
}

// Route -> required scopes mapping
// "admin" scope has implicit all-access (checked in hasAccess)
const ROUTE_SCOPES: Array<[string, string[]]> = [
  ['/terminal', ['trade']],
  ['/strategy', ['trade']],
  ['/bot', ['trade']],
  ['/admin', ['admin']],
];

function hasAccess(scopes: string[], requiredScopes: string[]): boolean {
  if (scopes.includes('admin')) return true;
  return requiredScopes.some((s) => scopes.includes(s));
}

export function proxy(request: NextRequest) {
  try {
    return handleMiddleware(request);
  } catch (error) {
    // Prevent proxy errors from crashing the standalone server
    console.error('[proxy] Unhandled error:', error);
    return NextResponse.next();
  }
}

function handleMiddleware(request: NextRequest) {
  const { pathname } = request.nextUrl;

  // Skip static assets and API routes
  if (SKIP_PATTERNS.some((pattern) => pathname.startsWith(pattern))) {
    return NextResponse.next();
  }

  // -- UX Consolidation Redirects (old routes -> new unified views) --
  // Prefix-based: any sub-route under these paths also redirects
  // Format: [oldPrefix, targetPathWithTabParam]
  // More specific rules first, then catch-all prefixes
  const PREFIX_REDIRECTS: Array<[string, string]> = [
    ['/trading', '/terminal'],
    ['/analysis', '/terminal'],
    ['/watchlist', '/terminal'],
    ['/tools', '/strategy'],
    ['/rebalance', '/portfolio?tab=rebalance'],
    ['/news', '/intelligence?tab=news'],
    ['/ai', '/intelligence?tab=ai'],
    ['/opportunities', '/intelligence?tab=ai'],
    ['/scanner', '/intelligence?tab=scanner'],
    ['/calendar', '/intelligence?tab=news'],
    ['/flow', '/market?tab=flow'],
    ['/briefing', '/intelligence?tab=briefing'],
    ['/paper-trading', '/paper'],
    ['/alerts', '/settings?tab=price-alerts'],
    ['/notifications', '/settings?tab=notification-center'],
    ['/status', '/settings?tab=system-status'],
  ];

  for (const [prefix, target] of PREFIX_REDIRECTS) {
    if (pathname === prefix || pathname.startsWith(prefix + '/')) {
      return NextResponse.redirect(new URL(target, request.url));
    }
  }

  // Allow public paths
  if (PUBLIC_PATHS.some((path) => pathname.startsWith(path))) {
    return NextResponse.next();
  }

  // Check for authentication token
  // Priority: 1) 'auth_session' cookie (set by login page), 2) 'access_token' cookie
  const authSession = request.cookies.get('auth_session')?.value;
  const accessToken = request.cookies.get('access_token')?.value;

  // If access_token exists but is expired, clear it and redirect
  if (accessToken && isTokenExpired(accessToken)) {
    const loginUrl = new URL('/login', request.url);
    loginUrl.searchParams.set('redirect', pathname);
    const response = NextResponse.redirect(loginUrl);
    response.cookies.delete('access_token');
    response.cookies.delete('auth_session');
    return response;
  }

  if (!authSession && !accessToken) {
    // No auth token found -- redirect to login
    const loginUrl = new URL('/login', request.url);
    loginUrl.searchParams.set('redirect', pathname);
    return NextResponse.redirect(loginUrl);
  }

  // -- Role-Based Route Protection --
  // Check if the requested route requires specific scopes
  const token = accessToken || '';
  const scopes = getScopesFromToken(token);

  for (const [routePrefix, requiredScopes] of ROUTE_SCOPES) {
    if (pathname === routePrefix || pathname.startsWith(routePrefix + '/')) {
      if (scopes.length > 0 && !hasAccess(scopes, requiredScopes)) {
        // Insufficient permissions -- redirect to dashboard with error
        const dashboardUrl = new URL('/dashboard', request.url);
        dashboardUrl.searchParams.set('error', 'forbidden');
        return NextResponse.redirect(dashboardUrl);
      }
      break;
    }
  }

  return NextResponse.next();
}

export const config = {
  matcher: [
    /*
     * Match all request paths except:
     * - _next/static (static files)
     * - _next/image (image optimization files)
     * - favicon.ico (browser icon)
     */
    '/((?!_next/static|_next/image|favicon.ico|api/).*)',
  ],
};
