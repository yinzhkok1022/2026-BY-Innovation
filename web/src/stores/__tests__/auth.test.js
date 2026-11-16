import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useAuth } from '../../stores/auth'

describe('auth', () => {
  beforeEach(() => { localStorage.clear(); setActivePinia(createPinia()) })
  afterEach(() => { vi.unstubAllGlobals() })

  function stubFetch(respond) {
    vi.stubGlobal('fetch', vi.fn(respond))
  }

  it('login 成功后处于已登录态,且不再向 localStorage 写 token', async () => {
    stubFetch(async () => new Response('{}', { status: 200 }))
    const auth = useAuth()
    await auth.login('admin', 'admin123')
    expect(auth.isAuthenticated).toBe(true)
    // 会话凭据只存 HttpOnly Cookie,前端不再持久化 token(检视报告 P1-7)
    expect(localStorage.getItem('innovation-admin-token')).toBeNull()
  })

  it('login 失败抛出后端 detail 且不保留会话', async () => {
    stubFetch(async () => new Response(
      JSON.stringify({ detail: '用户名或密码错误' }), { status: 401 }))
    const auth = useAuth()
    await expect(auth.login('admin', 'bad')).rejects.toThrow('用户名或密码错误')
    expect(auth.isAuthenticated).toBe(false)
  })

  it('logout 调用接口、携带 CSRF 双提交头并回到未登录态', async () => {
    const mock = vi.fn(async () => new Response('{}', { status: 200 }))
    vi.stubGlobal('fetch', mock)
    const auth = useAuth()
    await auth.login('admin', 'admin123')
    await auth.logout()
    expect(auth.isAuthenticated).toBe(false)
    const logoutCall = mock.mock.calls.find(([url]) => String(url).includes('/admin/logout'))
    expect(logoutCall).toBeTruthy()
    const options = logoutCall[1] || {}
    expect(options.headers['X-CSRF-Token']).toBeDefined()
  })

  it('ensureSessionChecked 探测有效会话后恢复登录态(仅探测一次)', async () => {
    const mock = vi.fn(async () => new Response(
      JSON.stringify({ username: 'admin' }), { status: 200 }))
    vi.stubGlobal('fetch', mock)
    const auth = useAuth()
    expect(auth.isAuthenticated).toBe(false)
    await auth.ensureSessionChecked()
    await auth.ensureSessionChecked()
    expect(auth.isAuthenticated).toBe(true)
    const meCalls = mock.mock.calls.filter(([url]) => String(url).includes('/admin/me'))
    expect(meCalls).toHaveLength(1)
  })

  it('ensureSessionChecked 探测 401 时保持未登录', async () => {
    stubFetch(async () => new Response(
      JSON.stringify({ detail: '未登录或登录已过期' }), { status: 401 }))
    const auth = useAuth()
    await auth.ensureSessionChecked()
    expect(auth.isAuthenticated).toBe(false)
  })

  it('markLoggedOut 立即回到未登录态(管理接口 401 时调用)', () => {
    const auth = useAuth()
    auth.markLoggedOut()
    expect(auth.isAuthenticated).toBe(false)
  })
})
