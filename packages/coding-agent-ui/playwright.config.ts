import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests/component',
  use: {
    baseURL: 'http://127.0.0.1:5175',
    launchOptions: { executablePath: process.env.XI_PLAYWRIGHT_CHROMIUM },
  },
  webServer: {
    command: 'npm exec -- vite --host 127.0.0.1 --port 5175 --strictPort',
    url: 'http://127.0.0.1:5175/tests/component/index.html',
    reuseExistingServer: !process.env.CI,
  },
})
