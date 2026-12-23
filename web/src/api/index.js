import { ApiError, request, requestSse } from './client'

function buildRecommendPayload(query, tags = []) {
  const payload = { query: String(query || '').trim() }
  if (Array.isArray(tags) && tags.length) {
    payload.tags = tags
  }
  return payload
}

export function recommend(query, tags = [], { signal } = {}) {
  const payload = buildRecommendPayload(query, tags)
  return request('/recommend', {
    method: 'POST',
    timeoutMs: 130_000,
    signal,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export async function recommendStream(query, tags = [], { onCoarse, onFinal, signal } = {}) {
  const payload = buildRecommendPayload(query, tags)
  let finalResult = null

  const res = await requestSse('/recommend/stream', {
    method: 'POST',
    timeoutMs: 130_000,
    signal,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    onEvent(event, data) {
      if (event === 'coarse' && data && typeof data === 'object') {
        onCoarse?.(data)
      } else if (event === 'final' && data && typeof data === 'object') {
        finalResult = data
        onFinal?.(data)
      }
    },
  })

  if (res.mode === 'unsupported') {
    const fallbackData = await recommend(query, tags, { signal })
    onFinal?.(fallbackData)
    return fallbackData
  }
  if (res.mode === 'json') {
    if (!res.data || typeof res.data !== 'object') {
      throw new ApiError('推荐响应格式异常，请稍后重试')
    }
    onFinal?.(res.data)
    return res.data
  }
  if (!finalResult) {
    throw new ApiError('推荐连接中断，请稍后重试')
  }
  return finalResult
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
