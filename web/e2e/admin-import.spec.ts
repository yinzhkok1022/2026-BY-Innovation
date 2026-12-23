import { expect, test } from '@playwright/test'
import { existsSync, readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import {
  API_BASE,
  DATA_DIR,
  SEED_DATA_DIR,
  adminLogin,
  backupData,
  fetchAdminToken,
  freshPage,
  restoreData,
} from './helpers'

const __dirname = dirname(fileURLToPath(import.meta.url))

/**
 * 看护范围:管理后台
 * - 概览统计卡与技术/展台/专家/部门数量一致
 * - 成果导入:单表模板下载、非法文件拦截、错误行明细与提交禁用
 * - 有效导入:警告提示新增部门 → 确认导入 → 统计更新 → 前台可搜 & 详情展示新字段(忽略列不入库)
 * - 导入写隔离目录 server/.e2e-data/(globalSetup 从种子 data/ 播种):
 *   用例前备份隔离目录、用例后还原,保证可重复执行且种子 data/ 不被改动
 */

const IMPORT_PAGE = '/admin/import'

/** 通过隐藏 file input 注入文件,走真实 el-upload 上传链路 */
function uploadExcel(page: import('@playwright/test').Page, filePath: string, name: string) {
  return page.setInputFiles('.import-page input[type="file"]', {
    name,
    mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    buffer: readFileSync(filePath),
  })
}

test.describe('管理后台概览', () => {
  test.beforeEach(async ({ page }) => {
    await freshPage(page)
    await adminLogin(page)
  })

  test('统计卡与知识库规模一致', async ({ page }) => {
    await page.goto('/admin')
    await expect(page.getByText('技术成果总数')).toBeVisible()
    const values = page.locator('.stat-card__value')
    // 技术 / 展台 / 专家 / 部门 + 累计搜索次数(非负整数)
    await expect(values).toHaveText(['20', '10', '12', '6', /^\d+$/])
  })
})

test.describe('成果导入(写隔离数据目录,自动备份还原)', () => {
  let snapshot: Record<string, string>

  test.beforeEach(async ({ page }) => {
    snapshot = backupData()
    await freshPage(page)
    await adminLogin(page)
  })

  test.afterEach(() => {
    restoreData(snapshot)
  })

  test('模板下载返回标准单表工作簿', async ({ page, request }) => {
    await page.goto(IMPORT_PAGE)
    const [download] = await Promise.all([
      page.waitForEvent('download'),
      page.getByRole('button', { name: '下载模板' }).click(),
    ])
    expect(download.suggestedFilename()).toBe('技术成果导入模板.xlsx')
    // 前端下载走 /api/admin/template,直接校验其内容为标准工作簿(接口需登录)
    const token = await fetchAdminToken(request)
    const resp = await request.get(`${API_BASE}/api/admin/template`, {
      headers: { Authorization: `Bearer ${token}` },
    })
    expect(resp.ok()).toBeTruthy()
    expect(resp.headers()['content-type']).toContain('spreadsheetml')
  })

  test('上传非 Excel 文件提示解析失败', async ({ page }) => {
    await page.goto(IMPORT_PAGE)
    await page.setInputFiles('.import-page input[type="file"]', {
      name: 'fake.xlsx',
      mimeType: 'application/octet-stream',
      buffer: Buffer.from('this is not an excel file'),
    })
    // 非 zip 魔数被服务端上传守卫拦截(415),提示 Office 文件校验失败
    await expect(page.locator('.el-message')).toContainText('不是有效的 Office 文件')
  })

  test('含错误行时给出明细并允许丢弃错误行仅导入有效行', async ({ page }) => {
    await page.goto(IMPORT_PAGE)
    await uploadExcel(page, resolve(__dirname, 'fixtures/invalid-import.xlsx'), 'invalid-import.xlsx')
    await expect(page.getByText(/错误/).first()).toBeVisible()
    const tableRows = page.locator('.el-table__row')
    await expect(tableRows).toHaveCount(2)
    await expect(tableRows.nth(0)).toContainText('必填字段缺失: 技术简介')
    await expect(tableRows.nth(0)).toContainText('展台编号「X00」不在当前展台库中')
    await expect(tableRows.nth(1)).toContainText('已存在于成果库,导入后将更新台账字段')
    await expect(page.getByText('存在 1 条错误行，提交时将自动丢弃')).toBeVisible()

    const confirmBtn = page.getByRole('button', { name: '确认导入 1 条有效行' })
    await expect(confirmBtn).toBeEnabled()
    await confirmBtn.click()
    await expect(page.locator('.import-page__result')).toContainText('更新已有技术成果 1 项')
    await expect(page.locator('.import-page__result')).toContainText('已自动丢弃错误行 1 条')

    // 确认错误行(展台 X00 / 虚拟制片工作流)未被写入知识库,仅有效行(T001)更新成功
    const stats = await page.evaluate(async () => {
      const resp = await fetch('/api/admin/stats')
      return resp.json()
    })
    expect(stats).toMatchObject({ tech_count: 20, booth_count: 10 })
    await page.goto('/tech/T001')
    await expect(page.getByText('重复导入演示。')).toBeVisible()
  })

  test('有效导入三步闭环:校验警告 → 提交 → 前台可搜与详情展示新字段', async ({ page }) => {
    await page.goto(IMPORT_PAGE)
    await uploadExcel(page, resolve(__dirname, 'fixtures/valid-import.xlsx'), 'valid-import.xlsx')
    // 校验:1 行技术成果为警告(新部门),页面提示将自动新增部门
    await expect(page.locator('.el-table__row')).toHaveCount(1)
    await expect(page.getByText('创新实验室').first()).toBeVisible()
    await expect(page.getByText('王博士').first()).toBeVisible()
    await expect(page.getByText('林现场').first()).toBeVisible()
    await expect(page.getByRole('button', { name: '确认导入' })).toBeEnabled()
    // 提交导入
    await page.getByRole('button', { name: '确认导入' }).click()
    await expect(page.locator('.el-message')).toContainText('知识库已更新,前台即可搜索到新成果')
    // 后台统计更新(页面内 fetch 自动携带 HttpOnly 会话 Cookie,GET 免 CSRF)
    const stats = await page.evaluate(async () => {
      const resp = await fetch('/api/admin/stats')
      return { ok: resp.ok, body: await resp.json() }
    })
    expect(stats.ok).toBeTruthy()
    expect(stats.body).toMatchObject({ tech_count: 21, booth_count: 10, expert_count: 13, department_count: 7 })
    // 种子数据必须保持原样:导入只允许写后端的隔离数据目录(INNOVATION_DATA_DIR),不许碰仓库 data/
    const seedTechs = JSON.parse(readFileSync(resolve(SEED_DATA_DIR, 'techs.json'), 'utf-8'))
    expect(seedTechs.some((t) => t.id === 'T021')).toBe(false)
    // 前台可搜到新成果(支持按新字段检索)
    await page.goto('/')
    await page.getByRole('textbox', { name: '描述你的技术需求' }).fill('量子通信安全')
    await page.getByTestId('match-submit-btn').click()
    const firstCard = page.locator('.match-cards-stack article').first()
    await expect(firstCard.getByRole('heading')).toHaveText('量子密钥分发演示系统')
    // 新成果详情页展示新字段,第一贡献人与现场专家清晰分离,忽略列不出现
    await page.goto('/tech/T021')
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('量子密钥分发演示系统')
    await expect(page.locator('.tech-detail__contributor')).toContainText('王博士')
    await expect(page.locator('.expert-list')).toContainText('林现场')
    await expect(page.locator('.expert-list')).not.toContainText('王博士')
    await expect(page.getByText('抗量子计算攻击,理论安全性有物理保证。')).toBeVisible()
    await expect(page.getByText('已在实验室完成 50 公里光纤链路演示,可推广至政务与金融专线。')).toBeVisible()
    await expect(page.getByText('跨部门联合试点与原型共建')).toBeVisible()
    await expect(page.locator('.booth-box__name')).toContainText('智能制造展台')
    await expect(page.getByText('赵助理')).toHaveCount(0)
  })

  test('Excel 重复编号 Upsert 更新台账并无损保留已关联 PPT 细节与图示', async ({ page }) => {
    // 1. 先通过 PPT 为 T001 补充细节与图片
    await page.goto('/admin/import/ppt')
    await page.setInputFiles('.ppt-import-page input[type="file"]', {
      name: 'T001_协作机器人.pptx',
      mimeType: 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
      buffer: readFileSync(resolve(__dirname, 'fixtures/ppt-enrich-t001.pptx')),
    })
    await expect(page.locator('.ppt-card')).toHaveCount(1)
    await page.getByRole('button', { name: '确认导入 1 项' }).click()
    await expect(page.locator('.ppt-import-page__result')).toContainText('补充/更新技术成果 1 项')

    // 2. 再通过 Excel 导入同一编号 T001 的更新台账
    await page.goto(IMPORT_PAGE)
    await uploadExcel(page, resolve(__dirname, 'fixtures/upsert-t001.xlsx'), 'upsert-t001.xlsx')
    await expect(page.getByText('以下编号已存在于成果库')).toBeVisible()
    await expect(page.locator('.el-table__row').first()).toContainText('T001')
    const confirmBtn = page.getByRole('button', { name: '确认导入' })
    await expect(confirmBtn).toBeEnabled()
    await confirmBtn.click()
    await expect(page.locator('.import-page__result')).toContainText('更新已有技术成果 1 项')

    // 3. 验证前台详情页:Excel 台账字段已更新,且此前 PPT 细节与 2 张图示完整保留,同时旧展台残留现场专家已清理
    await page.goto('/tech/T001')
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('自适应协作机器人系统')
    await expect(page.getByText('Excel 更新后的最新台账简介。')).toBeVisible()
    await expect(page.locator('.tech-detail__contributor')).toContainText('陈总工')
    await expect(page.locator('.booth-box__no')).toContainText('B03')
    await expect(page.locator('.expert-list')).toContainText('周现场')
    await expect(page.locator('.expert-list')).not.toContainText('陈总工')
    await expect(page.getByText('七自由度自适应力控与端边云推理算法')).toBeVisible()
    await expect(page.getByTestId('tech-media-gallery')).toContainText('共 2 张')

    // 原展台 A12 上因 T001 迁走,旧现场专家张老师已清理,仅保留 T004 的李工
    await page.goto('/tech/T004')
    await expect(page.locator('.expert-list')).toContainText('李工')
    await expect(page.locator('.expert-list')).not.toContainText('张老师')
  })

  test('管理后台一键清空全部数据同步清理媒体目录并支持退出登录', async ({ page }) => {
    // 先导入 PPT 图片确保 media 目录存在
    await page.goto('/admin/import/ppt')
    await page.setInputFiles('.ppt-import-page input[type="file"]', {
      name: 'T001_协作机器人.pptx',
      mimeType: 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
      buffer: readFileSync(resolve(__dirname, 'fixtures/ppt-enrich-t001.pptx')),
    })
    await page.getByRole('button', { name: '确认导入 1 项' }).click()
    await expect(page.locator('.ppt-import-page__result')).toContainText('补充/更新技术成果 1 项')
    expect(existsSync(resolve(DATA_DIR, 'media'))).toBe(true)

    await page.goto('/admin')
    await page.getByTestId('clear-library-btn').click()
    await page.locator('.el-message-box').getByRole('button', { name: '确认清空' }).click()
    await expect(page.locator('.el-message')).toContainText('已清空全部数据')
    await expect(page.locator('.stat-card__value')).toHaveText(['0', '0', '0', '0', '0'])
    expect(existsSync(resolve(DATA_DIR, 'media'))).toBe(false)

    // 退出登录后再访问管理页被拦截回登录页
    await page.getByText('退出登录').click()
    await page.waitForURL(/\/login/)
    await page.goto('/admin')
    await page.waitForURL(/\/login/)
  })
})
