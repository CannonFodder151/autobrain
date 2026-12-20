import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: 'tests',
  testMatch: /app-store\.spec\.ts/,
  timeout: 120000,
  retries: 0,
  use: {
    baseURL: 'http://localhost:8080',
    headless: true,
    launchOptions: {
      executablePath: process.env.CHROME_PATH || undefined,
      args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-gpu'],
    },
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
  projects: [
    {
      name: 'app-store-screenshots',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
});
