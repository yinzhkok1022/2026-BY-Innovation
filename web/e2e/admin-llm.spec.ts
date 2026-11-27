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

  test('错误口令登录提示失败并停留在登录页', async ({ page }) => {
    await page.goto('/login')
    await page.getByTestId('login-username').fill('admin')
    await page.getByTestId('login-password').fill('wrong-password')
    await page.getByTestId('login-submit').click()
    await expect(page.locator('.el-message')).toBeVisible()
    await expect(page).toHaveURL(/\/login/)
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

  test('可切换真实调用查看主模型与视觉模型配置项及测试入口', async ({ page }) => {
    await page.goto('/admin/llm')
    await expect(page.getByText('离线演示(Mock)').first()).toBeVisible()
    await page.locator('.el-form-item', { hasText: 'MOCK 模式' }).locator('.el-switch').click()
    await expect(page.getByText('真实调用').first()).toBeVisible()
    await expect(page.getByRole('button', { name: '测试连接' })).toBeVisible()
    await expect(page.getByText('PPT 导入视觉模型（可选）')).toBeVisible()
    await expect(page.getByRole('button', { name: '测试视觉模型' })).toBeVisible()

    // 切回 Mock 并保存，保持隔离环境离线模式
    await page.locator('.el-form-item', { hasText: 'MOCK 模式' }).locator('.el-switch').click()
    await expect(page.getByText('离线演示(Mock)').first()).toBeVisible()
    await page.getByRole('button', { name: '保存配置' }).click()
    await expect(page.locator('.el-message')).toContainText('配置已保存并立即生效')
  })
})
