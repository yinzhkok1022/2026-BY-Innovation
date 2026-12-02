import { expect, test } from '@playwright/test'
import { freshPage } from './helpers'

/**
 * 看护范围:电子屏首页(AI 合作撮合官单页闭环)
 * - 待机态一屏呈现 3 条精选创新成果、手写多行输入框、快捷提问词、多选需求标签与展馆速览入口
 * - 自然语言匹配:输入需求 → 3 张带百分比圆环与「最佳推荐」角标的结果卡(匹配度非递增)
 * - 零打字匹配:仅点选多选需求标签(含「其他 ∨」展开池)即可一键匹配
 * - 快捷提问词一键填入并触发匹配
 * - 空输入且未选标签点击「一键匹配」保持待机态
 * - 点击卡片/「查看详情」在当前屏滑出详情抽屉,关闭后输入与推荐结果完整保留
 * - 展馆速览抽屉切换「全部技术成果」与「展馆展台图」
 */

test.beforeEach(async ({ page }) => {
  await freshPage(page)
})

test('待机态一屏展示 3 条精选成果、输入区与多选标签', async ({ page }) => {
  await expect(page.getByRole('heading', { name: '2026年北研创新技术展' })).toBeVisible()
  await expect(page.getByText('聚AI全栈之力，筑安全技术之基，成全要素创新之势')).toBeVisible()
  await expect(page.getByRole('heading', { name: '告诉我你的技术需求' })).toBeVisible()
  const cards = page.locator('.match-cards-stack article')
  await expect(cards).toHaveCount(3)
  await expect(cards.first().getByRole('heading')).toHaveText('自适应协作机器人系统')
  // 快捷提问词(由成果库动态生成 4 条)与多选标签可见
  await expect(page.getByTestId('quick-prompt-chip')).toHaveCount(4)
  await expect(page.locator('.demand-tags__grid .tag-chip', { hasText: '人工智能' }).first()).toBeVisible()
  await expect(page.getByTestId('more-tags-btn')).toBeVisible()
})

test('输入需求一键匹配返回带百分比圆环与最佳推荐角标的结果卡', async ({ page }) => {
  await page.getByRole('textbox', { name: '描述你的技术需求' }).fill('机器人自动化')
  await page.getByTestId('match-submit-btn').click()

  await expect(page.getByRole('heading', { name: /为你找到\s*3\s*个最佳合作推荐/ })).toBeVisible()
  const cards = page.locator('.match-cards-stack article')
  await expect(cards).toHaveCount(3)

  // 第一名有「最佳推荐」角标、固定命中自适应协作机器人系统、带匹配理由
  await expect(cards.first().locator('.match-card__ribbon')).toContainText('最佳推荐')
  await expect(cards.first().getByRole('heading')).toHaveText('自适应协作机器人系统')
  await expect(cards.first().locator('.match-card__reason')).toContainText('与「机器人自动化」')

  // 3 张卡均展示 60%-98% 百分比圆环且降序排列,并明确标识关键词粗排模式(MOCK)
  await expect(page.getByTestId('match-mode-badge')).toContainText('关键词粗排')
  await expect(cards.first().getByTestId('card-match-source')).toContainText('关键词粗排')
  const scoreTexts = await page.getByTestId('match-score').allTextContents()
  expect(scoreTexts).toHaveLength(3)
  const scores = scoreTexts.map((t) => Number.parseInt(t.replace('%', ''), 10))
  for (const s of scores) {
    expect(s).toBeGreaterThanOrEqual(60)
    expect(s).toBeLessThanOrEqual(98)
  }
  expect(scores[0]).toBeGreaterThanOrEqual(scores[1])
  expect(scores[1]).toBeGreaterThanOrEqual(scores[2])
})

test('零打字场景:仅勾选需求标签也可一键匹配,且支持展开其他标签', async ({ page }) => {
  await page.locator('.demand-tags__grid .tag-chip', { hasText: '新能源' }).first().click()
  await page.getByTestId('more-tags-btn').click()
  await page.locator('.more-tags-popover .tag-chip', { hasText: '储能' }).first().click()
  await page.getByTestId('match-submit-btn').click()

  await expect(page.getByRole('heading', { name: /为你找到\s*\d+\s*个最佳合作推荐/ })).toBeVisible()
  await expect(page.locator('.match-cards-stack article').first().getByRole('heading')).toHaveText('高效储能技术')
  await expect(page.getByTestId('match-score').first()).toContainText('%')
})

test('点击动态生成的快捷提问词直接填入并触发智能匹配', async ({ page }) => {
  // 先勾选一个需求标签,验证点击快捷提问词时会自动清空已选标签避免交叉污染
  const energyTag = page.locator('.demand-tags__grid .tag-chip', { hasText: '新能源' }).first()
  await energyTag.click()
  await expect(energyTag).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.demand-tags__sub')).toContainText('已选 1 项')

  const firstChip = page.getByTestId('quick-prompt-chip').first()
  const label = (await firstChip.textContent())?.trim() || ''
  expect(label.length).toBeGreaterThan(0)
  await firstChip.click()
  await expect(energyTag).toHaveAttribute('aria-pressed', 'false')
  await expect(page.locator('.demand-tags__sub')).toContainText('可多选')
  await expect(page.getByRole('textbox', { name: '描述你的技术需求' })).toHaveValue(new RegExp(label.replace(/…$/, '')))
  await expect(page.getByRole('heading', { name: /为你找到\s*\d+\s*个最佳合作推荐/ })).toBeVisible()
  await expect(page.getByTestId('match-score').first()).toContainText('%')
})

test('空输入且未选标签点击一键匹配保持待机态', async ({ page }) => {
  await page.getByTestId('match-submit-btn').click()
  await expect(page.getByRole('heading', { name: /精选\s*3\s*个热门创新成果/ })).toBeVisible()
  await expect(page.getByTestId('match-score')).toHaveCount(0)
})

test('点击查看详情滑出详情抽屉,关闭后保留当前匹配结果', async ({ page }) => {
  await page.getByRole('textbox', { name: '描述你的技术需求' }).fill('机器人自动化')
  await page.getByTestId('match-submit-btn').click()
  await expect(page.getByRole('heading', { name: /为你找到\s*3\s*个最佳合作推荐/ })).toBeVisible()

  await page.locator('.match-cards-stack article').first().getByRole('button', { name: '查看详情' }).click()
  const drawer = page.getByTestId('tech-detail-drawer')
  await expect(drawer).toBeVisible()
  await expect(drawer.getByRole('heading', { name: '自适应协作机器人系统' })).toBeVisible()
  await expect(drawer).toContainText('智能制造展台')
  await expect(drawer).toContainText('张老师')

  // 关闭抽屉回到单页主屏,原有输入与结果仍在
  await page.getByTestId('drawer-close-back').click()
  await expect(drawer).toHaveCount(0)
  await expect(page.getByRole('textbox', { name: '描述你的技术需求' })).toHaveValue('机器人自动化')
  await expect(page.locator('.match-cards-stack article')).toHaveCount(3)
})

test('展馆速览抽屉支持浏览全部技术与切换展台平面图', async ({ page }) => {
  await page.getByTestId('dock-all-btn').click()
  const explore = page.getByTestId('quick-explore-drawer')
  await expect(explore).toBeVisible()
  await expect(explore.locator('.mini-tech-card')).toHaveCount(20)

  await explore.getByRole('tab', { name: /展馆展台图/ }).click()
  await expect(explore.locator('.kiosk-map-booth')).toHaveCount(10)
  await explore.locator('.kiosk-map-booth').filter({ hasText: 'C10' }).click()
  await expect(explore.locator('.explore-booth-detail h3')).toHaveText('清洁能源展台')
})

test('界面明确区分 LLM 大模型精选与关键词粗排降级结果', async ({ page }) => {
  await page.route(/\/api\/recommend(\/stream)?$/, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        query: '产线瑕疵排查',
        message: null,
        match_mode: 'llm',
        cards: [
          {
            rank: 1,
            tech_id: 'T002',
            name: 'AI视觉质检解决方案',
            tags: ['人工智能', '机器视觉'],
            summary: '表面缺陷自动检测',
            reason: '语义识别到产线瑕疵排查诉求',
            match_score: 94,
            booth_id: 'B03',
            booth_name: '质量检测展台',
            department: '质量控制部',
            media_count: 0,
            match_source: 'llm_semantic',
          },
          {
            rank: 2,
            tech_id: 'T001',
            name: '自适应协作机器人系统',
            tags: ['人工智能', '机器人'],
            summary: '柔性装配机器人',
            reason: '产线自动化相关',
            match_score: 82,
            booth_id: 'A12',
            booth_name: '智能制造展台',
            department: '智能制造部',
            media_count: 0,
            match_source: 'llm',
          },
        ],
      }),
    })
  })

  await page.getByRole('textbox', { name: '描述你的技术需求' }).fill('产线瑕疵排查')
  await page.getByTestId('match-submit-btn').click()

  await expect(page.getByTestId('match-mode-badge')).toContainText('AI 大模型精选')
  const sources = page.getByTestId('card-match-source')
  await expect(sources.nth(0)).toContainText('LLM 语义发现')
  await expect(sources.nth(1)).toContainText('LLM 精选')
})
