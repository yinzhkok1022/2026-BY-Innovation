import router from '../router'
import { useAuth } from '../stores/auth'
import { csrfToken, request, requestBlob } from './client'

function onUnauthorized() {
  // 会话过期:重置本地登录态,SPA 内软跳登录页并携带回跳地址,不整页刷新
  useAuth().markLoggedOut()
  if (router.currentRoute.value.path !== '/login') {
    router.push({
      path: '/login',
      query: { redirect: window.location.pathname + window.location.search },
    })
  }
}

// 管理端统一入口:CSRF 双提交头随请求携带(会话 Cookie 由浏览器自动附带),
// 401 时重置登录态并软跳登录
function adminRequest(path, options = {}) {
  return request(path, {
    unauthorized: onUnauthorized,
    ...options,
    headers: { 'X-CSRF-Token': csrfToken(), ...(options.headers || {}) },
  })
}

export function fetchStats() {
  return adminRequest('/admin/stats')
}

export function clearLibrary() {
  return adminRequest('/admin/library/clear', { method: 'POST' })
}

export function downloadTemplate() {
  return requestBlob('/admin/template', { unauthorized: onUnauthorized })
}

async function uploadForm(path, file, extraOptions = {}, extraFields = {}) {
  const form = new FormData()
  form.append('file', file)
  for (const [key, value] of Object.entries(extraFields)) {
    if (value !== undefined && value !== null) {
      form.append(key, String(value))
    }
  }
  // FormData 交由浏览器设置 Content-Type(含 boundary),不要手工覆盖
  return adminRequest(path, { method: 'POST', body: form, ...extraOptions })
}

export function validateImport(file) {
  return uploadForm('/admin/import/validate', file)
}

export function commitImport(rows) {
  return adminRequest('/admin/import/commit', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ rows }),
  })
}

export function validatePpt(file, splitMode = 'auto') {
  // 视觉模型识别多张图示及合集 PPT/PDF 并发抽取耗时较长,放宽前端超时至 180s
  return uploadForm('/admin/import/ppt/validate', file, { timeoutMs: 180_000 }, { split_mode: splitMode })
}

export function revalidatePptCard(fields, mode = 'create') {
  return adminRequest('/admin/import/ppt/revalidate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ fields, mode }),
  })
}

export function fetchLlmConfig() {
  return adminRequest('/admin/llm-config')
}

export function saveLlmConfig(payload) {
  return adminRequest('/admin/llm-config', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function testLlmConfig(payload) {
  const rawTimeout = Number(payload?.llm_timeout_seconds)
  const timeoutSeconds =
    Number.isFinite(rawTimeout) && rawTimeout >= 10 ? Math.min(rawTimeout, 120) : 120
  // 预留 10 秒缓冲，确保后端先返回明确的超时诊断信息而不被前端提前中断
  const timeoutMs = Math.round(timeoutSeconds * 1000) + 10_000
  return adminRequest('/admin/llm-config/test', {
    method: 'POST',
    timeoutMs,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}
