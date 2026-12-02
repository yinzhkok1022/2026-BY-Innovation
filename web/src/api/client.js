/**
 * 统一 HTTP 请求层(全站唯一 fetch 封装)。
 *
 * - 10s 超时:后端挂起时前端不会再无限 loading;
 * - 非 2xx 一律抛带 status 的 ApiError,错误文案优先取后端 detail;
 * - JSON 解析做防御:后端返回非 JSON(如网关错误页)时得到 null 而不是抛 SyntaxError;
 * - unauthorized 回调:管理端 401 时清理本地 token 并软跳登录页。
 */

const DEFAULT_TIMEOUT_MS = 10_000
const DEFAULT_SSE_TIMEOUT_MS = 130_000

export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export function isAbortError(err) {
  return Boolean(err && err.name === 'AbortError')
}

function makeAbortError() {
  if (typeof DOMException !== 'undefined') {
    return new DOMException('Aborted', 'AbortError')
  }
  const err = new Error('Aborted')
  err.name = 'AbortError'
  return err
}

/**
 * 增量 SSE 解析器：兼容任意 chunk 边界、\r\n / \n 行尾、: 注释保活行与多行 data。
 */
export function createSseParser(onEvent) {
  let buffer = ''
  let eventName = ''
  let dataLines = []

  function flushBlock() {
    if (dataLines.length > 0) {
      const raw = dataLines.join('\n')
      let parsed = raw
      try {
        parsed = JSON.parse(raw)
      } catch {
        // 非 JSON 数据保留原始字符串
      }
      onEvent(eventName || 'message', parsed, raw)
    }
    eventName = ''
    dataLines = []
  }

  function processLine(line) {
    if (line === '') {
      flushBlock()
      return
    }
    if (line.startsWith(':')) {
      return // SSE 注释保活行(如 : ping)
    }
    if (line.startsWith('event:')) {
      eventName = line.slice(6).trim()
      return
    }
    if (line.startsWith('data:')) {
      const val = line.startsWith('data: ') ? line.slice(6) : line.slice(5)
      dataLines.push(val)
    }
  }

  return {
    feed(chunk) {
      if (!chunk) return
      buffer += chunk
      // 保留末尾孤立 \r,等下一 chunk 判断是否为 \r\n
      let trailingCR = false
      if (buffer.endsWith('\r')) {
        buffer = buffer.slice(0, -1)
        trailingCR = true
      }
      const normalized = buffer.replace(/\r\n/g, '\n').replace(/\r/g, '\n')
      const lines = normalized.split('\n')
      buffer = lines.pop() ?? ''
      if (trailingCR) buffer += '\r'
      for (const line of lines) {
        processLine(line)
      }
    },
    end() {
      if (buffer) {
        const normalized = buffer.replace(/\r\n/g, '\n').replace(/\r/g, '\n')
        buffer = ''
        for (const line of normalized.split('\n')) {
          processLine(line)
        }
      }
      flushBlock()
    },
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
    if (options.signal?.aborted) {
      throw makeAbortError()
    }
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

/**
 * 统一 SSE 流式请求封装(相对路径 /api + path):
 * - 支持外部 AbortSignal 与整体超时(默认 130s);
 * - 遇到 404/405 返回 { mode: 'unsupported' } 供调用方无缝回退普通 POST;
 * - 遇到非 text/event-stream(如 JSON)返回 { mode: 'json', data } 供调用方兼容处理;
 * - 正常 SSE 流按块解析,忽略 : ping 保活行并回调 onEvent(event, data, raw)。
 */
export async function requestSse(
  path,
  { timeoutMs = DEFAULT_SSE_TIMEOUT_MS, signal, onEvent, headers, ...options } = {},
) {
  if (signal?.aborted) {
    throw makeAbortError()
  }

  const controller = new AbortController()
  let timedOut = false
  const onCallerAbort = () => controller.abort()
  signal?.addEventListener('abort', onCallerAbort, { once: true })
  const timer =
    timeoutMs > 0
      ? setTimeout(() => {
          timedOut = true
          controller.abort()
        }, timeoutMs)
      : null

  let reader = null
  try {
    let resp
    try {
      resp = await fetch('/api' + path, {
        ...options,
        headers: {
          Accept: 'text/event-stream, application/json',
          ...(headers || {}),
        },
        signal: controller.signal,
      })
    } catch (err) {
      if (signal?.aborted) throw makeAbortError()
      if (timedOut || (err && err.name === 'TimeoutError')) {
        throw new ApiError('请求超时,请稍后重试')
      }
      if (err && err.name === 'AbortError') throw err
      throw new ApiError('网络异常,请检查连接后重试')
    }

    if (resp.status === 404 || resp.status === 405) {
      return { mode: 'unsupported' }
    }
    if (!resp.ok) {
      const body = await parseBody(resp)
      throw new ApiError((body && body.detail) || `请求失败: ${resp.status}`, resp.status)
    }

    const contentType = (resp.headers?.get?.('content-type') || '').toLowerCase()
    if (!contentType.includes('text/event-stream')) {
      const data = await parseBody(resp)
      return { mode: 'json', data }
    }

    const parser = createSseParser((event, data, raw) => {
      onEvent?.(event, data, raw)
    })

    if (resp.body && typeof resp.body.getReader === 'function') {
      reader = resp.body.getReader()
      const decoder = new TextDecoder('utf-8')
      while (true) {
        const { value, done } = await reader.read()
        if (done) break
        if (value) {
          parser.feed(decoder.decode(value, { stream: true }))
        }
      }
      const tail = decoder.decode()
      if (tail) parser.feed(tail)
      parser.end()
    } else {
      const text = await resp.text()
      parser.feed(text)
      parser.end()
    }

    return { mode: 'sse' }
  } catch (err) {
    if (signal?.aborted) throw makeAbortError()
    if (timedOut) throw new ApiError('请求超时,请稍后重试')
    if (err instanceof ApiError || isAbortError(err)) throw err
    throw new ApiError('网络异常,请检查连接后重试')
  } finally {
    if (timer) clearTimeout(timer)
    signal?.removeEventListener('abort', onCallerAbort)
    if (reader) {
      reader.cancel().catch(() => {})
    }
  }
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
