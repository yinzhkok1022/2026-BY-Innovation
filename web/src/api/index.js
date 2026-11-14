async function request(path, options) {
  const resp = await fetch('/api' + path, options)
  if (!resp.ok) {
    throw new Error(`请求失败: ${resp.status}`)
  }
  return resp.json()
}

export function recommend(query) {
  return request('/recommend', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query }),
  })
}

export function fetchHotTags() {
  return request('/hot-tags')
}

export function fetchBooths() {
  return request('/booths')
}

export function fetchTechs() {
  return request('/techs')
}

export function fetchTech(id) {
  return request(`/techs/${id}`)
}
