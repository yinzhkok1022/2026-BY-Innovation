import { expect, test } from '@playwright/test'
import { freshPage } from './helpers'

/**
 * 看护范围:我的收藏
 * - 空收藏提示
 * - 详情页收藏后列表出现对应卡片,可从收藏页取消
 * - 刷新后收藏仍保留(localStorage 持久化)
 */

test.beforeEach(async ({ page }) => {
  await freshPage(page)
})

test('空收藏显示引导文案', async ({ page }) => {
  await page.goto('/favorites')
  await expect(page.locator('.favorites__empty')).toContainText('还没有收藏')
})

test('收藏 → 列表展示 → 取消收藏 → 空态 完整闭环', async ({ page }) => {
  // 在详情页收藏两项
  await page.goto('/tech/T001')
  await page.getByRole('button', { name: '☆ 收藏该技术' }).click()
  await page.goto('/tech/T003')
  await page.getByRole('button', { name: '☆ 收藏该技术' }).click()
  // 收藏页按收藏顺序展示
  await page.goto('/favorites')
  const cards = page.locator('.favorites__list article')
  await expect(cards).toHaveCount(2)
  await expect(cards.nth(0).getByRole('heading')).toHaveText('自适应协作机器人系统')
  await expect(cards.nth(1).getByRole('heading')).toHaveText('高效储能技术')
  // 从收藏页取消第一项
  await cards.nth(0).getByTitle('取消收藏').click()
  await expect(cards).toHaveCount(1)
  await expect(cards.first().getByRole('heading')).toHaveText('高效储能技术')
  // 刷新后仍是剩余项(持久化)
  await page.reload()
  await expect(cards).toHaveCount(1)
  await expect(cards.first().getByRole('heading')).toHaveText('高效储能技术')
  // 取消最后一项回到空态
  await cards.first().getByTitle('取消收藏').click()
  await expect(page.locator('.favorites__empty')).toBeVisible()
})
