import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  workers: 1,
  timeout: 50_000,
  use: {
    baseURL: process.env.YONT_IO_E2E_URL || 'http://127.0.0.1:8000',
    viewport: { width: 1440, height: 1000 },
    browserName: 'chromium',
    actionTimeout: 9000,
    launchOptions: {
      executablePath: process.env.YONT_IO_CHROME_PATH || undefined,
      args: ['--enable-webgl','--use-angle=swiftshader','--enable-unsafe-swiftshader'],
    },
    screenshot: 'only-on-failure',
    trace: 'off',
  },
})
