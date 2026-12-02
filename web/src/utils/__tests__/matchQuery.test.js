import { describe, expect, it } from 'vitest'
import {
  MAX_QUERY_LEN,
  applyQuickPrompt,
  buildMatchPayload,
  buildTagBuckets,
  canSubmitMatch,
  cardSourceMeta,
  domainVisual,
  matchModeMeta,
} from '../matchQuery'

describe('matchQuery(电子屏查询与标签工具)', () => {
  it('文字或标签任一非空即可发起匹配,两者皆空不允许', () => {
    expect(canSubmitMatch('', [])).toBe(false)
    expect(canSubmitMatch('   ', ['  '])).toBe(false)
    expect(canSubmitMatch('AI质检', [])).toBe(true)
    expect(canSubmitMatch('', ['人工智能'])).toBe(true)
    expect(canSubmitMatch('需要问答系统', ['大模型'])).toBe(true)
  })

  it('buildMatchPayload 裁剪超长文本并去重标签', () => {
    const longText = '测'.repeat(MAX_QUERY_LEN + 40)
    const payload = buildMatchPayload(`  ${longText}  `, ['人工智能', ' 人工智能 ', '大模型', ''])
    expect(payload.query).toHaveLength(MAX_QUERY_LEN)
    expect(payload.tags).toEqual(['人工智能', '大模型'])
  })

  it('applyQuickPrompt 填入快捷提问词并清空已选标签，避免旧标签污染推荐', () => {
    const next = applyQuickPrompt('寻找AI质检方案')
    expect(next).toEqual({
      query: '寻找AI质检方案',
      selectedTags: [],
    })
    expect(buildMatchPayload(next.query, next.selectedTags)).toEqual({
      query: '寻找AI质检方案',
      tags: [],
    })

    const overLong = applyQuickPrompt('问'.repeat(MAX_QUERY_LEN + 15))
    expect(overLong.query).toHaveLength(MAX_QUERY_LEN)
    expect(overLong.selectedTags).toEqual([])

    expect(applyQuickPrompt(null)).toEqual({ query: '', selectedTags: [] })
  })

  it('buildTagBuckets 优先保留高频标签并无重复切分主池与扩展池', () => {
    const hot = [{ tag: '人工智能', count: 8 }, { tag: '大数据', count: 6 }]
    const techs = [
      { field: '人工智能', tags: ['人工智能', '机器人', '自动化'] },
      { field: '新能源', tags: ['新能源', '储能'] },
    ]
    const { primary, extra } = buildTagBuckets(hot, techs, 3)
    expect(primary).toEqual(['人工智能', '大数据', '机器人'])
    expect(extra).toEqual(['自动化', '新能源', '储能'])
  })

  it('domainVisual 按领域关键词返回对应矢量图标与渐变色', () => {
    expect(domainVisual('人工智能', ['机器视觉', '质量检测']).icon).toBe('shield')
    expect(domainVisual('大数据', ['数据治理']).icon).toBe('layers')
    expect(domainVisual('机器人', ['机器人']).icon).toBe('bot')
    expect(domainVisual('新能源', ['储能']).icon).toBe('bolt')
    expect(domainVisual('人工智能', ['大模型']).icon).toBe('cloud')
  })

  it('matchModeMeta 与 cardSourceMeta 明确区分 LLM 精选、深度匹配中与关键词粗排', () => {
    expect(matchModeMeta('refining')).toMatchObject({
      label: 'AI 深度匹配中',
      icon: 'spark',
      tone: 'refining',
    })
    expect(matchModeMeta('llm')).toMatchObject({ label: 'AI 大模型精选', tone: 'llm' })
    expect(matchModeMeta('coarse')).toMatchObject({ label: '关键词粗排', tone: 'coarse' })
    expect(matchModeMeta('coarse_fallback')).toMatchObject({ label: '关键词粗排（AI 降级）', tone: 'fallback' })
    expect(matchModeMeta('none')).toBeNull()

    expect(cardSourceMeta('llm')).toMatchObject({ label: 'LLM 精选', tone: 'llm' })
    expect(cardSourceMeta('llm_semantic')).toMatchObject({ label: 'LLM 语义发现', tone: 'semantic' })
    expect(cardSourceMeta('coarse')).toMatchObject({ label: '关键词粗排', tone: 'coarse' })
    expect(cardSourceMeta('coarse_fallback')).toMatchObject({ label: '粗排降级', tone: 'fallback' })
    expect(cardSourceMeta('')).toBeNull()
  })
})
