import { ADMIN_TOKEN_KEY } from '../stores/auth'

function authHeaders() {
  let token = ''
  try {
    token = localStorage.getItem(ADMIN_TOKEN_KEY) || ''
  } catch {
    /* 存储不可用时按未登录处理 */
  }
  return token ? { Authorization: `Bearer ${token}` } : {}
}

function handleUnauthorized(resp) {
  if (resp.status !== 401) return false
  try {
    localStorage.removeItem(ADMIN_TOKEN_KEY)
  } catch {
    /* 忽略存储异常 */
  }
  if (window.location.pathname !== '/login') {
    window.location.href = '/login'
  }
  return true
}

async function request(path, options = {}) {
  const resp = await fetch('/api' + path, {
    ...options,
    headers: { ...authHeaders(), ...(options.headers || {}) },
  })
  if (!resp.ok) {
    if (handleUnauthorized(resp)) throw new Error('未登录或登录已过期')
    const body = await resp.json().catch(() => ({}))
    throw new Error(body.detail || `请求失败: ${resp.status}`)
  }
  return resp.json()
}

export function fetchStats() {
  return request('/admin/stats')
}

export async function downloadTemplate() {
  const resp = await fetch('/api/admin/template', { headers: authHeaders() })
  if (!resp.ok) {
    if (handleUnauthorized(resp)) throw new Error('未登录或登录已过期')
    throw new Error(`请求失败: ${resp.status}`)
  }
  return resp.blob()
}

export async function validateImport(file) {
  const form = new FormData()
  form.append('file', file)
  const resp = await fetch('/api/admin/import/validate', {
    method: 'POST',
    headers: authHeaders(),
    body: form,
  })
  if (!resp.ok) {
    if (handleUnauthorized(resp)) throw new Error('未登录或登录已过期')
    const body = await resp.json().catch(() => ({}))
    throw new Error(body.detail || `请求失败: ${resp.status}`)
  }
  return resp.json()
}

export function commitImport(rows) {
  return request('/admin/import/commit', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ rows }),
  })
}

export async function validatePpt(file) {
  const form = new FormData()
  form.append('file', file)
  const resp = await fetch('/api/admin/import/ppt/validate', {
    method: 'POST',
    headers: authHeaders(),
    body: form,
  })
  if (!resp.ok) {
    if (handleUnauthorized(resp)) throw new Error('未登录或登录已过期')
    const body = await resp.json().catch(() => ({}))
    throw new Error(body.detail || `请求失败: ${resp.status}`)
  }
  return resp.json()
}

export function revalidatePptCard(fields) {
  return request('/admin/import/ppt/revalidate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ fields }),
  })
}

export function fetchLlmConfig() {
  return request('/admin/llm-config')
}

export function saveLlmConfig(payload) {
  return request('/admin/llm-config', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}
