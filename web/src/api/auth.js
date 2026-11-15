async function request(path, options) {
  const resp = await fetch('/api' + path, options)
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}))
    throw new Error(body.detail || `请求失败: ${resp.status}`)
  }
  return resp.json()
}

export function adminLogin(payload) {
  return request('/admin/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function adminLogout(token) {
  return request('/admin/logout', {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
  })
}
