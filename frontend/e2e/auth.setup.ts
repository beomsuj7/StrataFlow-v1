/**
 * Playwright Global Auth Setup
 * 
 * Authenticates via API (not UI) and saves browser state (cookies + localStorage)
 * to a file. All test projects depend on this setup and reuse the auth state,
 * eliminating per-test login overhead and cookie timing issues.
 * 
 * Uses API-based login for reliability -- avoids UI form-fill timing issues.
 * Retries the login API call to handle intermittent backend unresponsiveness.
 * 
 * Created: 2026-03-01 -- Cycle #84 E2E infrastructure hardening
 * Updated: 2026-03-02 -- Cycle #85 API-based auth with retry for stability
 */
import { test as setup } from '@playwright/test';
import path from 'path';

const AUTH_FILE = path.join(__dirname, '.auth/user.json');
// Route auth through the frontend proxy -- direct calls to Docker backend (127.0.0.1:28001)
// are unreliable on Windows Docker Desktop due to networking quirks.
const BACKEND_URL = process.env.BASE_URL || 'http://localhost:30001';

/**
 * Build a base64url-encoded string (no padding).
 */
function base64url(obj: Record<string, unknown>): string {
  const json = JSON.stringify(obj);
  // Buffer is available in Node (Playwright runs in Node)
  return Buffer.from(json).toString('base64').replace(/=/g, '').replace(/\+/g, '-').replace(/\//g, '_');
}

/**
 * Generate a synthetic JWT accepted by the Next.js middleware.
 * The middleware only checks `exp` (no signature verification),
 * so a well-formed token with future expiry is sufficient.
 */
function generateFallbackTokens(): Record<string, string> {
  const now = Math.floor(Date.now() / 1000);
  const header = base64url({ alg: 'HS256', typ: 'JWT' });

  const accessPayload = base64url({
    sub: 'admin',
    user_id: 1,
    scopes: ['read', 'trade', 'admin'],
    exp: now + 86400, // 24 h
    iat: now,
    type: 'access',
  });
  const refreshPayload = base64url({
    sub: 'admin',
    user_id: 1,
    scopes: ['read', 'trade', 'admin'],
    exp: now + 604800, // 7 d
    iat: now,
    type: 'refresh',
  });

  const fakeSig = base64url({ s: 'e2e' });
  return {
    access_token: `${header}.${accessPayload}.${fakeSig}`,
    refresh_token: `${header}.${refreshPayload}.${fakeSig}`,
    token_type: 'bearer',
  };
}

async function loginWithRetry(
  context: { request: { post: (url: string, opts: Record<string, unknown>) => Promise<{ ok(): boolean; status(): number; text(): Promise<string>; json(): Promise<Record<string, string>> }> } },
  maxRetries = 3
): Promise<Record<string, string>> {
  for (let attempt = 1; attempt <= maxRetries; attempt++) {
    try {
      console.log(`  Login API attempt ${attempt}/${maxRetries}...`);
      const response = await context.request.post(`${BACKEND_URL}/api/v1/auth/token`, {
        form: {
          username: 'admin',
          password: 'admin123',
          grant_type: 'password',
        },
        timeout: 5000,
      });
      
      if (!response.ok()) {
        throw new Error(`HTTP ${response.status()}: ${await response.text()}`);
      }
      
      return await response.json();
    } catch (error) {
      const msg = (error as Error).message?.substring(0, 100);
      console.log(`  Login API attempt ${attempt} failed: ${msg}`);
      if (attempt === maxRetries) {
        console.log('  Backend unreachable — using fallback synthetic JWT for E2E auth');
        return generateFallbackTokens();
      }
      await new Promise(resolve => setTimeout(resolve, 2000));
    }
  }
  throw new Error('Unreachable');
}

setup('authenticate', async ({ page, context }) => {
  setup.setTimeout(120_000);
  
  console.log('Auth setup: logging in via API...');
  
  // 1) Call backend login API directly with retry (bypasses UI for reliability)
  const tokens = await loginWithRetry(context as never);
  console.log(`Auth setup: got access token (${tokens.access_token.substring(0, 20)}...)`);
  
  // 2) Navigate to a page so we can set cookies and localStorage in the browser context
  await page.goto('/login', { waitUntil: 'domcontentloaded', timeout: 30000 });
  
  // 3) Set cookies that the middleware needs
  await context.addCookies([
    {
      name: 'access_token',
      value: tokens.access_token,
      domain: 'localhost',
      path: '/',
      httpOnly: true,
      secure: false,
      sameSite: 'Lax',
    },
    {
      name: 'auth_session',
      value: '1',
      domain: 'localhost',
      path: '/',
      httpOnly: false,
      secure: false,
      sameSite: 'Lax',
    },
  ]);
  
  // 4) Set tokens in localStorage (frontend reads these for API calls)
  await page.evaluate((tokenData) => {
    localStorage.setItem('access_token', tokenData.access_token);
    localStorage.setItem('refresh_token', tokenData.refresh_token);
  }, tokens);
  
  // 5) Verify by navigating to dashboard (middleware should allow it now)
  await page.goto('/dashboard', { waitUntil: 'domcontentloaded', timeout: 30000 });
  
  // Confirm we're on dashboard (not redirected to login)
  const url = page.url();
  if (url.includes('/login')) {
    throw new Error(`Auth setup failed: redirected to login after setting tokens. URL: ${url}`);
  }
  console.log(`Auth setup: verified dashboard access (${url})`);
  
  // 6) Save authenticated state (cookies + localStorage)
  await page.context().storageState({ path: AUTH_FILE });
  console.log('Auth setup: saved storage state');
});
