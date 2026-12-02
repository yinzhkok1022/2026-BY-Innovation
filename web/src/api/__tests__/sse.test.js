import { afterEach, describe, expect, it, vi } from 'vitest'
import { createSseParser } from '../client'
import { recommendStream } from '../index'
import { chatStream } from '../chat'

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

describe('SSE 解析与流式接口封装', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('createSseParser 正确处理跨 chunk 边界、CRLF 与 : ping 保活注释', () => {
    const events = []
    const parser = createSseParser((event, data) => events.push({ event, data }))

    parser.feed(': ping\r\n\r\nevent: coa')
    parser.feed('rse\r\ndata: {"match_mode":"coarse","cards":[]}\r')
    parser.feed('\n\r\n: keepalive\n\nevent: final\ndata: {"match_mode":"llm","cards":[{"tech_id":"T001"}]}\n\n')
    parser.end()

    expect(events).toEqual([
      { event: 'coarse', data: { match_mode: 'coarse', cards: [] } },
      { event: 'final', data: { match_mode: 'llm', cards: [{ tech_id: 'T001' }] } },
    ])
  })

  it('recommendStream 按序触发 onCoarse 与 onFinal', async () => {
    const mockFetch = vi.fn(async () =>
      sseResponse([
        'event: coarse\ndata: {"query":"机器人","match_mode":"coarse","cards":[{"tech_id":"T001"}],"refining":true}\n\n',
        ': ping\n\n',
        'event: final\ndata: {"query":"机器人","match_mode":"llm","cards":[{"tech_id":"T001","reason":"AI精选"}]}\n\n',
      ]),
    )
    vi.stubGlobal('fetch', mockFetch)

    const onCoarse = vi.fn()
    const onFinal = vi.fn()
    const res = await recommendStream('机器人', ['人工智能'], { onCoarse, onFinal })

    expect(mockFetch).toHaveBeenCalledTimes(1)
    expect(mockFetch.mock.calls[0][0]).toBe('/api/recommend/stream')
    expect(onCoarse).toHaveBeenCalledWith(expect.objectContaining({ match_mode: 'coarse', refining: true }))
    expect(onFinal).toHaveBeenCalledWith(expect.objectContaining({ match_mode: 'llm' }))
    expect(res.match_mode).toBe('llm')
  })

  it('recommendStream 遇 404 时自动回退到 POST /api/recommend', async () => {
    const mockFetch = vi.fn(async (url) => {
      if (url === '/api/recommend/stream') {
        return new Response('Not Found', { status: 404 })
      }
      return new Response(JSON.stringify({ query: '质检', match_mode: 'coarse', cards: [] }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    })
    vi.stubGlobal('fetch', mockFetch)

    const onFinal = vi.fn()
    const res = await recommendStream('质检', [], { onFinal })

    expect(mockFetch).toHaveBeenCalledTimes(2)
    expect(mockFetch.mock.calls[1][0]).toBe('/api/recommend')
    expect(onFinal).toHaveBeenCalledWith(expect.objectContaining({ match_mode: 'coarse' }))
    expect(res.match_mode).toBe('coarse')
  })

  it('recommendStream 收到 JSON 响应时直接触发 onFinal', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        new Response(JSON.stringify({ query: '质检', match_mode: 'llm', cards: [{ tech_id: 'T002' }] }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    )

    const onFinal = vi.fn()
    const res = await recommendStream('质检', [], { onFinal })
    expect(onFinal).toHaveBeenCalledWith(expect.objectContaining({ match_mode: 'llm' }))
    expect(res.cards).toHaveLength(1)
  })

  it('chatStream 实时回调 delta 并在 done 返回清洗后的完整回复', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        sseResponse([
          ': ping\n\n',
          'event: delta\ndata: {"content":"这是"}\n\n',
          'event: delta\ndata: {"content":"流式回复"}\n\n',
          'event: done\ndata: {"reply":"这是流式回复（已校验）"}\n\n',
        ]),
      ),
    )

    const chunks = []
    const onDone = vi.fn()
    const res = await chatStream([{ role: 'user', content: '你好' }], 'T001', {
      onDelta: (c) => chunks.push(c),
      onDone,
    })

    expect(chunks).toEqual(['这是', '流式回复'])
    expect(onDone).toHaveBeenCalledWith({ reply: '这是流式回复（已校验）' })
    expect(res.reply).toBe('这是流式回复（已校验）')
  })

  it('chatStream 遇 405 时自动回退到 POST /api/chat', async () => {
    const mockFetch = vi.fn(async (url) => {
      if (url === '/api/chat/stream') {
        return new Response('Method Not Allowed', { status: 405 })
      }
      return new Response(JSON.stringify({ reply: '回退回复' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    })
    vi.stubGlobal('fetch', mockFetch)

    const onDone = vi.fn()
    const res = await chatStream([{ role: 'user', content: '你好' }], null, { onDone })
    expect(mockFetch).toHaveBeenCalledTimes(2)
    expect(mockFetch.mock.calls[1][0]).toBe('/api/chat')
    expect(onDone).toHaveBeenCalledWith({ reply: '回退回复' })
    expect(res.reply).toBe('回退回复')
  })
})
