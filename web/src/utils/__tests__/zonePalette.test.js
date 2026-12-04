import { describe, it, expect } from 'vitest'
import {
  AI_SUBZONE_COLORS,
  CANONICAL_ZONE_COLORS,
  ZONE_DEMAND_TAGS,
  ZONE_PALETTE,
  formatZoneLabel,
  zonesFrom,
  zoneColor,
} from '../zonePalette'

describe('zonePalette(两处地图共用的分区配色)', () => {
  it('调色板为 6 色', () => {
    expect(ZONE_PALETTE).toHaveLength(6)
    ZONE_PALETTE.forEach((color) => expect(color).toMatch(/^#[0-9a-f]{6}$/i))
  })

  it('按首次出现顺序去重分区并分配颜色(未知分区轮转,标准分区使用固定语义色)', () => {
    const booths = [
      { id: 'A12', zone: 'AI技术区' },
      { id: 'B03', zone: 'AI技术区' },
      { id: 'C07', zone: '能源技术区' },
    ]
    expect(zonesFrom(booths)).toEqual([
      { zone: 'AI技术区', color: ZONE_PALETTE[0] },
      { zone: '能源技术区', color: ZONE_PALETTE[1] },
    ])
    expect(zoneColor(booths, 'AI全栈', '应用')).toBe(AI_SUBZONE_COLORS.应用)
    expect(zoneColor(booths, '安全')).toBe(CANONICAL_ZONE_COLORS.安全)
  })

  it('分区数超过调色板时颜色循环', () => {
    const booths = Array.from({ length: 7 }, (_, i) => ({ id: `B${i}`, zone: `Z${i}` }))
    const zones = zonesFrom(booths)
    expect(zones[6].color).toBe(ZONE_PALETTE[0])
  })

  it('zoneColor 命中返回分区色,未知分区回退首色', () => {
    const booths = [{ id: 'A12', zone: 'AI技术区' }]
    expect(zoneColor(booths, 'AI技术区')).toBe(ZONE_PALETTE[0])
    expect(zoneColor(booths, '不存在的分区')).toBe('#4c6fff')
  })

  it('formatZoneLabel 正确拼接 AI全栈 子分类', () => {
    expect(formatZoneLabel('AI全栈', '辅助研发')).toBe('AI全栈 · 辅助研发')
    expect(formatZoneLabel('安全', '')).toBe('安全')
  })

  it('ZONE_DEMAND_TAGS 按规范顺序导出 6 个展区分类并绑定语义色', () => {
    expect(ZONE_DEMAND_TAGS.map((t) => t.label)).toEqual([
      'AI全栈 · 辅助研发',
      'AI全栈 · 基础设施',
      'AI全栈 · 应用',
      '安全',
      '生态',
      '综合',
    ])
    expect(ZONE_DEMAND_TAGS[0].color).toBe(AI_SUBZONE_COLORS.辅助研发)
    expect(ZONE_DEMAND_TAGS[3].color).toBe(CANONICAL_ZONE_COLORS.安全)
    expect(ZONE_DEMAND_TAGS[4].color).toBe(CANONICAL_ZONE_COLORS.生态)
  })
})
