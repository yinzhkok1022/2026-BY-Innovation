import { expect, test } from '@playwright/test'
import { adminLogin, freshPage } from './helpers'

/**
 * 看护范围:登录门禁 + 大模型配置页
 * - 未登录访问 /admin 一律跳登录页
 * - 登录成功回跳原地址
 * - 配置页加载当前生效值,保存后提示立即生效
 * (后端以 INNOVATION_LLM_CONFIG_FILE 指向隔离配置文件,写入不污染开发配置)
 */

test.describe('登录门禁', () => {
  test.beforeEach(async ({ page }) => {
    await freshPage(page)
  })

  test('未登录访问 /admin 跳转登录页', async ({ page }) => {
    await page.goto('/admin')
    await page.waitForURL(/\/login/)
    await expect(page.getByTestId('login-username')).toBeVisible()
  })

  test('登录成功回跳原地址', async ({ page }) => {
    await adminLogin(page, '/admin/llm')
    await expect(page.getByRole('heading', { name: '大模型配置' })).toBeVisible()
  })
})

test.describe('大模型配置页', () => {
  test.beforeEach(async ({ page }) => {
    await freshPage(page)
    await adminLogin(page)
  })

  test('加载生效配置并可保存(Mock 离线模式)', async ({ page }) => {
    await page.goto('/admin/llm')
    await expect(page.getByText('离线演示(Mock)').first()).toBeVisible()
    await page.getByRole('button', { name: '保存配置' }).click()
    await expect(page.locator('.el-message')).toContainText('配置已保存并立即生效')
  })
})
