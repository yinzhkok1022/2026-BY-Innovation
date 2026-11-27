import { expect, test } from '@playwright/test'
import { freshPage } from './helpers'

/**
 * 看护范围:技术详情页
 * - 四段式内容(问题/优势场景/展台专家/案例)与建议交流问题完整
 * - 点击建议问题可直接唤起 AI 导览并发送
 * - 不存在的编号显示未找到提示
 * - 「前往展台」携带展台编号进入地图
 */

test.beforeEach(async ({ page }) => {
  await freshPage(page)
})

test('T001 详情页四段信息与建议问题完整', async ({ page }) => {
  await page.goto('/tech/T001')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('自适应协作机器人系统')
  await expect(page.getByRole('heading', { name: '解决什么问题' })).toBeVisible()
  await expect(page.getByText('协作控制算法')).toBeVisible()
  // 展台信息 + 两位驻场专家 + 落地案例
  await expect(page.locator('.booth-box__name')).toContainText('智能制造展台')
  await expect(page.locator('.expert-item')).toHaveCount(2)
  await expect(page.getByRole('heading', { name: '落地案例' })).toBeVisible()
  await expect(page.locator('.suggest-card li')).toHaveCount(3)
})

test('点击建议交流问题直接唤起 AI 对话并发送', async ({ page }) => {
  await page.goto('/tech/T001')
  await page.locator('.suggest-card__q').first().click()
  await expect(page.locator('.chat-panel')).toBeVisible()
  await expect(page.locator('.chat-panel__context')).toHaveText('话题: 自适应协作机器人系统')
  await expect(page.locator('.chat-bubble')).toHaveCount(2)
})

test('不存在的技术编号显示未找到提示', async ({ page }) => {
  await page.goto('/tech/T999')
  await expect(page.getByText('未找到该技术成果,可能已被移除。')).toBeVisible()
})

test('前往展台按钮携带展台编号进入地图并预选', async ({ page }) => {
  await page.goto('/tech/T001')
  await page.getByRole('button', { name: '前往展台 →' }).click()
  await expect(page).toHaveURL(/\/map\?booth=A12$/)
  await expect(page.locator('.booth-panel h2')).toHaveText('智能制造展台')
})
