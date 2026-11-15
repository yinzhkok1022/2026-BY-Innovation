import { expect, test } from '@playwright/test'
import { FAV_KEY, freshPage } from './helpers'

/**
 * 看护范围:技术详情页
 * - 四段式内容(问题/优势场景/展台专家/案例)与建议交流问题完整
 * - 收藏状态与 localStorage 双向一致,可反复切换
 * - 不存在的编号显示未找到提示
 * - 「前往展台」携带展台编号进入地图
 */

test.beforeEach(async ({ page }) => {
  await freshPage(page)
})

test('T001 详情页四段信息与建议问题完整', async ({ page }) => {
  await page.goto('/tech/T001')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('自适应协作机器人系统')
  await expect(page.getByRole('heading', { name: '❓ 解决什么问题' })).toBeVisible()
  await expect(page.getByText('协作控制算法')).toBeVisible()
  // 展台信息 + 两位驻场专家 + 落地案例
  await expect(page.locator('.booth-box__name')).toContainText('智能制造展台')
  await expect(page.locator('.expert-item')).toHaveCount(2)
  await expect(page.getByRole('heading', { name: '🏆 落地案例' })).toBeVisible()
  await expect(page.locator('.suggest-card li')).toHaveCount(3)
})

test('不存在的技术编号显示未找到提示', async ({ page }) => {
  await page.goto('/tech/T999')
  await expect(page.getByText('未找到该技术成果,可能已被移除。')).toBeVisible()
})

test('收藏切换与 localStorage 同步', async ({ page }) => {
  await page.goto('/tech/T001')
  const favBtn = page.getByRole('button', { name: /收藏该技术|已收藏/ })
  await expect(favBtn).toHaveText('☆ 收藏该技术')
  await favBtn.click()
  await expect(favBtn).toHaveText('★ 已收藏')
  expect(await page.evaluate((k) => localStorage.getItem(k), FAV_KEY)).toContain('T001')
  // 再点一次取消
  await favBtn.click()
  await expect(favBtn).toHaveText('☆ 收藏该技术')
  expect(await page.evaluate((k) => localStorage.getItem(k), FAV_KEY)).toBe('[]')
})

test('前往展台按钮携带展台编号进入地图并预选', async ({ page }) => {
  await page.goto('/tech/T001')
  await page.getByRole('button', { name: '前往展台 →' }).click()
  await expect(page).toHaveURL(/\/map\?booth=A12$/)
  await expect(page.locator('.booth-panel h2')).toHaveText('智能制造展台')
})
