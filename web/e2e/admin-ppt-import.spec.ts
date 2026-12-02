import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import {
  SEED_DATA_DIR,
  adminLogin,
  backupData,
  freshPage,
  restoreData,
} from './helpers'

const __dirname = dirname(fileURLToPath(import.meta.url))
const PPT_IMPORT_PAGE = '/admin/import/ppt'
const PPT_MIME = 'application/vnd.openxmlformats-officedocument.presentationml.presentation'

function uploadPpt(page: import('@playwright/test').Page, fixtureName: string, uploadName: string) {
  return page.setInputFiles('.ppt-import-page input[type="file"]', {
    name: uploadName,
    mimeType: PPT_MIME,
    buffer: readFileSync(resolve(__dirname, 'fixtures', fixtureName)),
  })
}

function formInput(container: import('@playwright/test').Locator, label: string) {
  return container.locator('.el-form-item', { hasText: label }).locator('input, textarea').first()
}

test.describe('PPT 导入与参观端图集灯箱(写隔离数据目录,自动备份还原)', () => {
  let snapshot: Record<string, string>

  test.beforeEach(async ({ page }) => {
    snapshot = backupData()
    await freshPage(page)
    await adminLogin(page)
  })

  test.afterEach(() => {
    restoreData(snapshot)
  })

  test('自动匹配补充已有成果 → 采纳文案与筛选改图注 → 首页徽标/抽屉图集与灯箱 Escape 隔离', async ({ page }) => {
    await page.goto(PPT_IMPORT_PAGE)
    await uploadPpt(page, 'ppt-enrich-t001.pptx', 'T001_自适应协作机器人.pptx')

    const card = page.locator('.ppt-card').first()
    await expect(card).toBeVisible()
    await expect(card.getByText('自动关联')).toBeVisible()
    await expect(card.locator('.ppt-card__ledger-box')).toContainText('T001 · 自适应协作机器人系统')
    await expect(card.locator('.ppt-card__ledger-box')).toContainText('展台：A12')

    // 重叠字段(技术简介)保留 Excel 原值并展示 PPT 抽取稿,点击一键采纳
    const summaryInput = formInput(card, '技术简介')
    await expect(summaryInput).toHaveValue(/支持人机共融作业/)
    const draftBox = card.locator('.ppt-draft-box').first()
    await expect(draftBox).toContainText('PPT 抽取的新版柔性装配机器人简介文案')
    await draftBox.getByRole('button', { name: '采纳 PPT 文案' }).click()
    await expect(summaryInput).toHaveValue('PPT 抽取的新版柔性装配机器人简介文案，用于测试一键采纳功能。')

    // 提取出 2 张有效预览图且真实加载成功
    const mediaItems = card.locator('.ppt-media-item')
    await expect(mediaItems).toHaveCount(2)
    await expect.poll(async () =>
      mediaItems.nth(0).locator('img').evaluate((img: HTMLImageElement) => img.complete && img.naturalWidth > 0),
    ).toBe(true)

    // 修改第 1 张图注,取消勾选剔除第 2 张图
    await mediaItems.nth(0).locator('input[type="text"], .el-input__inner').fill('自定义架构图注-E2E')
    await mediaItems.nth(1).locator('.el-checkbox').click()
    await expect(mediaItems.nth(1)).toHaveClass(/ppt-media-item--excluded/)

    // 提交补充
    await page.getByRole('button', { name: '确认导入 1 项' }).click()
    await expect(page.locator('.el-message')).toContainText('知识库已更新')
    await expect(page.locator('.ppt-import-page__result')).toContainText('补充/更新技术成果 1 项')

    // 参观端首页待机态 & 搜索结果卡均显示「含 1 张图示」徽标
    await page.goto('/')
    const firstFeatured = page.locator('.match-cards-stack article').first()
    await expect(firstFeatured.locator('.match-card__media')).toContainText('含 1 张图示')

    await page.getByRole('textbox', { name: '描述你的技术需求' }).fill('自适应协作机器人')
    await page.getByTestId('match-submit-btn').click()
    const matchedCard = page.locator('.match-cards-stack article').first()
    await expect(matchedCard.locator('.match-card__media')).toContainText('含 1 张图示')

    // 点开详情抽屉:图集与修改后的图注可见,图片加载成功
    await matchedCard.getByRole('button', { name: '查看详情' }).click()
    const drawer = page.getByTestId('tech-detail-drawer')
    await expect(drawer).toBeVisible()
    const gallery = drawer.getByTestId('tech-media-gallery')
    await expect(gallery).toBeVisible()
    await expect(gallery).toContainText('PPT 图示与架构展示（共 1 张）')
    await expect(gallery).toContainText('自定义架构图注-E2E')
    await expect.poll(async () =>
      gallery.locator('img').first().evaluate((img: HTMLImageElement) => img.complete && img.naturalWidth > 0),
    ).toBe(true)

    // 打开灯箱后按 Escape 只关闭灯箱,不关闭外层详情抽屉
    await gallery.locator('.media-thumb').first().click()
    const lightbox = page.getByTestId('media-lightbox')
    await expect(lightbox).toBeVisible()
    await expect(lightbox).toContainText('1 / 1')
    await page.keyboard.press('Escape')
    await expect(lightbox).toHaveCount(0)
    await expect(drawer).toBeVisible()

    // 独立详情页同样展示图集与保留后的 Excel 主台账(展台仍为 A12)
    await page.goto('/tech/T001')
    await expect(page.locator('.booth-box__no')).toContainText('A12')
    await expect(page.getByText('七自由度自适应力控与端边云推理算法')).toBeVisible()
    await expect(page.getByTestId('tech-media-gallery')).toContainText('自定义架构图注-E2E')
  })

  test('多图灯箱左右切换与重传 PPT 勾选保留原有图示', async ({ page }) => {
    await page.goto(PPT_IMPORT_PAGE)
    await uploadPpt(page, 'ppt-enrich-t001.pptx', 'T001_v1.pptx')
    await expect(page.locator('.ppt-media-item')).toHaveCount(2)
    await page.getByRole('button', { name: '确认导入 1 项' }).click()
    await expect(page.locator('.ppt-import-page__result')).toContainText('补充/更新技术成果 1 项')

    // 详情页测试 2 张图的灯箱左右切换
    await page.goto('/tech/T001')
    const gallery = page.getByTestId('tech-media-gallery')
    await expect(gallery).toContainText('PPT 图示与架构展示（共 2 张）')
    await gallery.locator('.media-thumb').first().click()
    const lightbox = page.getByTestId('media-lightbox')
    await expect(lightbox).toContainText('1 / 2')
    await lightbox.getByRole('button', { name: '下一张' }).click()
    await expect(lightbox).toContainText('2 / 2')
    await lightbox.getByRole('button', { name: '上一张' }).click()
    await expect(lightbox).toContainText('1 / 2')
    await lightbox.getByRole('button', { name: '关闭大图' }).click()
    await expect(lightbox).toHaveCount(0)

    // 再次上传新版 PPT 并勾选「保留该成果原有图示，不使用本次 PPT 图片」
    await page.goto(PPT_IMPORT_PAGE)
    await uploadPpt(page, 'ppt-enrich-t001.pptx', 'T001_v2.pptx')
    const card = page.locator('.ppt-card').first()
    await expect(card.locator('.ppt-card__ledger-box')).toContainText('当前已有 2 张图示')
    await card.getByText('保留该成果原有图示，不使用本次 PPT 图片').click()
    await expect(card.locator('.ppt-media-item')).toHaveCount(0)
    await formInput(card, '核心技术').fill('二版核心技术说明')
    await page.getByRole('button', { name: '确认导入 1 项' }).click()
    await expect(page.locator('.ppt-import-page__result')).toContainText('补充/更新技术成果 1 项')

    await page.goto('/tech/T001')
    await expect(page.getByText('二版核心技术说明')).toBeVisible()
    await expect(page.getByTestId('tech-media-gallery')).toContainText('共 2 张')
  })

  test('未匹配 PPT 自动进入新建成果模式并联动创建占位展台与专家', async ({ page }) => {
    await page.goto(PPT_IMPORT_PAGE)
    await uploadPpt(page, 'ppt-new-tech.pptx', '全新光通信终端.pptx')

    const card = page.locator('.ppt-card').first()
    await expect(card).toContainText('待补全')
    await expect(page.getByRole('button', { name: /确认导入/ })).toBeDisabled()

    await formInput(card, '技术编号').fill('T025')
    await formInput(card, '技术领域').fill('光电子')
    await formInput(card, '展台编号').fill('Z88')
    await formInput(card, '第一贡献人').fill('陈博士')
    await formInput(card, '现场专家').fill('刘专家、钱专家')

    const submitBtn = page.getByRole('button', { name: '确认导入 1 项' })
    await expect(submitBtn).toBeEnabled()
    await submitBtn.click()

    const result = page.locator('.ppt-import-page__result')
    await expect(result).toContainText('新增技术成果 1 项')
    await expect(result).toContainText('自动创建占位展台:Z88')
    await expect(result).toContainText('自动收录现场专家:刘专家、钱专家')

    const seedTechs = JSON.parse(readFileSync(resolve(SEED_DATA_DIR, 'techs.json'), 'utf-8'))
    expect(seedTechs.some((t: { id: string }) => t.id === 'T025')).toBe(false)

    await page.goto('/tech/T025')
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('激光通信终端原型')
    await expect(page.locator('.tech-detail__contributor')).toContainText('陈博士')
    await expect(page.locator('.expert-item')).toHaveCount(2)
    await expect(page.locator('.expert-list')).toContainText('刘专家')
    await expect(page.locator('.expert-list')).toContainText('钱专家')
    await expect(page.locator('.expert-list')).not.toContainText('陈博士')
    await expect(page.locator('.booth-box__no')).toContainText('Z88')
    await expect(page.getByTestId('tech-media-gallery')).toContainText('共 1 张')
  })

  test('上传非 PPTX 伪造文件给出错误提示', async ({ page }) => {
    await page.goto(PPT_IMPORT_PAGE)
    await page.setInputFiles('.ppt-import-page input[type="file"]', {
      name: 'fake.pptx',
      mimeType: PPT_MIME,
      buffer: Buffer.from('not a valid pptx zip'),
    })
    await expect(page.locator('.el-message')).toContainText('不是有效的 Office 文件')
  })
})
