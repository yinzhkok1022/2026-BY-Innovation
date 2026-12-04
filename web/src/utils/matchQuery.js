/**
 * 电子屏匹配查询、标签分组与领域视觉映射工具。
 * 保持纯函数以便 Vitest 直接覆盖;快捷提问词已由后端 /api/quick-prompts 基于成果库动态生成。
 */

export const MAX_QUERY_LEN = 200

/** 是否满足发起匹配条件:手写/输入文字与多选标签至少一项非空 */
export function canSubmitMatch(query, selectedTags = []) {
  const hasQuery = String(query || '').trim().length > 0
  const hasTags = Array.isArray(selectedTags) && selectedTags.some((t) => String(t || '').trim().length > 0)
  return hasQuery || hasTags
}

/** 构造提交给 /api/recommend 的规范载荷 */
export function buildMatchPayload(query, selectedTags = []) {
  const cleanQuery = String(query || '').trim().slice(0, MAX_QUERY_LEN)
  const cleanTags = []
  for (const tag of selectedTags || []) {
    const t = String(tag || '').trim()
    if (t && !cleanTags.includes(t)) cleanTags.push(t)
  }
  return { query: cleanQuery, tags: cleanTags }
}

/**
 * 选中快捷提问词时生成独立查询状态：填入提问文本并清空已选标签，避免旧标签污染本次匹配。
 */
export function applyQuickPrompt(promptText = '') {
  return {
    query: String(promptText || '').slice(0, MAX_QUERY_LEN),
    selectedTags: [],
  }
}

/**
 * 将库内高频标签与全量标签合并去重,切分为首屏主标签与「其他 ∨」扩展池。
 */
export function buildTagBuckets(hotTags = [], allTechs = [], primaryCount = 7) {
  const ordered = []
  const pushUnique = (tag) => {
    const clean = String(tag || '').trim()
    if (clean && !ordered.includes(clean)) ordered.push(clean)
  }

  for (const item of hotTags || []) {
    pushUnique(typeof item === 'string' ? item : item?.tag)
  }
  for (const tech of allTechs || []) {
    for (const tag of tech?.tags || []) pushUnique(tag)
    if (tech?.field) pushUnique(tech.field)
  }

  return {
    primary: ordered.slice(0, primaryCount),
    extra: ordered.slice(primaryCount),
  }
}

/**
 * 按技术领域/标签映射电子屏卡片左侧大号发光图标块。
 * 视觉对标参考图中的蓝/紫/青高饱和立体图标块。
 */
export function domainVisual(field = '', tags = [], department = '', name = '') {
  const text = `${name} ${field} ${(tags || []).join(' ')} ${department}`
  if (/视觉|质检|质量|安全|防护|巡检/.test(text)) {
    return {
      icon: 'shield',
      gradient: 'linear-gradient(145deg, #6366f1 0%, #4f46e5 55%, #7c3aed 100%)',
      glow: 'rgba(110, 96, 255, 0.48)',
    }
  }
  if (/客服|数字员工|对话/.test(text)) {
    return {
      icon: 'chat',
      gradient: 'linear-gradient(145deg, #818cf8 0%, #6366f1 52%, #7c3aed 100%)',
      glow: 'rgba(129, 140, 248, 0.48)',
    }
  }
  if (/会议|纪要|报表|办公|流程|RPA/.test(text)) {
    return {
      icon: 'file',
      gradient: 'linear-gradient(145deg, #2dd4bf 0%, #0ea5e9 55%, #2563eb 100%)',
      glow: 'rgba(45, 212, 191, 0.45)',
    }
  }
  if (/数据|治理|分析|画像|大屏/.test(text)) {
    return {
      icon: 'layers',
      gradient: 'linear-gradient(145deg, #22d3ee 0%, #0ea5e9 55%, #2563eb 100%)',
      glow: 'rgba(34, 211, 238, 0.46)',
    }
  }
  if (/机器人|叉车|协作|自动化/.test(text)) {
    return {
      icon: 'bot',
      gradient: 'linear-gradient(145deg, #38bdf8 0%, #2563eb 52%, #6366f1 100%)',
      glow: 'rgba(56, 189, 248, 0.48)',
    }
  }
  if (/能源|储能|光伏|电池|节能/.test(text)) {
    return {
      icon: 'bolt',
      gradient: 'linear-gradient(145deg, #34d399 0%, #06b6d4 55%, #2563eb 100%)',
      glow: 'rgba(45, 212, 191, 0.45)',
    }
  }
  if (/大模型|问答|知识|智能|人工智能|数字化/.test(text)) {
    return {
      icon: 'cloud',
      gradient: 'linear-gradient(145deg, #38bdf8 0%, #3b82f6 52%, #7c3aed 100%)',
      glow: 'rgba(59, 130, 246, 0.5)',
    }
  }
  return {
    icon: 'cpu',
    gradient: 'linear-gradient(145deg, #60a5fa 0%, #4f46e5 55%, #8b5cf6 100%)',
    glow: 'rgba(99, 102, 241, 0.46)',
  }
}

const MATCH_MODE_META = {
  refining: {
    label: 'AI 深度匹配中',
    icon: 'spark',
    tone: 'refining',
    desc: '大模型正在深度语义分析与精排，完成后将自动刷新排序与推荐理由…',
  },
  llm: {
    label: 'AI 大模型精选',
    icon: 'spark',
    tone: 'llm',
    desc: '由大模型结合语义理解与成果库事实精选排序',
  },
  coarse: {
    label: '关键词粗排',
    icon: 'search',
    tone: 'coarse',
    desc: '离线关键词与需求标签粗排匹配（未调用大模型）',
  },
  coarse_fallback: {
    label: '关键词粗排（AI 降级）',
    icon: 'sliders',
    tone: 'fallback',
    desc: '大模型暂不可用，已自动降级为关键词与标签粗排',
  },
}

const CARD_SOURCE_META = {
  llm: { label: 'LLM 精选', icon: 'spark', tone: 'llm' },
  llm_semantic: { label: 'LLM 语义发现', icon: 'spark', tone: 'semantic' },
  coarse: { label: '关键词粗排', icon: 'search', tone: 'coarse' },
  coarse_fallback: { label: '粗排降级', icon: 'sliders', tone: 'fallback' },
}

export function matchModeMeta(matchMode = '') {
  return MATCH_MODE_META[matchMode] || null
}

export function cardSourceMeta(matchSource = '') {
  return CARD_SOURCE_META[matchSource] || null
}
