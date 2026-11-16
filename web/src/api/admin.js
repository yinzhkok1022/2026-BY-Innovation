import router from '../router'
import { ADMIN_TOKEN_KEY } from '../stores/auth'
import { request, requestBlob } from './client'

function authHeaders() {
  let token = ''
  try {
    token = localStorage.getItem(ADMIN_TOKEN_KEY) || ''
  } catch {
    /* 存储不可用时按未登录处理 */
  }
  return token ? { Authorization: `Bearer ${token}` } : {}
}

function onUnauthorized() {
  try {
    localStorage.removeItem(ADMIN_TOKEN_KEY)
  } catch {
    /* 忽略存储异常 */
  }
  // SPA 内软跳登录页并携带回跳地址,不整页刷新
  if (router.currentRoute.value.path !== '/login') {
    router.push({
      path: '/login',
      query: { redirect: window.location.pathname + window.location.search },
    })
  }
}

// 管理端统一入口:自动带 token、401 时清 token 并软跳登录
function adminRequest(path, options = {}) {
  return request(path, {
    unauthorized: onUnauthorized,
    ...options,
    headers: { ...authHeaders(), ...(options.headers || {}) },
  })
}

export function fetchStats() {
  return adminRequest('/admin/stats')
}

export function downloadTemplate() {
  return requestBlob('/admin/template', { headers: authHeaders(), unauthorized: onUnauthorized })
}

async function uploadForm(path, file) {
  const form = new FormData()
  form.append('file', file)
  // FormData 交由浏览器设置 Content-Type(含 boundary),不要手工覆盖
  return adminRequest(path, { method: 'POST', body: form })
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

export function validatePpt(file) {
  return uploadForm('/admin/import/ppt/validate', file)
}

export function revalidatePptCard(fields) {
  return adminRequest('/admin/import/ppt/revalidate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ fields }),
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
