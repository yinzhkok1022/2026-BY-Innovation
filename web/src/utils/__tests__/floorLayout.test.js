import { describe, it, expect } from 'vitest'
import {
  buildStructuredFloorLayout,
  MAP_HEIGHT,
  MAP_WIDTH,
  parseVenueSlotId,
  VENUE_PAIRS,
  VENUE_SLOTS,
} from '../floorLayout'

function rectsOverlap(a, b) {
  return !(
    a.x + a.w <= b.x ||
    b.x + b.w <= a.x ||
    a.y + a.h <= b.y ||
    b.y + b.h <= a.y
  )
}

describe('floorLayout(实际场地 54 展位平面布局引擎)', () => {
  it('内置 54 个物理展位（1-1 ~ 5-10，6-1 ~ 6-4）与 27 组双联展台，位置关系与场地布局图一致', () => {
    expect(VENUE_SLOTS).toHaveLength(54)
    expect(VENUE_PAIRS).toHaveLength(27)

    // 校验所有 54 个物理展位落在画布内且两两不重叠
    for (const slot of VENUE_SLOTS) {
      expect(slot.x).toBeGreaterThanOrEqual(0)
      expect(slot.y).toBeGreaterThanOrEqual(0)
      expect(slot.x + slot.w).toBeLessThanOrEqual(MAP_WIDTH)
      expect(slot.y + slot.h).toBeLessThanOrEqual(MAP_HEIGHT)
    }
    for (let i = 0; i < VENUE_SLOTS.length; i++) {
      for (let j = i + 1; j < VENUE_SLOTS.length; j++) {
        expect(rectsOverlap(VENUE_SLOTS[i], VENUE_SLOTS[j])).toBe(false)
      }
    }

    const byId = Object.fromEntries(VENUE_SLOTS.map((s) => [s.slotId, s]))
    // 同排自右向左编号：1-10 在最左，1-1 在最右
    expect(byId['1-10'].x).toBeLessThan(byId['1-9'].x)
    expect(byId['1-9'].x).toBeLessThan(byId['1-2'].x)
    expect(byId['1-2'].x).toBeLessThan(byId['1-1'].x)
    // 第 1 排在最上方，第 6 排在最下方
    expect(byId['1-1'].y).toBeLessThan(byId['5-1'].y)
    expect(byId['5-1'].y).toBeLessThan(byId['6-1'].y)
    // 第 6 排仅右侧 6-4 ~ 6-1，分别垂直对齐 5-4 ~ 5-1
    expect(byId['6-4'].x).toBe(byId['5-4'].x)
    expect(byId['6-3'].x).toBe(byId['5-3'].x)
    expect(byId['6-2'].x).toBe(byId['5-2'].x)
    expect(byId['6-1'].x).toBe(byId['5-1'].x)
    expect(byId['6-5']).toBeUndefined()
  })

  it('精确解析真实展位编号并落位对应物理坐标', () => {
    expect(parseVenueSlotId('1-1')).toBe('1-1')
    expect(parseVenueSlotId(' 1-01 ')).toBe('1-1')
    expect(parseVenueSlotId('5_10')).toBe('5-10')
    expect(parseVenueSlotId('6-4')).toBe('6-4')
    expect(parseVenueSlotId('6-5')).toBeNull()
    expect(parseVenueSlotId('A12')).toBeNull()

    const layout = buildStructuredFloorLayout([
      { id: '1-10', zone: 'AI全栈', sub_zone: '应用' },
      { id: '6-1', zone: '安全', sub_zone: '' },
      { id: 'A12', zone: '生态', sub_zone: '' },
    ])
    expect(layout.booths).toHaveLength(3)
    expect(layout.emptySlots).toHaveLength(51)

    const b110 = layout.booths.find((b) => b.booth.id === '1-10')
    const b61 = layout.booths.find((b) => b.booth.id === '6-1')
    const ba12 = layout.booths.find((b) => b.booth.id === 'A12')
    expect(b110.slotId).toBe('1-10')
    expect(b61.slotId).toBe('6-1')
    // 非 r-c 编号自动分配到首个空闲展位 1-1
    expect(ba12.slotId).toBe('1-1')
    expect(b110.x).toBeLessThan(ba12.x)
    expect(ba12.y).toBeLessThan(b61.y)
  })

  it('将 50 个展台分配到四大展区与 AI全栈 3 个子区且互不重叠', () => {
    const booths = [
      ...Array.from({ length: 7 }, (_, i) => ({ id: `D0${i + 1}`, zone: 'AI全栈', sub_zone: '辅助研发' })),
      ...Array.from({ length: 9 }, (_, i) => ({ id: `I0${i + 1}`, zone: 'AI全栈', sub_zone: '基础设施' })),
      ...Array.from({ length: 14 }, (_, i) => ({ id: `A${String(i + 1).padStart(2, '0')}`, zone: 'AI全栈', sub_zone: '应用' })),
      ...Array.from({ length: 6 }, (_, i) => ({ id: `S0${i + 1}`, zone: '安全', sub_zone: '' })),
      ...Array.from({ length: 7 }, (_, i) => ({ id: `E0${i + 1}`, zone: '生态', sub_zone: '' })),
      ...Array.from({ length: 7 }, (_, i) => ({ id: `C0${i + 1}`, zone: '综合', sub_zone: '' })),
    ]

    const layout = buildStructuredFloorLayout(booths)
    expect(layout.counts.total).toBe(50)
    expect(layout.counts.zones).toEqual({ AI全栈: 30, 安全: 6, 生态: 7, 综合: 7 })
    expect(layout.counts.subZones).toEqual({ 辅助研发: 7, 基础设施: 9, 应用: 14 })
    expect(layout.booths).toHaveLength(50)
    expect(layout.emptySlots).toHaveLength(4)

    for (const item of layout.booths) {
      expect(item.x).toBeGreaterThanOrEqual(0)
      expect(item.y).toBeGreaterThanOrEqual(0)
      expect(item.x + item.w).toBeLessThanOrEqual(MAP_WIDTH)
      expect(item.y + item.h).toBeLessThanOrEqual(MAP_HEIGHT)
      expect(item.w).toBeGreaterThan(20)
      expect(item.h).toBeGreaterThan(15)
    }

    for (let i = 0; i < layout.booths.length; i++) {
      for (let j = i + 1; j < layout.booths.length; j++) {
        expect(rectsOverlap(layout.booths[i], layout.booths[j])).toBe(false)
      }
    }
  })

  it('空展台列表与未知展区可安全兜底到综合展区并保留 54 个空展位骨架', () => {
    const empty = buildStructuredFloorLayout([])
    expect(empty.booths).toHaveLength(0)
    expect(empty.emptySlots).toHaveLength(54)

    const fallback = buildStructuredFloorLayout([{ id: 'X01', zone: '未知区' }])
    expect(fallback.counts.zones.综合).toBe(1)
    expect(fallback.booths[0].booth.id).toBe('X01')
    expect(fallback.emptySlots).toHaveLength(53)
  })

  it('超出 54 展台（极端高密度 400 展台）触发兜底排座，严格落在画布内且互不重叠', () => {
    const dense = Array.from({ length: 400 }, (_, i) => ({
      id: `D${String(i + 1).padStart(3, '0')}`,
      zone: '综合',
      sub_zone: '',
    }))
    const layout = buildStructuredFloorLayout(dense)
    expect(layout.denseOverflow).toBe(true)
    expect(layout.booths).toHaveLength(400)

    for (const item of layout.booths) {
      expect(item.w).toBeGreaterThan(0)
      expect(item.h).toBeGreaterThan(0)
      expect(item.x).toBeGreaterThanOrEqual(0)
      expect(item.y).toBeGreaterThanOrEqual(0)
      expect(item.x + item.w).toBeLessThanOrEqual(MAP_WIDTH)
      expect(item.y + item.h).toBeLessThanOrEqual(MAP_HEIGHT)
    }

    for (let i = 0; i < layout.booths.length; i++) {
      for (let j = i + 1; j < layout.booths.length; j++) {
        expect(rectsOverlap(layout.booths[i], layout.booths[j])).toBe(false)
      }
    }
  })
})
