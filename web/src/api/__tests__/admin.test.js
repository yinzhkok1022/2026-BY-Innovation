import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('../../router', () => ({
  default: {
    currentRoute: { value: { path: '/admin/llm' } },
    push: vi.fn(),
  },
}))

vi.mock('../../stores/auth', () => ({
  useAuth: () => ({ markLoggedOut: vi.fn() }),
}))

import { testLlmConfig } from '../admin'

describe('admin API 超时设置', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('testLlmConfig 根据表单 llm_timeout_seconds 放宽前端超时并预留缓冲', async () => {
    const timeoutSpy = vi.spyOn(AbortSignal, 'timeout')
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        new Response(JSON.stringify({ ok: true, latency_ms: 120, reply: 'OK' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    )

    await testLlmConfig({
      target: 'llm',
      llm_base_url: 'https://api.example.com/v1',
      llm_model: 'MiniMax-M2.7',
      llm_timeout_seconds: 120,
    })
    expect(timeoutSpy).toHaveBeenLastCalledWith(130_000)

    await testLlmConfig({
      target: 'llm',
      llm_base_url: 'https://api.example.com/v1',
      llm_model: 'gpt-4o-mini',
      llm_timeout_seconds: 45,
    })
    expect(timeoutSpy).toHaveBeenLastCalledWith(55_000)

    // 未传 llm_timeout_seconds 时按上限 120s + 10s 缓冲，避免提前截断已保存的高超时配置
    await testLlmConfig({
      target: 'llm',
      llm_base_url: 'https://api.example.com/v1',
      llm_model: 'gpt-4o-mini',
    })
    expect(timeoutSpy).toHaveBeenLastCalledWith(130_000)
  })
})
