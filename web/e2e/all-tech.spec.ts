import { expect, test } from '@playwright/test'
import { freshPage } from './helpers'

/**
 * 看护范围:全部技术页
 * - 20 项初始数据,部门/领域下拉选项完整,31 个标签
 * - 部门筛选、标签多选 AND 语义、清空筛选
 * - 组合无结果时的空态文案
 * - 行点击跳转详情
 */

test.beforeEach(async ({ page }) => {
  await freshPage(page)
})

const rows = (page: import('@playwright/test').Page) => page.locator('.tech-row')

test('初始展示 20 项与筛选器选项', async ({ page }) => {
  await page.goto('/all')
  await expect(rows(page)).toHaveCount(20)
  await expect(page.locator('.all-tech__count')).toHaveText('共 20 项')
  const selects = page.locator('.filter-bar__select')
  await expect(selects.nth(0).locator('option')).toHaveCount(7) // 全部部门 + 6 个
  await expect(selects.nth(1).locator('option')).toHaveCount(7) // 全部领域 + 6 个
  await expect(page.locator('.filter-tags__chip')).toHaveCount(31)
})

test('部门筛选收窄结果', async ({ page }) => {
  await page.goto('/all')
  await page.locator('.filter-bar__select').first().selectOption({ label: '智能制造部' })
  await expect(page.locator('.all-tech__count')).toHaveText('共 4 项')
  await expect(rows(page).filter({ hasText: '自适应协作机器人系统' })).toHaveCount(1)
})

test('标签多选为 AND 语义', async ({ page }) => {
  await page.goto('/all')
  // 仅选 人工智能 → 多项
  await page.locator('.filter-tags__chip', { hasText: '人工智能' }).first().click()
  const aiOnly = await page.locator('.all-tech__count').textContent()
  expect(aiOnly).not.toBe('共 20 项')
  // 叠加 机器人 → 仅同时含两个标签的 2 项
  await page.locator('.filter-tags__chip', { hasText: '机器人' }).first().click()
  await expect(page.locator('.all-tech__count')).toHaveText('共 2 项')
  await expect(rows(page).filter({ hasText: '自适应协作机器人系统' })).toHaveCount(1)
  await expect(rows(page).filter({ hasText: '无人叉车调度系统' })).toHaveCount(1)
  // 已选中的标签再次点击取消
  await page.locator('.filter-tags__chip--on', { hasText: '机器人' }).click()
  await expect(page.locator('.filter-tags__chip--on')).toHaveCount(1)
})

test('清空筛选恢复全量', async ({ page }) => {
  await page.goto('/all')
  await page.locator('.filter-bar__select').first().selectOption({ label: '智能制造部' })
  await page.locator('.filter-tags__chip', { hasText: '人工智能' }).first().click()
  await expect(page.locator('.all-tech__count')).toHaveText('共 3 项')
  await page.locator('.filter-bar__reset').click()
  await expect(page.locator('.all-tech__count')).toHaveText('共 20 项')
  await expect(page.locator('.filter-tags__chip--on')).toHaveCount(0)
})

test('组合筛选无结果时显示空态文案', async ({ page }) => {
  await page.goto('/all')
  await page.locator('.filter-bar__select').first().selectOption({ label: '智能制造部' })
  await page.locator('.filter-tags__chip', { hasText: '新能源' }).first().click()
  await expect(page.locator('.all-tech__count')).toHaveText('共 0 项')
  await expect(page.locator('.all-tech__empty')).toContainText('没有符合筛选条件')
})

test('点击行名跳转对应详情页', async ({ page }) => {
  await page.goto('/all')
  await rows(page).filter({ hasText: '高效储能技术' }).locator('.tech-row__name').click()
  await expect(page).toHaveURL(/\/tech\/T003$/)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('高效储能技术')
})
