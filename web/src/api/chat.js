import { request } from './client'

export function chat(messages, techId) {
  return request('/chat', {
    method: 'POST',
    timeoutMs: 35_000,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ messages, tech_id: techId }),
  })
}
