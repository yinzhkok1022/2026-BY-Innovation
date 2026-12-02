import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useChat } from '../chat'

function sseResponse(chunks) {
  const encoder = new TextEncoder()
  const stream = new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk))
      }
      controller.close()
    },
  })
  return new Response(stream, {
    status: 200,
    headers: { 'Content-Type': 'text/event-stream; charset=utf-8' },
  })
}

describe('useChat (SSE 流式对话 store)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('收到 delta 时实时追加助手消息,收到 done 时以校验文本定稿', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        sseResponse([
          'event: delta\ndata: {"content":"第一段"}\n\n',
          'event: delta\ndata: {"content":"第二段"}\n\n',
          'event: done\ndata: {"reply":"第一段第二段（已净化）"}\n\n',
        ]),
      ),
    )

    const chat = useChat()
    await chat.send('介绍一下')

    expect(chat.sending).toBe(false)
    expect(chat.streamingContent).toBe('')
    expect(chat.messages).toEqual([
      { role: 'user', content: '介绍一下' },
      { role: 'assistant', content: '第一段第二段（已净化）' },
    ])
  })

  it('resetConversation 会中断在途流并不残留错误提示或旧消息', async () => {
    let capturedSignal = null
    vi.stubGlobal(
      'fetch',
      vi.fn((_url, opts) => {
        capturedSignal = opts.signal
        return new Promise((_resolve, reject) => {
          opts.signal.addEventListener('abort', () => {
            const err = new Error('Aborted')
            err.name = 'AbortError'
            reject(err)
          })
        })
      }),
    )

    const chat = useChat()
    const sendPromise = chat.send('慢请求')
    expect(chat.sending).toBe(true)

    chat.resetConversation()
    await sendPromise

    expect(capturedSignal?.aborted).toBe(true)
    expect(chat.sending).toBe(false)
    expect(chat.messages).toEqual([])
  })

  it('openPanel 切换话题时会中断旧话题在途流', async () => {
    let capturedSignal = null
    vi.stubGlobal(
      'fetch',
      vi.fn((_url, opts) => {
        capturedSignal = opts.signal
        return new Promise((_resolve, reject) => {
          opts.signal.addEventListener('abort', () => {
            const err = new Error('Aborted')
            err.name = 'AbortError'
            reject(err)
          })
        })
      }),
    )

    const chat = useChat()
    chat.openPanel({ id: 'T001', name: '技术A' })
    const sendPromise = chat.send('问题A')

    chat.openPanel({ id: 'T002', name: '技术B' })
    await sendPromise

    expect(capturedSignal?.aborted).toBe(true)
    expect(chat.techId).toBe('T002')
    expect(chat.sending).toBe(false)
    expect(chat.messages.some((m) => m.role === 'notice' && m.content.includes('切换话题'))).toBe(true)
  })
})
