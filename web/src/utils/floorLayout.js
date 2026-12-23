/**
 * 2026 北研创新技术展 · 实际场地展台布局引擎：
 * 按真实场地平面图构建 54 个固定展位（1-1 ~ 5-10，6-1 ~ 6-4）：
 * - 第 1~5 排：每排 5 组双联展台（自右向左编号 r-1 ~ r-10）
 * - 第 6 排：右侧 2 组双联展台（6-1 ~ 6-4，对齐 4-3 / 2-1 列）
 * - 匹配到真实展位号（如 1-1、5-10、6-4）的展台精准落位对应物理展位；
 *   其他编号（如演示数据 A12/B03/C10）按展区分组有序分配至空闲展位；
 *   超过 54 个展台时自动切换展区高密度网格兜底，确保永不越界、永不重叠。
 */

import {
  AI_STACK_SUB_ZONES,
  AI_STACK_ZONE,
  MAIN_ZONES,
  subZoneColor,
  zoneColor,
} from './zonePalette'

export const MAP_WIDTH = 1200
export const MAP_HEIGHT = 860

// 展台区物理排布几何（严格对齐场地平面图）
const BOOTH_W = 66
const BOOTH_H = 34
const PAIR_INNER_GAP = 2
const PAIR_W = BOOTH_W * 2 + PAIR_INNER_GAP // 134
const PAIR_GAP = 31 // 双联组间距（含两侧展翼各 ~10px，保留清晰过道）
const PAIR_STEP = PAIR_W + PAIR_GAP // 165
const PAIR_ORIGIN_X = 224 // 左起第 1 组（r-10 / r-9）起点 X
const ROW_ORIGIN_Y = 258 // 第 1 排展台矩形顶部 Y
const ROW_PITCH = 72 // 排间距

// 超过 54 展台时的展区兜底区域（严格落在主展厅中心地面内）
const FLOOR_GRID_BOX = { x: 214, y: 244, w: 818, h: 430 }

const ZONE_SORT_ORDER = {
  'AI全栈:辅助研发': 0,
  'AI全栈:基础设施': 1,
  'AI全栈:应用': 2,
  安全: 3,
  生态: 4,
  综合: 5,
}

/** 构造 54 个物理展位与 27 组双联展台几何 */
function createVenueGeometry() {
  const slots = []
  const pairs = []

  // 第 1~5 排（每排 5 组，自左向右为 (10,9), (8,7), (6,5), (4,3), (2,1)）
  for (let row = 1; row <= 5; row++) {
    const y = ROW_ORIGIN_Y + (row - 1) * ROW_PITCH
    for (let pairIdx = 0; pairIdx < 5; pairIdx++) {
      const pairX = PAIR_ORIGIN_X + pairIdx * PAIR_STEP
      const leftCol = 10 - pairIdx * 2
      const rightCol = leftCol - 1
      const leftId = `${row}-${leftCol}`
      const rightId = `${row}-${rightCol}`

      pairs.push({
        key: `pair-${row}-${pairIdx}`,
        row,
        pairIdx,
        x: pairX,
        y,
        w: PAIR_W,
        h: BOOTH_H,
        leftId,
        rightId,
      })

      slots.push({
        slotId: leftId,
        row,
        col: leftCol,
        pairIdx,
        side: 'left',
        x: pairX,
        y,
        w: BOOTH_W,
        h: BOOTH_H,
      })
      slots.push({
        slotId: rightId,
        row,
        col: rightCol,
        pairIdx,
        side: 'right',
        x: pairX + BOOTH_W + PAIR_INNER_GAP,
        y,
        w: BOOTH_W,
        h: BOOTH_H,
      })
    }
  }

  // 第 6 排（仅右侧 2 组：对齐 pairIdx=3 (6-4, 6-3) 和 pairIdx=4 (6-2, 6-1)）
  const row6Y = ROW_ORIGIN_Y + 5 * ROW_PITCH
  for (let pairIdx = 3; pairIdx <= 4; pairIdx++) {
    const pairX = PAIR_ORIGIN_X + pairIdx * PAIR_STEP
    const leftCol = 10 - pairIdx * 2 // pairIdx=3 -> 4, pairIdx=4 -> 2
    const rightCol = leftCol - 1 // pairIdx=3 -> 3, pairIdx=4 -> 1
    const leftId = `6-${leftCol}`
    const rightId = `6-${rightCol}`

    pairs.push({
      key: `pair-6-${pairIdx}`,
      row: 6,
      pairIdx,
      x: pairX,
      y: row6Y,
      w: PAIR_W,
      h: BOOTH_H,
      leftId,
      rightId,
    })

    slots.push({
      slotId: leftId,
      row: 6,
      col: leftCol,
      pairIdx,
      side: 'left',
      x: pairX,
      y: row6Y,
      w: BOOTH_W,
      h: BOOTH_H,
    })
    slots.push({
      slotId: rightId,
      row: 6,
      col: rightCol,
      pairIdx,
      side: 'right',
      x: pairX + BOOTH_W + PAIR_INNER_GAP,
      y: row6Y,
      w: BOOTH_W,
      h: BOOTH_H,
    })
  }

  return { slots, pairs }
}

const { slots: RAW_VENUE_SLOTS, pairs: RAW_VENUE_PAIRS } = createVenueGeometry()

export const VENUE_SLOTS = Object.freeze(RAW_VENUE_SLOTS)
export const VENUE_PAIRS = Object.freeze(RAW_VENUE_PAIRS)

const SLOT_BY_ID = new Map(RAW_VENUE_SLOTS.map((slot) => [slot.slotId, slot]))

// 默认空闲展位分配顺序：按真实编号 1-1 → 1-10 → 2-1 → ... → 6-4
const NATURAL_ALLOCATION_SLOTS = [...RAW_VENUE_SLOTS].sort((a, b) =>
  a.row !== b.row ? a.row - b.row : a.col - b.col,
)

/** 解析展台号是否对应场地 54 个物理展位（支持 1-1、1-01、1_1、6-4 等写法） */
export function parseVenueSlotId(rawId) {
  const m = String(rawId || '').match(/^\s*([1-6])\s*[-_—–]\s*0?([1-9]|10)\s*$/)
  if (!m) return null
  const row = Number(m[1])
  const col = Number(m[2])
  const key = `${row}-${col}`
  return SLOT_BY_ID.has(key) ? key : null
}

/** 场馆固定建筑与功能区地标（与真实场地布局图一一对应） */
export const VENUE_LANDMARKS = Object.freeze({
  hall: { x: 96, y: 52, w: 958, h: 778 },
  visitorCheckin: { x: 672, y: 8, w: 244, h: 32, label: '参展人员签到区' },
  stage: { x: 204, y: 64, w: 726, h: 56, label: '舞台 + 签约台' },
  stageDivider: { x1: 156, x2: 1036, y: 129 },
  signingReg: { x: 104, y: 64, w: 40, h: 170, label: '签约登记' },
  audience: {
    rows: 3,
    cols: 27,
    startX: 196,
    startY: 142,
    seatW: 20,
    seatH: 14,
    gapX: 8,
    gapY: 10,
  },
  signingTalk: {
    cx: 132,
    r: 22,
    circlesY: [298, 356, 414],
    braceX: 162,
    labelX: 184,
    label: '签约沟通区',
  },
  exhibitorCheckin: { x: 1106, y: 356, w: 46, h: 178, label: '摊主签到区' },
  teaArea: { x: 186, y: 706, w: 354, h: 38, label: '茶歇区域  4张桌子' },
  giftArea: { x: 602, y: 706, w: 354, h: 38, label: '签约奖 + 参展礼' },
  controlRoom: { x: 16, y: 678, w: 116, h: 152, titleEn: 'CONTROL RM', titleCn: '控制室' },
  foodPrep: { x: 1054, y: 678, w: 130, h: 152, titleEn: 'FOOD PREP', titleCn: '备餐间' },
})

function compareBoothId(a, b) {
  return String(a.id || '').localeCompare(String(b.id || ''), 'zh-CN', { numeric: true })
}

function normalizeBoothBucket(booth) {
  const z = MAIN_ZONES.includes(booth.zone) ? booth.zone : '综合'
  if (z === AI_STACK_ZONE) {
    const sz = AI_STACK_SUB_ZONES.includes(booth.sub_zone) ? booth.sub_zone : '应用'
    return { zone: AI_STACK_ZONE, subZone: sz, orderKey: `${AI_STACK_ZONE}:${sz}` }
  }
  return { zone: z, subZone: '', orderKey: z }
}

function boothColor(allBooths, booth) {
  const { zone, subZone } = normalizeBoothBucket(booth)
  return zone === AI_STACK_ZONE ? subZoneColor(subZone) : zoneColor(allBooths, zone)
}

function floor2(value) {
  return Math.floor((value + 1e-9) * 100) / 100
}

/** 超过 54 展台时的高密度兜底排座，确保严格落在主展厅地面框内且互不重叠 */
function layoutDenseFallback(sortedBooths, allBooths) {
  const count = sortedBooths.length
  const { x: innerX, y: innerY, w: innerW, h: innerH } = FLOOR_GRID_BOX
  let best = null

  for (let cols = 1; cols <= count; cols++) {
    const rows = Math.ceil(count / cols)
    const gapX = cols > 1 ? Math.min(8, Math.max(0, (innerW / cols) * 0.14)) : 0
    const gapY = rows > 1 ? Math.min(8, Math.max(0, (innerH / rows) * 0.14)) : 0
    const rawW = (innerW - (cols - 1) * gapX) / cols
    const rawH = (innerH - (rows - 1) * gapY) / rows
    if (rawW <= 0 || rawH <= 0) continue
    const cellW = Math.min(BOOTH_W, rawW)
    const cellH = Math.min(BOOTH_H, rawH)
    const area = cellW * cellH
    const ratioPenalty = Math.abs(cellW / cellH - 1.9)
    const score = area - ratioPenalty * Math.min(180, area * 0.15)
    if (!best || score > best.score) {
      best = { cols, rows, cellW, cellH, gapX, gapY, score }
    }
  }

  const cols = best ? best.cols : Math.max(1, Math.ceil(Math.sqrt(count)))
  const rows = Math.ceil(count / cols)
  const cellW = floor2(best ? best.cellW : innerW / cols)
  const cellH = floor2(best ? best.cellH : innerH / rows)
  const gapX = floor2(best ? best.gapX : 0)
  const gapY = floor2(best ? best.gapY : 0)
  const usedW = cols * cellW + (cols - 1) * gapX
  const usedH = rows * cellH + (rows - 1) * gapY
  const offsetX = floor2(innerX + Math.max(0, (innerW - usedW) / 2))
  const offsetY = floor2(innerY + Math.max(0, (innerH - usedH) / 2))

  return sortedBooths.map((booth, index) => {
    const col = index % cols
    const row = Math.floor(index / cols)
    return {
      booth,
      slotId: null,
      x: Number((offsetX + col * (cellW + gapX)).toFixed(2)),
      y: Number((offsetY + row * (cellH + gapY)).toFixed(2)),
      w: cellW,
      h: cellH,
      color: boothColor(allBooths, booth),
    }
  })
}

export function buildStructuredFloorLayout(booths = []) {
  const counts = {
    total: booths.length,
    zones: { AI全栈: 0, 安全: 0, 生态: 0, 综合: 0 },
    subZones: { 辅助研发: 0, 基础设施: 0, 应用: 0 },
  }

  for (const booth of booths) {
    const { zone, subZone } = normalizeBoothBucket(booth)
    counts.zones[zone] += 1
    if (zone === AI_STACK_ZONE) {
      counts.subZones[subZone] += 1
    }
  }

  const denseOverflow = booths.length > RAW_VENUE_SLOTS.length

  if (denseOverflow) {
    const sorted = [...booths].sort((a, b) => {
      const ka = ZONE_SORT_ORDER[normalizeBoothBucket(a).orderKey] ?? 99
      const kb = ZONE_SORT_ORDER[normalizeBoothBucket(b).orderKey] ?? 99
      if (ka !== kb) return ka - kb
      return compareBoothId(a, b)
    })
    return {
      viewBox: { width: MAP_WIDTH, height: MAP_HEIGHT },
      landmarks: VENUE_LANDMARKS,
      pairs: [],
      slots: [],
      emptySlots: [],
      booths: layoutDenseFallback(sorted, booths),
      denseOverflow: true,
      counts,
    }
  }

  // 1. 优先将展台编号与场地 54 物理展位（1-1 ~ 6-4）精确匹配的展台落位
  const assignedBySlot = new Map()
  const unassigned = []

  for (const booth of booths) {
    const matchedSlotId = parseVenueSlotId(booth.id)
    if (matchedSlotId && !assignedBySlot.has(matchedSlotId)) {
      assignedBySlot.set(matchedSlotId, booth)
    } else {
      unassigned.push(booth)
    }
  }

  // 2. 其余非 r-c 编号展台（如演示数据 A12/B03/C10）按展区分组有序落入剩余空闲展位
  unassigned.sort((a, b) => {
    const ka = ZONE_SORT_ORDER[normalizeBoothBucket(a).orderKey] ?? 99
    const kb = ZONE_SORT_ORDER[normalizeBoothBucket(b).orderKey] ?? 99
    if (ka !== kb) return ka - kb
    return compareBoothId(a, b)
  })

  const freeSlots = NATURAL_ALLOCATION_SLOTS.filter((slot) => !assignedBySlot.has(slot.slotId))
  for (let i = 0; i < unassigned.length && i < freeSlots.length; i++) {
    assignedBySlot.set(freeSlots[i].slotId, unassigned[i])
  }

  const slots = RAW_VENUE_SLOTS.map((slot) => {
    const booth = assignedBySlot.get(slot.slotId) || null
    return {
      ...slot,
      booth,
      occupied: Boolean(booth),
      color: booth ? boothColor(booths, booth) : null,
    }
  })

  const positionedBooths = slots
    .filter((slot) => slot.occupied)
    .map((slot) => ({
      booth: slot.booth,
      slotId: slot.slotId,
      row: slot.row,
      col: slot.col,
      x: slot.x,
      y: slot.y,
      w: slot.w,
      h: slot.h,
      color: slot.color,
    }))

  const emptySlots = slots.filter((slot) => !slot.occupied)

  return {
    viewBox: { width: MAP_WIDTH, height: MAP_HEIGHT },
    landmarks: VENUE_LANDMARKS,
    pairs: RAW_VENUE_PAIRS,
    slots,
    emptySlots,
    booths: positionedBooths,
    denseOverflow: false,
    counts,
  }
}
