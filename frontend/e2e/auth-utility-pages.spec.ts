/**
 * E2E Test: Auth Utility Pages (Forgot/Reset Password, Verify Email)
 * Tests: Page load, form validation, error states, navigation links
 *
 * Created: 2026-03-03 (Auto-ZIRL v15.0 -- Forensic Loop coverage expansion)
 * Routes: /forgot-password, /reset-password, /verify-email
 *
 * NOTE: These pages don't require authentication (public pages)
 */
import { test, expect } from '@playwright/test';

test.use({ storageState: { cookies: [], origins: [] } }); // No auth needed

test.describe('Forgot Password', () => {
  test('loads with email form and heading', async ({ page }) => {
    await page.goto('/forgot-password', { waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('networkidle').catch(() => {});

    // Heading
    await expect(page.getByText('비밀번호 찾기')).toBeVisible({ timeout: 10000 });

    // Email input
    const emailInput = page.locator('input[type="email"]');
    await expect(emailInput).toBeVisible();

    // Submit button
    await expect(page.getByRole('button', { name: /재설정 링크 발송/ })).toBeVisible();

    // Back to login link
    await expect(page.getByText('로그인으로 돌아가기')).toBeVisible();
  });

  test('shows validation error on empty email', async ({ page }) => {
    await page.goto('/forgot-password', { waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('networkidle').catch(() => {});

    // Click submit without entering email
    await page.getByRole('button', { name: /재설정 링크 발송/ }).click();

    // Should show validation error
    await expect(page.getByText(/이메일 주소를 입력해주세요|올바른 이메일/)).toBeVisible({ timeout: 5000 });
  });

  test('submits valid email and shows success', async ({ page }) => {
    await page.goto('/forgot-password', { waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('networkidle').catch(() => {});

    // Fill email
    await page.locator('input[type="email"]').fill('admin@test.com');

    // Submit
    await page.getByRole('button', { name: /재설정 링크 발송/ }).click();

    // Should show success or toast
    await expect(page.getByText(/이메일을 확인해주세요|이메일이 발송되었습니다/).first()).toBeVisible({ timeout: 10000 });
  });

  test('login link navigates to login page', async ({ page }) => {
    await page.goto('/forgot-password', { waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('networkidle').catch(() => {});

    await page.getByText('로그인으로 돌아가기').click();
    await expect(page).toHaveURL(/\/login/, { timeout: 10000 });
  });
});

test.describe('Reset Password', () => {
  test('shows error for missing token', async ({ page }) => {
    await page.goto('/reset-password', { waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('networkidle').catch(() => {});

    // Without ?token= param, should show error
    await expect(page.getByText(/유효하지 않은 재설정 링크|비밀번호 찾기를 다시 요청/).first()).toBeVisible({ timeout: 10000 });
  });

  test('shows password form with valid-looking token', async ({ page }) => {
    await page.goto('/reset-password?token=fake-test-token', { waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('networkidle').catch(() => {});

    // Heading
    await expect(page.getByText('비밀번호 재설정')).toBeVisible({ timeout: 10000 });

    // Two password fields
    const passwordInputs = page.locator('input[type="password"]');
    const count = await passwordInputs.count();
    expect(count).toBeGreaterThanOrEqual(2);

    // Submit button
    await expect(page.getByRole('button', { name: /비밀번호 변경/ })).toBeVisible();

    // Login link
    await expect(page.getByText('로그인으로 돌아가기')).toBeVisible();
  });

  test('shows password mismatch validation', async ({ page }) => {
    await page.goto('/reset-password?token=fake-test-token', { waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('networkidle').catch(() => {});

    // Fill mismatched passwords
    const passwordInputs = page.locator('input[type="password"]');
    await passwordInputs.nth(0).fill('newpass123');
    await passwordInputs.nth(1).fill('different456');

    await page.getByRole('button', { name: /비밀번호 변경/ }).click();

    // Should show mismatch error
    await expect(page.getByText(/비밀번호가 일치하지 않습니다/).first()).toBeVisible({ timeout: 5000 });
  });

  test('shows API error on invalid token submission', async ({ page }) => {
    await page.goto('/reset-password?token=fake-test-token', { waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('networkidle').catch(() => {});

    const passwordInputs = page.locator('input[type="password"]');
    await passwordInputs.nth(0).fill('newpassword123');
    await passwordInputs.nth(1).fill('newpassword123');

    await page.getByRole('button', { name: /비밀번호 변경/ }).click();

    // API should return error for fake token -- toast or inline error
    await expect(page.getByText(/유효하지 않|만료된|오류가 발생/).first()).toBeVisible({ timeout: 10000 });
  });
});

test.describe('Verify Email', () => {
  test('shows error for missing token', async ({ page }) => {
    await page.goto('/verify-email', { waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('networkidle').catch(() => {});
    await page.waitForTimeout(3000);

    // Without ?token= param -- should show no-token error
    await expect(page.getByText(/인증 토큰이 없습니다|유효하지 않은 인증 링크|인증.*오류/).first()).toBeVisible({ timeout: 20000 });
  });

  test('shows error for invalid token', async ({ page }) => {
    await page.goto('/verify-email?token=invalid-token', { waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('networkidle').catch(() => {});
    await page.waitForTimeout(3000);

    // Should auto-verify and show error
    await expect(page.getByText(/인증에 실패|유효하지 않|만료된|오류가 발생/).first()).toBeVisible({ timeout: 20000 });
  });

  test('has resend verification form on error state', async ({ page }) => {
    await page.goto('/verify-email', { waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('networkidle').catch(() => {});
    await page.waitForTimeout(5000);

    // Should show resend form or login link
    const resendBtn = page.getByRole('button', { name: /인증 이메일 재발송/ });
    const loginLink = page.getByText(/로그인으로 돌아가기|지금 로그인/);
    const hasResend = await resendBtn.isVisible().catch(() => false);
    const hasLogin = await loginLink.isVisible().catch(() => false);

    expect(hasResend || hasLogin).toBeTruthy();
  });

  test('login link navigates to login page', async ({ page }) => {
    await page.goto('/verify-email', { waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('networkidle').catch(() => {});
    await page.waitForTimeout(5000);

    const loginLink = page.getByText(/로그인으로 돌아가기|지금 로그인/);
    await loginLink.waitFor({ state: 'visible', timeout: 20000 });
    await loginLink.click();
    await expect(page).toHaveURL(/\/login/, { timeout: 10000 });
  });
});

test.describe('Root Redirect', () => {
  test('/ redirects to /dashboard or /login', async ({ page }) => {
    await page.goto('/', { waitUntil: 'domcontentloaded' });
    // Root should redirect -- either to /dashboard (if auth'd) or /login
    await expect(page).toHaveURL(/\/(dashboard|login)/, { timeout: 15000 });
  });
});
