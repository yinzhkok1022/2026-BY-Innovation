async function request(path, options) {
  const resp = await fetch('/api' + path, options)
  if (!resp.ok) {
    throw new Error(`请求失败: ${resp.status}`)
  }
  return resp.json()
}

export function fetchStats() {
  return request('/admin/stats')
}

export async function downloadTemplate() {
  const resp = await fetch('/api/admin/template')
  if (!resp.ok) {
    throw new Error(`请求失败: ${resp.status}`)
  }
  return resp.blob()
}

export async function validateImport(file) {
  const form = new FormData()
  form.append('file', file)
  const resp = await fetch('/api/admin/import/validate', {
    method: 'POST',
    body: form,
  })
  if (!resp.ok) {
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
