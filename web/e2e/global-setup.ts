import { copyFileSync, mkdirSync, rmSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = dirname(fileURLToPath(import.meta.url))

/**
 * 每轮测试开始前,把仓库种子数据 data/ 复制到隔离目录 server/.e2e-data/。
 * 后端 webServer 以 INNOVATION_DATA_DIR 指向该隔离目录启动,导入用例的写入
 * 永远不会落到仓库种子 data/ 上;硬杀进程也不存在污染风险。
 */
export default function globalSetup() {
  const seedDir = resolve(__dirname, '../../server/tests/fixtures/seed_data')
  const targetDir = resolve(__dirname, '../../server/.e2e-data')
  mkdirSync(targetDir, { recursive: true })
  rmSync(resolve(targetDir, 'media'), { recursive: true, force: true })
  for (const name of ['techs.json', 'booths.json', 'experts.json', 'departments.json']) {
    copyFileSync(resolve(seedDir, name), resolve(targetDir, name))
  }
}
