import { test } from '@playwright/test';

const baseUrl = process.env.PLAYWRIGHT_BASE_URL || 'http://localhost:8080';

const devices = [
  { name: 'iphone-6-9-pro-max', viewport: { width: 1320, height: 2868 }, label: '6.9 iPhone' },
  { name: 'iphone-6-7-plus', viewport: { width: 1290, height: 2796 }, label: '6.7 iPhone' },
  { name: 'iphone-6-5-pro-max', viewport: { width: 1242, height: 2688 }, label: '6.5 iPhone' },
  { name: 'iphone-5-5-plus', viewport: { width: 1242, height: 2208 }, label: '5.5 iPhone' },
  { name: 'ipad-12-9', viewport: { width: 2048, height: 2732 }, label: '12.9 iPad' },
];

const screens = [
  { name: 'login', path: '/' },
  { name: 'signup', path: '/?signup=1' },
];

test.describe('App Store screenshots', () => {
  test.beforeEach(async ({ page }) => {
    // Local preview is cross-origin to the hosted API and that origin sends
    // no CORS headers, so stub the boot probe and anonymous config endpoints.
    await page.route('https://hosted.autobrainservice.app/**', (route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        headers: { 'access-control-allow-origin': '*' },
        body: JSON.stringify({ status: 'ok', signup_enabled: true }),
      }),
    );
  });

  for (const device of devices) {
    for (const screen of screens) {
      test(`${device.label} — ${screen.name}`, async ({ page }) => {
        await page.setViewportSize(device.viewport);
        await page.goto(`${baseUrl}${screen.path}`);
        await page.waitForLoadState('networkidle');
        await page.waitForTimeout(6000);
        await page.screenshot({
          path: `tests/visual/screenshots/${device.name}/${screen.name}.png`,
        });
      });
    }
  }
});
