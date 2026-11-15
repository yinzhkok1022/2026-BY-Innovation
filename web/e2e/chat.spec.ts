import { expect, test } from '@playwright/test'
import { freshPage } from './helpers'

/**
 * 看护范围:AI 连续对话
 * - 详情页打开对话面板携带话题上下文,回复围绕当前技术
 * - 连续追问保持同一话题;清空会话与收起面板
 * - 首页全局对话无话题时返回通用欢迎语
 * - 空消息不发送
 */

const openChat = async (page: import('@playwright/test').Page) => {
  await page.goto('/tech/T001')
  await page.locator('.suggest-card__ask').click()
  await expect(page.locator('.chat-panel')).toBeVisible()
  await expect(page.locator('.chat-panel__context')).toHaveText('话题: 自适应协作机器人系统')
}

test.beforeEach(async ({ page }) => {
  await freshPage(page)
})

test('详情页对话回复围绕当前技术并支持连续追问', async ({ page }) => {
  await openChat(page)
  const input = page.locator('.chat-panel__input input')
  await input.fill('这个技术解决什么问题')
  await input.press('Enter')
  const bubbles = page.locator('.chat-bubble')
  await expect(bubbles).toHaveCount(2)
  await expect(bubbles.nth(0)).toHaveText('这个技术解决什么问题')
  // MOCK 模式回复包含当前技术名
  await expect(bubbles.nth(1)).toContainText('自适应协作机器人系统')
  // 连续追问:上下文仍保持同一技术
  await input.fill('它的展台号是多少')
  await input.press('Enter')
  await expect(bubbles).toHaveCount(4)
  await expect(bubbles.nth(3)).toContainText('自适应协作机器人系统')
})

test('清空会话后回到初始提示', async ({ page }) => {
  await openChat(page)
  const input = page.locator('.chat-panel__input input')
  await input.fill('你好')
  await input.press('Enter')
  await expect(page.locator('.chat-bubble')).toHaveCount(2)
  await page.locator('.chat-panel__icon-btn[title="清空会话"]').click()
  await expect(page.locator('.chat-bubble')).toHaveCount(0)
  await expect(page.locator('.chat-panel__hint')).toBeVisible()
})

test('收起面板后不再显示', async ({ page }) => {
  await openChat(page)
  await page.locator('.chat-panel__icon-btn[title="收起"]').click()
  await expect(page.locator('.chat-panel')).toHaveCount(0)
})

test('首页全局对话无话题上下文时返回通用欢迎语', async ({ page }) => {
  await page.goto('/')
  await page.locator('.rail-card__chat-btn').click()
  await expect(page.locator('.chat-panel')).toBeVisible()
  await expect(page.locator('.chat-panel__context')).toHaveCount(0)
  const input = page.locator('.chat-panel__input input')
  await input.fill('有哪些机器人相关的技术')
  await input.press('Enter')
  await expect(page.locator('.chat-bubble')).toHaveCount(2)
  await expect(page.locator('.chat-bubble').nth(1)).toContainText('演示模式')
})

test('空消息不发送', async ({ page }) => {
  await openChat(page)
  await page.locator('.chat-panel__input input').press('Enter')
  await expect(page.locator('.chat-bubble')).toHaveCount(0)
})
