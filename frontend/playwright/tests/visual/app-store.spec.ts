import { test } from '@playwright/test';

const baseUrl = process.env.PLAYWRIGHT_BASE_URL || 'http://localhost:8080';

// Apple App Store pixel sizes = logical viewport * deviceScaleFactor.
const devices = [
  { name: 'iphone-6-9-pro-max', viewport: { width: 440, height: 956 }, dpr: 3, mobile: true, label: '6.9 iPhone' },
  { name: 'iphone-6-7-plus', viewport: { width: 430, height: 932 }, dpr: 3, mobile: true, label: '6.7 iPhone' },
  { name: 'iphone-6-5-pro-max', viewport: { width: 414, height: 896 }, dpr: 3, mobile: true, label: '6.5 iPhone' },
  { name: 'iphone-5-5-plus', viewport: { width: 414, height: 736 }, dpr: 3, mobile: true, label: '5.5 iPhone' },
  { name: 'ipad-12-9', viewport: { width: 1024, height: 1366 }, dpr: 2, mobile: true, label: '12.9 iPad' },
];

const screens = [
  { name: 'login', path: '/' },
  { name: 'server-setup', path: '/?screen=server-setup' },
];

for (const device of devices) {
  for (const screen of screens) {
    test(`${device.label} — ${screen.name}`, async ({ browser }) => {
      const context = await browser.newContext({
        viewport: device.viewport,
        deviceScaleFactor: device.dpr,
        isMobile: device.mobile,
        hasTouch: device.mobile,
      });
      const page = await context.newPage();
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
      await page.goto(`${baseUrl}${screen.path}`);
      await page.waitForLoadState('networkidle');
      await page.waitForTimeout(6000);
      await page.screenshot({
        path: `tests/visual/screenshots/${device.name}/${screen.name}.png`,
      });
      await context.close();
    });
  }
}
