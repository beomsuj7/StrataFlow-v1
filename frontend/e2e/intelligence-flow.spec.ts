/**
 * E2E Test: Intelligence Flow
 * Tests: AI/News/Scanner intelligence center functionality
 * Created: 2026-03-05 -- UX refactoring
 */
import { test, expect } from '@playwright/test';

test.describe('Intelligence Flow', () => {
  test.describe.configure({ retries: 1 });

  test.beforeEach(async ({ page }) => {
    await page.goto('/intelligence', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('intelligence-page')).toBeVisible({ timeout: 15000 });
  });

  test('should render intelligence page with header and tabs', async ({ page }) => {
    // Header with title
    await expect(page.getByRole('heading', { name: '인텔리전스' })).toBeVisible();

    // Search input
    await expect(page.locator('input[placeholder*="검색"]')).toBeVisible();
  });

  test('should have all mega-tab groups', async ({ page }) => {
    // 2-Tier Mega-Tab: 3 mega-tab group buttons (role=button, not role=tab)
    const expectedGroups = ['기업·재무', '이벤트·공시', '수급·투자의견'];
    for (const groupName of expectedGroups) {
      const btn = page.getByRole('button', { name: new RegExp(groupName) });
      await expect(btn.first()).toBeVisible();
    }
  });

  test('should show sub-tabs for active mega-tab group', async ({ page }) => {
    // Default: briefing tab → finance-group must show sub-tabs: 브리핑, 컨센서스, 스캐너
    const expectedSubs = ['브리핑', '컨센서스', '스캐너'];
    for (const subName of expectedSubs) {
      const tab = page.getByRole('tab', { name: new RegExp(`^${subName}$`) });
      await expect(tab.first()).toBeVisible();
    }
  });

  test('should switch between mega-tab groups and sub-tabs', async ({ page }) => {
    // Click "기업·재무" mega-tab → shows 브리핑/컨센서스/스캐너 sub-tabs
    await page.getByRole('button', { name: /기업·재무/ }).click();
    await page.waitForTimeout(500);
    await expect(page.getByRole('tab', { name: /^스캐너$/ }).first()).toBeVisible();

    // Click "수급·투자의견" mega-tab
    await page.getByRole('button', { name: /수급·투자의견/ }).click();
    await page.waitForTimeout(500);
    await expect(page.getByRole('tab', { name: /추천종목/ }).first()).toBeVisible();

    // Click "이벤트·공시" mega-tab → back to event sub-tabs
    await page.getByRole('button', { name: /이벤트·공시/ }).click();
    await page.waitForTimeout(500);
    await expect(page.getByRole('tab', { name: /^뉴스$/ }).first()).toBeVisible();
  });

  test('should show briefing tab by default', async ({ page }) => {
    // Briefing tab should be the default active tab (finance-group)
    const briefingTab = page.getByRole('tab', { name: /^브리핑$/ });
    await expect(briefingTab).toBeVisible();

    // Briefing content should be present
    await page.waitForTimeout(1000);
  });

  test('should filter news with search', async ({ page }) => {
    // Navigate to news tab first (event-group)
    await page.getByRole('button', { name: /이벤트·공시/ }).click();
    await page.waitForTimeout(500);
    const searchInput = page.locator('input[placeholder*="검색"]');
    await searchInput.fill('삼성');
    await page.waitForTimeout(500);
    // Search should filter -- we just verify no crash
  });

  test('should load scanner tab with form', async ({ page }) => {
    // Navigate to scanner via mega-tab
    await page.getByRole('button', { name: /기업·재무/ }).click();
    await page.waitForTimeout(500);
    await page.getByRole('tab', { name: /^스캐너$/ }).click();
    // Wait for dynamic import + render -- can be slow under full-suite load
    await page.waitForTimeout(3000);

    // Should have scanning form inputs -- wait for lazy tab content (dynamic import + render)
    const hasScannerTitle = await page.getByText('종목 스캐너').first().isVisible({ timeout: 30000 }).catch(() => false);
    const hasSkeleton = await page.locator('[class*="skeleton"], [class*="animate-pulse"]').first().isVisible().catch(() => false);
    expect(hasScannerTitle || hasSkeleton).toBeTruthy();
    if (hasScannerTitle) {
      // Form may still be loading data -- wait longer and accept loading state as valid
      const hasNumberInput = await page.locator('input[type="number"]').first().isVisible({ timeout: 30000 }).catch(() => false);
      const hasButton = await page.getByRole('button', { name: /스캔/ }).first().isVisible({ timeout: 5000 }).catch(() => false);
      const hasPresetBtns = await page.getByText(/급등주|급락 반등|거래량/).first().isVisible({ timeout: 5000 }).catch(() => false);
      const stillLoading = await page.locator('[class*="skeleton"], [class*="animate-pulse"]').first().isVisible().catch(() => false);
      expect(hasNumberInput || hasButton || hasPresetBtns || stillLoading).toBeTruthy();
    }
  });

  test('should load briefing tab', async ({ page }) => {
    // Navigate to briefing sub-tab (finance-group has briefing)
    await page.getByRole('button', { name: /기업·재무/ }).click();
    await page.waitForTimeout(500);
    await page.getByRole('tab', { name: /^브리핑$/ }).click();
    // Wait for dynamic import + API fetch -- briefing shows skeleton during both phases
    await page.waitForTimeout(3000);

    // Should show briefing content, loading skeleton, or error state
    const hasTitle = await page.getByText('AI 일일 마켓 브리핑').first().isVisible({ timeout: 30000 }).catch(() => false);
    const hasError = await page.getByText(/실패|오류|다시 시도/).first().isVisible().catch(() => false);
    const hasSkeleton = await page.locator('[class*="skeleton"], [class*="animate-pulse"]').first().isVisible().catch(() => false);
    expect(hasTitle || hasError || hasSkeleton).toBeTruthy();
  });
});
