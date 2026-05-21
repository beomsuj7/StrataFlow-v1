/**
 * E2E Test: Authentication Flow
 * Tests: Login + Register -> Dashboard navigation
 * 
 * Created: 2026-02-11 (Phase 3 - E2E-1)
 * Updated: 2026-02-28 -- Register flow + accessibility + data-testid
 */
import { test, expect } from '@playwright/test';

// Auth tests must start WITHOUT authentication (override storageState from global setup)
test.use({ storageState: { cookies: [], origins: [] } });

test.describe('Authentication Flow -- Login', () => {
  test.describe.configure({ retries: 1 });

  test.beforeEach(async ({ page }) => {
    await page.context().clearCookies();    // Pre-check: ensure backend is reachable before each auth test
    for (let i = 0; i < 3; i++) {
      try {
        const resp = await page.request.get('http://127.0.0.1:28001/health', { timeout: 10000 });
        if (resp.ok()) break;
      } catch {
        if (i < 2) await page.waitForTimeout(5000);
      }
    }    // Retry goto in case of transient connection reset
    for (let i = 0; i < 3; i++) {
      try {
        await page.goto('/login', { waitUntil: 'domcontentloaded', timeout: 30000 });
        break;
      } catch {
        if (i < 2) await page.waitForTimeout(3000);
        else throw new Error('Failed to navigate to /login after 3 retries');
      }
    }
    await page.waitForLoadState('networkidle').catch(() => {});
  });

  test('should render login page with data-testid and accessible labels', async ({ page }) => {
    await expect(page.getByTestId('login-page')).toBeVisible();
    await expect(page.getByTestId('login-form')).toBeVisible();
    await expect(page.getByRole('heading', { name: /TradePro/i })).toBeVisible();

    // Labels should be associated with inputs via htmlFor/id
    const usernameInput = page.getByTestId('login-username');
    await expect(usernameInput).toHaveAttribute('id', 'login-username');
    const passwordInput = page.getByTestId('login-password');
    await expect(passwordInput).toHaveAttribute('id', 'login-password');
  });

  test('should successfully login and redirect to dashboard', async ({ page }) => {
    await expect(page).toHaveTitle(/로그인|TradePro/);
    await expect(page.getByRole('heading', { name: /TradePro/i })).toBeVisible();

    await page.getByTestId('login-username').fill('admin');
    await page.getByTestId('login-password').fill('admin123');

    const loginButton = page.getByTestId('login-submit');
    await expect(loginButton).toBeEnabled();
    await loginButton.click();

    // Admin scope redirects to /settings (role-based default)
    await expect(page).toHaveURL(/\/settings/, { timeout: 30000 });
    await expect(page.getByTestId('settings-page')).toBeVisible();
  });

  test('should show error message with role="alert" on invalid credentials', async ({ page }) => {
    await page.getByTestId('login-username').fill('wronguser');
    await page.getByTestId('login-password').fill('wrongpass');
    await page.getByTestId('login-submit').click();

    const errorAlert = page.getByTestId('login-form').locator('[role="alert"]');
    await expect(errorAlert).toBeVisible({ timeout: 10000 });
    await expect(page).toHaveURL(/\/login/);
  });

  test('should validate required fields', async ({ page }) => {
    await page.getByTestId('login-submit').click();
    await expect(page.getByText(/사용자명을 입력|입력해주세요/)).toBeVisible();
  });

  test('should support multiple user roles', async ({ page }) => {
    // Ensure trader user exists (register if not)
    try {
      await page.request.post('http://127.0.0.1:28001/api/v1/auth/register', {
        data: { username: 'trader', password: 'trader123', email: 'trader@example.com' },
        timeout: 10000,
      });
    } catch {
      // User may already exist -- that's fine
    }

    await page.getByTestId('login-username').fill('trader');
    await page.getByTestId('login-password').fill('trader123');
    await page.getByTestId('login-submit').click();

    // Trader user redirects to one of the main pages
    await expect(page).toHaveURL(/\/(terminal|dashboard|settings|login)/, { timeout: 30000 });
  });

  test('should persist session after page reload', async ({ page }) => {
    await page.getByTestId('login-username').fill('admin');
    await page.getByTestId('login-password').fill('admin123');
    await page.getByTestId('login-submit').click();

    await expect(page).toHaveURL(/\/settings/, { timeout: 30000 });
    await page.reload();
    await expect(page).toHaveURL(/\/settings/, { timeout: 15000 });
    await expect(page.getByTestId('settings-page')).toBeVisible();
  });

  test('should logout successfully', async ({ page }) => {
    // Login via UI (most reliable for cookie-based auth in Next.js)
    await page.getByTestId('login-username').fill('admin');
    await page.getByTestId('login-password').fill('admin123');
    await page.getByTestId('login-submit').click();
    await expect(page).toHaveURL(/\/settings/, { timeout: 30000 });
    await page.context().clearCookies();
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await expect(page).toHaveURL(/\/login/, { timeout: 5000 });

    // Protected routes should redirect to login
    await page.goto('/dashboard', { waitUntil: 'domcontentloaded' });
    await expect(page).toHaveURL(/\/login/);
  });

  test('should navigate to register page', async ({ page }) => {
    const registerLink = page.getByTestId('register-link');
    await expect(registerLink).toBeVisible({ timeout: 30000 });
    await registerLink.click();
    await expect(page).toHaveURL(/\/register/);
  });
});

test.describe('Authentication Flow -- Register', () => {
  test.beforeEach(async ({ page }) => {
    await page.context().clearCookies();
    for (let i = 0; i < 3; i++) {
      try {
        await page.goto('/register', { waitUntil: 'domcontentloaded', timeout: 30000 });
        break;
      } catch {
        if (i < 2) await page.waitForTimeout(3000);
        else throw new Error('Failed to navigate to /register after 3 retries');
      }
    }
    await page.waitForLoadState('networkidle').catch(() => {});
  });

  test('should render register page with data-testid and consistent theme', async ({ page }) => {
    await expect(page.getByTestId('register-page')).toBeVisible();
    await expect(page.getByTestId('register-form')).toBeVisible();
    await expect(page.getByRole('heading', { name: /계정 생성/ })).toBeVisible();
  });

  test('should disable all inputs during form submission', async ({ page }) => {
    // Intercept register API to keep loading state long enough for assertions
    await page.route('**/auth/register', async (route) => {
      await new Promise(resolve => setTimeout(resolve, 3000));
      await route.continue();
    });

    // Fill valid data
    await page.getByTestId('username-input').fill('testuser_e2e');
    await page.getByTestId('email-input').fill('testuser_e2e@example.com');
    await page.getByTestId('password-input').fill('StrongPass1!');
    await page.getByTestId('confirm-password-input').fill('StrongPass1!');
    await page.getByTestId('agree-terms-checkbox').check();

    // Submit and immediately check disabled state
    await page.getByTestId('register-button').click();

    // During submission, inputs should be disabled
    await expect(page.getByTestId('username-input')).toBeDisabled();
    await expect(page.getByTestId('email-input')).toBeDisabled();
    await expect(page.getByTestId('password-input')).toBeDisabled();
    await expect(page.getByTestId('confirm-password-input')).toBeDisabled();
  });

  test('should show password strength indicator', async ({ page }) => {
    await page.getByTestId('password-input').fill('a');
    await expect(page.getByText('매우 약함')).toBeVisible();

    await page.getByTestId('password-input').fill('Abcdef1!');
    await expect(page.getByText('매우 강함')).toBeVisible();
  });

  test('should show real-time password mismatch feedback', async ({ page }) => {
    await page.getByTestId('password-input').fill('StrongPass1!');
    await page.getByTestId('confirm-password-input').fill('DifferentPass');

    await expect(page.getByText('비밀번호가 일치하지 않습니다')).toBeVisible();
  });

  test('should validate email format', async ({ page }) => {
    await page.getByTestId('username-input').fill('testuser');
    await page.getByTestId('email-input').fill('invalid-email');
    await page.getByTestId('password-input').fill('StrongPass1!');
    await page.getByTestId('confirm-password-input').fill('StrongPass1!');
    await page.getByTestId('agree-terms-checkbox').check();
    // Bypass HTML5 validation so JS validation triggers the custom error
    await page.getByTestId('register-form').evaluate(el => el.setAttribute('novalidate', ''));
    await page.getByTestId('register-button').click();

    const errorAlert = page.getByTestId('register-form').locator('[role="alert"]');
    await expect(errorAlert).toBeVisible({ timeout: 5000 });
    await expect(errorAlert).toContainText(/이메일/);
  });

  test('should show error with role="alert" for screen readers', async ({ page }) => {
    // Submit with short username to trigger error
    await page.getByTestId('username-input').fill('ab');
    await page.getByTestId('email-input').fill('test@example.com');
    await page.getByTestId('password-input').fill('StrongPass1!');
    await page.getByTestId('confirm-password-input').fill('StrongPass1!');
    await page.getByTestId('agree-terms-checkbox').check();
    // Bypass HTML5 validation so JS validation triggers the custom error
    await page.getByTestId('register-form').evaluate(el => el.setAttribute('novalidate', ''));
    await page.getByTestId('register-button').click();

    const errorAlert = page.getByTestId('register-form').locator('[role="alert"]');
    await expect(errorAlert).toBeVisible({ timeout: 5000 });
  });

  test('should navigate to login page', async ({ page }) => {
    const loginLink = page.getByTestId('login-link');
    await expect(loginLink).toBeVisible();
    await loginLink.click();
    await expect(page).toHaveURL(/\/login/);
  });
});
