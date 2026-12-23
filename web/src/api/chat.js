import { ApiError, request, requestSse } from './client'

export function chat(messages, techId, { signal } = {}) {
  return request('/chat', {
    method: 'POST',
    timeoutMs: 130_000,
    signal,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ messages, tech_id: techId }),
  })
}

export async function chatStream(messages, techId, { onDelta, onDone, signal } = {}) {
  let doneResult = null
  let accumulated = ''

  const res = await requestSse('/chat/stream', {
    method: 'POST',
    timeoutMs: 130_000,
    signal,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ messages, tech_id: techId }),
    onEvent(event, data) {
      if (event === 'delta' && data && typeof data.content === 'string' && data.content) {
        accumulated += data.content
        onDelta?.(data.content, data)
      } else if (event === 'done' && data && typeof data === 'object') {
        doneResult = data
        onDone?.(data)
      }
    },
  })

  if (res.mode === 'unsupported') {
    const fallbackData = await chat(messages, techId, { signal })
    onDone?.(fallbackData)
    return fallbackData
  }
  if (res.mode === 'json') {
    if (!res.data || typeof res.data !== 'object') {
      throw new ApiError('对话响应格式异常，请稍后重试')
    }
    onDone?.(res.data)
    return res.data
  }
  if (!doneResult) {
    if (accumulated) {
      doneResult = { reply: accumulated }
      onDone?.(doneResult)
      return doneResult
    }
    throw new ApiError('对话连接中断，请稍后重试')
  }
  return doneResult
}
