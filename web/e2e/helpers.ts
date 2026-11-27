import type { APIRequestContext, Page } from '@playwright/test'
import { readFileSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = dirname(fileURLToPath(import.meta.url))

export const API_BASE = 'http://127.0.0.1:8000'

/** 管理后台测试账号,与 server/.env.example 的默认值一致 */
export const ADMIN_USERNAME = 'admin'
export const ADMIN_PASSWORD = 'admin123'

/** 每个用例开始前清空本地状态,保证用例之间互不影响 */
export async function freshPage(page: Page) {
  await page.goto('/')
  await page.evaluate(() => localStorage.clear())
}

/** 走真实登录页链路登录管理后台;redirect 为登录后的回跳地址 */
export async function adminLogin(page: Page, redirect?: string) {
  const target = redirect || '/admin'
  await page.goto(`/login?redirect=${encodeURIComponent(target)}`)
  await page.getByTestId('login-username').fill(ADMIN_USERNAME)
  await page.getByTestId('login-password').fill(ADMIN_PASSWORD)
  await page.getByTestId('login-submit').click()
  await page.waitForURL(target)
}

/** 为 request 夹具直接换取 Bearer token(不经页面) */
export async function fetchAdminToken(request: APIRequestContext) {
  const resp = await request.post(`${API_BASE}/api/admin/login`, {
    data: { username: ADMIN_USERNAME, password: ADMIN_PASSWORD },
  })
  if (!resp.ok()) throw new Error(`登录失败: ${resp.status()}`)
  const body = (await resp.json()) as { token: string }
  return body.token
}

/**
 * 仓库种子 data/(只读对照:断言测试不污染种子)与后端隔离数据目录
 * server/.e2e-data/(globalSetup 播种,INNOVATION_DATA_DIR 指向,测试可写)。
 * 后端每次请求都重新读盘(load_library),因此写回文件即恢复,无需重启服务。
 * 供导入用例使用:测试前备份隔离目录,测试后还原,保证多次运行结果一致。
 */
const SEED_DATA_DIR = resolve(__dirname, '../../server/tests/fixtures/seed_data')
const DATA_DIR = resolve(__dirname, '../../server/.e2e-data')
const DATA_FILES = ['techs.json', 'booths.json', 'experts.json', 'departments.json'] as const

export { DATA_DIR, SEED_DATA_DIR }

export function backupData(): Record<string, string> {
  const snapshot: Record<string, string> = {}
  for (const file of DATA_FILES) {
    snapshot[file] = readFileSync(resolve(DATA_DIR, file), 'utf-8')
  }
  return snapshot
}

export function restoreData(snapshot: Record<string, string>) {
  rmSync(resolve(DATA_DIR, 'media'), { recursive: true, force: true })
  for (const file of DATA_FILES) {
    writeFileSync(resolve(DATA_DIR, file), snapshot[file])
  }
}
