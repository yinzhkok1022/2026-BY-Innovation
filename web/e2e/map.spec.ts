import { expect, test } from '@playwright/test'
import { freshPage } from './helpers'

/**
 * 看护范围:展台地图
 * - 10 个展台、分区图例、默认空态面板
 * - 点击 SVG 展台切换选中态与详情面板(技术/专家)
 * - ?booth= 查询参数直达预选
 * - 详情面板内技术按钮跳转详情页
 */

test.beforeEach(async ({ page }) => {
  await freshPage(page)
})

test('地图渲染 10 个展台与四大展区筛选,默认显示空态面板', async ({ page }) => {
  await page.goto('/map')
  await expect(page.getByRole('heading', { name: '展台地图' })).toBeVisible()
  await expect(page.locator('.map-booth')).toHaveCount(10)
  await expect(page.locator('.map-legend__item')).toHaveCount(4)
  await expect(page.locator('.map-legend__subchip')).toHaveCount(3)
  await expect(page.locator('.booth-panel--empty')).toContainText('从地图中选择一个展台')
})

test('支持按展区筛选和搜索定位展台', async ({ page }) => {
  await page.goto('/map')
  await page.locator('.map-legend__item', { hasText: '生态' }).click()
  await expect(page.locator('.map-booth--dimmed')).toHaveCount(8)
  await page.locator('.map-legend__item', { hasText: '生态' }).click()
  await expect(page.locator('.map-booth--dimmed')).toHaveCount(0)

  await page.getByTestId('map-search-input').fill('C10')
  await page.getByTestId('map-search-input').press('Enter')
  await expect(page.locator('.booth-panel h2')).toHaveText('清洁能源展台')
})

test('点击展台显示详情面板与技术/专家列表', async ({ page }) => {
  await page.goto('/map')
  await page.locator('.map-booth').filter({ hasText: 'C10' }).click()
  await expect(page.locator('.map-booth--active')).toHaveText(/C10/)
  await expect(page.locator('.booth-panel h2')).toHaveText('清洁能源展台')
  await expect(page.locator('.booth-panel__tech')).toHaveCount(2)
  // 再切换到另一个展台
  await page.locator('.map-booth').filter({ hasText: 'A05' }).click()
  await expect(page.locator('.booth-panel h2')).toHaveText('孪生与维护展台')
})

test('通过 URL 查询参数直达指定展台', async ({ page }) => {
  await page.goto('/map?booth=A12')
  await expect(page.locator('.map-booth--active')).toHaveText(/A12/)
  await expect(page.locator('.booth-panel h2')).toHaveText('智能制造展台')
  await expect(page.locator('.booth-panel__tech')).toHaveCount(2)
})

test('详情面板技术按钮跳转技术详情', async ({ page }) => {
  await page.goto('/map?booth=A12')
  await page.locator('.booth-panel__tech').first().click()
  await expect(page).toHaveURL(/\/tech\/T001$/)
})
