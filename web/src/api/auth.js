import { csrfToken, request } from './client'

export function adminLogin(payload) {
  return request('/admin/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function adminLogout() {
  // 会话凭据在 HttpOnly Cookie 中自动携带;写请求按双提交约定回传 CSRF 头
  return request('/admin/logout', {
    method: 'POST',
    headers: { 'X-CSRF-Token': csrfToken() },
  })
}

/** 探测当前会话是否有效(刷新后恢复登录态用) */
export function adminMe() {
  return request('/admin/me')
}
