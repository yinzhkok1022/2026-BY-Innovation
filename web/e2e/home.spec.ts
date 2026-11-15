import { expect, test } from '@playwright/test'
import { FAV_KEY, freshPage } from './helpers'

/**
 * 看护范围:首页(参观端入口)
 * - 浏览态完整展示 20 条技术成果、侧栏展台迷你地图与热门标签
 * - 智能推荐:输入需求 → 骨架屏 → 推荐卡片(序号 + 推荐理由)
 * - 空输入不触发请求
 * - 热门标签一键带入并搜索
 * - 卡片收藏写入 localStorage、查看详情正确跳转
 */

test.beforeEach(async ({ page }) => {
  await freshPage(page)
})

test('浏览态展示 20 条技术成果与侧栏信息', async ({ page }) => {
  await expect(page.getByRole('heading', { name: '全部技术成果' })).toBeVisible()
  const cards = page.locator('.results-panel article')
  await expect(cards).toHaveCount(20)
  // 浏览态不显示推荐序号
  await expect(page.locator('.tech-card__rank')).toHaveCount(0)
  // 侧栏:迷你地图渲染全部 10 个展台(A12/E05 抽查)+ 展台地图入口 + 8 个热门标签
  const miniMap = page.getByRole('complementary').getByRole('img', { name: '展台迷你地图' })
  await expect(miniMap).toBeVisible()
  await expect(miniMap).toContainText('A12')
  await expect(miniMap).toContainText('E05')
  await expect(page.getByRole('complementary').getByRole('link', { name: '点击查看展台地图 →' })).toBeVisible()
  await expect(page.getByRole('complementary').getByRole('button', { name: '人工智能' })).toBeVisible()
})

test('智能推荐返回带序号与推荐理由的结果卡', async ({ page }) => {
  await page.getByRole('textbox').fill('机器人自动化')
  await page.getByRole('button', { name: '智能推荐 →' }).click()
  await expect(page.getByRole('heading', { name: '为你推荐以下技术' })).toBeVisible()
  const cards = page.locator('.results-panel article')
  await expect(cards).toHaveCount(3)
  // 第一名固定为自适应协作机器人系统,且带推荐理由与序号
  await expect(cards.first().getByRole('heading')).toHaveText('自适应协作机器人系统')
  await expect(cards.first().locator('.tech-card__rank')).toHaveText('1')
  await expect(cards.first().locator('.tech-card__reason, p').filter({ hasText: '与「机器人自动化」' })).toBeVisible()
})

test('空输入点击智能推荐不改变浏览态', async ({ page }) => {
  await page.getByRole('button', { name: '智能推荐 →' }).click()
  await expect(page.getByRole('heading', { name: '全部技术成果' })).toBeVisible()
  await expect(page.locator('.results-panel article')).toHaveCount(20)
})

test('热门标签一键带入并触发推荐', async ({ page }) => {
  await page.getByRole('complementary').getByRole('button', { name: '人工智能' }).click()
  await expect(page.getByRole('textbox')).toHaveValue('人工智能')
  await expect(page.getByRole('heading', { name: '为你推荐以下技术' })).toBeVisible()
  await expect(page.locator('.results-panel article').first().getByRole('heading')).toHaveText('自适应协作机器人系统')
})

test('卡片收藏写入 localStorage 并可在详情页看到已收藏', async ({ page }) => {
  const firstCard = page.locator('.results-panel article').first()
  await firstCard.getByTitle('收藏').click()
  await expect(firstCard.getByTitle('取消收藏')).toBeVisible()
  const ids = await page.evaluate((key) => JSON.parse(localStorage.getItem(key) || '[]'), FAV_KEY)
  expect(ids).toContain('T001')
  // 详情页收藏按钮呈已收藏状态
  await page.goto('/tech/T001')
  await expect(page.getByRole('button', { name: '★ 已收藏' })).toBeVisible()
})

test('查看详情跳转到对应技术详情页', async ({ page }) => {
  await page.locator('.results-panel article').first().getByRole('button', { name: '查看详情 →' }).click()
  await expect(page).toHaveURL(/\/tech\/T001$/)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('自适应协作机器人系统')
})

test('关于我们页面正常渲染', async ({ page }) => {
  await page.getByRole('link', { name: '关于我们' }).click()
  await expect(page).toHaveURL(/\/about$/)
  await expect(page.getByRole('heading', { name: '关于我们' })).toBeVisible()
  await expect(page.getByText('AI 智能导航')).toBeVisible()
})
