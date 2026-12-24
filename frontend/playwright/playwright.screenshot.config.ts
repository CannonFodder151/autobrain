import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: 'tests',
  snapshotDir: 'tests/visual/__screenshots__',
  timeout: 120000,
  retries: 0,
  use: {
    baseURL: 'http://localhost:8080',
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
});
