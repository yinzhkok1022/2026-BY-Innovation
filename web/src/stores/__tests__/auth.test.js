import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useAuth } from '../../stores/auth'

describe('auth', () => {
  beforeEach(() => { localStorage.clear(); setActivePinia(createPinia()) })
  afterEach(() => { vi.unstubAllGlobals() })

  function stubFetch(respond) {
    vi.stubGlobal('fetch', vi.fn(respond))
  }

  it('login 成功保存 token', async () => {
    stubFetch(async () => new Response(JSON.stringify({ token: 'tk-1' }), { status: 200 }))
    const auth = useAuth()
    await auth.login('admin', 'admin123')
    expect(auth.isAuthenticated).toBe(true)
    expect(localStorage.getItem('innovation-admin-token')).toBe('tk-1')
  })

  it('login 失败抛出后端 detail 且不保留会话', async () => {
    stubFetch(async () => new Response(
      JSON.stringify({ detail: '用户名或密码错误' }), { status: 401 }))
    const auth = useAuth()
    await expect(auth.login('admin', 'bad')).rejects.toThrow('用户名或密码错误')
    expect(auth.isAuthenticated).toBe(false)
    expect(localStorage.getItem('innovation-admin-token')).toBeNull()
  })

  it('logout 清空 token', async () => {
    localStorage.setItem('innovation-admin-token', 'tk-1')
    stubFetch(async () => new Response('{}', { status: 200 }))
    const auth = useAuth()
    expect(auth.isAuthenticated).toBe(true)
    await auth.logout()
    expect(auth.isAuthenticated).toBe(false)
    expect(localStorage.getItem('innovation-admin-token')).toBeNull()
  })
})
