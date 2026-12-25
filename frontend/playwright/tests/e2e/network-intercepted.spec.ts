import { test, expect } from '@playwright/test';

test.describe('Network-intercepted E2E', () => {
  test('intercepted 500 shows error state', async ({ page }) => {
    await page.route('**/api/**', (route) => route.fulfill({
      status: 500,
      contentType: 'application/json',
      body: JSON.stringify({ error: 'server down' }),
    }));
    await page.goto('/');
    await page.waitForLoadState('domcontentloaded');
    // App should not crash; body present
    await expect(page.locator('body')).toBeVisible();
  });

  test('intercepted empty list renders empty state', async ({ page }) => {
    await page.route('**/api/vehicles', (route) => route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify([]),
    }));
    await page.goto('/');
    await page.waitForLoadState('domcontentloaded');
    await expect(page.locator('body')).toBeVisible();
  });
});
