import type { Page } from '@playwright/test'
import { readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = dirname(fileURLToPath(import.meta.url))

export const API_BASE = 'http://127.0.0.1:8000'

/** 收藏数据在 localStorage 中的键,与 stores/favorites.js 保持一致 */
export const FAV_KEY = 'innovation-favorites'

/** 每个用例开始前清空本地状态,保证用例之间互不影响 */
export async function freshPage(page: Page) {
  await page.goto('/')
  await page.evaluate(() => localStorage.clear())
}

/**
 * data/ 目录四个 JSON 的备份与还原。
 * 后端每次请求都重新读盘(load_library),因此写回文件即恢复,无需重启服务。
 * 供导入用例使用:测试前备份,测试后还原,保证多次运行结果一致。
 */
const DATA_DIR = resolve(__dirname, '../../data')
const DATA_FILES = ['techs.json', 'booths.json', 'experts.json', 'departments.json'] as const

export function backupData(): Record<string, string> {
  const snapshot: Record<string, string> = {}
  for (const file of DATA_FILES) {
    snapshot[file] = readFileSync(resolve(DATA_DIR, file), 'utf-8')
  }
  return snapshot
}

export function restoreData(snapshot: Record<string, string>) {
  for (const file of DATA_FILES) {
    writeFileSync(resolve(DATA_DIR, file), snapshot[file])
  }
}
