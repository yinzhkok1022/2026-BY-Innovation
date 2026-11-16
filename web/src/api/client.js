/**
 * 统一 HTTP 请求层(全站唯一 fetch 封装)。
 *
 * - 10s 超时:后端挂起时前端不会再无限 loading;
 * - 非 2xx 一律抛带 status 的 ApiError,错误文案优先取后端 detail;
 * - JSON 解析做防御:后端返回非 JSON(如网关错误页)时得到 null 而不是抛 SyntaxError;
 * - unauthorized 回调:管理端 401 时清理本地 token 并软跳登录页。
 */

const DEFAULT_TIMEOUT_MS = 10_000

export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

/**
 * 读登录时服务端下发的 CSRF Cookie(非 HttpOnly),写请求以 X-CSRF-Token
 * 头回传做双提交校验;会话本体在 HttpOnly Cookie 中,JS 不可见。
 */
export function csrfToken() {
  if (typeof document === 'undefined') return ''
  const match = document.cookie.match(/(?:^|;\s*)admin_csrf=([^;]+)/)
  return match ? decodeURIComponent(match[1]) : ''
}

async function parseBody(resp) {
  const text = await resp.text().catch(() => '')
  if (!text) return null
  try {
    return JSON.parse(text)
  } catch {
    return null // 网关错误页/空响应,交给调用方按数据缺失处理
  }
}

export async function request(path, { timeoutMs = DEFAULT_TIMEOUT_MS, unauthorized, ...options } = {}) {
  let resp
  try {
    resp = await fetch('/api' + path, {
      ...options,
      signal: options.signal || (timeoutMs > 0 ? AbortSignal.timeout(timeoutMs) : undefined),
    })
  } catch (err) {
    if (err && (err.name === 'TimeoutError' || err.name === 'AbortError')) {
      throw new ApiError('请求超时,请稍后重试')
    }
    throw new ApiError('网络异常,请检查连接后重试')
  }
  if (resp.status === 401 && unauthorized) {
    unauthorized()
    throw new ApiError('未登录或登录已过期', 401)
  }
  if (!resp.ok) {
    const body = await parseBody(resp)
    throw new ApiError((body && body.detail) || `请求失败: ${resp.status}`, resp.status)
  }
  return parseBody(resp)
}

export async function requestBlob(path, { timeoutMs = DEFAULT_TIMEOUT_MS, unauthorized, ...options } = {}) {
  let resp
  try {
    resp = await fetch('/api' + path, {
      ...options,
      signal: options.signal || (timeoutMs > 0 ? AbortSignal.timeout(timeoutMs) : undefined),
    })
  } catch (err) {
    if (err && (err.name === 'TimeoutError' || err.name === 'AbortError')) {
      throw new ApiError('请求超时,请稍后重试')
    }
    throw new ApiError('网络异常,请检查连接后重试')
  }
  if (resp.status === 401 && unauthorized) {
    unauthorized()
    throw new ApiError('未登录或登录已过期', 401)
  }
  if (!resp.ok) {
    throw new ApiError(`请求失败: ${resp.status}`, resp.status)
  }
  return resp.blob()
}
