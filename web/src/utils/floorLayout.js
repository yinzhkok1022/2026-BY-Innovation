/**
 * 结构化展馆平面图自动排座引擎：
 * - 上半区：AI全栈（内嵌 辅助研发 / 基础设施 / 应用 三个子区岛）
 * - 中庭：主通道、主入口、AI 导览机（您在这里）
 * - 下半区：安全 / 生态 / 综合 三大展区岛
 * 按实际展台数量弹性分配岛宽与网格行列，50+ 展台一屏全显且永不重叠。
 */

import {
  AI_STACK_SUB_ZONES,
  AI_STACK_ZONE,
  CANONICAL_ZONE_COLORS,
  MAIN_ZONES,
  subZoneColor,
  zoneColor,
} from './zonePalette'

export const MAP_WIDTH = 1200
export const MAP_HEIGHT = 740

const OUTER_X = 20
const OUTER_W = MAP_WIDTH - OUTER_X * 2 // 1160

const TOP_Y = 16
const TOP_H = 354 // y: 16..370
const TOP_HEADER_H = 42
const TOP_PAD = 16
const SUB_GAP = 16

const CORRIDOR_Y = 382
const CORRIDOR_H = 62 // y: 382..444

const BOTTOM_Y = 456
const BOTTOM_H = 256 // y: 456..712
const ZONE_GAP = 18

const ISLAND_HEADER_H = 36
const ISLAND_PAD_X = 12
const ISLAND_PAD_Y = 12
const CELL_GAP = 9
const MAX_CELL_W = 108
const MAX_CELL_H = 52

function compareBoothId(a, b) {
  return String(a.id || '').localeCompare(String(b.id || ''), 'zh-CN', { numeric: true })
}

function normalizeBoothBucket(booth) {
  const z = MAIN_ZONES.includes(booth.zone) ? booth.zone : '综合'
  if (z === AI_STACK_ZONE) {
    const sz = AI_STACK_SUB_ZONES.includes(booth.sub_zone) ? booth.sub_zone : '应用'
    return { zone: AI_STACK_ZONE, subZone: sz }
  }
  return { zone: z, subZone: '' }
}

function floor2(value) {
  return Math.floor((value + 1e-9) * 100) / 100
}

/** 根据岛宽与展台数选出最接近黄金矩形比例（~1.85:1）且不越界的网格列数 */
function chooseGrid(count, innerW, innerH) {
  if (count <= 0 || innerW <= 0 || innerH <= 0) {
    return { cols: 1, rows: 1, cellW: 0, cellH: 0, gapX: 0, gapY: 0 }
  }
  let best = null
  for (let cols = 1; cols <= count; cols++) {
    const rows = Math.ceil(count / cols)
    const rawW = (innerW - (cols - 1) * CELL_GAP) / cols
    const rawH = (innerH - (rows - 1) * CELL_GAP) / rows
    if (rawW <= 12 || rawH <= 12) continue
    const cellW = Math.min(MAX_CELL_W, rawW)
    const cellH = Math.min(MAX_CELL_H, rawH)
    // 希望宽高比接近 1.85，且单元面积尽量大
    const ratioPenalty = Math.abs(cellW / cellH - 1.85)
    const score = cellW * cellH - ratioPenalty * 260
    if (!best || score > best.score) {
      best = { cols, rows, cellW, cellH, gapX: CELL_GAP, gapY: CELL_GAP, score }
    }
  }
  if (best) return best

  // 极端高密度兜底：自适应缩小间距且绝不向上钳位 cellW/cellH，确保严格落在岛内且互不重叠
  let fallback = null
  for (let cols = 1; cols <= count; cols++) {
    const rows = Math.ceil(count / cols)
    const gapX = cols > 1 ? Math.min(CELL_GAP, Math.max(0, (innerW / cols) * 0.18)) : 0
    const gapY = rows > 1 ? Math.min(CELL_GAP, Math.max(0, (innerH / rows) * 0.18)) : 0
    const rawW = (innerW - (cols - 1) * gapX) / cols
    const rawH = (innerH - (rows - 1) * gapY) / rows
    if (rawW <= 0 || rawH <= 0) continue
    const cellW = Math.min(MAX_CELL_W, rawW)
    const cellH = Math.min(MAX_CELL_H, rawH)
    const area = cellW * cellH
    const ratioPenalty = Math.abs(cellW / cellH - 1.85)
    const score = area - ratioPenalty * Math.min(260, area * 0.15)
    if (!fallback || score > fallback.score) {
      fallback = { cols, rows, cellW, cellH, gapX, gapY, score }
    }
  }
  if (fallback) return fallback

  const cols = Math.max(1, Math.ceil(Math.sqrt(count)))
  const rows = Math.ceil(count / cols)
  return {
    cols,
    rows,
    cellW: Math.min(MAX_CELL_W, innerW / cols),
    cellH: Math.min(MAX_CELL_H, innerH / rows),
    gapX: 0,
    gapY: 0,
  }
}

/** 按权重在 totalWidth 中分配各段宽度，保证最小宽度不低于 minWidth（除非 minWidth 总和超过可用宽） */
function allocateWidths(items, totalWidth, gap, minWidth) {
  if (!items.length) return []
  const available = Math.max(0, totalWidth - gap * Math.max(0, items.length - 1))
  const weights = items.map((item) => Math.max(4, item.count + 2))
  const weightSum = weights.reduce((acc, w) => acc + w, 0)
  const widths = weights.map((w) => Math.max(minWidth, (available * w) / weightSum))

  const sum = widths.reduce((acc, w) => acc + w, 0)
  const excess = sum - available
  if (excess > 1e-6) {
    if (minWidth * items.length >= available) {
      const scale = sum > 0 ? available / sum : 0
      for (let i = 0; i < widths.length; i++) {
        widths[i] *= scale
      }
    } else {
      // 仅对宽度大于 minWidth 的富余项按富余量等比例缩减，保证不低于 minWidth
      const totalSurplus = widths.reduce((acc, w) => acc + Math.max(0, w - minWidth), 0)
      if (totalSurplus > 0) {
        const keepRatio = Math.max(0, (totalSurplus - excess) / totalSurplus)
        for (let i = 0; i < widths.length; i++) {
          if (widths[i] > minWidth) {
            widths[i] = minWidth + (widths[i] - minWidth) * keepRatio
          }
        }
      }
    }
  }
  return widths
}

function layoutIslandBooths(booths, box, color) {
  const innerX = box.x + ISLAND_PAD_X
  const innerY = box.y + ISLAND_HEADER_H + ISLAND_PAD_Y
  const innerW = Math.max(0, box.w - ISLAND_PAD_X * 2)
  const innerH = Math.max(0, box.h - ISLAND_HEADER_H - ISLAND_PAD_Y * 2)

  const sorted = [...booths].sort(compareBoothId)
  if (!sorted.length) return []

  const grid = chooseGrid(sorted.length, innerW, innerH)
  const cols = grid.cols
  const rows = Math.ceil(sorted.length / cols)
  const cellW = floor2(grid.cellW)
  const cellH = floor2(grid.cellH)
  const gapX = floor2(grid.gapX)
  const gapY = floor2(grid.gapY)
  const usedW = cols * cellW + (cols - 1) * gapX
  const usedH = rows * cellH + (rows - 1) * gapY
  const offsetX = floor2(innerX + Math.max(0, (innerW - usedW) / 2))
  const offsetY = floor2(innerY + Math.max(0, (innerH - usedH) / 2))

  return sorted.map((booth, index) => {
    const col = index % cols
    const row = Math.floor(index / cols)
    return {
      booth,
      x: Number((offsetX + col * (cellW + gapX)).toFixed(2)),
      y: Number((offsetY + row * (cellH + gapY)).toFixed(2)),
      w: cellW,
      h: cellH,
      color,
    }
  })
}

export function buildStructuredFloorLayout(booths = []) {
  const subBuckets = Object.fromEntries(AI_STACK_SUB_ZONES.map((sz) => [sz, []]))
  const bottomBuckets = { 安全: [], 生态: [], 综合: [] }

  for (const booth of booths) {
    const { zone, subZone } = normalizeBoothBucket(booth)
    if (zone === AI_STACK_ZONE) {
      subBuckets[subZone].push(booth)
    } else {
      bottomBuckets[zone].push(booth)
    }
  }

  // 上半区：AI全栈外框 + 3 个子区岛
  const aiInnerX = OUTER_X + TOP_PAD
  const aiInnerY = TOP_Y + TOP_HEADER_H
  const aiInnerW = OUTER_W - TOP_PAD * 2
  const aiInnerH = TOP_H - TOP_HEADER_H - TOP_PAD

  const subMeta = AI_STACK_SUB_ZONES.map((sz) => ({
    subZone: sz,
    count: subBuckets[sz].length,
  }))
  const subWidths = allocateWidths(subMeta, aiInnerW, SUB_GAP, 220)

  let cursorX = aiInnerX
  const subZones = subMeta.map((item, idx) => {
    const w = subWidths[idx]
    const box = {
      x: Number(cursorX.toFixed(2)),
      y: aiInnerY,
      w: Number(w.toFixed(2)),
      h: aiInnerH,
    }
    cursorX += w + SUB_GAP
    const color = subZoneColor(item.subZone)
    return {
      key: `${AI_STACK_ZONE}:${item.subZone}`,
      zone: AI_STACK_ZONE,
      subZone: item.subZone,
      title: item.subZone,
      color,
      box,
      count: item.count,
      booths: layoutIslandBooths(subBuckets[item.subZone], box, color),
    }
  })

  // 下半区：安全 / 生态 / 综合 3 个独立展区岛
  const bottomNames = ['安全', '生态', '综合']
  const bottomMeta = bottomNames.map((z) => ({
    zone: z,
    count: bottomBuckets[z].length,
  }))
  const bottomWidths = allocateWidths(bottomMeta, OUTER_W, ZONE_GAP, 260)

  cursorX = OUTER_X
  const bottomZones = bottomMeta.map((item, idx) => {
    const w = bottomWidths[idx]
    const box = {
      x: Number(cursorX.toFixed(2)),
      y: BOTTOM_Y,
      w: Number(w.toFixed(2)),
      h: BOTTOM_H,
    }
    cursorX += w + ZONE_GAP
    const color = zoneColor(booths, item.zone)
    return {
      key: item.zone,
      zone: item.zone,
      subZone: '',
      title: item.zone,
      color,
      box,
      count: item.count,
      booths: layoutIslandBooths(bottomBuckets[item.zone], box, color),
    }
  })

  const positionedBooths = [
    ...subZones.flatMap((sz) => sz.booths),
    ...bottomZones.flatMap((bz) => bz.booths),
  ]

  const aiCount = AI_STACK_SUB_ZONES.reduce((sum, sz) => sum + subBuckets[sz].length, 0)

  return {
    viewBox: { width: MAP_WIDTH, height: MAP_HEIGHT },
    aiStackBox: {
      x: OUTER_X,
      y: TOP_Y,
      w: OUTER_W,
      h: TOP_H,
      title: AI_STACK_ZONE,
      color: CANONICAL_ZONE_COLORS[AI_STACK_ZONE],
      count: aiCount,
    },
    corridor: {
      x: OUTER_X,
      y: CORRIDOR_Y,
      w: OUTER_W,
      h: CORRIDOR_H,
    },
    subZones,
    bottomZones,
    booths: positionedBooths,
    counts: {
      total: booths.length,
      zones: {
        AI全栈: aiCount,
        安全: bottomBuckets['安全'].length,
        生态: bottomBuckets['生态'].length,
        综合: bottomBuckets['综合'].length,
      },
      subZones: {
        辅助研发: subBuckets['辅助研发'].length,
        基础设施: subBuckets['基础设施'].length,
        应用: subBuckets['应用'].length,
      },
    },
  }
}
