/**
 * Playwright Configuration (Optimized for 300+ tests)
 *
 * Strategy:
 * - Local: Chromium only (fast feedback)
 * - CI (PR): Chromium + Firefox
 * - Nightly (FULL_CROSS_BROWSER=true): All browsers + mobile
 * - Backend bottleneck considered (limited workers)
 */

import { defineConfig, devices } from '@playwright/test';
import path from 'path';

// Environment
const PORT = process.env.PORT || 30001;
const BASE_URL = process.env.BASE_URL || `http://localhost:${PORT}`;
const AUTH_FILE = path.join(__dirname, 'e2e/.auth/user.json');

// Flags
const isCI = !!process.env.CI;
const isFull = process.env.FULL_CROSS_BROWSER === 'true';

export default defineConfig({
  testDir: './e2e',

  // Reduced timeout (slow tests should be fixed, not hidden)
  timeout: 60 * 1000,

  fullyParallel: true,
  forbidOnly: isCI,
  retries: isCI ? 2 : 1,

  // Balance between speed and backend reliability
  workers: 6,

  reporter: [
    ['html', { outputFolder: 'playwright-report' }],
    ['list'],
    ['json', { outputFile: 'test-results/results.json' }],
  ],

  use: {
    baseURL: BASE_URL,

    // Only collect heavy artifacts when retrying
    trace: 'on-first-retry',
    screenshot: 'only-on-failure',
    video: 'off',

    viewport: { width: 1440, height: 900 },

    actionTimeout: 10000,
    navigationTimeout: 30000,
  },

  expect: {
    timeout: 8000,
  },

  projects: [
    /**
     * 1️⃣ Setup project (login once)
     */
    {
      name: 'setup',
      testMatch: /auth\.setup\.ts/,
    },

    /**
     * 2️⃣ Always run Chromium
     */
    {
      name: 'chromium',
      use: {
        ...devices['Desktop Chrome'],
        storageState: AUTH_FILE,
      },
      dependencies: ['setup'],
    },

    /**
     * 3️⃣ Add Firefox only in CI
     */
    ...(isCI
      ? [
          {
            name: 'firefox',
            use: {
              ...devices['Desktop Firefox'],
              storageState: AUTH_FILE,
            },
            dependencies: ['setup'],
          },
        ]
      : []),

    /**
     * 4️⃣ Full cross-browser (Nightly only)
     */
    ...(isFull
      ? [
          {
            name: 'webkit',
            use: {
              ...devices['Desktop Safari'],
              storageState: AUTH_FILE,
            },
            dependencies: ['setup'],
          },
          {
            name: 'Mobile Chrome',
            use: {
              ...devices['Pixel 5'],
              storageState: AUTH_FILE,
            },
            dependencies: ['setup'],
          },
          {
            name: 'Mobile Safari',
            use: {
              ...devices['iPhone 12'],
              storageState: AUTH_FILE,
            },
            dependencies: ['setup'],
          },
          {
            name: 'iPad',
            use: {
              ...devices['iPad Pro'],
              storageState: AUTH_FILE,
            },
            dependencies: ['setup'],
          },
        ]
      : []),
  ],

  // Local dev server (disabled in Docker)
  webServer: process.env.USE_DOCKER
    ? undefined
    : {
        command: isCI
          ? 'npm run build && npm run start'
          : 'npm run dev',
        url: BASE_URL,
        reuseExistingServer: !isCI,
        timeout: 90 * 1000,
      },
});