import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { adminLogin, adminLogout, adminMe } from '../api/auth'

/**
 * 管理后台登录态(检视报告 P1-7 收尾)。
 *
 * 会话凭据存服务端下发的 HttpOnly Cookie,JS 不可读写,页面不再向
 * localStorage 写 token(XSS 无法窃取);本地只保留内存级"已登录"标记,
 * 刷新后由 ensureSessionChecked() 调 /api/admin/me 探测恢复。
 */
export const useAuth = defineStore('auth', () => {
  const authenticated = ref(false)
  const sessionChecked = ref(false)
  let checking = null

  const isAuthenticated = computed(() => authenticated.value)

  /** 首次进入 /admin* 前调用:探测 Cookie 会话是否仍有效(仅请求一次) */
  async function ensureSessionChecked() {
    if (sessionChecked.value) return
    if (!checking) {
      checking = (async () => {
        try {
          await adminMe()
          authenticated.value = true
        } catch {
          authenticated.value = false
        } finally {
          sessionChecked.value = true
          checking = null
        }
      })()
    }
    await checking
  }

  async function login(username, password) {
    // 失败时抛出后端 detail,由登录页展示;成功即 HttpOnly Cookie 已就位
    await adminLogin({ username, password })
    authenticated.value = true
    sessionChecked.value = true
  }

  async function logout() {
    try {
      await adminLogout()
    } catch {
      /* 后端会话已失效也不阻塞本地登出 */
    }
    authenticated.value = false
  }

  /** 任意管理接口返回 401 时由请求层调用:本地立即回到未登录态 */
  function markLoggedOut() {
    authenticated.value = false
  }

  return { isAuthenticated, sessionChecked, ensureSessionChecked, login, logout, markLoggedOut }
})
