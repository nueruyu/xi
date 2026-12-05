import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests/e2e',
  reporter: 'list',
  fullyParallel: Boolean(process.env.CI),
  workers: process.env.CI ? 2 : undefined,
  use: {
    baseURL: 'http://localhost:5173',
    launchOptions: { executablePath: process.env.XI_PLAYWRIGHT_CHROMIUM },
  },
  webServer: [
    {
      command: 'npm run dev -- --mode mock',
      url: 'http://localhost:5173',
      reuseExistingServer: !process.env.CI,
    },
    {
      command: 'npm run dev -- --port 5174',
      url: 'http://localhost:5174',
      reuseExistingServer: !process.env.CI,
    },
  ],
})
