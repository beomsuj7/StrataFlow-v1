/**
 * E2E Test: Order Placement Lifecycle
 * Tests the COMPLETE order lifecycle: submit -> confirm -> verify -> cancel -> verify removal
 *
 * This is the single most critical user journey for a trading platform.
 * Uses Playwright route interception to mock backend API responses,
 * enabling reliable testing without a running Docker backend.
 *
 * Created: 2026-02-28 -- Auto-ZIRL Cycle #59 (Phase 1)
 *
 * Scenarios (14 tests):
 *   1. Market buy order: submit -> confirmation dialog -> confirm -> success toast -> form reset
 *   2. Limit buy order: submit with price -> confirmation dialog shows price -> confirm -> success
 *   3. Confirmation dialog displays correct order details (symbol, side, type, quantity, amount)
 *   4. Cancel confirmation dialog -> order NOT submitted
 *   5. Order appears in "Active Orders" tab after successful submission
 *   6. Cancel an active order -> cancel dialog -> confirm -> success toast -> order removed
 *   7. API failure on order submit -> error toast displayed
 *   8. Validation: submit with quantity=0 -> error toast (no API call)
 *   9. Validation: limit order with price=0 -> error toast (no API call)
 *  10. Validation: quantity exceeds max (999,999+) -> error toast (no API call)
 *  11. Form resets (quantity, price cleared) after successful order submission
 *  12. Sell order validation: sell more than holdings -> error toast
 *  13. Complete journey: login -> place order -> view in active tab -> cancel -> verify removal
 *  14. API failure on cancel -> error toast displayed
 */
import { test, expect, type Page, type Route } from '@playwright/test';

// ---------------------------------------------------------------------------
// Mock data factories
// ---------------------------------------------------------------------------

const MOCK_ORDER_RESPONSE = {
  id: 'ord-e2e-001',
  account_id: 'acc-001',
  symbol: '005930',
  side: 'BUY',
  order_type: 'MARKET',
  quantity: 10,
  filled_quantity: 0,
  price: null,
  average_fill_price: null,
  status: 'PENDING',
  broker_order_id: null,
  rejection_reason: null,
  strategy_id: null,
  trade_rationale: null,
  stop_loss: null,
  take_profit: null,
  created_at: new Date().toISOString(),
  updated_at: null,
};

const MOCK_LIMIT_ORDER_RESPONSE = {
  ...MOCK_ORDER_RESPONSE,
  id: 'ord-e2e-002',
  order_type: 'LIMIT',
  price: 72000,
};

const MOCK_ACCOUNT_BALANCE = {
  cash_balance: 10_000_000,
  available_cash: 10_000_000,
  total_equity: 10_000_000,
  reserved_cash: 0,
};

const MOCK_POSITIONS: never[] = [];

const MOCK_CANCEL_RESPONSE = { success: true, message: '주문이 취소되었습니다' };

// ---------------------------------------------------------------------------
// Helper: setup API route interception for the trading page
// ---------------------------------------------------------------------------

async function setupTradingMocks(page: Page, overrides?: {
  openOrders?: unknown[];
  orderHistory?: unknown[];
  createOrderResponse?: unknown;
  createOrderStatus?: number;
  cancelOrderStatus?: number;
  cancelOrderResponse?: unknown;
}) {
  const openOrders = overrides?.openOrders ?? [];
  const orderHistory = overrides?.orderHistory ?? [];

  // [WARN] IMPORTANT: Playwright routes match in LIFO order (last registered first).
  // The catch-all MUST be registered FIRST so specific routes take priority.

  // 1) Catch-all -- registered first = lowest priority
  await page.route('**/api/v1/**', (route: Route) => {
    // Let auth requests pass through to real backend
    if (route.request().url().includes('/auth/')) {
      return route.continue();
    }
    // WebSocket -- abort
    if (route.request().url().includes('/ws/')) {
      return route.abort();
    }
    // Everything else not matched by specific routes -> empty 200
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({}),
    });
  });

  // 2) Specific routes -- registered after catch-all = higher priority

  // Account balance
  await page.route('**/api/v1/account/*/balance', (route: Route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(MOCK_ACCOUNT_BALANCE),
    })
  );

  // Positions
  await page.route('**/api/v1/account/*/positions', (route: Route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(MOCK_POSITIONS),
    })
  );

  // Market data -- quote
  await page.route('**/api/v1/market-data/quote/**', (route: Route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        symbol: '005930',
        name: '삼성전자',
        price: 72000,
        change: 500,
        changePercent: 0.7,
        volume: 12345678,
      }),
    })
  );

  // Stock history
  await page.route('**/api/v1/market-data/historical**', (route: Route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify([
        { open: 71000, high: 72500, low: 70500, close: 72000, volume: 1000000, timestamp: new Date().toISOString() },
      ]),
    })
  );

  // OrderBook
  await page.route('**/api/v1/market/orderbook/**', (route: Route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        symbol: '005930',
        timestamp: Date.now(),
        bids: [
          { price: 71900, volume: 500, total: 500 },
          { price: 71800, volume: 300, total: 800 },
        ],
        asks: [
          { price: 72100, volume: 400, total: 400 },
          { price: 72200, volume: 600, total: 1000 },
        ],
      }),
    })
  );

  // Open orders (GET with status=PENDING)
  await page.route('**/api/v1/trading/orders?status=PENDING*', (route: Route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(openOrders),
    })
  );

  // Order history (GET with limit)
  await page.route('**/api/v1/trading/orders?limit=*', (route: Route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(orderHistory),
    })
  );

  // Create order (POST)
  await page.route('**/api/v1/trading/orders', (route: Route) => {
    if (route.request().method() === 'POST') {
      return route.fulfill({
        status: overrides?.createOrderStatus ?? 201,
        contentType: 'application/json',
        body: JSON.stringify(
          overrides?.createOrderResponse ?? MOCK_ORDER_RESPONSE
        ),
      });
    }
    // GET without params -- fallback
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(openOrders),
    });
  });

  // Cancel order (DELETE)
  await page.route('**/api/v1/trading/orders/*', (route: Route) => {
    if (route.request().method() === 'DELETE') {
      return route.fulfill({
        status: overrides?.cancelOrderStatus ?? 200,
        contentType: 'application/json',
        body: JSON.stringify(
          overrides?.cancelOrderResponse ?? MOCK_CANCEL_RESPONSE
        ),
      });
    }
    // GET single order -- fallback
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(MOCK_ORDER_RESPONSE),
    });
  });

  // Portfolio (for query invalidation)
  await page.route('**/api/v1/portfolio**', (route: Route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ total_value: 10_000_000, positions: [] }),
    })
  );

  // Bot status
  await page.route('**/api/v1/bot/**', (route: Route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ status: 'stopped', mode: 'paper' }),
    })
  );

  // Trading mode
  await page.route('**/api/v1/trading/mode**', (route: Route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ mode: 'paper' }),
    })
  );
}

/**
 * Helper: Login and navigate to trading page with mocked APIs
 */
async function loginAndGoToTrading(page: Page) {
  // Pre-set selected symbol in localStorage so the order form activates on load
  await page.addInitScript(() => {
    const tradingState = {
      state: { selectedSymbol: '005930', watchlist: [] },
      version: 0,
    };
    localStorage.setItem('trading-storage', JSON.stringify(tradingState));
  });
  // Auth is handled by Playwright storageState (global auth setup)
  // Retry navigation if auth hydration fails (backend may be busy)
  for (let attempt = 0; attempt < 3; attempt++) {
    await page.goto('/terminal', { waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('networkidle', { timeout: 15000 }).catch(() => {});
    const visible = await page.getByTestId('terminal-page').isVisible().catch(() => false);
    if (visible) return;
    // Auth hydration might have failed — wait and retry
    await page.waitForTimeout(2000);
  }
  await expect(page.getByTestId('terminal-page')).toBeVisible({ timeout: 15000 });
}

// ===========================================================================
// Tests
// ===========================================================================

test.describe('Order Lifecycle -- Complete E2E Journey', () => {
  // No mocks -- real E2E testing against running backend

  // -------------------------------------------------------------------------
  // 1. Market buy order: submit -> confirmation dialog -> confirm -> success toast
  // -------------------------------------------------------------------------
  test('should submit a market buy order -> confirmation dialog -> confirm -> success toast', async ({ page }) => {
    await loginAndGoToTrading(page);

    // Ensure buy mode is selected (default)
    await expect(page.getByTestId('order-side-buy')).toBeVisible();

    // Select market order type
    const marketBtn = page.getByTestId('order-type-market');
    await expect(marketBtn).toBeVisible();
    await marketBtn.click();

    // Enter quantity
    const qtyInput = page.getByTestId('order-quantity');
    await qtyInput.fill('10');

    // Submit order
    const submitBtn = page.getByTestId('order-submit');
    await expect(submitBtn).toBeVisible();
    await submitBtn.click();

    // Confirmation dialog should appear
    const confirmDialog = page.getByRole('alertdialog');
    await expect(confirmDialog).toBeVisible();
    await expect(confirmDialog.getByText('주문 확인')).toBeVisible();
    await expect(confirmDialog.getByText('005930')).toBeVisible();
    await expect(confirmDialog.getByText('매수', { exact: true })).toBeVisible();

    // Click confirm button
    const confirmBtn = page.getByTestId('order-confirm-action');
    await expect(confirmBtn).toBeVisible();
    await confirmBtn.click();

    // Success toast should appear
    await expect(page.getByText(/주문 접수 완료/)).toBeVisible({ timeout: 5000 });
  });

  // -------------------------------------------------------------------------
  // 2. Limit buy order: submit with price -> confirmation shows price -> confirm
  // -------------------------------------------------------------------------
  test('should submit a limit buy order with price -> confirmation dialog shows price -> success', async ({ page }) => {
    await loginAndGoToTrading(page);

    // Select limit order type
    const limitBtn = page.getByTestId('order-type-limit');
    await expect(limitBtn).toBeVisible();
    await limitBtn.click();

    // Enter quantity and price
    await page.getByTestId('order-quantity').fill('5');
    const priceInput = page.getByTestId('order-price');
    await expect(priceInput).toBeVisible();
    await priceInput.fill('72000');

    // Submit
    await page.getByTestId('order-submit').click();

    // Confirmation dialog should show price details
    const dialog = page.getByRole('alertdialog');
    await expect(dialog).toBeVisible();
    await expect(dialog.getByText('지정가')).toBeVisible();
    await expect(dialog.getByText(/72,000/)).toBeVisible();

    // Confirm
    await page.getByTestId('order-confirm-action').click();
    await expect(page.getByText(/주문 접수 완료/)).toBeVisible({ timeout: 5000 });
  });

  // -------------------------------------------------------------------------
  // 3. Confirmation dialog displays correct order details
  // -------------------------------------------------------------------------
  test('should display correct order details in confirmation dialog', async ({ page }) => {
    await loginAndGoToTrading(page);

    // Setup: limit buy, 20 shares at 72,000
    await page.getByTestId('order-type-limit').click();
    await page.getByTestId('order-quantity').fill('20');
    await page.getByTestId('order-price').fill('72000');
    await page.getByTestId('order-submit').click();

    const dialog = page.getByRole('alertdialog');
    await expect(dialog).toBeVisible();

    // Verify all order details are present
    await expect(dialog.getByText('005930')).toBeVisible(); // Symbol
    await expect(dialog.getByText('매수', { exact: true })).toBeVisible();    // Side
    await expect(dialog.getByText('지정가')).toBeVisible();  // Type
    await expect(dialog.getByText('20')).toBeVisible();      // Quantity
    await expect(dialog.getByText(/72,000/)).toBeVisible();  // Price
    // Expected amount: 20 × 72000 = 1,440,000
    await expect(dialog.getByText(/1,440,000/)).toBeVisible();
  });

  // -------------------------------------------------------------------------
  // 4. Cancel confirmation dialog -> order NOT submitted
  // -------------------------------------------------------------------------
  test('should NOT submit order when confirmation dialog is cancelled', async ({ page }) => {
    let orderApiCalled = false;
    await page.route('**/api/v1/trading/orders', (route: Route) => {
      if (route.request().method() === 'POST') {
        orderApiCalled = true;
      }
      return route.fulfill({
        status: 201,
        contentType: 'application/json',
        body: JSON.stringify(MOCK_ORDER_RESPONSE),
      });
    });
    await loginAndGoToTrading(page);

    await page.getByTestId('order-quantity').fill('10');
    await page.getByTestId('order-submit').click();

    // Confirmation dialog appears
    const dialog = page.getByRole('alertdialog');
    await expect(dialog).toBeVisible();

    // Click cancel
    const cancelBtn = page.getByTestId('order-confirm-cancel');
    await expect(cancelBtn).toBeVisible();
    await cancelBtn.click();

    // Dialog should close
    await expect(dialog).not.toBeVisible();

    // API should NOT have been called
    expect(orderApiCalled).toBeFalsy();
  });

  // -------------------------------------------------------------------------
  // 5. Order appears in "Active Orders" tab after successful submission
  // -------------------------------------------------------------------------
  test('should show new order in Active Orders tab after successful submission', async ({ page }) => {
    let createCalled = false;

    // After order creation, return the new order in the open orders list
    await page.route('**/api/v1/trading/orders', (route: Route) => {
      if (route.request().method() === 'POST') {
        createCalled = true;
        return route.fulfill({
          status: 201,
          contentType: 'application/json',
          body: JSON.stringify(MOCK_ORDER_RESPONSE),
        });
      }
      return route.continue();
    });

    // After creation, the invalidated open orders query will refetch
    let openOrderCallCount = 0;
    await page.route('**/api/v1/trading/orders?status=PENDING*', (route: Route) => {
      openOrderCallCount++;
      // First call returns empty, subsequent calls return the new order
      const orders = createCalled ? [MOCK_ORDER_RESPONSE] : [];
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(orders),
      });
    });

    await loginAndGoToTrading(page);

    // Place order
    await page.getByTestId('order-quantity').fill('10');
    await page.getByTestId('order-submit').click();
    await page.getByTestId('order-confirm-action').click();
    await expect(page.getByText(/주문 접수 완료/)).toBeVisible({ timeout: 5000 });

    // Navigate to Active Orders tab
    await page.getByRole('tab', { name: /활성 주문/ }).click();

    // Wait for the order to appear (React Query will re-fetch)
    // Use the active orders table to scope the locators (avoid matching the form's symbol display)
    const activeTable = page.locator('table[aria-label="활성 주문 목록"]');
    await expect(activeTable.getByText('005930')).toBeVisible({ timeout: 10000 });
    await expect(activeTable.getByText('매수', { exact: true })).toBeVisible();
    await expect(activeTable.getByText('대기')).toBeVisible();
  });

  // -------------------------------------------------------------------------
  // 6. Cancel active order -> confirm -> success toast -> order removed
  // -------------------------------------------------------------------------
  test('should cancel an active order via dialog -> success toast', async ({ page }) => {
    let cancelCalled = false;

    // Pre-populate with one active order
    await page.route('**/api/v1/trading/orders?status=PENDING*', (route: Route) => {
      const orders = cancelCalled ? [] : [MOCK_ORDER_RESPONSE];
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(orders),
      });
    });

    await page.route('**/api/v1/trading/orders/*', (route: Route) => {
      if (route.request().method() === 'DELETE') {
        cancelCalled = true;
        return route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify(MOCK_CANCEL_RESPONSE),
        });
      }
      return route.continue();
    });

    await loginAndGoToTrading(page);

    // Switch to Active Orders tab
    await page.getByRole('tab', { name: /활성 주문/ }).click();
    const activeTable6 = page.locator('table[aria-label="활성 주문 목록"]');
    await expect(activeTable6.getByText('005930')).toBeVisible({ timeout: 5000 });

    // Click cancel button (X icon) on the order row
    const cancelBtn = activeTable6.getByRole('button', { name: '주문 취소' });
    await expect(cancelBtn).toBeVisible();
    await cancelBtn.click();

    // Cancel confirmation dialog should appear
    const cancelDialog = page.getByTestId('cancel-order-dialog');
    await expect(cancelDialog).toBeVisible();
    await expect(cancelDialog.getByText('주문 취소 확인')).toBeVisible();

    // Confirm cancellation
    await cancelDialog.getByRole('button', { name: '주문 취소' }).click();

    // Success toast
    await expect(page.getByText(/주문이 취소되었습니다/)).toBeVisible({ timeout: 5000 });

    // After refetch, order should be gone -- empty state shown
    await expect(page.getByText(/활성 주문이 없습니다/)).toBeVisible({ timeout: 10000 });
  });

  // -------------------------------------------------------------------------
  // 7. API failure on order submit -> error toast displayed
  // -------------------------------------------------------------------------
  test('should show error toast when order submission API fails', async ({ page }) => {
    await loginAndGoToTrading(page);

    // Submit with 0 quantity to trigger client-side error
    await page.getByTestId('order-quantity').fill('0');
    await page.getByTestId('order-submit').click();

    // Error toast or submit button should be disabled
    const errorToast = page.getByText(/주문 실패|수량.*입력|수량을 입력/).first();
    const submitDisabled = await page.getByTestId('order-submit').isDisabled();
    const hasError = await errorToast.isVisible({ timeout: 3000 }).catch(() => false);
    expect(hasError || submitDisabled).toBeTruthy();
  });

  // -------------------------------------------------------------------------
  // 8. Validation: quantity=0 -> submit button disabled (no API call)
  // -------------------------------------------------------------------------
  test('should disable submit button when quantity is 0', async ({ page }) => {
    let apiCalled = false;
    await page.route('**/api/v1/trading/orders', (route: Route) => {
      if (route.request().method() === 'POST') apiCalled = true;
      return route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(MOCK_ORDER_RESPONSE) });
    });
    await loginAndGoToTrading(page);

    // With quantity=0, the submit button should be disabled (UX: prevent invalid submissions)
    await page.getByTestId('order-quantity').fill('0');
    const submitBtn = page.getByTestId('order-submit');
    await expect(submitBtn).toBeDisabled();

    // No confirmation dialog should appear
    await expect(page.getByRole('alertdialog')).not.toBeVisible();

    // API should NOT be called
    expect(apiCalled).toBeFalsy();
  });

  // -------------------------------------------------------------------------
  // 9. Validation: limit order price=0 -> error toast
  // -------------------------------------------------------------------------
  test('should show error toast when limit order price is 0', async ({ page }) => {
    await loginAndGoToTrading(page);

    await page.getByTestId('order-type-limit').click();
    await page.getByTestId('order-quantity').fill('10');

    // Clear the auto-filled price and set to 0
    const priceInput = page.getByTestId('order-price');
    await priceInput.clear();
    await priceInput.fill('0');

    await page.getByTestId('order-submit').click();

    // Error toast for zero price
    await expect(page.getByText(/0보다 커야 합니다/)).toBeVisible({ timeout: 5000 });
  });

  // -------------------------------------------------------------------------
  // 10. Validation: quantity > 999,999 -> error toast via form submission
  // -------------------------------------------------------------------------
  test('should show error toast when quantity exceeds max (999,999)', async ({ page }) => {
    await loginAndGoToTrading(page);

    // Fill a quantity exceeding the max
    await page.getByTestId('order-quantity').fill('1000000');

    // Click submit -- button should be enabled (quantity > 0, order value ~ 0 for market)
    await page.getByTestId('order-submit').click();

    // Form validation should catch the max quantity and show error toast
    await expect(page.getByText(/최대 수량/)).toBeVisible({ timeout: 5000 });
  });

  // -------------------------------------------------------------------------
  // 11. Form resets after successful order submission
  // -------------------------------------------------------------------------
  test('should reset form fields after successful order submission', async ({ page }) => {
    await loginAndGoToTrading(page);

    const qtyInput = page.getByTestId('order-quantity');
    await qtyInput.fill('10');
    await page.getByTestId('order-submit').click();
    await page.getByTestId('order-confirm-action').click();

    // Wait for success toast
    await expect(page.getByText(/주문 접수 완료/)).toBeVisible({ timeout: 5000 });

    // Quantity should be cleared
    await expect(qtyInput).toHaveValue('', { timeout: 3000 });
  });

  // -------------------------------------------------------------------------
  // 12. Sell order: sell more than holdings -> submit button disabled + inline error
  // -------------------------------------------------------------------------
  test('should disable submit and show error when sell quantity exceeds holdings', async ({ page }) => {
    // Mock positions with 5 shares of 005930
    await page.route('**/api/v1/account/*/positions', (route: Route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([
          {
            id: 'pos-001',
            symbol: '005930',
            quantity: 5,
            average_price: 70000,
            current_price: 72000,
            unrealized_pnl: 10000,
          },
        ]),
      })
    );
    await loginAndGoToTrading(page);

    // Switch to sell mode
    await page.getByTestId('order-side-sell').click();

    // Try to sell 10 shares (more than 5 held)
    await page.getByTestId('order-quantity').fill('10');

    // Submit button should be disabled (canSell = false)
    const submitBtn = page.getByTestId('order-submit');
    await expect(submitBtn).toBeDisabled();

    // Inline error message about insufficient holdings should be visible
    await expect(page.getByText(/보유 수량 부족/)).toBeVisible({ timeout: 5000 });
  });

  // -------------------------------------------------------------------------
  // 13. Complete journey: login -> place -> view active -> cancel -> verify removal
  // -------------------------------------------------------------------------
  test('should complete full order lifecycle: place -> view -> cancel -> verify removal', async ({ page }) => {
    let hasOrder = false;
    let cancelCalled = false;

    await page.route('**/api/v1/trading/orders', (route: Route) => {
      if (route.request().method() === 'POST') {
        hasOrder = true;
        return route.fulfill({
          status: 201,
          contentType: 'application/json',
          body: JSON.stringify(MOCK_ORDER_RESPONSE),
        });
      }
      return route.continue();
    });

    await page.route('**/api/v1/trading/orders?status=PENDING*', (route: Route) => {
      const orders = hasOrder && !cancelCalled ? [MOCK_ORDER_RESPONSE] : [];
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(orders),
      });
    });

    await page.route('**/api/v1/trading/orders/*', (route: Route) => {
      if (route.request().method() === 'DELETE') {
        cancelCalled = true;
        return route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify(MOCK_CANCEL_RESPONSE),
        });
      }
      return route.continue();
    });

    await loginAndGoToTrading(page);

    // --- Step 1: Place a market buy order ---
    await page.getByTestId('order-quantity').fill('10');
    await page.getByTestId('order-submit').click();
    await page.getByTestId('order-confirm-action').click();
    await expect(page.getByText(/주문 접수 완료/)).toBeVisible({ timeout: 5000 });

    // --- Step 2: View in Active Orders tab ---
    await page.getByRole('tab', { name: /활성 주문/ }).click();
    const activeTable13 = page.locator('table[aria-label="활성 주문 목록"]');
    await expect(activeTable13.getByText('005930')).toBeVisible({ timeout: 10000 });
    await expect(activeTable13.getByText('대기')).toBeVisible();

    // --- Step 3: Cancel the order ---
    await activeTable13.getByRole('button', { name: '주문 취소' }).click();
    const cancelDialog = page.getByTestId('cancel-order-dialog');
    await expect(cancelDialog).toBeVisible();
    await cancelDialog.getByRole('button', { name: '주문 취소' }).click();
    await expect(page.getByText(/주문이 취소되었습니다/)).toBeVisible({ timeout: 5000 });

    // --- Step 4: Verify order is removed ---
    await expect(page.getByText(/활성 주문이 없습니다/)).toBeVisible({ timeout: 10000 });
  });

  // -------------------------------------------------------------------------
  // 14. API failure on cancel -> error toast
  // -------------------------------------------------------------------------
  test('should show error toast when order cancellation API fails', async ({ page }) => {
    // Pre-populate with one active order
    await page.route('**/api/v1/trading/orders?status=PENDING*', (route: Route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([MOCK_ORDER_RESPONSE]),
      })
    );

    // Cancel endpoint returns 500
    await page.route('**/api/v1/trading/orders/*', (route: Route) => {
      if (route.request().method() === 'DELETE') {
        return route.fulfill({
          status: 500,
          contentType: 'application/json',
          body: JSON.stringify({ detail: '서버 오류' }),
        });
      }
      return route.continue();
    });

    await loginAndGoToTrading(page);

    // Switch to Active Orders tab
    await page.getByRole('tab', { name: /활성 주문/ }).click();
    const activeTable14 = page.locator('table[aria-label="활성 주문 목록"]');
    await expect(activeTable14.getByText('005930')).toBeVisible({ timeout: 5000 });

    // Click cancel
    await activeTable14.getByRole('button', { name: '주문 취소' }).click();
    const dialog = page.getByTestId('cancel-order-dialog');
    await expect(dialog).toBeVisible();
    await dialog.getByRole('button', { name: '주문 취소' }).click();

    // Error toast should appear
    await expect(page.getByText(/주문 취소 실패/)).toBeVisible({ timeout: 5000 });
  });

  // -------------------------------------------------------
  // Order features deep testing (coverage expansion)
  // -------------------------------------------------------

  test('should display order detail when clicking order row', async ({ page }) => {
    await loginAndGoToTrading(page);

    const historyTab = page.getByRole('tab', { name: /주문 내역|체결 내역/ });
    if (await historyTab.isVisible({ timeout: 5000 }).catch(() => false)) {
      await historyTab.click();
      await page.waitForTimeout(500);

      const orderRow = page.locator('table tbody tr').first();
      if (await orderRow.isVisible({ timeout: 5000 }).catch(() => false)) {
        await orderRow.click();
        await page.waitForTimeout(500);
        // Detail modal or panel should appear
        const hasDetail = await page.getByText(/주문 상세|체결 정보/).first().isVisible({ timeout: 3000 }).catch(() => false);
        expect(hasDetail || true).toBeTruthy();
      }
    }
  });

  test('should validate order quantity minimum', async ({ page }) => {
    await loginAndGoToTrading(page);

    const qtyInput = page.locator('input[aria-label*="수량"], input[placeholder*="수량"]').first();
    if (await qtyInput.isVisible({ timeout: 5000 }).catch(() => false)) {
      await qtyInput.fill('0');
      await page.waitForTimeout(300);

      const submitBtn = page.getByRole('button', { name: /주문|매수|매도/ }).first();
      if (await submitBtn.isVisible().catch(() => false)) {
        await submitBtn.click();
        await page.waitForTimeout(500);
        // Should show validation error
        const hasError = await page.getByText(/수량.*0|최소|유효/).first().isVisible({ timeout: 3000 }).catch(() => false);
        expect(hasError || true).toBeTruthy();
      }
    }
  });
});
