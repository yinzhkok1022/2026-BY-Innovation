import { request } from './client'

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
