import { request } from './client'

export function recommend(query, tags = []) {
  const payload = { query: String(query || '').trim() }
  if (Array.isArray(tags) && tags.length) {
    payload.tags = tags
  }
  return request('/recommend', {
    method: 'POST',
    timeoutMs: 35_000,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function fetchHotTags() {
  return request('/hot-tags')
}

export function fetchQuickPrompts(limit = 4) {
  return request(`/quick-prompts?limit=${encodeURIComponent(limit)}`)
}

export function fetchBooths() {
  return request('/booths')
}

export function fetchTechs() {
  return request('/techs')
}

export function fetchTech(id) {
  return request(`/techs/${encodeURIComponent(id)}`)
}
