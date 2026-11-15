import { defineConfig, devices } from '@playwright/test'

/**
 * 端到端看护测试配置。
 *
 * - 走本机已安装的 Chrome(channel: 'chrome'),无需额外下载浏览器;
 *   CI 无 Chrome 时可把 channel 改为 'chromium' 并执行 npx playwright install chromium。
 * - webServer 会在前后端未启动时自动拉起,已启动则直接复用。
 * - workers 固定为 1:导入用例会写 data/*.json,串行保证断言确定性。
 */
export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  expect: { timeout: 5_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [['list'], ['html', { open: 'never' }]],
  outputDir: './test-results',
  use: {
    baseURL: 'http://localhost:5173',
    channel: 'chrome',
    headless: true,
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
  webServer: [
    {
      command: 'cd ../server && .venv/Scripts/uvicorn.exe app.main:app --port 8000',
      url: 'http://127.0.0.1:8000/api/health',
      reuseExistingServer: true,
      timeout: 60_000,
    },
    {
      command: 'npm run dev',
      url: 'http://localhost:5173',
      reuseExistingServer: true,
      timeout: 60_000,
    },
  ],
})
