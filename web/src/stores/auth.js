import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { adminLogin, adminLogout } from '../api/auth'

export const ADMIN_TOKEN_KEY = 'innovation-admin-token'

function readToken() {
  try {
    return localStorage.getItem(ADMIN_TOKEN_KEY) || ''
  } catch {
    return ''
  }
}

export const useAuth = defineStore('auth', () => {
  const token = ref(readToken())
  const isAuthenticated = computed(() => Boolean(token.value))

  function persist() {
    try {
      if (token.value) {
        localStorage.setItem(ADMIN_TOKEN_KEY, token.value)
      } else {
        localStorage.removeItem(ADMIN_TOKEN_KEY)
      }
    } catch {
      /* 存储不可用时静默降级为内存态 */
    }
  }

  async function login(username, password) {
    const data = await adminLogin({ username, password })
    token.value = data.token
    persist()
  }

  async function logout() {
    try {
      if (token.value) await adminLogout(token.value)
    } catch {
      /* 后端会话已失效也不阻塞本地登出 */
    }
    token.value = ''
    persist()
  }

  return { token, isAuthenticated, login, logout }
})
