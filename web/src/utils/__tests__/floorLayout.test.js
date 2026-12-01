import { describe, it, expect } from 'vitest'
import { buildStructuredFloorLayout, MAP_HEIGHT, MAP_WIDTH } from '../floorLayout'

function rectsOverlap(a, b) {
  return !(
    a.x + a.w <= b.x ||
    b.x + b.w <= a.x ||
    a.y + a.h <= b.y ||
    b.y + b.h <= a.y
  )
}

describe('floorLayout(50展台结构化分区自动排座)', () => {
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

  it('空展台列表与未知展区可安全兜底到综合展区', () => {
    const empty = buildStructuredFloorLayout([])
    expect(empty.booths).toHaveLength(0)
    expect(empty.subZones).toHaveLength(3)
    expect(empty.bottomZones).toHaveLength(3)

    const fallback = buildStructuredFloorLayout([{ id: 'X01', zone: '未知区' }])
    expect(fallback.counts.zones.综合).toBe(1)
    expect(fallback.booths[0].booth.id).toBe('X01')
  })

  it('极端偏斜分布（50 展台全集中单区、其余为 0）时各岛不低于最小宽且不越界不重叠', () => {
    const aiSkewed = Array.from({ length: 50 }, (_, i) => ({
      id: `A${String(i + 1).padStart(2, '0')}`,
      zone: 'AI全栈',
      sub_zone: '应用',
    }))
    const aiLayout = buildStructuredFloorLayout(aiSkewed)
    for (const island of aiLayout.subZones) {
      expect(island.box.w).toBeGreaterThanOrEqual(220)
      for (const item of island.booths) {
        expect(item.x).toBeGreaterThanOrEqual(island.box.x)
        expect(item.y).toBeGreaterThanOrEqual(island.box.y)
        expect(item.x + item.w).toBeLessThanOrEqual(island.box.x + island.box.w)
        expect(item.y + item.h).toBeLessThanOrEqual(island.box.y + island.box.h)
      }
    }
    for (let i = 0; i < aiLayout.booths.length; i++) {
      for (let j = i + 1; j < aiLayout.booths.length; j++) {
        expect(rectsOverlap(aiLayout.booths[i], aiLayout.booths[j])).toBe(false)
      }
    }

    const bottomSkewed = Array.from({ length: 50 }, (_, i) => ({
      id: `S${String(i + 1).padStart(2, '0')}`,
      zone: '安全',
      sub_zone: '',
    }))
    const bottomLayout = buildStructuredFloorLayout(bottomSkewed)
    for (const island of bottomLayout.bottomZones) {
      expect(island.box.w).toBeGreaterThanOrEqual(260)
      for (const item of island.booths) {
        expect(item.x).toBeGreaterThanOrEqual(island.box.x)
        expect(item.y).toBeGreaterThanOrEqual(island.box.y)
        expect(item.x + item.w).toBeLessThanOrEqual(island.box.x + island.box.w)
        expect(item.y + item.h).toBeLessThanOrEqual(island.box.y + island.box.h)
      }
    }
    for (let i = 0; i < bottomLayout.booths.length; i++) {
      for (let j = i + 1; j < bottomLayout.booths.length; j++) {
        expect(rectsOverlap(bottomLayout.booths[i], bottomLayout.booths[j])).toBe(false)
      }
    }
  })

  it('极端高密度（单岛 400 展台触发兜底排座）严格落在岛框内且互不重叠', () => {
    const dense = Array.from({ length: 400 }, (_, i) => ({
      id: `D${String(i + 1).padStart(3, '0')}`,
      zone: '综合',
      sub_zone: '',
    }))
    const layout = buildStructuredFloorLayout(dense)
    expect(layout.booths).toHaveLength(400)
    const targetIsland = layout.bottomZones.find((z) => z.zone === '综合')
    expect(targetIsland.booths).toHaveLength(400)

    for (const item of targetIsland.booths) {
      expect(item.w).toBeGreaterThan(0)
      expect(item.h).toBeGreaterThan(0)
      expect(item.x).toBeGreaterThanOrEqual(targetIsland.box.x)
      expect(item.y).toBeGreaterThanOrEqual(targetIsland.box.y)
      expect(item.x + item.w).toBeLessThanOrEqual(targetIsland.box.x + targetIsland.box.w)
      expect(item.y + item.h).toBeLessThanOrEqual(targetIsland.box.y + targetIsland.box.h)
      expect(item.x + item.w).toBeLessThanOrEqual(MAP_WIDTH)
      expect(item.y + item.h).toBeLessThanOrEqual(MAP_HEIGHT)
    }

    for (let i = 0; i < targetIsland.booths.length; i++) {
      for (let j = i + 1; j < targetIsland.booths.length; j++) {
        expect(rectsOverlap(targetIsland.booths[i], targetIsland.booths[j])).toBe(false)
      }
    }
  })
})
