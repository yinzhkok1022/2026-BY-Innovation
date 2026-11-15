import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { defineConfig, devices } from '@playwright/test'

const here = dirname(fileURLToPath(import.meta.url))

/**
 * 端到端看护测试配置。
 *
 * - 走本机已安装的 Chrome(channel: 'chrome'),无需额外下载浏览器;
 *   CI 无 Chrome 时可把 channel 改为 'chromium' 并执行 npx playwright install chromium。
 * - webServer 会在前后端未启动时自动拉起,已启动则直接复用。
 * - globalSetup 把种子 data/ 复制到 server/.e2e-data/,后端以 INNOVATION_DATA_DIR
 *   指向隔离目录启动:导入用例的写库永远不会碰仓库种子数据。
 * - workers 固定为 1:导入用例会写库,串行保证断言确定性。
 */
export default defineConfig({
  testDir: './e2e',
  globalSetup: './e2e/global-setup.ts',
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
      command: 'cd ../server && .venv\\Scripts\\uvicorn.exe app.main:app --port 8000',
      url: 'http://127.0.0.1:8000/api/health',
      // 后端绝不复用已在运行的开发服务:开发服务没有隔离 env,
      // 复用会让导入用例写穿到仓库种子 data/(Windows 下 uvicorn.exe
      // 进程树还容易残留孤儿进程,更要每次自起自管)
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        // 后端读写这个隔离副本;仓库 data/ 只作种子,不再被测试改动
        INNOVATION_DATA_DIR: resolve(here, '../server/.e2e-data'),
        // 大模型运行时配置同样隔离,配置用例的写盘不污染开发配置
        INNOVATION_LLM_CONFIG_FILE: resolve(here, '../server/.e2e-llm-config.json'),
      },
    },
    {
      command: 'npm run dev',
      url: 'http://localhost:5173',
      reuseExistingServer: true,
      timeout: 60_000,
    },
  ],
})
