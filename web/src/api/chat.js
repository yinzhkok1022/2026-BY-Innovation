async function request(path, options) {
  const resp = await fetch('/api' + path, options)
  if (!resp.ok) {
    throw new Error(`请求失败: ${resp.status}`)
  }
  return resp.json()
}

export function chat(messages, techId) {
  return request('/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ messages, tech_id: techId }),
  })
}
