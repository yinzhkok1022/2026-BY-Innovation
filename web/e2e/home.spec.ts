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

test('待机态一屏展示 3 条精选成果、输入区与 6 个展区分类标签', async ({ page }) => {
  await expect(page.getByRole('heading', { name: '2026年北研创新技术展' })).toBeVisible()
  await expect(page.getByText('聚AI全栈之力，筑安全技术之基，成全要素创新之势')).toBeVisible()
  await expect(page.getByRole('heading', { name: '告诉我你的技术需求' })).toBeVisible()
  const cards = page.locator('.match-cards-stack article')
  await expect(cards).toHaveCount(3)
  await expect(cards.first().getByRole('heading')).toHaveText('自适应协作机器人系统')
  // 快捷提问词(由成果库动态生成 4 条)与 6 个展区分类需求标签可见，且不再显示「其他」按钮
  await expect(page.getByTestId('quick-prompt-chip')).toHaveCount(4)
  const tagChips = page.locator('.demand-tags__grid .tag-chip')
  await expect(tagChips).toHaveCount(6)
  await expect(tagChips).toHaveText([
    'AI全栈 · 辅助研发',
    'AI全栈 · 基础设施',
    'AI全栈 · 应用',
    '安全',
    '生态',
    '综合',
  ])
  await expect(page.getByTestId('more-tags-btn')).toHaveCount(0)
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

test('零打字场景:仅勾选展区分类标签也可一键精准匹配对应展区成果', async ({ page }) => {
  await page.locator('.demand-tags__grid .tag-chip', { hasText: '生态' }).first().click()
  await page.getByTestId('match-submit-btn').click()

  await expect(page.getByRole('heading', { name: /为你找到\s*\d+\s*个最佳合作推荐/ })).toBeVisible()
  await expect(page.locator('.match-cards-stack article').first().locator('.match-card__booth')).toContainText(/C07|C10/)
  await expect(page.getByTestId('match-score').first()).toContainText('%')
})

test('点击动态生成的快捷提问词直接填入并触发智能匹配', async ({ page }) => {
  // 先勾选一个展区需求标签,验证点击快捷提问词时会自动清空已选标签避免交叉污染
  const ecoTag = page.locator('.demand-tags__grid .tag-chip', { hasText: '生态' }).first()
  await ecoTag.click()
  await expect(ecoTag).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.demand-tags__sub')).toContainText('已选 1 项')

  const firstChip = page.getByTestId('quick-prompt-chip').first()
  const label = (await firstChip.textContent())?.trim() || ''
  expect(label.length).toBeGreaterThan(0)
  await firstChip.click()
  await expect(ecoTag).toHaveAttribute('aria-pressed', 'false')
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

test('粗排精排期显性展示 AI 深度匹配进度横幅并锁定重复点击，精排完成后解锁', async ({ page }) => {
  // 注入可控双阶段 SSE 流：立即推送 coarse 初步结果，待测试放行后再推送 final
  await page.evaluate(() => {
    const origFetch = window.fetch.bind(window)
    ;(window as any).__recommendFetchCount = 0
    ;(window as any).__finishRefine = null
    window.fetch = (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
      if (url.includes('/api/recommend/stream')) {
        ;(window as any).__recommendFetchCount += 1
        const encoder = new TextEncoder()
        const coarsePayload = {
          query: '产线质检',
          message: null,
          match_mode: 'coarse',
          refining: true,
          cards: [
            {
              rank: 1,
              tech_id: 'T002',
              name: 'AI视觉质检解决方案',
              tags: ['人工智能'],
              summary: '表面缺陷自动检测',
              reason: '关键词粗排初步命中',
              match_score: 86,
              booth_id: 'B03',
              booth_name: '视觉质检展台',
              department: '质量控制部',
              media_count: 0,
              match_source: 'coarse',
            },
          ],
        }
        const finalPayload = {
          query: '产线质检',
          message: null,
          match_mode: 'llm',
          cards: [
            {
              ...coarsePayload.cards[0],
              reason: '大模型深度语义分析确认最契合产线缺陷检测诉求',
              match_score: 95,
              match_source: 'llm',
            },
            {
              rank: 2,
              tech_id: 'T001',
              name: '自适应协作机器人系统',
              tags: ['人工智能'],
              summary: '柔性产线人机协作装配',
              reason: '可配合视觉质检实现产线自动化闭环',
              match_score: 84,
              booth_id: 'A12',
              booth_name: '智能制造展台',
              department: '智能制造部',
              media_count: 0,
              match_source: 'llm',
            },
          ],
        }
        const stream = new ReadableStream({
          start(controller) {
            controller.enqueue(encoder.encode(`event: coarse\ndata: ${JSON.stringify(coarsePayload)}\n\n`))
            ;(window as any).__finishRefine = () => {
              controller.enqueue(encoder.encode(`event: final\ndata: ${JSON.stringify(finalPayload)}\n\n`))
              controller.close()
            }
          },
        })
        return Promise.resolve(
          new Response(stream, {
            status: 200,
            headers: { 'Content-Type': 'text/event-stream; charset=utf-8' },
          }),
        )
      }
      return origFetch(input, init)
    }
  })

  const textarea = page.getByRole('textbox', { name: '描述你的技术需求' })
  const submitBtn = page.getByTestId('match-submit-btn')
  await textarea.fill('产线质检')
  await submitBtn.click()

  // 粗排已展示但 AI 深度匹配仍在进行：标题、横幅、按钮锁定、首卡不提前挂最佳推荐
  await expect(page.getByTestId('refining-banner')).toBeVisible()
  await expect(page.getByRole('heading', { name: /AI 正在深度匹配中/ })).toBeVisible()
  await expect(page.getByTestId('match-mode-badge')).toContainText('AI 深度匹配中')
  await expect(page.locator('.match-cards-stack article').first().locator('.match-card__ribbon')).toHaveCount(0)

  // 未匹配完不能再次点击：按钮与快捷提问词禁用，且强点/快捷键不发起第 2 次请求
  await expect(submitBtn).toBeDisabled()
  await expect(submitBtn).toContainText('AI 深度匹配中...')
  await expect(page.getByTestId('quick-prompt-chip').first()).toBeDisabled()
  await submitBtn.click({ force: true })
  await textarea.press('Control+Enter')
  const countDuringRefine = await page.evaluate(() => (window as any).__recommendFetchCount)
  expect(countDuringRefine).toBe(1)

  // 放行 final：横幅消失、标题转完成态、挂上最佳推荐角标、按钮解锁恢复「一键匹配」
  await page.evaluate(() => (window as any).__finishRefine?.())
  await expect(page.getByTestId('refining-banner')).toHaveCount(0)
  await expect(page.getByRole('heading', { name: /为你找到\s*2\s*个最佳合作推荐/ })).toBeVisible()
  await expect(page.locator('.match-cards-stack article').first().locator('.match-card__ribbon')).toContainText('最佳推荐')
  await expect(submitBtn).toBeEnabled()
  await expect(submitBtn).toContainText('一键匹配')
})

test('紧凑视口下长标题与多行理由结果卡不重叠且第 2 张卡片技术主题不被遮挡', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 740 })
  await page.route(/\/api\/recommend(\/stream)?$/, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        query: '财务与大模型安全治理',
        message: null,
        match_mode: 'llm',
        cards: [
          {
            rank: 1,
            tech_id: 'T014',
            name: 'RPA+AI 财务与供应链单据自动稽核机器人全流程智能审核平台',
            tags: ['RPA', '票据OCR', '大模型', '财务自动化'],
            summary: '融合多版式票据 OCR 与大模型语义比对的跨系统自动对账、开票与三单匹配流程机器人。',
            reason: '大模型深度匹配财务与供应链单据自动稽核场景，支持无模板自适应解析扫描件印章、手写备注与跨页明细表，大幅降低差错率。',
            match_score: 96,
            booth_id: 'B02',
            booth_name: '数字办公展台',
            department: '数字办公部',
            media_count: 3,
            match_source: 'llm',
          },
          {
            rank: 2,
            tech_id: 'T015',
            name: '研发代码与大模型输入敏感信息防泄漏实时脱敏审计安全网关',
            tags: ['信息安全', '防泄漏', '脱敏审计', '大模型安全'],
            summary: '面向内部大模型助手与研发工具的实时 PII、密钥、源码片段识别脱敏与审计网关。',
            reason: '精准匹配大模型输入敏感信息防护与合规审计需求，毫秒级正则与轻量 NER 混合检测保障源码与客户隐私安全。',
            match_score: 91,
            booth_id: 'B04',
            booth_name: '信息安全展台',
            department: '信息安全部',
            media_count: 2,
            match_source: 'llm_semantic',
          },
          {
            rank: 3,
            tech_id: 'T016',
            name: '跨系统主数据治理与全链路血缘质量自动对码清洗平台',
            tags: ['主数据', '数据治理', '血缘追溯'],
            summary: '自动识别客户、物料、供应商重复编码与脏数据的主数据清洗、对码与全链路血缘追溯平台。',
            reason: '支撑跨系统数据口径统一与主数据质量治理，减少 ERP 与 CRM 数据合并冲突。',
            match_score: 85,
            booth_id: 'B05',
            booth_name: '大数据展台',
            department: '大数据中心',
            media_count: 1,
            match_source: 'llm',
          },
        ],
      }),
    })
  })

  await page.getByRole('textbox', { name: '描述你的技术需求' }).fill('财务与大模型安全治理')
  await page.getByTestId('match-submit-btn').click()
  await expect(page.getByRole('heading', { name: /为你找到\s*3\s*个最佳合作推荐/ })).toBeVisible()

  const cards = page.locator('.match-cards-stack article')
  await expect(cards).toHaveCount(3)

  const box1 = await cards.nth(0).boundingBox()
  const box2 = await cards.nth(1).boundingBox()
  const box3 = await cards.nth(2).boundingBox()
  const title2Box = await cards.nth(1).locator('.match-card__name').boundingBox()

  expect(box1).not.toBeNull()
  expect(box2).not.toBeNull()
  expect(box3).not.toBeNull()
  expect(title2Box).not.toBeNull()

  // 第 1 张卡片底部不得压盖第 2 张卡片顶部，第 2 张卡片底部不得压盖第 3 张卡片顶部
  expect(box1!.y + box1!.height).toBeLessThanOrEqual(box2!.y + 1)
  expect(box2!.y + box2!.height).toBeLessThanOrEqual(box3!.y + 1)

  // 第 2 张卡片技术主题完整位于卡片内部，顶部不被裁剪或遮挡
  expect(title2Box!.y).toBeGreaterThanOrEqual(box2!.y)
  expect(title2Box!.height).toBeGreaterThanOrEqual(20)
  expect(title2Box!.y + title2Box!.height).toBeLessThanOrEqual(box2!.y + box2!.height + 1)
})
