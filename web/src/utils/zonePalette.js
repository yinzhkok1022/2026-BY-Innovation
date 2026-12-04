/**
 * 展台地图分区配色 —— ExpoFloorMap / BoothMapView / QuickExploreDrawer / BoothMiniMap
 * 的唯一颜色来源：四大展区与 AI全栈三子分类采用固定语义色，未知自定义分区按出现顺序轮转兜底。
 */

export const MAIN_ZONES = ['AI全栈', '安全', '生态', '综合']
export const AI_STACK_ZONE = 'AI全栈'
export const AI_STACK_SUB_ZONES = ['辅助研发', '基础设施', '应用']

export const ZONE_PALETTE = ['#4c6fff', '#7b5cff', '#22c3ee', '#2fbf71', '#f59e0b', '#ef6c9a']

export const CANONICAL_ZONE_COLORS = {
  AI全栈: '#4c6fff',
  安全: '#f59e0b',
  生态: '#10b981',
  综合: '#ec4899',
}

export const AI_SUBZONE_COLORS = {
  辅助研发: '#0ea5e9',
  基础设施: '#6366f1',
  应用: '#8b5cf6',
}

/** 默认兜底色(与调色板首色一致) */
const FALLBACK_COLOR = '#4c6fff'

/** 展台所属展区展示文案 */
export function formatZoneLabel(zone, subZone = '') {
  if (zone === AI_STACK_ZONE && subZone) {
    return `${zone} · ${subZone}`
  }
  return zone || '综合'
}

/** 由展台列表推导分区色表:去重(保序)+ 语义色优先 + 调色板轮转 */
export function zonesFrom(booths) {
  const seen = []
  for (const booth of booths) {
    const z = booth.zone || ''
    if (z && !seen.includes(z)) seen.push(z)
  }
  return seen.map((zone, index) => ({
    zone,
    color: CANONICAL_ZONE_COLORS[zone] || ZONE_PALETTE[index % ZONE_PALETTE.length],
  }))
}

/** 查询某展区/子分类颜色;优先语义配色,未知分区按顺序轮转或回退首色 */
export function zoneColor(booths, zone, subZone = '') {
  if (zone === AI_STACK_ZONE && subZone && AI_SUBZONE_COLORS[subZone]) {
    return AI_SUBZONE_COLORS[subZone]
  }
  if (CANONICAL_ZONE_COLORS[zone]) {
    return CANONICAL_ZONE_COLORS[zone]
  }
  const found = zonesFrom(booths).find((item) => item.zone === zone)
  return found ? found.color : FALLBACK_COLOR
}

/** 查询 AI全栈 子分类颜色 */
export function subZoneColor(subZone) {
  return AI_SUBZONE_COLORS[subZone] || CANONICAL_ZONE_COLORS[AI_STACK_ZONE]
}

/** 首页「需求标签」展区分类选项（与展馆分区唯一权威口径保持一致） */
export const ZONE_DEMAND_TAGS = [
  ...AI_STACK_SUB_ZONES.map((subZone) => ({
    label: formatZoneLabel(AI_STACK_ZONE, subZone),
    zone: AI_STACK_ZONE,
    subZone,
    color: subZoneColor(subZone),
  })),
  ...MAIN_ZONES.filter((zone) => zone !== AI_STACK_ZONE).map((zone) => ({
    label: formatZoneLabel(zone),
    zone,
    subZone: '',
    color: CANONICAL_ZONE_COLORS[zone] || FALLBACK_COLOR,
  })),
]
