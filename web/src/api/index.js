import { request } from './client'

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
  return request(`/techs/${encodeURIComponent(id)}`)
}
